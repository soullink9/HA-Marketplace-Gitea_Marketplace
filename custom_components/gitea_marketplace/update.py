"""Update entities: one per integration installed by Gitea Marketplace.

update.<domain> shows the installed and the latest version, the release
notes and a link to the Gitea release, and installs the update. After an
update Home Assistant must be restarted; the integration is never reloaded
in place.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.update import UpdateEntity, UpdateEntityFeature
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import GiteaMarketplaceConfigEntry
from .const import DOMAIN, SIGNAL_INSTALLED_CHANGED
from .coordinator import GiteaMarketplaceCoordinator
from .installer import InstallError
from .manager import GiteaMarketplace
from .models import InstallRecord, Repository, integration_id
from .repository import pending_update

PARALLEL_UPDATES = 1

# The update entity's release summary may be at most 255 characters.
SUMMARY_LENGTH = 255


def update_unique_id(domain: str) -> str:
    return f"{DOMAIN}_{domain}"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: GiteaMarketplaceConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create update entities for this instance's installs, now and later."""
    marketplace: GiteaMarketplace = hass.data[DOMAIN]
    coordinator = entry.runtime_data
    known: set[str] = set()

    @callback
    def add_new() -> None:
        new = []
        for record in marketplace.store.all():
            if record.domain in known:
                continue
            if marketplace.coordinator_for_record(record) is not coordinator:
                continue
            known.add(record.domain)
            new.append(GiteaIntegrationUpdate(coordinator, marketplace, record.domain))
        if new:
            async_add_entities(new)

    add_new()
    entry.async_on_unload(async_dispatcher_connect(hass, SIGNAL_INSTALLED_CHANGED, add_new))

    @callback
    def forget_removed() -> None:
        # An entity removed after an uninstall may be created again by a
        # later install of the same domain.
        for domain in list(known):
            if marketplace.store.get(domain) is None:
                known.discard(domain)

    entry.async_on_unload(
        async_dispatcher_connect(hass, SIGNAL_INSTALLED_CHANGED, forget_removed)
    )


class GiteaIntegrationUpdate(CoordinatorEntity[GiteaMarketplaceCoordinator], UpdateEntity):
    """The update entity of one installed integration."""

    _attr_has_entity_name = False
    _attr_supported_features = (
        UpdateEntityFeature.INSTALL | UpdateEntityFeature.PROGRESS | UpdateEntityFeature.RELEASE_NOTES
    )

    def __init__(
        self,
        coordinator: GiteaMarketplaceCoordinator,
        marketplace: GiteaMarketplace,
        domain: str,
    ) -> None:
        super().__init__(coordinator)
        self._marketplace = marketplace
        self._domain = domain
        self._attr_unique_id = update_unique_id(domain)
        # update.<domain>, as in update.example_integration.
        self.entity_id = f"update.{domain}"

    # ------------------------------------------------------------------

    @property
    def _record(self) -> InstallRecord | None:
        return self._marketplace.store.get(self._domain)

    @property
    def _repository(self) -> Repository | None:
        record = self._record
        if record is None:
            return None
        return self.coordinator.find_repository(record.repository_id)

    @property
    def available(self) -> bool:
        return self._record is not None and super().available

    @property
    def name(self) -> str:
        repository = self._repository
        if repository is not None:
            for integration in repository.integrations:
                if integration.domain == self._domain:
                    return integration.name
        return self._domain

    @property
    def installed_version(self) -> str | None:
        record = self._record
        return record.installed_version if record else None

    @property
    def latest_version(self) -> str | None:
        """The newer version when there is one, else the installed one.

        Reporting the installed version when nothing newer exists is what
        keeps Home Assistant from offering a downgrade.
        """
        record = self._record
        if record is None:
            return None
        repository = self._repository
        if repository is not None and pending_update(record, repository):
            assert repository.available is not None
            return repository.available.version
        return record.installed_version

    @property
    def release_summary(self) -> str | None:
        release = self._pending_release()
        if release is None or not release.body:
            return None
        summary = release.body.strip()
        if len(summary) > SUMMARY_LENGTH:
            summary = summary[: SUMMARY_LENGTH - 1].rstrip() + "…"
        return summary

    @property
    def release_url(self) -> str | None:
        release = self._pending_release()
        if release is not None:
            return release.url
        repository = self._repository
        return repository.url if repository else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        record = self._record
        if record is None:
            return None
        return {
            "repository": record.repository,
            "installed_ref": record.installed_ref,
            "development": record.is_development,
        }

    def _pending_release(self):
        record = self._record
        repository = self._repository
        if record is None or repository is None or not pending_update(record, repository):
            return None
        return repository.latest_release

    async def async_release_notes(self) -> str | None:
        release = self._pending_release()
        if release is None:
            return None
        return release.body or None

    # ------------------------------------------------------------------

    async def async_install(self, version: str | None, backup: bool, **kwargs: Any) -> None:
        """Install the available update.

        The installer always keeps a backup of the previous version, so the
        backup flag needs no extra work.
        """
        record = self._record
        repository = self._repository
        if record is None or repository is None:
            raise HomeAssistantError(f"{self._domain} is not managed by Gitea Marketplace")

        self._attr_in_progress = True
        self._attr_update_percentage = 0
        self.async_write_ha_state()

        def progress(percent: int) -> None:
            self._attr_update_percentage = percent
            self.async_write_ha_state()

        try:
            await self._marketplace.async_install(
                integration_id(repository.id, self._domain),
                # A branch install follows its branch; everything else the
                # available version.
                ref=record.installed_ref if record.is_development else None,
                progress=progress,
            )
        except InstallError as err:
            raise HomeAssistantError(f"Updating {self._domain} failed: {err}") from err
        finally:
            self._attr_in_progress = False
            self._attr_update_percentage = None
            self.async_write_ha_state()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(self.hass, SIGNAL_INSTALLED_CHANGED, self._installed_changed)
        )

    @callback
    def _installed_changed(self) -> None:
        if self._record is None:
            # Uninstalled: the entity goes away with it.
            registry = er.async_get(self.hass)
            if self.registry_entry is not None:
                registry.async_remove(self.entity_id)
            else:
                self.hass.async_create_task(self.async_remove())
            return
        self.async_write_ha_state()
