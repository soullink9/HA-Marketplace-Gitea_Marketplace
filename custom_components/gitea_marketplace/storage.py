"""Install records, kept in Home Assistant storage.

The records live in <config>/.storage/gitea_marketplace.installed, one per
domain. They are shared by every configured Gitea instance, because a domain
can only be installed once in custom_components, whichever server it came
from.
"""

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import STORAGE_KEY, STORAGE_VERSION
from .models import InstallRecord


class InstalledStore:
    """Reads and writes the install records."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Open the store; call async_load before use."""
        self._store: Store[dict[str, dict[str, Any]]] = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self._records: dict[str, InstallRecord] = {}

    async def async_load(self) -> None:
        """Read the install records from storage."""
        data = await self._store.async_load() or {}
        records = data.get("installed", {})
        self._records = {domain: InstallRecord.from_dict(record) for domain, record in records.items()}

    def get(self, domain: str) -> InstallRecord | None:
        """Return the install record of a domain, if any."""
        return self._records.get(domain)

    def all(self) -> list[InstallRecord]:
        """Return every install record."""
        return sorted(self._records.values(), key=lambda record: record.domain)

    async def async_set(self, record: InstallRecord) -> None:
        """Save an install record, replacing one for the same domain."""
        self._records[record.domain] = record
        await self._async_save()

    async def async_remove(self, domain: str) -> None:
        """Forget the install record of a domain."""
        self._records.pop(domain, None)
        await self._async_save()

    async def _async_save(self) -> None:
        # Saved straight away, not delayed: the record must match what is on
        # disk in custom_components even if Home Assistant stops right after.
        await self._store.async_save(
            {"installed": {domain: record.as_dict() for domain, record in self._records.items()}}
        )
