"""Which integrations the Home Assistant Marketplace manages, from its own data.

The Home Assistant Marketplace (the `marketplace` integration in Home
Assistant Core since 2026.11) keeps the repositories it knows in
<config>/.storage/marketplace.repositories, a Home Assistant Store file:

    {"version": 1, "key": "marketplace.repositories",
     "data": {"<repository id>": {"full_name": "owner/name",
                                  "category": "integration",
                                  "domain": "<domain>",
                                  "installed": true,
                                  "version_installed": "1.2.0", ...}}}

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
"""

from dataclasses import dataclass
import json
import logging
import os
from pathlib import Path
from typing import Any

from homeassistant.core import HomeAssistant

from .const import HA_MARKETPLACE_STORAGE_FILE, LEGACY_MARKETPLACE_STORAGE_FILE
from .repository import is_valid_domain

_LOGGER = logging.getLogger(__name__)

CATEGORY_INTEGRATION = "integration"


@dataclass(slots=True, frozen=True)
class HaMarketplaceEntry:
    """One integration the Home Assistant Marketplace has installed."""

    domain: str
    # owner/name of the repository it was installed from (on GitHub).
    repository: str | None
    version: str | None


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
    for item in repositories.values():
        if not isinstance(item, dict):
            continue
        if item.get("category") != CATEGORY_INTEGRATION or item.get("installed") is not True:
            continue
        domain = item.get("domain")
        if not isinstance(domain, str) or not is_valid_domain(domain):
            continue
        repository = item.get("full_name")
        version = item.get("version_installed") or item.get("installed_commit")
        found[domain] = HaMarketplaceEntry(
            domain=domain,
            repository=repository if isinstance(repository, str) else None,
            version=str(version) if version else None,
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
            return state, parse_marketplace_repositories(raw)
        # Neither file: nothing installed through the Home Assistant Marketplace yet.
        return None, {}
