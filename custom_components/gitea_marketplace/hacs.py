"""Which integrations HACS manages, read from HACS's own stored data.

HACS keeps the repositories it knows in <config>/.storage/hacs.repositories.
Each installed integration there has its category, "installed": true and its
domain. Gitea Marketplace only ever reads that file, never writes it, so
HACS is not affected in any way. When the file is missing (HACS is not
used) or its format is not understood, nothing counts as managed by HACS.

An integration counts as managed by HACS when HACS lists it as installed,
custom_components/<domain> exists, and Gitea Marketplace has no install
record for it. Taking control in the panel installs over it and writes a
record, so from then on it is managed here.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from homeassistant.core import HomeAssistant

from .const import HACS_STORAGE_FILE
from .repository import is_valid_domain

_LOGGER = logging.getLogger(__name__)

HACS_CATEGORY_INTEGRATION = "integration"


@dataclass(slots=True, frozen=True)
class HacsEntry:
    """One integration HACS has installed."""

    domain: str
    # owner/name of the repository HACS installed it from (usually GitHub).
    repository: str | None
    version: str | None


def parse_hacs_repositories(raw: Any) -> dict[str, HacsEntry]:
    """Return the integrations HACS lists as installed, by domain.

    raw is the decoded hacs.repositories file. Anything unexpected in it is
    skipped rather than raised, because the file belongs to HACS and its
    format may change.
    """
    if not isinstance(raw, dict):
        return {}
    repositories = raw.get("data")
    if not isinstance(repositories, dict):
        return {}
    found: dict[str, HacsEntry] = {}
    for item in repositories.values():
        if not isinstance(item, dict):
            continue
        if item.get("category") != HACS_CATEGORY_INTEGRATION or item.get("installed") is not True:
            continue
        domain = item.get("domain")
        if not isinstance(domain, str) or not is_valid_domain(domain):
            continue
        repository = item.get("full_name")
        version = item.get("version_installed") or item.get("installed_commit")
        found[domain] = HacsEntry(
            domain=domain,
            repository=repository if isinstance(repository, str) else None,
            version=str(version) if version else None,
        )
    return found


class HacsRegistry:
    """A read-only view of HACS's installed integrations.

    The file is read again only when its modification time changes, so
    checking it on every panel request costs one stat call.
    """

    def __init__(self, hass: HomeAssistant) -> None:
        self._path = Path(hass.config.path(HACS_STORAGE_FILE))
        self._mtime: float | None = None
        self._entries: dict[str, HacsEntry] = {}

    def get(self, domain: str) -> HacsEntry | None:
        return self._entries.get(domain)

    async def async_refresh(self, hass: HomeAssistant) -> None:
        """Read the HACS file again if it changed since the last read."""
        self._mtime, self._entries = await hass.async_add_executor_job(
            self._read, self._mtime, self._entries
        )

    def _read(
        self, mtime: float | None, entries: dict[str, HacsEntry]
    ) -> tuple[float | None, dict[str, HacsEntry]]:
        try:
            current = os.stat(self._path).st_mtime
        except OSError:
            # No HACS (or no installed HACS repositories yet).
            return None, {}
        if current == mtime:
            return mtime, entries
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as err:
            _LOGGER.debug("Could not read %s: %s", self._path, err)
            return current, {}
        return current, parse_hacs_repositories(raw)
