"""Which integrations the Home Assistant Marketplace manages, from its own data.

The Home Assistant Marketplace (the `marketplace` integration in Home
Assistant Core since 2026.11) keeps the repositories it knows in
<config>/.storage/marketplace.repositories, a Home Assistant Store file:

    {"version": 1, "key": "marketplace.repositories",
     "data": {"<repository id>": {"full_name": "owner/name",
                                  "category": "integration",
                                  "domain": "<domain>",
                                  "installed": true,
                                  "version_installed": "1.2.0",
                                  "last_version": "1.3.0", ...}}}

Keys with their default value are left out, so "installed" is only there
for installed repositories. Gitea Marketplace only ever reads that file,
never writes it, so the Home Assistant Marketplace is not affected.

On the first start of Home Assistant 2026.11 the Home Assistant Marketplace
adopts the data of the community integration it replaced, which had the
same layout in .storage/hacs.repositories, and removes that file. Until
then (Home Assistant not yet restarted after the update) the old file is
read instead. When neither file exists or its format is not understood,
nothing counts as managed by the Home Assistant Marketplace.

An integration counts as managed by the Home Assistant Marketplace when
its data lists it as installed, custom_components/<domain> exists, and Gitea
Marketplace has no install record for it. Taking control in the panel
installs over it and writes a record, so from then on it is managed here.

Whether the Home Assistant Marketplace has an update for one of them is
read from its update entity (platform `marketplace`, unique id = the
repository id), which is what Settings > Updates shows. Without that entity
(the Home Assistant Marketplace not loaded, the entity disabled) the
`last_version` its storage file keeps is compared instead. Either way
nothing is fetched from the internet for it.

The Home Assistant Marketplace only checks the GitHub repository it installed
from. is_newer_than_ha_marketplace tells whether a version found in one of
the configured sources is ahead of everything it knows, so the panel can
flag a release that has not reached GitHub yet.
"""

from dataclasses import dataclass, replace
import json
import logging
import os
from pathlib import Path
from typing import Any

from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import entity_registry as er

from .const import CUSTOM_COMPONENTS, HA_MARKETPLACE_STORAGE_FILE, LEGACY_MARKETPLACE_STORAGE_FILE, MANIFEST_JSON
from .repository import is_valid_domain
from .version import is_newer, is_version

_LOGGER = logging.getLogger(__name__)

CATEGORY_INTEGRATION = "integration"
# The Home Assistant Marketplace's own domain: its panel (/marketplace) and
# the platform of its update entities.
HA_MARKETPLACE_DOMAIN = "marketplace"
UPDATE_DOMAIN = "update"


@dataclass(slots=True, frozen=True)
class HaMarketplaceEntry:
    """One integration the Home Assistant Marketplace has installed."""

    domain: str
    # owner/name of the repository it was installed from (on GitHub).
    repository: str | None
    version: str | None
    # Its key in the storage file: the id of its update entity and of its
    # page in the Home Assistant Marketplace.
    repository_id: str | None = None
    # The newest version the Home Assistant Marketplace knew of when it last
    # saved its storage file; see ha_marketplace_update for the live one.
    latest_version: str | None = None
    # Installed from the default branch: the two versions above are commits.
    from_branch: bool = False
    # The version in its manifest.json on disk, read only when the installed
    # version is a commit or a tag that can't be compared.
    manifest_version: str | None = None

    @property
    def url(self) -> str:
        """The page of this integration in the Home Assistant Marketplace."""
        if self.repository_id is None:
            return f"/{HA_MARKETPLACE_DOMAIN}"
        return f"/{HA_MARKETPLACE_DOMAIN}/repository/{self.repository_id}"


@dataclass(slots=True, frozen=True)
class HaMarketplaceUpdate:
    """An update the Home Assistant Marketplace offers for one of its integrations."""

    installed_version: str | None
    latest_version: str | None


def parse_marketplace_repositories(raw: Any) -> dict[str, HaMarketplaceEntry]:
    """Return the integrations listed as installed, by domain.

    raw is the decoded storage file. Anything unexpected in it is skipped
    rather than raised, because the file belongs to the Home Assistant
    Marketplace and its format may change.
    """
    if not isinstance(raw, dict):
        return {}
    repositories = raw.get("data")
    if not isinstance(repositories, dict):
        return {}
    found: dict[str, HaMarketplaceEntry] = {}
    for key, item in repositories.items():
        if not isinstance(item, dict):
            continue
        if item.get("category") != CATEGORY_INTEGRATION or item.get("installed") is not True:
            continue
        domain = item.get("domain")
        if not isinstance(domain, str) or not is_valid_domain(domain):
            continue
        repository = item.get("full_name")
        from_branch = not item.get("version_installed")
        if not from_branch:
            version, latest = item.get("version_installed"), item.get("last_version")
        else:
            # Installed from the default branch: versions are commits.
            version, latest = item.get("installed_commit"), item.get("last_commit")
        found[domain] = HaMarketplaceEntry(
            domain=domain,
            repository=repository if isinstance(repository, str) else None,
            version=str(version) if version else None,
            repository_id=str(key),
            latest_version=str(latest) if latest else None,
            from_branch=from_branch,
        )
    return found


class HaMarketplaceRegistry:
    """A read-only view of the Home Assistant Marketplace's installed integrations.

    The file is read again only when it or its modification time changes,
    so checking it on every panel request costs a stat call or two.
    """

    def __init__(self, hass: HomeAssistant) -> None:
        # Current file first, the one it replaces as the fallback.
        """Keep the Home Assistant instance; the list is read on demand."""
        self._paths = (
            Path(hass.config.path(HA_MARKETPLACE_STORAGE_FILE)),
            Path(hass.config.path(LEGACY_MARKETPLACE_STORAGE_FILE)),
        )
        self._custom_components = Path(hass.config.path(CUSTOM_COMPONENTS))
        self._read_state: tuple[Path, float] | None = None
        self._entries: dict[str, HaMarketplaceEntry] = {}

    def get(self, domain: str) -> HaMarketplaceEntry | None:
        """Return what the Home Assistant Marketplace knows about a domain, if anything."""
        return self._entries.get(domain)

    async def async_refresh(self, hass: HomeAssistant) -> None:
        """Read the storage file again if it changed since the last read."""
        self._read_state, self._entries = await hass.async_add_executor_job(self._read, self._read_state, self._entries)

    def _read(
        self, read_state: tuple[Path, float] | None, entries: dict[str, HaMarketplaceEntry]
    ) -> tuple[tuple[Path, float] | None, dict[str, HaMarketplaceEntry]]:
        for path in self._paths:
            try:
                state = (path, os.stat(path).st_mtime)
            except OSError:
                continue
            if state == read_state:
                return read_state, entries
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as err:
                _LOGGER.debug("Could not read %s: %s", path, err)
                return state, {}
            return state, {
                domain: self._with_manifest_version(entry)
                for domain, entry in parse_marketplace_repositories(raw).items()
            }
        # Neither file: nothing installed through the Home Assistant Marketplace yet.
        return None, {}

    def _with_manifest_version(self, entry: HaMarketplaceEntry) -> HaMarketplaceEntry:
        """Add the version on disk to an entry whose installed version can't be compared."""
        if not entry.from_branch and entry.version and is_version(entry.version):
            return entry
        path = self._custom_components / entry.domain / MANIFEST_JSON
        try:
            manifest = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as err:
            _LOGGER.debug("Could not read %s: %s", path, err)
            return entry
        version = manifest.get("version") if isinstance(manifest, dict) else None
        return replace(entry, manifest_version=version) if isinstance(version, str) else entry


def _update_state(hass: HomeAssistant, entry: HaMarketplaceEntry) -> State | None:
    """The state of the Home Assistant Marketplace's update entity for entry, if it has one that works."""
    if entry.repository_id is None:
        return None
    entity_id = er.async_get(hass).async_get_entity_id(UPDATE_DOMAIN, HA_MARKETPLACE_DOMAIN, entry.repository_id)
    state = hass.states.get(entity_id) if entity_id else None
    return state if state is not None and state.state in (STATE_ON, STATE_OFF) else None


def ha_marketplace_update(hass: HomeAssistant, entry: HaMarketplaceEntry) -> HaMarketplaceUpdate | None:
    """Return the update the Home Assistant Marketplace offers for entry, or None.

    Its update entity is asked first: it is what Settings > Updates shows
    and it follows the Home Assistant Marketplace's own checks. Only
    without one is the version in its storage file compared.
    """
    state = _update_state(hass, entry)
    if state is not None:
        if state.state == STATE_OFF:
            return None
        installed = state.attributes.get("installed_version")
        latest = state.attributes.get("latest_version")
        return HaMarketplaceUpdate(
            installed_version=str(installed) if installed else entry.version,
            latest_version=str(latest) if latest else None,
        )
    if entry.latest_version and entry.version and entry.latest_version != entry.version:
        return HaMarketplaceUpdate(installed_version=entry.version, latest_version=entry.latest_version)
    return None


def is_newer_than_ha_marketplace(hass: HomeAssistant, entry: HaMarketplaceEntry, version: str) -> bool:
    """Return True if version is newer than every version the Home Assistant Marketplace knows of entry.

    That is the installed version and the newest one it found, also when
    that one was skipped there: a skipped version is not flagged again
    because another repository has it too. Commits can't be compared, so
    for an install from the default branch the version on disk counts.
    """
    known: list[str | None] = []
    if not entry.from_branch:
        known = [entry.version, entry.latest_version]
        state = _update_state(hass, entry)
        if state is not None:
            known += [state.attributes.get("installed_version"), state.attributes.get("latest_version")]
    comparable = [str(item) for item in known if item and is_version(str(item))]
    if not comparable and entry.manifest_version:
        comparable = [entry.manifest_version]
    return bool(comparable) and all(is_newer(version, item) for item in comparable)
