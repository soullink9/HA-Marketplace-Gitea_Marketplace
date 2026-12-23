"""Gitea Marketplace: install and update integrations, dashboard cards and themes from Gitea and GitHub repositories.

Each config entry is one Gitea server and account, or one GitHub account. They share one
GiteaMarketplace object (see manager.py) with the install records and the
installer, because custom_components is shared too, and one panel that
shows the integrations of every server together.

The first entry set up with "Follow blueprint updates" on also runs the
blueprint coordinator (see blueprints.py), which checks the saved blueprints
for updates.
"""

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.typing import ConfigType

from .api import GiteaClient, instance_id
from .blueprints import BlueprintCoordinator
from .config_flow import GiteaMarketplaceConfigFlow
from .const import (
    CONF_FORGE,
    CONF_TOKEN,
    CONF_TRACK_BLUEPRINTS,
    CONF_URL,
    CONF_VERIFY_SSL,
    DEFAULT_TRACK_BLUEPRINTS,
    DEFAULT_VERIFY_SSL,
    DOMAIN,
    FORGE_GITEA,
    FORGE_GITHUB,
    PLATFORMS,
)
from .coordinator import GiteaMarketplaceCoordinator
from .dashboard import async_serve_card_files
from .github import GitHubClient
from .icons import PictureView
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
    # Serves the pictures of the update entities (see icons.py).
    hass.http.register_view(PictureView(hass))
    # Serves the dashboard cards it installs (see dashboard.py).
    await async_serve_card_files(hass)
    # The panel needs the frontend, which every normal installation runs.
    if "frontend" in hass.config.components:
        await async_register_panel(hass)
    return True


async def async_migrate_entry(hass: HomeAssistant, entry: GiteaMarketplaceConfigEntry) -> bool:
    """Bring an entry saved by an older version up to the current format.

    Version 1.1 is the only format so far, so there is nothing to change
    yet. An entry saved by a newer version (after a downgrade) is refused
    rather than guessed at.
    """
    return entry.version <= GiteaMarketplaceConfigFlow.VERSION


async def async_setup_entry(hass: HomeAssistant, entry: GiteaMarketplaceConfigEntry) -> bool:
    """Set up one Gitea server or GitHub account."""
    marketplace: GiteaMarketplace = hass.data[DOMAIN]

    session = async_get_clientsession(hass, verify_ssl=entry.data.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL))
    client: GiteaClient
    if entry.data.get(CONF_FORGE, FORGE_GITEA) == FORGE_GITHUB:
        client = GitHubClient(session, entry.data[CONF_TOKEN])
    else:
        client = GiteaClient(session, entry.data[CONF_URL], entry.data[CONF_TOKEN])
    coordinator = GiteaMarketplaceCoordinator(hass, entry, client, instance_id(entry.data[CONF_URL]), marketplace.store)
    # Raises ConfigEntryAuthFailed (starts reauthentication) or
    # ConfigEntryNotReady (Home Assistant retries later) on failure.
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    marketplace.coordinators[entry.entry_id] = coordinator

    if marketplace.blueprints is None and entry.options.get(CONF_TRACK_BLUEPRINTS, DEFAULT_TRACK_BLUEPRINTS):
        blueprints = BlueprintCoordinator(hass, entry, marketplace)
        marketplace.blueprints = blueprints

        async def check_blueprints(_hass: HomeAssistant) -> None:
            await blueprints.async_refresh()

        # The first check waits until Home Assistant has started, so
        # fetching the sources never slows down the start, and every
        # blueprint domain (automation, script, ...) is loaded by then.
        entry.async_on_unload(async_at_started(hass, check_blueprints))
    elif marketplace.blueprints is not None and hass.is_running:
        # A server added later: search its repositories for blueprints now
        # instead of on the next check.
        entry.async_create_background_task(
            hass, marketplace.blueprints.async_refresh(), "gitea_marketplace search for blueprints"
        )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # Changed options take effect without an update listener: the options
    # flow reloads the entry when it ends (OptionsFlowWithReload). The panel
    # has no settings of its own.
    return True


async def async_unload_entry(hass: HomeAssistant, entry: GiteaMarketplaceConfigEntry) -> bool:
    """Unload one Gitea server or GitHub account."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        marketplace: GiteaMarketplace = hass.data[DOMAIN]
        marketplace.coordinators.pop(entry.entry_id, None)
        if marketplace.blueprints is not None:
            if marketplace.blueprints.config_entry is entry:
                await marketplace.blueprints.async_shutdown()
                marketplace.blueprints = None
            else:
                marketplace.blueprints.forget_server(entry.entry_id)
    return unloaded
