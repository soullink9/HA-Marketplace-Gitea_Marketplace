"""Diagnostics for a Gitea instance, with credentials removed."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from . import GiteaMarketplaceConfigEntry
from .const import CONF_TOKEN, DOMAIN
from .manager import GiteaMarketplace

# The token is never included. The username is kept: it helps support and
# is not a secret.
TO_REDACT = {CONF_TOKEN, "Authorization"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: GiteaMarketplaceConfigEntry
) -> dict[str, Any]:
    marketplace: GiteaMarketplace = hass.data[DOMAIN]
    coordinator = entry.runtime_data
    repositories = [
        {
            "id": repository.id,
            "integrations": [item.domain for item in repository.integrations],
            "available": repository.available.version if repository.available else None,
            "releases": len(repository.releases),
            "tags": len(repository.tags),
            "hacs": repository.hacs.as_dict(),
        }
        for repository in (coordinator.data or {}).values()
    ]
    return {
        "entry": {
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": dict(entry.options),
        },
        "instance": coordinator.instance,
        "last_update_success": coordinator.last_update_success,
        "repositories": repositories,
        "installed": [record.as_dict() for record in marketplace.store.all()],
    }
