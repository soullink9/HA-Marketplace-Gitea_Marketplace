"""Update entities for installed integrations, cards, themes and saved blueprints.

update.<domain>, one per integration installed by Gitea Marketplace, shows
the installed and the latest version, the release notes and a link to the
Gitea release, and installs the update. After an update Home Assistant must
be restarted; the integration is never reloaded in place. Dashboard cards
and themes get update.card_<folder> and update.theme_<folder> and need no
restart.

The update dialog's "Back up" switch makes a full Home Assistant backup
first, with the settings of the automatic backups. Without it, the
previous version is still kept for a roll back in the panel.

update.blueprint_<name>, one per saved blueprint with a source_url, shows
the saved and the source version and saves the source copy, as "Re-import
blueprint" does. No restart is needed (see blueprints.py).
"""

from typing import Any
from urllib.parse import urlencode

from homeassistant.components.update import UpdateEntity, UpdateEntityFeature
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import async_generate_entity_id
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import slugify

from . import GiteaMarketplaceConfigEntry
from .blueprints import BlueprintCoordinator, BlueprintUpdateError, TrackedBlueprint
from .const import DOMAIN, KIND_INTEGRATION, SIGNAL_INSTALLED_CHANGED
from .coordinator import GiteaMarketplaceCoordinator
from .entity import GiteaMarketplaceEntity
from .icons import SignedPicture, blueprint_picture_path, integration_picture_path, item_picture_path
from .installer import InstallError
from .manager import GiteaMarketplace
from .models import InstallRecord, Release, Repository, integration_id, split_item_key
from .repository import pending_update

# One install at a time: installs swap directories in custom_components and
# write the shared install records, so they must not overlap.
PARALLEL_UPDATES = 1

# The update entity's release summary may be at most 255 characters.
SUMMARY_LENGTH = 255


def update_unique_id(domain: str) -> str:
    """Return the unique id of an integration's (or card's, or theme's) update entity."""
    return f"{DOMAIN}_{domain}"


def update_entity_id(domain: str) -> str:
    """update.<domain> for an integration, update.card_<folder> or update.theme_<folder> otherwise."""
    kind, folder = split_item_key(domain)
    if kind == KIND_INTEGRATION:
        return f"update.{domain}"
    return f"update.{kind}_{slugify(folder)}"


def blueprint_unique_id(key: str) -> str:
    """Return the unique id of a blueprint's update entity."""
    return f"{DOMAIN}_blueprint_{key}"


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

    entry.async_on_unload(async_dispatcher_connect(hass, SIGNAL_INSTALLED_CHANGED, forget_removed))

    blueprints = marketplace.blueprints
    if blueprints is not None and blueprints.config_entry is entry:
        _setup_blueprint_entities(hass, entry, blueprints, async_add_entities)


def _setup_blueprint_entities(
    hass: HomeAssistant,
    entry: GiteaMarketplaceConfigEntry,
    blueprints: BlueprintCoordinator,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create an update entity for every followed blueprint, now and later."""
    known: set[str] = set()

    @callback
    def add_new() -> None:
        current = blueprints.data or {}
        # A blueprint deleted and imported again gets its entity back.
        known.intersection_update(current)
        new = [BlueprintUpdate(hass, blueprints, tracked) for key, tracked in current.items() if key not in known]
        known.update(current)
        if new:
            async_add_entities(new)

    add_new()
    entry.async_on_unload(blueprints.async_add_listener(add_new))


class GiteaIntegrationUpdate(GiteaMarketplaceEntity, CoordinatorEntity[GiteaMarketplaceCoordinator], UpdateEntity):
    """The update entity of one installed integration."""

    # Named after the integration it updates: a proper name from its
    # manifest, so there is nothing to translate. The entity has no device,
    # so Home Assistant shows that name as it is.
    _attr_has_entity_name = True
    _follows_install_records = True
    _attr_supported_features = (
        UpdateEntityFeature.INSTALL
        | UpdateEntityFeature.PROGRESS
        | UpdateEntityFeature.RELEASE_NOTES
        | UpdateEntityFeature.BACKUP
    )

    def __init__(
        self,
        coordinator: GiteaMarketplaceCoordinator,
        marketplace: GiteaMarketplace,
        domain: str,
    ) -> None:
        """Set up the update entity of one installed integration, as update.<domain>."""
        super().__init__(coordinator)
        self._marketplace = marketplace
        self._domain = domain
        self._attr_unique_id = update_unique_id(domain)
        # update.<domain>, as in update.example_integration (update.card_<folder>
        # and update.theme_<folder> for cards and themes).
        self.entity_id = update_entity_id(domain)
        self._picture = SignedPicture()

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
        """Available while the integration is installed and its server answers."""
        return self._record is not None and super().available

    @property
    def name(self) -> str:
        """The integration's name from its repository, else its domain."""
        repository = self._repository
        if repository is not None:
            for integration in repository.integrations:
                if integration.domain == self._domain:
                    return integration.name
        return self._domain

    @property
    def entity_picture(self) -> str:
        """The integration's own brand icon, or the icon in a card's or theme's repository (see icons.py).

        Without this, Home Assistant would show Gitea Marketplace's icon.
        The version in the path makes browsers load a new icon: the
        installed one for an integration, whose icon is on disk, and the one
        on offer for a card or theme, whose icon is read from there.
        """
        if split_item_key(self._domain)[0] == KIND_INTEGRATION:
            path, version = integration_picture_path(self._domain), self.installed_version
        else:
            path, version = item_picture_path(self._domain), self.latest_version
        if version is not None:
            path += "?" + urlencode({"v": version})
        return self._picture.url(self.hass, path)

    @property
    def installed_version(self) -> str | None:
        """The version installed now."""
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
        """The first lines of the offered release's notes."""
        release = self._pending_release()
        if release is None or not release.body:
            return None
        summary = release.body.strip()
        if len(summary) > SUMMARY_LENGTH:
            summary = summary[: SUMMARY_LENGTH - 1].rstrip() + "…"
        return summary

    @property
    def release_url(self) -> str | None:
        """A link to the offered release on Gitea."""
        release = self._pending_release()
        if release is not None:
            return release.url
        repository = self._repository
        return repository.url if repository else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Where the integration came from (repository, ref)."""
        record = self._record
        if record is None:
            return None
        return {
            "repository": record.repository,
            "installed_ref": record.installed_ref,
            "development": record.is_development,
            "kind": record.kind,
        }

    def _pending_release(self) -> Release | None:
        """The release offered as the update, if there is one."""
        record = self._record
        repository = self._repository
        if record is None or repository is None or not pending_update(record, repository):
            return None
        return repository.latest_release

    async def async_release_notes(self) -> str | None:
        """The full release notes of the offered version."""
        release = self._pending_release()
        if release is None:
            return None
        return release.body or None

    # ------------------------------------------------------------------

    async def async_install(self, version: str | None, backup: bool, **kwargs: Any) -> None:
        """Install the available update, after a full backup when asked for.

        The installer always keeps the previous version too, for a roll
        back in the panel.
        """
        record = self._record
        repository = self._repository
        if record is None or repository is None:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="not_managed",
                translation_placeholders={"domain": self._domain},
            )

        self._attr_in_progress = True
        self._attr_update_percentage = 0
        self.async_write_ha_state()

        def progress(percent: int) -> None:
            self._attr_update_percentage = percent
            self.async_write_ha_state()

        try:
            if backup:
                await self._marketplace.async_create_backup()
            await self._marketplace.async_install(
                integration_id(repository.id, self._domain),
                # A branch install follows its branch; everything else the
                # available version.
                ref=record.installed_ref if record.is_development else None,
                progress=progress,
            )
        except InstallError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="integration_update_failed",
                translation_placeholders={"domain": self._domain, "error": str(err)},
            ) from err
        finally:
            self._attr_in_progress = False
            self._attr_update_percentage = None
            self.async_write_ha_state()

    @callback
    def _async_install_records_changed(self) -> None:
        """Remove the entity once its integration is uninstalled, else write its state."""
        if self._record is None:
            # Uninstalled: the entity goes away with it.
            registry = er.async_get(self.hass)
            if self.registry_entry is not None:
                registry.async_remove(self.entity_id)
            else:
                self.hass.async_create_task(self.async_remove())
            return
        self.async_write_ha_state()


class BlueprintUpdate(GiteaMarketplaceEntity, CoordinatorEntity[BlueprintCoordinator], UpdateEntity):
    """The update entity of one saved blueprint that has a source_url."""

    # Named "<blueprint name> blueprint" through translations/en.json; the
    # entity has no device, so Home Assistant shows that name as it is.
    _attr_has_entity_name = True
    _attr_translation_key = "blueprint"
    _attr_supported_features = (
        UpdateEntityFeature.INSTALL | UpdateEntityFeature.RELEASE_NOTES | UpdateEntityFeature.BACKUP
    )

    def __init__(self, hass: HomeAssistant, coordinator: BlueprintCoordinator, tracked: TrackedBlueprint) -> None:
        """Set up the update entity of one saved blueprint."""
        super().__init__(coordinator)
        self._key = tracked.key
        self._attr_unique_id = blueprint_unique_id(tracked.key)
        # update.blueprint_<file name>, as in update.blueprint_adaptive_light_controller;
        # a second blueprint with the same file name gets _2.
        stem = tracked.path.rsplit("/", 1)[-1].removesuffix(".yaml")
        self.entity_id = async_generate_entity_id("update.{}", f"blueprint_{slugify(stem)}", hass=hass)
        self._attr_translation_placeholders = {"name": tracked.saved.name}
        self._picture = SignedPicture()

    @property
    def _tracked(self) -> TrackedBlueprint | None:
        return (self.coordinator.data or {}).get(self._key)

    @property
    def available(self) -> bool:
        """Available while the blueprint is saved and tracked."""
        return self._tracked is not None and super().available

    @property
    def title(self) -> str | None:
        """The blueprint's name, as the update's title."""
        tracked = self._tracked
        return tracked.saved.name if tracked else None

    @property
    def entity_picture(self) -> str | None:
        """The blueprint's own icon or the blueprint picture, instead of Gitea Marketplace's icon (see icons.py)."""
        tracked = self._tracked
        return self._picture.url(self.hass, blueprint_picture_path(self._key, tracked.icon if tracked else None))

    @property
    def installed_version(self) -> str | None:
        """The version of the saved copy."""
        tracked = self._tracked
        return tracked.saved.version if tracked else None

    @property
    def latest_version(self) -> str | None:
        """The source version when it is an update, else the saved one (no downgrades)."""
        tracked = self._tracked
        if tracked is None:
            return None
        if tracked.has_update:
            assert tracked.source is not None
            return tracked.source.version
        return tracked.saved.version

    @property
    def release_url(self) -> str | None:
        """The blueprint's source_url."""
        tracked = self._tracked
        return tracked.source_url if tracked else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """The blueprint's domain and path."""
        tracked = self._tracked
        if tracked is None:
            return None
        attributes: dict[str, Any] = {
            "blueprint_path": tracked.key,
            "source_url": tracked.source_url,
        }
        if tracked.problem:
            attributes["problem"] = tracked.problem
        return attributes

    async def async_release_notes(self) -> str | None:
        """The source copy's description, which is where authors note what changed."""
        tracked = self._tracked
        if tracked is None or not tracked.has_update or tracked.source is None:
            return None
        return tracked.source.metadata.get("description") or None

    async def async_install(self, version: str | None, backup: bool, **kwargs: Any) -> None:
        """Save the source copy over the saved blueprint, after a full backup when asked for.

        A copy of the saved file is always kept while saving too.
        """
        self._attr_in_progress = True
        self.async_write_ha_state()
        try:
            if backup:
                await self.hass.data[DOMAIN].async_create_backup()
            await self.coordinator.async_install(self._key)
        except BlueprintUpdateError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="blueprint_update_failed",
                translation_placeholders={"blueprint": self._key, "error": str(err)},
            ) from err
        finally:
            self._attr_in_progress = False
            self.async_write_ha_state()

    @callback
    def _handle_coordinator_update(self) -> None:
        """Follow the blueprint: remove the entity once it is deleted, else write its state."""
        tracked = self._tracked
        if tracked is None:
            # The blueprint was deleted: the entity goes away with it.
            registry = er.async_get(self.hass)
            if self.registry_entry is not None:
                registry.async_remove(self.entity_id)
            else:
                self.hass.async_create_task(self.async_remove())
            return
        self._follow_blueprint_name(tracked.saved.name)
        super()._handle_coordinator_update()

    def _follow_blueprint_name(self, name: str) -> None:
        """Use the blueprint's new name after its author renamed it.

        Home Assistant caches an entity's translated name; setting the
        placeholder refreshes the placeholder only, so the cached name is
        dropped as well and worked out again from the translation.
        """
        if self.translation_placeholders.get("name") == name:
            return
        self._attr_translation_placeholders = {"name": name}
        self.__dict__.pop("name", None)
