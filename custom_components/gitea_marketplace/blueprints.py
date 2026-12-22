"""Updates for the blueprints Home Assistant has imported.

Every blueprint imported from a link keeps that link as its source_url.
BlueprintCoordinator reads the blueprints under <config>/blueprints, fetches
each source_url on the update interval and compares the two copies:

  - When both carry a version (see blueprint_version), a newer version on
    the source is an update. A lower one never is, so nothing is downgraded.
  - When either has no version, any change to the content is an update,
    shown with a short content fingerprint instead of a version.

Installing an update does what Home Assistant's own "Re-import blueprint"
does: it saves the new copy over the old one, keeps the source_url and
reloads the automations and scripts that use it. Gitea Marketplace keeps a
copy of the old file first and puts it back if saving fails.

A source_url on a Gitea server or GitHub account set up in Gitea Marketplace
is read through that server's API with its token, so blueprints in private
repositories work too. Any other link is fetched the way Home Assistant
fetches it on a re-import (public GitHub, gists, the community forum or a
plain .yaml link).

A blueprint can have an icon: a PNG next to its file, named after the file
(motion_light.png beside motion_light.yaml) or icon.png in the same folder.
It is read from the source with each check, the same way as the blueprint
(through a configured server's API with its token, or from a public GitHub
file link), and shown in the panel and as the update entity's picture.
Only PNG files up to MAX_ICON_BYTES count; without one the blueprint keeps
the generic blueprint picture.

The repositories of the followed blueprints are also searched for other
blueprints, which the panel offers to install (see async_discover): in the
folder tree the followed file lives in (blueprints/ in a repository laid
out as blueprints/<name>/<name>.yaml), at the same branch or tag. Installing
one saves it the way an import does, with a source_url, so it is followed
from then on.
"""

import asyncio
from dataclasses import dataclass
import hashlib
import json
import logging
from pathlib import Path, PurePosixPath
import re
import shutil
from typing import TYPE_CHECKING, Any

import aiohttp
from homeassistant.components.blueprint import BLUEPRINT_SCHEMA, DOMAIN as BLUEPRINT_DOMAIN, Blueprint, DomainBlueprints
from homeassistant.components.blueprint.importer import fetch_blueprint_from_url
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import yaml as yaml_util
from yarl import URL

from .api import GiteaClient, GiteaError
from .check import CURRENT_CHECK, add_work, work_done
from .const import (
    BACKUP_DIRECTORY,
    BLUEPRINT_BACKUP_DIRECTORY,
    BLUEPRINT_FETCH_TIMEOUT_SECONDS,
    CONF_UPDATE_INTERVAL,
    DEFAULT_UPDATE_INTERVAL_HOURS,
    DOMAIN,
    MAX_ICON_BYTES,
    SILENT_SERVER_SECONDS,
    WORK_DIRECTORY,
    update_interval,
)
from .github import GITHUB_RAW_HOST, GitHubClient, github_file
from .icons import accepted_png
from .version import is_newer

if TYPE_CHECKING:
    from .manager import GiteaMarketplace

_LOGGER = logging.getLogger(__name__)

# How many sources are fetched at the same time.
PARALLEL_FETCHES = 4

# Searching a repository for more blueprints: how deep below the top folder
# of a followed blueprint, how many YAML files at most, and how large one may be.
DISCOVERY_DEPTH = 2
DISCOVERY_MAX_FILES = 200
MAX_BLUEPRINT_BYTES = 256 * 1024

# A version at the end of the name, as in "Adaptive Lights · v0.15.0" or
# "Motion Light 1.2". It needs at least one dot, so "Motion Light 2" has none.
NAME_VERSION = re.compile(r"(?:^|[\s(\[])v?(\d+(?:\.\d+)+)[)\]]?\s*$", re.IGNORECASE)
# A version on the first line of the description, as in "**Version 0.15.0**"
# or "Version: 1.2".
DESCRIPTION_VERSION = re.compile(r"^\W*version\W+v?(\d+(?:\.\d+)+)\b", re.IGNORECASE)
# What separates the version from the rest of the name.
NAME_SEPARATORS = " \t·•|-–—:,(["


class BlueprintUpdateError(HomeAssistantError):
    """A blueprint update could not be checked or installed."""


# ----------------------------------------------------------------------
# Reading a blueprint
# ----------------------------------------------------------------------


def blueprint_version(metadata: dict[str, Any]) -> str | None:
    """Return the version a blueprint declares, or None.

    Home Assistant has no version field for blueprints, so authors put it
    in the name or at the top of the description. Both are read, the name
    first.
    """
    name = metadata.get("name")
    if isinstance(name, str) and (match := NAME_VERSION.search(name)):
        return match.group(1)
    description = metadata.get("description")
    if isinstance(description, str):
        first_line = description.strip().split("\n", 1)[0]
        if match := DESCRIPTION_VERSION.search(first_line):
            return match.group(1)
    return None


def display_name(metadata: dict[str, Any]) -> str:
    """Return the blueprint's name without the version at its end."""
    name = str(metadata.get("name") or "")
    match = NAME_VERSION.search(name)
    if match is None:
        return name
    return name[: match.start()].rstrip(NAME_SEPARATORS) or name


def _plain(value: Any) -> Any:
    """Turn YAML objects (such as !input) into JSON values for fingerprinting."""
    if isinstance(value, dict):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_plain(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, yaml_util.Input):
        return {"!input": value.name}
    return {f"!{type(value).__name__}": str(value)}


def fingerprint(data: dict[str, Any]) -> str:
    """Return a short fingerprint of a blueprint's content.

    It ignores formatting and comments (Home Assistant rewrites the file
    when it saves a blueprint) and the source_url (Home Assistant adds it on
    import), so the saved copy and its source match when nothing changed.
    """
    content = _plain(data)
    content.get("blueprint", {}).pop("source_url", None)
    encoded = json.dumps(content, sort_keys=True, ensure_ascii=False).encode()
    return hashlib.sha256(encoded).hexdigest()[:7]


@dataclass(slots=True, frozen=True)
class BlueprintCopy:
    """One copy of a blueprint, saved or at its source."""

    data: dict[str, Any]

    @property
    def metadata(self) -> dict[str, Any]:
        """The blueprint's metadata block (name, domain, source_url, ...)."""
        metadata: dict[str, Any] = self.data["blueprint"]
        return metadata

    @property
    def name(self) -> str:
        """The blueprint's name without a version suffix."""
        return display_name(self.metadata)

    @property
    def domain(self) -> str:
        """The blueprint domain: automation or script."""
        domain: str = self.metadata["domain"]
        return domain

    @property
    def declared_version(self) -> str | None:
        """The version the blueprint states in its name or description, if any."""
        return blueprint_version(self.metadata)

    @property
    def fingerprint(self) -> str:
        """A hash of the content, used as the version when none is stated."""
        return fingerprint(self.data)

    @property
    def version(self) -> str:
        """The declared version, or the content fingerprint when there is none."""
        return self.declared_version or self.fingerprint

    @property
    def min_version(self) -> str | None:
        """The minimum Home Assistant version the blueprint asks for, if any."""
        return (self.metadata.get("homeassistant") or {}).get("min_version")


def update_available(saved: BlueprintCopy, source: BlueprintCopy) -> bool:
    """Return True if the source copy is an update of the saved one."""
    if saved.declared_version and source.declared_version:
        return is_newer(source.declared_version, saved.declared_version)
    return saved.fingerprint != source.fingerprint


@dataclass(slots=True)
class TrackedBlueprint:
    """A saved blueprint with a source_url, and what its source has now."""

    domain: str
    # Path inside <config>/blueprints/<domain>, as in "soullink9/lights.yaml".
    path: str
    source_url: str
    saved: BlueprintCopy
    source: BlueprintCopy | None = None
    # Why the source could not be checked or can't be installed, if so.
    problem: str | None = None
    # The PNG next to the blueprint at its source (see blueprint_icon_paths), if any.
    icon: bytes | None = None

    @property
    def key(self) -> str:
        """The blueprint's identifier: its domain and path."""
        return blueprint_key(self.domain, self.path)

    @property
    def has_update(self) -> bool:
        """Whether the source offers a newer version than the saved copy."""
        return self.source is not None and self.problem is None and update_available(self.saved, self.source)


def fetch_timeout() -> int:
    """Seconds a source gets to answer: fewer while someone waits for a check in the panel.

    Then a little more than SILENT_SERVER_SECONDS, so that an API client's
    own limit runs out first and it can note that its server is silent.
    """
    return BLUEPRINT_FETCH_TIMEOUT_SECONDS if CURRENT_CHECK.get() is None else SILENT_SERVER_SECONDS + 5


async def read_at_most(response: aiohttp.ClientResponse, max_bytes: int) -> bytes | None:
    """Read a whole response body, or return None once it is larger than max_bytes.

    content.read(n) returns whatever has arrived so far, up to n bytes, not
    n bytes: reading an icon that way cut it off after the first network
    packets. This reads chunk by chunk until the end.
    """
    chunks: list[bytes] = []
    size = 0
    async for chunk in response.content.iter_chunked(64 * 1024):
        size += len(chunk)
        if size > max_bytes:
            return None
        chunks.append(chunk)
    return b"".join(chunks)


def blueprint_icon_paths(path: str) -> list[str]:
    """Where a blueprint's icon may be, next to its file, in the order they are tried.

    For blueprints/motion_light/motion_light.yaml: blueprints/motion_light/motion_light.png,
    then blueprints/motion_light/icon.png.
    """
    file = PurePosixPath(path)
    return [str(file.with_suffix(".png")), str(file.parent / "icon.png")]


# Owners shown by a friendlier name: (owner, repository) -> name. Home
# Assistant's own example blueprints link to its core repository.
KNOWN_SOURCES = {("home-assistant", "core"): "Home Assistant Core"}
# Sites shown by name, by host.
SITE_NAMES = {
    "github.com": "GitHub",
    GITHUB_RAW_HOST: "GitHub",
    "gist.github.com": "GitHub Gist",
    "gist.githubusercontent.com": "GitHub Gist",
    "community.home-assistant.io": "Home Assistant Community",
}


def describe_source(url: str, server: tuple[str, str, str] | None = None) -> tuple[str | None, str]:
    """Return (owner, site) of a blueprint's source_url, to show where it comes from.

    server is (site name, owner, repository) when the link is on a Gitea
    server or GitHub account set up here. Otherwise the link itself is read:
    GitHub and gist links name their owner; any other site is named by its
    host, without an owner.
    """
    if server is not None:
        site, owner, repository = server
        return KNOWN_SOURCES.get((owner.lower(), repository.lower()), owner), site
    link = URL(url)
    host = (link.host or "").lower()
    site = SITE_NAMES.get(host, host or url)
    if (found := github_file(url)) is not None:
        owner, repository = found[0], found[1]
        return KNOWN_SOURCES.get((owner.lower(), repository.lower()), owner), site
    parts = [part for part in link.path.split("/") if part]
    if host in ("gist.github.com", "gist.githubusercontent.com") and parts:
        return parts[0], site
    return None, site


@dataclass(slots=True)
class AvailableBlueprint:
    """A blueprint in the repository of a followed one that is not saved here yet."""

    # The link it is installed from, and followed by afterwards.
    source_url: str
    # The repository it is in, and its path there.
    owner: str
    repository: str
    path: str
    copy: BlueprintCopy
    icon: bytes | None = None

    @property
    def domain(self) -> str:
        """automation, script or template."""
        return self.copy.domain

    @property
    def target_path(self) -> str:
        """Where it is saved in <config>/blueprints/<domain>: <owner>/<file name>, as an import does."""
        return f"{self.owner}/{PurePosixPath(self.path).name}"


@dataclass(slots=True, frozen=True)
class RepositoryFile:
    """A file in a repository at a ref, reached through a client, and the link prefix of its files."""

    client: GiteaClient
    owner: str
    repository: str
    ref: str
    path: str
    # The source_url of a file is link_prefix + its path.
    link_prefix: str

    @property
    def repository_key(self) -> tuple[str, str, str, str]:
        """The repository (on its server) and ref."""
        return (self.client.base_url, self.owner.lower(), self.repository.lower(), self.ref)

    @property
    def search_root(self) -> tuple[str, int]:
        """The folder searched for more blueprints, and how deep.

        The top folder of the file (blueprints for blueprints/lights/lights.yaml),
        or the repository root, only its own files, for a file at the root.
        """
        parts = PurePosixPath(self.path).parts
        if len(parts) == 1:
            return "", 0
        return parts[0], DISCOVERY_DEPTH


def _parse_blueprint(content: bytes | None) -> Blueprint | None:
    """The valid blueprint in a YAML file, or None for any other file."""
    # Cheap test first: most YAML files in a repository are not blueprints,
    # and the YAML loader logs an error for each file it can't parse.
    if not content or b"blueprint:" not in content:
        return None
    try:
        data = yaml_util.parse_yaml(content.decode("utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("blueprint"), dict):
            return None
        blueprint = Blueprint(data, schema=BLUEPRINT_SCHEMA)
    except HomeAssistantError, UnicodeDecodeError, ValueError:
        return None
    return None if blueprint.validate() else blueprint


def blueprint_key(domain: str, path: str) -> str:
    """Return the id of a saved blueprint: "<domain>/<path>"."""
    return f"{domain}/{path}"


# ----------------------------------------------------------------------
# The coordinator
# ----------------------------------------------------------------------


class BlueprintCoordinator(DataUpdateCoordinator[dict[str, TrackedBlueprint]]):
    """Follows the source of every saved blueprint that has a source_url.

    There is one, shared by every server, because the blueprints
    folder is shared. It belongs to the first config entry set up with
    "Follow blueprint updates" on, and uses that entry's update interval.
    """

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, marketplace: GiteaMarketplace) -> None:
        """Set up the checks; the entry owns the schedule and the session."""
        hours = entry.options.get(CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL_HOURS)
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} blueprints",
            update_interval=update_interval(hours),
        )
        self._marketplace = marketplace
        self._lock = asyncio.Lock()
        # Blueprints that could be installed, by source_url (see async_discover).
        self.available: dict[str, AvailableBlueprint] = {}
        # Parsed repository files by (repository key, path, blob sha): None
        # when a file is not a blueprint. A file is only read again when it changes.
        self._file_cache: dict[tuple[tuple[str, str, str, str], str, str], AvailableBlueprint | None] = {}
        # Reads public GitHub repositories without a token, made on first use.
        self._public_github: GiteaClient | None = None

    # ------------------------------------------------------------------
    # Sync
    # ------------------------------------------------------------------

    def _domain_blueprints(self) -> dict[str, DomainBlueprints]:
        """The blueprint domains Home Assistant has loaded (automation, script, ...)."""
        return dict(self.hass.data.get(BLUEPRINT_DOMAIN, {}))

    async def _async_update_data(self) -> dict[str, TrackedBlueprint]:
        domains = self._domain_blueprints()
        if not domains:
            # Automations and scripts are not set up yet; keep what is known.
            return self.data or {}

        saved: dict[str, TrackedBlueprint] = {}
        for domain, domain_blueprints in domains.items():
            found = await domain_blueprints.async_get_blueprints()
            for path, blueprint in found.items():
                if not isinstance(blueprint, Blueprint):
                    continue  # failed to load; Home Assistant reports it
                source_url = blueprint.metadata.get("source_url")
                if not source_url:
                    continue  # made by hand: nothing to follow
                tracked = TrackedBlueprint(domain, path, source_url, BlueprintCopy(blueprint.data))
                saved[tracked.key] = tracked

        # Several blueprints can share one source; fetch each source once.
        semaphore = asyncio.Semaphore(PARALLEL_FETCHES)
        urls = sorted({tracked.source_url for tracked in saved.values()})

        add_work(len(urls))

        async def fetch(url: str) -> tuple[BlueprintCopy | str, bytes | None]:
            """The source copy (or why it can't be read) and its icon."""
            async with semaphore:
                try:
                    try:
                        result: BlueprintCopy | str = await self.async_fetch(url)
                    except BlueprintUpdateError as err:
                        result = str(err)
                    return result, await self.async_fetch_icon(url)
                finally:
                    work_done()

        fetched = dict(zip(urls, await asyncio.gather(*(fetch(url) for url in urls)), strict=True))
        results = {url: result for url, (result, _icon) in fetched.items()}
        icons = {url: icon for url, (_result, icon) in fetched.items()}

        previous = self.data or {}
        for key, tracked in saved.items():
            result = results[tracked.source_url]
            tracked.icon = icons[tracked.source_url]
            if isinstance(result, str):
                _LOGGER.warning("Could not check blueprint %s for updates: %s", key, result)
                # Keep the last known source, so a short outage doesn't hide an update.
                if (known := previous.get(key)) is not None:
                    tracked.source = known.source
                    tracked.icon = tracked.icon or known.icon
                tracked.problem = result
                continue
            tracked.source = result
            tracked.problem = self._install_problem(tracked)

        self.available = await self.async_discover(saved, domains)
        return saved

    def _install_problem(self, tracked: TrackedBlueprint) -> str | None:
        """Return why the source copy can't replace the saved one, if so."""
        source = tracked.source
        if source is None:
            return None
        if source.domain != tracked.domain:
            return f"The source is now a {source.domain} blueprint, not a {tracked.domain} blueprint"
        errors = Blueprint(source.data, schema=BLUEPRINT_SCHEMA).validate()
        if errors:
            return "; ".join(errors)
        return None

    async def async_fetch(self, url: str) -> BlueprintCopy:
        """Fetch the blueprint at a source_url. Raises BlueprintUpdateError."""
        try:
            async with asyncio.timeout(fetch_timeout()):
                if (found := self._server_source(url)) is not None:
                    client, owner, name, ref, path = found
                    content = await client.get_file(owner, name, path, ref)
                    if content is None:
                        raise BlueprintUpdateError(f"{path} is not in {owner}/{name} at {ref}")
                    data = yaml_util.parse_yaml(content.decode("utf-8"))
                    if not isinstance(data, dict):
                        raise BlueprintUpdateError("The source is not a blueprint")
                    blueprint = Blueprint(data, schema=BLUEPRINT_SCHEMA)
                else:
                    blueprint = (await fetch_blueprint_from_url(self.hass, url)).blueprint
        except BlueprintUpdateError:
            raise
        except TimeoutError as err:
            raise BlueprintUpdateError("The source did not answer in time") from err
        except aiohttp.ClientResponseError as err:
            raise BlueprintUpdateError(f"The source answered HTTP {err.status}") from err
        except aiohttp.ClientError as err:
            raise BlueprintUpdateError(f"Could not reach the source: {type(err).__name__}") from err
        except (GiteaError, HomeAssistantError, UnicodeDecodeError) as err:
            raise BlueprintUpdateError(str(err)) from err
        except (AssertionError, KeyError, TypeError, ValueError) as err:
            # Home Assistant's importer asserts the page is a YAML mapping;
            # a web page or a list instead of a blueprint ends up here.
            raise BlueprintUpdateError("The source is not a blueprint") from err
        # Home Assistant keeps the link in the saved copy; keep it in this
        # one too, so a source without it still compares as unchanged.
        blueprint.update_metadata(source_url=url)
        return BlueprintCopy(blueprint.data)

    async def async_fetch_icon(self, url: str) -> bytes | None:
        """Return the icon next to the blueprint at url, or None.

        Tried in the order of blueprint_icon_paths. A missing, unreadable or
        unacceptable icon is no error: the blueprint keeps the generic picture.
        """
        if (found := self._server_source(url)) is not None:
            client, owner, name, ref, path = found

            async def read(candidate: str) -> bytes | None:
                return await client.get_file(owner, name, candidate, ref, max_bytes=MAX_ICON_BYTES)

        elif (public := github_file(url)) is not None:
            # A public GitHub link without a GitHub account set up here: the
            # same host and no token, as the blueprint itself is fetched.
            owner, name, ref, path = public
            session = async_get_clientsession(self.hass)

            async def read(candidate: str) -> bytes | None:
                raw = f"https://{GITHUB_RAW_HOST}/{owner}/{name}/{ref}/{candidate}"
                async with session.get(raw, allow_redirects=False) as response:
                    if response.status != 200:
                        return None
                    return await read_at_most(response, MAX_ICON_BYTES)

        else:
            return None

        for candidate in blueprint_icon_paths(path):
            try:
                async with asyncio.timeout(fetch_timeout()):
                    data = await read(candidate)
            except (GiteaError, aiohttp.ClientError, TimeoutError) as err:
                _LOGGER.debug("Could not read the blueprint icon %s: %s", candidate, err)
                continue
            if (icon := accepted_png(data)) is not None:
                return icon
        return None

    # ------------------------------------------------------------------
    # More blueprints in the repositories of the followed ones
    # ------------------------------------------------------------------

    def _repository_file(self, url: str) -> RepositoryFile | None:
        """The repository file a source_url points at, if its repository can be read.

        On a server set up here, through its client and token; a public GitHub
        link through GitHub's API without a token. Anything else can't be
        searched.
        """
        found = self._server_source(url)
        if found is None and (public := github_file(url)) is not None:
            if self._public_github is None:
                self._public_github = GitHubClient(async_get_clientsession(self.hass), None)
            found = (self._public_github, *public)
        if found is None:
            return None
        client, owner, name, ref, path = found
        if not url.endswith(path):
            return None
        return RepositoryFile(client, owner, name, ref, path, url[: -len(path)])

    async def async_discover(
        self, saved: dict[str, TrackedBlueprint], domains: dict[str, DomainBlueprints]
    ) -> dict[str, AvailableBlueprint]:
        """Find the blueprints next to the followed ones that are not saved here.

        Each repository (at the followed ref) is searched once, from the top
        folder of a followed file; a repository that can't be read is
        skipped until the next check. Only valid blueprints of a domain
        Home Assistant has loaded are offered.
        """
        roots: dict[tuple[tuple[str, str, str, str], str], RepositoryFile] = {}
        installed: set[tuple[tuple[str, str, str, str], str]] = set()
        for tracked in saved.values():
            if (file := self._repository_file(tracked.source_url)) is None:
                continue
            installed.add((file.repository_key, file.path))
            roots.setdefault((file.repository_key, file.search_root[0]), file)

        # Repositories are searched, and their files read, a few at a time.
        semaphore = asyncio.Semaphore(PARALLEL_FETCHES)

        async def read(root: RepositoryFile, path: str, sha: str) -> AvailableBlueprint | None:
            async with semaphore:
                try:
                    return await self._read_blueprint(root, path, sha)
                finally:
                    work_done()

        async def search(root: RepositoryFile) -> list[AvailableBlueprint | None]:
            try:
                async with semaphore:
                    files = await self._list_yaml_files(root)
            except GiteaError as err:
                _LOGGER.debug("Could not search %s/%s for blueprints: %s", root.owner, root.repository, err)
                return []
            wanted = [(path, sha) for path, sha in files if (root.repository_key, path) not in installed]
            add_work(len(wanted))
            return await asyncio.gather(*(read(root, path, sha) for path, sha in wanted))

        available: dict[str, AvailableBlueprint] = {}
        for found in await asyncio.gather(*(search(root) for root in roots.values())):
            for item in found:
                if item is not None and item.domain in domains:
                    available[item.source_url] = item
        return available

    async def _list_yaml_files(self, root: RepositoryFile) -> list[tuple[str, str]]:
        """(path, blob sha) of the YAML files under the root folder, breadth first."""
        folder, depth = root.search_root
        queue = [(folder, 0)]
        files: list[tuple[str, str]] = []
        while queue and len(files) < DISCOVERY_MAX_FILES:
            directory, level = queue.pop(0)
            for entry in await root.client.list_directory(root.owner, root.repository, directory, root.ref):
                path = str(entry.get("path") or "")
                if entry.get("type") == "file" and path.endswith((".yaml", ".yml")):
                    files.append((path, str(entry.get("sha") or "")))
                elif entry.get("type") == "dir" and level < depth and path:
                    queue.append((path, level + 1))
        return files[:DISCOVERY_MAX_FILES]

    async def _read_blueprint(self, root: RepositoryFile, path: str, sha: str) -> AvailableBlueprint | None:
        """The blueprint in a repository file, or None if it is none (cached by blob sha)."""
        cache_key = (root.repository_key, path, sha)
        if sha and cache_key in self._file_cache:
            return self._file_cache[cache_key]
        source_url = root.link_prefix + path
        try:
            content = await root.client.get_file(root.owner, root.repository, path, root.ref, MAX_BLUEPRINT_BYTES)
        except GiteaError as err:
            # Not cached: tried again on the next check.
            _LOGGER.debug("Could not read %s: %s", source_url, err)
            return None
        item: AvailableBlueprint | None = None
        if (blueprint := _parse_blueprint(content)) is not None:
            blueprint.update_metadata(source_url=source_url)
            item = AvailableBlueprint(source_url, root.owner, root.repository, path, BlueprintCopy(blueprint.data))
            item.icon = await self.async_fetch_icon(source_url)
        if sha:
            self._file_cache[cache_key] = item
        return item

    async def async_install_new(self, source_url: str) -> TrackedBlueprint:
        """Save a blueprint the panel offered, as an import from its link would.

        Fetches it again, so what is saved is what the source has now, and
        never replaces a file that is already there. Raises BlueprintUpdateError.
        """
        async with self._lock:
            item = self.available.get(source_url)
            if item is None:
                raise BlueprintUpdateError("This blueprint is not offered; check for updates and try again")
            domain_blueprints = self._domain_blueprints().get(item.domain)
            if domain_blueprints is None:
                raise BlueprintUpdateError(f"{item.domain} blueprints are not loaded")
            source = await self.async_fetch(source_url)
            if source.domain != item.domain:
                raise BlueprintUpdateError(f"The source is now a {source.domain} blueprint")
            path = item.target_path
            if (domain_blueprints.blueprint_folder / path).exists():
                raise BlueprintUpdateError(f"A blueprint is already saved as {item.domain}/{path}")
            blueprint = Blueprint(source.data, expected_domain=item.domain, path=path, schema=BLUEPRINT_SCHEMA)
            try:
                await domain_blueprints.async_add_blueprint(blueprint, path)
            except HomeAssistantError as err:
                raise BlueprintUpdateError(f"Saving {path} failed: {err}") from err
            _LOGGER.info("Installed blueprint %s from %s", path, source_url)
            key = blueprint_key(item.domain, path)
        # Follow it from now on (and stop offering it).
        await self.async_refresh()
        tracked = (self.data or {}).get(key)
        if tracked is None:
            raise BlueprintUpdateError(f"{path} was saved but could not be read back")
        return tracked

    def source_of(self, url: str) -> tuple[str | None, str]:
        """(owner, site) of a source_url, for the panel; see describe_source."""
        if (found := self._server_source(url)) is not None:
            client, owner, name, _ref, _path = found
            return describe_source(url, (client.forge, owner, name))
        return describe_source(url)

    def _server_source(self, url: str) -> tuple[GiteaClient, str, str, str, str] | None:
        """The server (Gitea or GitHub) and file a source_url points at, if it is one set up here."""
        for coordinator in self._marketplace.coordinators.values():
            client = coordinator.client
            if (found := client.file_from_url(url)) is not None:
                return (client, *found)
        return None

    # ------------------------------------------------------------------
    # Install
    # ------------------------------------------------------------------

    async def async_install(self, key: str) -> TrackedBlueprint:
        """Save the source copy of a blueprint over the saved one.

        Fetches the source again, so what is installed is what the source
        has now. Raises BlueprintUpdateError.
        """
        async with self._lock:
            tracked = (self.data or {}).get(key)
            if tracked is None:
                raise BlueprintUpdateError(f"Unknown blueprint: {key}")
            domain_blueprints = self._domain_blueprints().get(tracked.domain)
            if domain_blueprints is None:
                raise BlueprintUpdateError(f"{tracked.domain} blueprints are not loaded")

            tracked.source = await self.async_fetch(tracked.source_url)
            if problem := self._install_problem(tracked):
                raise BlueprintUpdateError(problem)
            blueprint = Blueprint(
                tracked.source.data,
                expected_domain=tracked.domain,
                path=tracked.path,
                schema=BLUEPRINT_SCHEMA,
            )

            target = domain_blueprints.blueprint_folder / tracked.path
            backup = Path(
                self.hass.config.path(
                    WORK_DIRECTORY, BACKUP_DIRECTORY, BLUEPRINT_BACKUP_DIRECTORY, tracked.domain, tracked.path
                )
            )
            await self.hass.async_add_executor_job(_copy_file, target, backup)
            try:
                # Writes the file and reloads the automations or scripts using it.
                await domain_blueprints.async_add_blueprint(blueprint, tracked.path, allow_override=True)
            except Exception as err:
                await self.hass.async_add_executor_job(_copy_file, backup, target)
                await domain_blueprints.async_reset_cache()
                raise BlueprintUpdateError(f"Saving {tracked.path} failed: {err}") from err

            tracked.saved = BlueprintCopy(blueprint.data)
            tracked.problem = None
            self.async_set_updated_data({**(self.data or {}), key: tracked})
            _LOGGER.info("Updated blueprint %s to %s", key, tracked.saved.version)
            return tracked


def _copy_file(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)
