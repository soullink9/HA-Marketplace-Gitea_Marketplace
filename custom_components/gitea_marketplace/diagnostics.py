"""Diagnostics for a Gitea instance, with credentials removed."""

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from . import GiteaMarketplaceConfigEntry
from .const import CONF_TOKEN, CONF_URL, CONF_USERNAME, DOMAIN
from .manager import GiteaMarketplace

# The token, the server's address and the account name are never included.
# Repositories are shown as owner/name, without the server they live on.
TO_REDACT = {CONF_TOKEN, "Authorization", CONF_URL, CONF_USERNAME, "instance", "repository_id"}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: GiteaMarketplaceConfigEntry) -> dict[str, Any]:
    """Return the entry, its repositories and the install records, with the token removed."""
    marketplace: GiteaMarketplace = hass.data[DOMAIN]
    coordinator = entry.runtime_data
    repositories = [
        {
            "repository": repository.full_name,
            "integrations": [item.domain for item in repository.integrations],
            "available": repository.available.version if repository.available else None,
            "releases": len(repository.releases),
            # null: not read, because nothing needed them since the last sync.
            "tags": len(repository.tags) if repository.tags is not None else None,
            "hacs": repository.hacs.as_dict(),
        }
        for repository in (coordinator.data or {}).values()
    ]
    return {
        "entry": {
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": async_redact_data(dict(entry.options), TO_REDACT),
        },
        "last_update_success": coordinator.last_update_success,
        "repositories": repositories,
        "installed": [
            async_redact_data(record.as_dict(), TO_REDACT)
            for record in marketplace.store.all()
            if record.instance == coordinator.instance
        ],
    }
