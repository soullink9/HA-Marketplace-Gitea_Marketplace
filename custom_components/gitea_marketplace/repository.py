"""Repository discovery and metadata processing.

For one Gitea repository this works out:
  - which version is available (latest release, a chosen ref, or the
    default branch),
  - what hacs.json says,
  - which integrations it contains (custom_components/<domain>/manifest.json,
    or the root with content_in_root),
  - or, for a repository with a hacs.json and no integration, the theme
    (themes/*.yaml) or the dashboard card (a JavaScript module named after
    the repository, in the root, in dist/ or attached to the release) it is.

It follows the Marketplace conventions in docs/Marketplace-Conventions.md.
Downloaded files are only parsed as JSON here, never executed.
"""

from dataclasses import dataclass
import json
import logging
import re
from typing import Any

from .api import GiteaClient, GiteaError, GiteaNotFoundError
from .const import (
    CARD_CONTENT_RELEASE,
    CARD_DIST_DIRECTORY,
    CUSTOM_COMPONENTS,
    DOMAIN_PATTERN,
    HACS_JSON,
    KIND_CARD,
    KIND_THEME,
    MANIFEST_JSON,
    REF_TYPE_BRANCH,
    REF_TYPE_RELEASE,
    REF_TYPE_TAG,
    THEMES_DIRECTORY,
)
from .models import (
    AvailableRef,
    HacsManifest,
    InstallRecord,
    Integration,
    Release,
    Repository,
    item_key,
    repository_id,
)
from .version import is_newer, pick_latest, version_from_tag

_LOGGER = logging.getLogger(__name__)


class InvalidMetadataError(Exception):
    """manifest.json or hacs.json is missing or not acceptable."""


# ----------------------------------------------------------------------
# Metadata validation (shared with the installer)
# ----------------------------------------------------------------------


def is_valid_domain(domain: object) -> bool:
    """Return True for a valid Home Assistant integration domain."""
    return isinstance(domain, str) and DOMAIN_PATTERN.match(domain) is not None


# A folder a card or theme is installed to, and a file name inside it: no
# path separators, not hidden, nothing like "..".
_SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def is_safe_name(name: object) -> bool:
    """Return True for a name that is safe as one folder or file name."""
    return isinstance(name, str) and len(name) <= 128 and _SAFE_NAME.match(name) is not None and ".." not in name


def card_filenames(repository_name: str, hacs: HacsManifest) -> tuple[str, ...]:
    """The names a card's JavaScript module can have, as the Home Assistant Marketplace looks for them.

    hacs.json's filename when it names one; else the repository name
    (without a "lovelace-" prefix), plain, as .umd.js or as -bundle.js.
    """
    if hacs.filename:
        return (hacs.filename,) if hacs.filename.endswith(".js") else ()
    return tuple(
        dict.fromkeys(
            (
                f"{repository_name.replace('lovelace-', '')}.js",
                f"{repository_name}.js",
                f"{repository_name}.umd.js",
                f"{repository_name}-bundle.js",
            )
        )
    )


def card_archive_name(filename: str) -> str:
    """The name of the ZIP attachment a card can ship as instead of its module."""
    return f"{filename.removesuffix('.js')}.zip"


def card_release_source(filenames: tuple[str, ...], release: Release | None) -> tuple[str, str] | None:
    """(attachment, module) when a release ships the card as an attachment, else None.

    The module itself is preferred; a ZIP of the same name holds it with
    the files it loads.
    """
    if release is None:
        return None
    for filename in filenames:
        if filename in release.assets:
            return filename, filename
    for filename in filenames:
        if card_archive_name(filename) in release.assets:
            return card_archive_name(filename), filename
    return None


def parse_manifest(raw: bytes, expected_domain: str | None) -> dict[str, Any]:
    """Parse and check an integration's manifest.json.

    It must be a JSON object with a valid "domain" (equal to the directory
    name when one is expected), and text "name" and "version". Home
    Assistant refuses to load custom integrations without a version, so a
    manifest without one is rejected here already.
    """
    try:
        manifest = json.loads(raw)
    except (UnicodeDecodeError, ValueError) as err:
        raise InvalidMetadataError(f"{MANIFEST_JSON} is not valid JSON") from err
    if not isinstance(manifest, dict):
        raise InvalidMetadataError(f"{MANIFEST_JSON} is not a JSON object")

    domain = manifest.get("domain")
    if not is_valid_domain(domain):
        raise InvalidMetadataError(f"{MANIFEST_JSON} has an invalid domain: {domain!r}")
    if expected_domain is not None and domain != expected_domain:
        raise InvalidMetadataError(
            f"{MANIFEST_JSON} domain {domain!r} does not match its directory {expected_domain!r}"
        )
    for key in ("name", "version"):
        if not isinstance(manifest.get(key), str) or not manifest[key].strip():
            raise InvalidMetadataError(f"{MANIFEST_JSON} has no {key!r}")
    return manifest


def parse_hacs_json(raw: bytes | None) -> HacsManifest:
    """Parse hacs.json. A repository without one gets the defaults.

    Unknown keys are ignored, as the Marketplace does. Known keys with the
    wrong type make the repository invalid, because guessing could install
    the wrong files.
    """
    if raw is None:
        return HacsManifest()
    try:
        data = json.loads(raw)
    except (UnicodeDecodeError, ValueError) as err:
        raise InvalidMetadataError(f"{HACS_JSON} is not valid JSON") from err
    if not isinstance(data, dict):
        raise InvalidMetadataError(f"{HACS_JSON} is not a JSON object")

    bools = ("content_in_root", "zip_release", "hide_default_branch")
    texts = ("name", "filename", "homeassistant", "persistent_directory")
    values: dict[str, Any] = {}
    for key in bools:
        if key in data:
            if not isinstance(data[key], bool):
                raise InvalidMetadataError(f"{HACS_JSON} key {key!r} must be true or false")
            values[key] = data[key]
    for key in texts:
        if key in data and data[key] is not None:
            if not isinstance(data[key], str):
                raise InvalidMetadataError(f"{HACS_JSON} key {key!r} must be text")
            values[key] = data[key]

    hacs = HacsManifest(**values)
    if hacs.zip_release and not (hacs.filename and hacs.filename.endswith(".zip")):
        raise InvalidMetadataError(f"{HACS_JSON} sets zip_release without a .zip filename")
    return hacs


def release_from_gitea(data: dict[str, Any]) -> Release:
    """Build a Release from Gitea's release JSON."""
    tag = data.get("tag_name") or ""
    return Release(
        tag=tag,
        version=version_from_tag(tag),
        name=data.get("name") or tag,
        body=data.get("body") or "",
        url=data.get("html_url"),
        published_at=data.get("published_at") or data.get("created_at"),
        prerelease=bool(data.get("prerelease")),
        is_release=True,
        downloads=release_downloads(data),
        assets=[
            asset["name"]
            for asset in data.get("assets") or []
            if isinstance(asset, dict) and isinstance(asset.get("name"), str)
        ],
    )


def release_downloads(data: dict[str, Any]) -> int | None:
    """The download count of a release: the sum over its attachments (Gitea and GitHub alike).

    None without attachments: neither counts downloads of the source
    archives, so a release installed from its archive has no count.
    """
    assets = data.get("assets")
    if not isinstance(assets, list) or not assets:
        return None
    return sum(
        count
        for asset in assets
        if isinstance(asset, dict) and isinstance(count := asset.get("download_count"), int) and count >= 0
    )


def download_totals(releases: list[Release], latest: Release | None) -> tuple[int | None, int | None]:
    """(downloads of the latest release, downloads of all releases); None where nothing is counted."""
    counted = [release.downloads for release in releases if release.downloads is not None]
    return (latest.downloads if latest else None), (sum(counted) if counted else None)


def development_version(branch: str, commit: str | None) -> str:
    """Return the version shown for a branch install: "main@1a2b3c4"."""
    if commit:
        return f"{branch}@{commit[:7]}"
    return branch


def pending_update(record: InstallRecord, repository: Repository | None) -> bool:
    """Return True if a newer version than the installed one is available.

    Releases and tags: only a newer version counts, so nothing is ever
    downgraded automatically. Branch installs: a new commit on the same
    branch counts.
    """
    if repository is None or repository.available is None:
        return False
    available = repository.available
    if record.is_development:
        return (
            available.ref_type == REF_TYPE_BRANCH
            and available.ref == record.installed_ref
            and available.version != record.installed_version
        )
    if available.ref_type == REF_TYPE_BRANCH:
        # A release install never "updates" to a development version.
        return False
    return is_newer(available.version, record.installed_version)


# ----------------------------------------------------------------------
# Scanning a repository
# ----------------------------------------------------------------------


@dataclass(slots=True)
class _ContentCacheEntry:
    hacs: HacsManifest
    integrations: list[Integration]


class RepositoryScanner:
    """Reads repositories of one Gitea instance and finds their integrations.

    Contents (hacs.json and the manifests) are cached per repository and
    ref: a release tag's files never change, and a branch is re-read only
    when its commit changes. Repositories without integrations are skipped
    until Gitea reports them as updated. Together this keeps a regular sync
    down to a few requests per repository.
    """

    def __init__(self, client: GiteaClient, instance: str, entry_id: str) -> None:
        """Keep the client and the ids that go into every repository and integration id."""
        self._client = client
        self._instance = instance
        self._entry_id = entry_id
        self._content_cache: dict[tuple[str, str, str], _ContentCacheEntry] = {}
        # repository id -> updated_at of the last scan that found nothing.
        self._not_integration: dict[str, str | None] = {}

    async def async_scan(
        self,
        data: dict[str, Any],
        include_prereleases: bool,
        ref_preference: str | None = None,
        manual: bool = False,
    ) -> Repository | None:
        """Return the repository with its integrations, or None if it has none."""
        owner = (data.get("owner") or {}).get("login") or data.get("owner_name") or ""
        name = data.get("name") or ""
        full_name = data.get("full_name") or f"{owner}/{name}"
        if "/" in full_name:
            owner, name = full_name.split("/", 1)
        repo_id = repository_id(self._instance, full_name)
        updated_at = data.get("updated_at")

        if data.get("empty"):
            return None
        if data.get("archived") and not manual:
            # Archived repositories are not offered, like in the Marketplace,
            # unless someone added them on purpose.
            return None
        if (
            not manual
            and repo_id in self._not_integration
            and self._not_integration[repo_id] == updated_at
            and updated_at is not None
        ):
            return None

        default_branch = data.get("default_branch") or "main"
        releases = [
            release_from_gitea(item) for item in await self._client.list_releases(owner, name) if not item.get("draft")
        ]
        available, tags = await self._choose_ref(
            owner, name, releases, default_branch, include_prereleases, ref_preference
        )

        # Read the contents at the ref that would be installed, falling back
        # to the default branch when nothing is installable (so a repository
        # is still recognised and listed).
        content_ref = available.ref if available else default_branch
        content_key = available.version if available else default_branch
        release = next((item for item in releases if available and item.tag == available.ref), None)
        try:
            content = await self._read_contents(owner, name, repo_id, content_ref, content_key, release)
        except InvalidMetadataError as err:
            _LOGGER.info("Skipping %s: %s", full_name, err)
            content = None

        if content is None or not content.integrations:
            self._not_integration[repo_id] = updated_at
            return None
        self._not_integration.pop(repo_id, None)

        # hide_default_branch: the default branch is never offered.
        if (
            available is not None
            and available.ref_type == REF_TYPE_BRANCH
            and available.ref == default_branch
            and content.hacs.hide_default_branch
        ):
            available = None

        return Repository(
            id=repo_id,
            instance=self._instance,
            entry_id=self._entry_id,
            owner=owner,
            name=name,
            url=data.get("html_url") or f"{self._client.base_url}/{full_name}",
            description=data.get("description") or "",
            default_branch=default_branch,
            updated_at=updated_at,
            hacs=content.hacs,
            integrations=content.integrations,
            releases=releases,
            tags=tags,
            available=available,
            ref_preference=ref_preference,
            manual=manual,
        )

    async def _choose_ref(
        self,
        owner: str,
        name: str,
        releases: list[Release],
        default_branch: str,
        include_prereleases: bool,
        ref_preference: str | None,
    ) -> tuple[AvailableRef | None, list[str] | None]:
        """Work out what would be installed: preference, release, or branch.

        The tags and a branch are read only when the releases don't settle
        it, which saves two requests for most repositories. Returns the
        tags too, or None when they were not read.
        """
        if ref_preference:
            for release in releases:
                if release.tag == ref_preference:
                    return AvailableRef(release.tag, REF_TYPE_RELEASE, release.version), None
            tags = await async_list_tag_names(self._client, owner, name)
            if ref_preference in tags:
                return AvailableRef(ref_preference, REF_TYPE_TAG, version_from_tag(ref_preference)), tags
            if ref_preference == default_branch:
                commit = await self._default_commit(owner, name, default_branch)
            else:
                branch = await self._client.get_branch(owner, name, ref_preference)
                commit = (branch.get("commit") or {}).get("id")
            return AvailableRef(ref_preference, REF_TYPE_BRANCH, development_version(ref_preference, commit)), tags

        latest = pick_latest(releases, include_prereleases)
        if latest is not None:
            return AvailableRef(latest.tag, REF_TYPE_RELEASE, latest.version), None
        default_commit = await self._default_commit(owner, name, default_branch)
        if default_commit is None:
            return None, None
        version = development_version(default_branch, default_commit)
        return AvailableRef(default_branch, REF_TYPE_BRANCH, version), None

    async def _default_commit(self, owner: str, name: str, default_branch: str) -> str | None:
        """The commit of the default branch, or None for a repository without commits on it."""
        try:
            branch = await self._client.get_branch(owner, name, default_branch)
        except GiteaNotFoundError:
            return None
        commit: str | None = (branch.get("commit") or {}).get("id")
        return commit

    async def _read_contents(
        self, owner: str, name: str, repo_id: str, ref: str, cache_key: str, release: Release | None = None
    ) -> _ContentCacheEntry | None:
        key = (repo_id, ref, cache_key)
        if key in self._content_cache:
            return self._content_cache[key]

        hacs_raw = await self._client.get_file(owner, name, HACS_JSON, ref)
        hacs = parse_hacs_json(hacs_raw)
        integrations: list[Integration] = []

        if hacs.content_in_root:
            raw = await self._client.get_file(owner, name, MANIFEST_JSON, ref)
            if raw is not None:
                integration = self._integration_from_manifest(raw, None, "", f"{owner}/{name}")
                if integration is not None:
                    integrations.append(integration)
        else:
            entries = await self._client.list_directory(owner, name, CUSTOM_COMPONENTS, ref)
            for entry in sorted(entries, key=lambda item: item.get("name") or ""):
                if entry.get("type") != "dir":
                    continue
                directory = entry.get("name") or ""
                path = f"{CUSTOM_COMPONENTS}/{directory}"
                raw = await self._client.get_file(owner, name, f"{path}/{MANIFEST_JSON}", ref)
                if raw is None:
                    continue
                integration = self._integration_from_manifest(raw, directory, path, f"{owner}/{name}")
                if integration is not None:
                    integrations.append(integration)

        # Cards and themes need a hacs.json, as in the Home Assistant
        # Marketplace: without one, any repository with a JavaScript file
        # named after it would be offered as a card.
        if not integrations and hacs_raw is not None:
            item = await self._find_theme(owner, name, ref, hacs) or await self._find_card(
                owner, name, ref, hacs, release
            )
            if item is not None:
                integrations.append(item)

        content = _ContentCacheEntry(hacs=hacs, integrations=integrations)
        # Drop older cached refs of this repository; only the current one
        # is ever looked up again.
        for old_key in [k for k in self._content_cache if k[0] == repo_id]:
            del self._content_cache[old_key]
        self._content_cache[key] = content
        return content

    async def _find_theme(self, owner: str, name: str, ref: str, hacs: HacsManifest) -> Integration | None:
        """The theme of a repository: YAML files in themes/ (in the root with content_in_root)."""
        directory = "" if hacs.content_in_root else THEMES_DIRECTORY
        entries = await self._client.list_directory(owner, name, directory, ref)
        files = sorted(
            entry_name
            for entry in entries
            if entry.get("type") == "file"
            and isinstance(entry_name := entry.get("name"), str)
            and entry_name.endswith(".yaml")
            and is_safe_name(entry_name)
        )
        if hacs.filename and hacs.filename in files:
            main = hacs.filename
        elif files and not hacs.content_in_root:
            main = files[0]
        else:
            # In the root, only the file hacs.json names is a theme (a root
            # has other YAML files too).
            return None
        folder = main.removesuffix(".yaml")
        return Integration(
            domain=item_key(KIND_THEME, folder),
            name=hacs.name or name,
            manifest_version="",
            path=directory,
            kind=KIND_THEME,
            filename=main,
        )

    async def _find_card(
        self, owner: str, name: str, ref: str, hacs: HacsManifest, release: Release | None
    ) -> Integration | None:
        """The dashboard card of a repository: its module as a release attachment, in the root or in dist/."""
        folder = name.lower()
        filenames = tuple(filename for filename in card_filenames(name, hacs) if is_safe_name(filename))
        if not filenames or not is_safe_name(folder):
            return None
        found: tuple[str, str] | None = None
        if not hacs.content_in_root and (attachment := card_release_source(filenames, release)) is not None:
            found = (CARD_CONTENT_RELEASE, attachment[1])
        else:
            directories = ("",) if hacs.content_in_root else ("", CARD_DIST_DIRECTORY)
            for directory in directories:
                entries = await self._client.list_directory(owner, name, directory, ref)
                present = {entry.get("name") for entry in entries if entry.get("type") == "file"}
                filename = next((item for item in filenames if item in present), None)
                if filename is not None:
                    found = (directory, filename)
                    break
        if found is None:
            return None
        return Integration(
            domain=item_key(KIND_CARD, folder),
            name=hacs.name or name,
            manifest_version="",
            path=found[0],
            kind=KIND_CARD,
            filename=found[1],
        )

    @staticmethod
    def _integration_from_manifest(raw: bytes, directory: str | None, path: str, full_name: str) -> Integration | None:
        try:
            manifest = parse_manifest(raw, directory)
        except InvalidMetadataError as err:
            _LOGGER.info("Skipping %s/%s in %s: %s", path or ".", MANIFEST_JSON, full_name, err)
            return None
        documentation = manifest.get("documentation")
        return Integration(
            domain=manifest["domain"],
            name=manifest["name"],
            manifest_version=manifest["version"],
            path=path,
            documentation=documentation if isinstance(documentation, str) else None,
        )


async def async_list_tag_names(client: GiteaClient, owner: str, name: str) -> list[str]:
    """Return the names of a repository's tags, newest first."""
    names = [item.get("name") for item in await client.list_tags(owner, name)]
    return [tag for tag in names if isinstance(tag, str) and tag]


async def async_check_repository_access(client: GiteaClient, owner: str, name: str) -> dict[str, Any]:
    """Return a repository's metadata if the account may read it.

    Used before a manually added repository is saved. Raises GiteaError
    subclasses (not found, no permission) otherwise.
    """
    data = await client.get_repository(owner, name)
    permissions = data.get("permissions") or {}
    if permissions and not permissions.get("pull", True):
        raise GiteaError(f"The account may not read {owner}/{name}")
    return data
