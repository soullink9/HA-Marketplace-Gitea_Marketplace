"""Base entity shared by every Gitea Marketplace entity.

It follows the install records where an entity needs to (the status
sensors and the integration update entities), describes the device of one
Gitea server or GitHub account, and opts in to Home Assistant 2026.11's in-place entity ID
changes.
"""

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from .const import CONF_URL, DOMAIN, NAME, SIGNAL_INSTALLED_CHANGED
from .coordinator import GiteaMarketplaceCoordinator


def instance_device_info(coordinator: GiteaMarketplaceCoordinator) -> DeviceInfo:
    """Return the device of one Gitea server or GitHub account (a service, not hardware)."""
    entry = coordinator.config_entry
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=f"{NAME} {coordinator.instance}",
        manufacturer=coordinator.client.forge,
        entry_type=DeviceEntryType.SERVICE,
        configuration_url=entry.data[CONF_URL],
    )


class GiteaMarketplaceEntity(Entity):
    """Base of every Gitea Marketplace entity."""

    # True for entities whose state depends on the install records; they
    # are written again whenever an integration is installed, updated or
    # removed.
    _follows_install_records = False

    async def async_added_to_hass(self) -> None:
        """Follow the install records when the entity depends on them."""
        await super().async_added_to_hass()
        if self._follows_install_records:
            self.async_on_remove(
                async_dispatcher_connect(self.hass, SIGNAL_INSTALLED_CHANGED, self._async_install_records_changed)
            )

    @callback
    def _async_install_records_changed(self) -> None:
        """Write the state again after an install, update or removal."""
        self.async_write_ha_state()

    @callback
    def async_entity_id_changed(self, old_entity_id: str) -> None:
        """Keep the entity when its ID is renamed, instead of removing and re-adding it.

        Home Assistant 2026.11 calls this after a rename. Nothing here is
        keyed on the entity ID (listeners hang on the coordinator and the
        install-records signal), so there is nothing to move. Defining the
        hook is the opt-in; it becomes mandatory in Home Assistant 2027.11.
        """
        # The tests still run on Home Assistant 2026.10.4, which lacks the hook; drop the
        # ignore once requirements_test.txt reaches 2026.11.
        super().async_entity_id_changed(old_entity_id)  # type: ignore[misc]
