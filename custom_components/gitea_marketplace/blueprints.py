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

Blueprints that are not installed yet are looked for too, and the panel
offers to install them (see async_discover). Two kinds of repositories are
searched: every repository of the servers set up here (the same list the
integrations are found in), and the repositories of the followed blueprints
wherever they are. Installing one saves it the way an import does, with a
source_url, so it is followed from then on.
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
from .models import repository_id
from .version import is_newer

if TYPE_CHECKING:
    from .coordinator import GiteaMarketplaceCoordinator
    from .manager import GiteaMarketplace

_LOGGER = logging.getLogger(__name__)

# How many sources are fetched at the same time.
PARALLEL_FETCHES = 4

# Searching a repository for blueprints: the top folders that hold them, how
# deep below a top folder, how many folders and YAML files at most, and how
# large a file may be.
BLUEPRINT_FOLDERS = ("blueprints", "blueprint")
DISCOVERY_DEPTH = 2
DISCOVERY_MAX_FOLDERS = 100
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


# A repository on its server, and the ref: (base URL, owner, name, ref).
type RepositoryKey = tuple[str, str, str, str]
# What tells that two blueprints are the same one (see without_copies).
type Identity = tuple[str, ...]


@dataclass(slots=True)
class AvailableBlueprint:
    """A blueprint in a searched repository that is not saved here yet."""

    # The link it is installed from, and followed by afterwards.
    source_url: str
    # The repository it is in, and its path there.
    owner: str
    repository: str
    path: str
    copy: BlueprintCopy
    icon: bytes | None = None
    # The config entry whose token reads the repository; None for public GitHub.
    entry_id: str | None = None
    on_github: bool = False

    @property
    def domain(self) -> str:
        """automation, script or template."""
        return self.copy.domain

    @property
    def identities(self) -> set[Identity]:
        """What it is recognised by in another repository, or as an installed one."""
        return {blueprint_place(self.owner, self.repository, self.path), blueprint_content(self.copy)}

    @property
    def target_path(self) -> str:
        """Where it is saved in <config>/blueprints/<domain>: <owner>/<file name>, as an import does."""
        return f"{self.owner}/{PurePosixPath(self.path).name}"


@dataclass(slots=True, frozen=True)
class SearchedRepository:
    """A repository at a ref, reached through a client, and the link prefix of its files."""

    client: GiteaClient
    owner: str
    name: str
    ref: str
    # The source_url of a file is link_prefix + its path.
    link_prefix: str
    # The config entry whose token reads it; None for public GitHub.
    entry_id: str | None

    @property
    def key(self) -> RepositoryKey:
        """The repository (on its server) and ref."""
        return (self.client.base_url, self.owner.lower(), self.name.lower(), self.ref)

    def source_url(self, path: str) -> str | None:
        """The link to a file, or None if it would not lead back to that file.

        A branch with a slash in its name or a "#" in a path can't be told
        apart in a link, so a blueprint there could never be followed.
        """
        url = self.link_prefix + path
        return url if self.client.file_from_url(url) == (self.owner, self.name, self.ref, path) else None


def top_folder(path: str) -> str:
    """The first folder of a file's path, or "" for a file at the root."""
    parts = PurePosixPath(path).parts
    return parts[0] if len(parts) > 1 else ""


def holds_blueprints(repository: str, folder: str) -> bool:
    """Whether a top folder of a repository nothing is followed from is worth searching.

    A folder named blueprints, or any folder of a repository that has
    "blueprint" in its name.
    """
    return folder.lower() in BLUEPRINT_FOLDERS or "blueprint" in repository.lower()


def blueprint_place(owner: str, repository: str, path: str) -> Identity:
    """Identifies a repository file by its place, on whichever server and at whichever ref."""
    return ("place", owner.lower(), repository.lower(), path)


def blueprint_content(copy: BlueprintCopy) -> Identity:
    """Identifies a blueprint by its content, wherever it is."""
    return ("content", copy.fingerprint)


def without_copies(found: list[AvailableBlueprint], installed: set[Identity]) -> dict[str, AvailableBlueprint]:
    """The blueprints to offer, by source_url: none that is installed, and each only once.

    A repository mirrored from Gitea to GitHub holds the same blueprints
    twice. Two are the same when their content is, or when they are the
    same file of a repository with the same owner and name (one of the two
    may be behind). Of those the newest version is offered, else the one on
    Gitea.
    """
    offered: list[AvailableBlueprint] = []
    position: dict[Identity, int] = {}
    for item in sorted(found, key=lambda item: item.on_github):
        identities = item.identities
        if identities & installed:
            continue
        index = next((position[identity] for identity in identities if identity in position), None)
        if index is None:
            index = len(offered)
            offered.append(item)
        else:
            version, other = item.copy.declared_version, offered[index].copy.declared_version
            if version and other and is_newer(version, other):
                offered[index] = item
        for identity in identities:
            position.setdefault(identity, index)
    return {item.source_url: item for item in offered}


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
        self._file_cache: dict[tuple[RepositoryKey, str, str], AvailableBlueprint | None] = {}
        # Repositories the last search found no blueprint in -> when they last
        # changed. They are not searched again until that differs.
        self._without_blueprints: dict[RepositoryKey, tuple[Any, ...]] = {}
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
        # What is installed, so it isn't offered as well.
        installed: set[Identity] = set()
        for domain, domain_blueprints in domains.items():
            found = await domain_blueprints.async_get_blueprints()
            for path, blueprint in found.items():
                if not isinstance(blueprint, Blueprint):
                    continue  # failed to load; Home Assistant reports it
                installed.add(blueprint_content(BlueprintCopy(blueprint.data)))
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

        self.available = await self.async_discover(saved, installed, domains)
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
    # Blueprints that are not installed yet
    # ------------------------------------------------------------------

    def _repository_file(self, url: str) -> tuple[SearchedRepository, str] | None:
        """The repository a source_url points into and the file's path, if it can be read.

        On a server set up here, through its client and token; a public GitHub
        link through GitHub's API without a token. Anything else can't be
        searched.
        """
        client: GiteaClient
        entry_id: str | None = None
        if (server := self._server_file(url)) is not None:
            coordinator, (owner, name, ref, path) = server
            client, entry_id = coordinator.client, coordinator.config_entry.entry_id
        elif (public := github_file(url)) is not None:
            if self._public_github is None:
                self._public_github = GitHubClient(async_get_clientsession(self.hass), None)
            client = self._public_github
            owner, name, ref, path = public
        else:
            return None
        if not url.endswith(path):
            return None
        return SearchedRepository(client, owner, name, ref, url[: -len(path)], entry_id), path

    async def _listed_repositories(self) -> dict[RepositoryKey, tuple[SearchedRepository, tuple[Any, ...]]]:
        """Every repository of the servers set up here, at its default branch, and when it last changed."""
        listed: dict[RepositoryKey, tuple[SearchedRepository, tuple[Any, ...]]] = {}
        for coordinator in list(self._marketplace.coordinators.values()):
            client = coordinator.client
            for data in (await coordinator.async_listed_repositories()).values():
                owner, _, name = str(data.get("full_name") or "").partition("/")
                ref = data.get("default_branch") or "main"
                if not owner or not name:
                    continue
                # Built on the configured address, not the server's own idea
                # of it (html_url), so the link is recognised afterwards.
                prefix = client.files_url(f"{client.base_url}/{owner}/{name}", ref, is_branch=True)
                repository = SearchedRepository(client, owner, name, ref, prefix, coordinator.config_entry.entry_id)
                # GitHub notes a push in pushed_at, Gitea in updated_at.
                listed.setdefault(repository.key, (repository, (data.get("updated_at"), data.get("pushed_at"))))
        return listed

    async def async_discover(
        self, saved: dict[str, TrackedBlueprint], installed: set[Identity], domains: dict[str, DomainBlueprints]
    ) -> dict[str, AvailableBlueprint]:
        """Find the blueprints that are not saved here, by source_url.

        Searched are the repositories of the servers set up here, at their
        default branch, and those of the followed blueprints, at the
        followed ref. Each is searched once: its root, the folders that
        hold blueprints (see holds_blueprints) and the top folders of the
        followed files. A repository that can't be read is skipped until
        the next check. Only valid blueprints of a domain Home Assistant
        has loaded are offered.
        """
        followed: dict[RepositoryKey, tuple[SearchedRepository, set[str]]] = {}
        for tracked in saved.values():
            if tracked.source is not None:
                installed.add(blueprint_content(tracked.source))
            if (file := self._repository_file(tracked.source_url)) is None:
                continue
            repository, path = file
            installed.add(blueprint_place(repository.owner, repository.name, path))
            followed.setdefault(repository.key, (repository, set()))[1].add(top_folder(path))
        listed = await self._listed_repositories()

        # Repositories are searched, and their files read, a few at a time.
        semaphore = asyncio.Semaphore(PARALLEL_FETCHES)

        async def read(repository: SearchedRepository, path: str, sha: str) -> AvailableBlueprint | None:
            async with semaphore:
                try:
                    return await self._read_blueprint(repository, path, sha)
                finally:
                    work_done()

        async def search(
            repository: SearchedRepository, folders: set[str], changed: tuple[Any, ...] | None
        ) -> list[AvailableBlueprint]:
            """The blueprints of one repository; changed is None for one no server here lists."""
            try:
                async with semaphore:
                    files = await self._list_yaml_files(repository, folders, whole=changed is not None)
            except GiteaError as err:
                _LOGGER.debug("Could not search %s/%s for blueprints: %s", repository.owner, repository.name, err)
                return []
            finally:
                work_done()
            wanted = [
                (path, sha)
                for path, sha in files
                if blueprint_place(repository.owner, repository.name, path) not in installed
            ]
            add_work(len(wanted))
            results = await asyncio.gather(
                *(read(repository, path, sha) for path, sha in wanted), return_exceptions=True
            )
            found: list[AvailableBlueprint] = []
            complete = True
            for (path, _sha), result in zip(wanted, results, strict=True):
                if isinstance(result, GiteaError):
                    # Tried again on the next check.
                    _LOGGER.debug("Could not read %s%s: %s", repository.link_prefix, path, result)
                    complete = False
                elif isinstance(result, BaseException):
                    raise result
                elif result is not None:
                    found.append(result)
            # len(wanted): files skipped as installed are offered again once
            # they are removed here, so such a repository is not empty.
            if changed is not None and complete and not found and not folders and len(wanted) == len(files):
                self._without_blueprints[repository.key] = changed
            return found

        searches = []
        for key, (repository, folders) in followed.items():
            changed = listed[key][1] if key in listed else None
            searches.append(search(listed[key][0] if key in listed else repository, folders, changed))
        for key, (repository, changed) in listed.items():
            unchanged = any(changed) and self._without_blueprints.get(key) == changed
            if key not in followed and not unchanged:
                self._without_blueprints.pop(key, None)
                searches.append(search(repository, set(), changed))
        add_work(len(searches))

        found = [item for items in await asyncio.gather(*searches) for item in items if item.domain in domains]
        return without_copies(found, installed)

    async def _list_yaml_files(
        self, repository: SearchedRepository, folders: set[str], *, whole: bool
    ) -> list[tuple[str, str]]:
        """(path, blob sha) of the YAML files that can be blueprints, breadth first.

        folders are the top folders of followed files ("" for the root).
        With whole, the root and the folders that hold blueprints are
        searched too. Hidden files and folders are left out.
        """
        queue = [""] if whole else sorted(folders)
        files: list[tuple[str, str]] = []
        folders_read = 0
        while queue and len(files) < DISCOVERY_MAX_FILES and folders_read < DISCOVERY_MAX_FOLDERS:
            directory = queue.pop(0)
            folders_read += 1
            level = len(PurePosixPath(directory).parts)
            for entry in await repository.client.list_directory(
                repository.owner, repository.name, directory, repository.ref
            ):
                path = str(entry.get("path") or "")
                if not path or PurePosixPath(path).name.startswith("."):
                    continue
                if entry.get("type") == "file" and path.endswith((".yaml", ".yml")):
                    files.append((path, str(entry.get("sha") or "")))
                elif entry.get("type") == "dir" and (
                    level <= DISCOVERY_DEPTH
                    if directory
                    else whole and (path in folders or holds_blueprints(repository.name, path))
                ):
                    queue.append(path)
        return files[:DISCOVERY_MAX_FILES]

    async def _read_blueprint(self, repository: SearchedRepository, path: str, sha: str) -> AvailableBlueprint | None:
        """The blueprint in a repository file, or None if it is none (cached by blob sha).

        Raises GiteaError when the file can't be read.
        """
        cache_key = (repository.key, path, sha)
        if sha and cache_key in self._file_cache:
            return self._file_cache[cache_key]
        item: AvailableBlueprint | None = None
        if (source_url := repository.source_url(path)) is not None:
            content = await repository.client.get_file(
                repository.owner, repository.name, path, repository.ref, MAX_BLUEPRINT_BYTES
            )
            if (blueprint := _parse_blueprint(content)) is not None:
                blueprint.update_metadata(source_url=source_url)
                item = AvailableBlueprint(
                    source_url,
                    repository.owner,
                    repository.name,
                    path,
                    BlueprintCopy(blueprint.data),
                    entry_id=repository.entry_id,
                    on_github=isinstance(repository.client, GitHubClient),
                )
                item.icon = await self.async_fetch_icon(source_url)
        if sha:
            self._file_cache[cache_key] = item
        return item

    def forget_server(self, entry_id: str) -> None:
        """Stop offering the blueprints read with the token of a config entry that is gone."""
        self.available = {url: item for url, item in self.available.items() if item.entry_id != entry_id}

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
        if (server := self._server_file(url)) is None:
            return None
        coordinator, file = server
        return (coordinator.client, *file)

    def _server_file(self, url: str) -> tuple[GiteaMarketplaceCoordinator, tuple[str, str, str, str]] | None:
        """The coordinator and (owner, repository, ref, path) of a source_url on a server set up here.

        With several accounts on one server, the one that lists the
        repository: another account's token may not read it.
        """
        first: tuple[GiteaMarketplaceCoordinator, tuple[str, str, str, str]] | None = None
        for coordinator in self._marketplace.coordinators.values():
            if (file := coordinator.client.file_from_url(url)) is None:
                continue
            if repository_id(coordinator.instance, f"{file[0]}/{file[1]}") in coordinator.listed_repositories:
                return coordinator, file
            first = first or (coordinator, file)
        return first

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
