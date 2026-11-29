"""Gitea Marketplace: install and update integrations from Gitea repositories.

Each config entry is one Gitea server and account. They share one
GiteaMarketplace object (see manager.py) with the install records and the
installer, because custom_components is shared too, and one panel that
shows the integrations of every server together.
"""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import GiteaClient, instance_id
from .const import CONF_TOKEN, CONF_URL, CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL, DOMAIN, PLATFORMS
from .coordinator import GiteaMarketplaceCoordinator
from .manager import GiteaMarketplace
from .panel import async_register_panel
from .storage import InstalledStore
from .websocket import async_register_commands

type GiteaMarketplaceConfigEntry = ConfigEntry[GiteaMarketplaceCoordinator]


CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Create the shared GiteaMarketplace once, before any config entry.

    Doing it here, not in async_setup_entry, means two Gitea instances set
    up at the same time can never create two separate install stores.
    """
    store = InstalledStore(hass)
    await store.async_load()
    hass.data[DOMAIN] = GiteaMarketplace(hass, store)

    async_register_commands(hass)
    # The panel needs the frontend, which every normal installation runs.
    if "frontend" in hass.config.components:
        await async_register_panel(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: GiteaMarketplaceConfigEntry) -> bool:
    """Set up one Gitea instance."""
    marketplace: GiteaMarketplace = hass.data[DOMAIN]

    session = async_get_clientsession(
        hass, verify_ssl=entry.data.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL)
    )
    client = GiteaClient(session, entry.data[CONF_URL], entry.data[CONF_TOKEN])
    coordinator = GiteaMarketplaceCoordinator(
        hass, entry, client, instance_id(entry.data[CONF_URL]), marketplace.store
    )
    # Raises ConfigEntryAuthFailed (starts reauthentication) or
    # ConfigEntryNotReady (Home Assistant retries later) on failure.
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    marketplace.coordinators[entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # Options (interval, discovery, repositories) take effect by reloading.
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def _async_options_updated(hass: HomeAssistant, entry: GiteaMarketplaceConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: GiteaMarketplaceConfigEntry) -> bool:
    """Unload one Gitea instance."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        marketplace: GiteaMarketplace = hass.data[DOMAIN]
        marketplace.coordinators.pop(entry.entry_id, None)
    return unloaded
