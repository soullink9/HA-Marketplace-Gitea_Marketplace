"""Status sensors of one Gitea instance.

  - Integrations: how many integrations the instance offers.
  - Updates: how many installed integrations from it have an update.

They carry names and versions only, never credentials.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import GiteaMarketplaceConfigEntry
from .const import CONF_URL, DOMAIN, NAME, SIGNAL_INSTALLED_CHANGED
from .coordinator import GiteaMarketplaceCoordinator
from .manager import GiteaMarketplace


@dataclass(frozen=True, kw_only=True)
class GiteaSensorDescription(SensorEntityDescription):
    value: Callable[[GiteaMarketplace, GiteaMarketplaceCoordinator], int]
    attributes: Callable[[GiteaMarketplace, GiteaMarketplaceCoordinator], dict[str, Any]]


def _integrations(coordinator: GiteaMarketplaceCoordinator) -> list[str]:
    return sorted(
        integration.domain
        for repository in (coordinator.data or {}).values()
        for integration in repository.integrations
    )


def _updates(marketplace: GiteaMarketplace, coordinator: GiteaMarketplaceCoordinator) -> list[str]:
    return sorted(
        record.domain
        for record in marketplace.store.all()
        if marketplace.coordinator_for_record(record) is coordinator
        and marketplace.has_update(record)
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
        attributes=lambda marketplace, coordinator: {
            "domains": _updates(marketplace, coordinator)
        },
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GiteaMarketplaceConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    marketplace: GiteaMarketplace = hass.data[DOMAIN]
    async_add_entities(
        GiteaStatusSensor(entry.runtime_data, marketplace, description) for description in SENSORS
    )


class GiteaStatusSensor(CoordinatorEntity[GiteaMarketplaceCoordinator], SensorEntity):
    """One status number of a Gitea instance."""

    _attr_has_entity_name = True
    entity_description: GiteaSensorDescription

    def __init__(
        self,
        coordinator: GiteaMarketplaceCoordinator,
        marketplace: GiteaMarketplace,
        description: GiteaSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self._marketplace = marketplace
        self.entity_description = description
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=f"{NAME} {coordinator.instance}",
            manufacturer="Gitea",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=entry.data[CONF_URL],
        )

    @property
    def native_value(self) -> int:
        return self.entity_description.value(self._marketplace, self.coordinator)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self.entity_description.attributes(self._marketplace, self.coordinator)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(self.hass, SIGNAL_INSTALLED_CHANGED, self._refresh)
        )

    @callback
    def _refresh(self) -> None:
        self.async_write_ha_state()
