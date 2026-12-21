"""Status sensors of one Gitea instance.

  - Integrations: how many integrations the instance offers.
  - Updates: how many installed integrations from it have an update.

They carry names and versions only, never credentials.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import GiteaMarketplaceConfigEntry
from .const import DOMAIN, KIND_INTEGRATION
from .coordinator import GiteaMarketplaceCoordinator
from .entity import GiteaMarketplaceEntity, instance_device_info
from .manager import GiteaMarketplace

# The sensors only read the coordinator's data; it does all the fetching.
PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class GiteaSensorDescription(SensorEntityDescription):
    """A status sensor: how to read its value and attributes."""

    value: Callable[[GiteaMarketplace, GiteaMarketplaceCoordinator], int]
    attributes: Callable[[GiteaMarketplace, GiteaMarketplaceCoordinator], dict[str, Any]]


def _integrations(coordinator: GiteaMarketplaceCoordinator) -> list[str]:
    # Integrations only; the updates below count cards and themes too.
    return sorted(
        integration.domain
        for repository in (coordinator.data or {}).values()
        for integration in repository.integrations
        if integration.kind == KIND_INTEGRATION
    )


def _updates(marketplace: GiteaMarketplace, coordinator: GiteaMarketplaceCoordinator) -> list[str]:
    return sorted(
        record.domain
        for record in marketplace.store.all()
        if marketplace.coordinator_for_record(record) is coordinator and marketplace.has_update(record)
    )


SENSORS = (
    GiteaSensorDescription(
        key="integrations",
        translation_key="integrations",
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda _, coordinator: len(_integrations(coordinator)),
        attributes=lambda _, coordinator: {"domains": _integrations(coordinator)},
    ),
    GiteaSensorDescription(
        key="updates",
        translation_key="updates",
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda marketplace, coordinator: len(_updates(marketplace, coordinator)),
        attributes=lambda marketplace, coordinator: {"domains": _updates(marketplace, coordinator)},
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GiteaMarketplaceConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the status sensors of one Gitea instance."""
    marketplace: GiteaMarketplace = hass.data[DOMAIN]
    async_add_entities(GiteaStatusSensor(entry.runtime_data, marketplace, description) for description in SENSORS)


class GiteaStatusSensor(GiteaMarketplaceEntity, CoordinatorEntity[GiteaMarketplaceCoordinator], SensorEntity):
    """One status number of a Gitea instance."""

    _attr_has_entity_name = True
    _follows_install_records = True
    entity_description: GiteaSensorDescription

    def __init__(
        self,
        coordinator: GiteaMarketplaceCoordinator,
        marketplace: GiteaMarketplace,
        description: GiteaSensorDescription,
    ) -> None:
        """Set up one status sensor on the instance's device."""
        super().__init__(coordinator)
        self._marketplace = marketplace
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_{description.key}"
        self._attr_device_info = instance_device_info(coordinator)

    @property
    def native_value(self) -> int:
        """The number this sensor counts."""
        return self.entity_description.value(self._marketplace, self.coordinator)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """The domains behind the number."""
        return self.entity_description.attributes(self._marketplace, self.coordinator)
