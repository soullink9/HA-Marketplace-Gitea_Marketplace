"""The shared state of Gitea Marketplace across all configured Gitea instances.

There is one GiteaMarketplace object in hass.data[DOMAIN]. It holds the
install records and the installer (shared, because custom_components is
shared), the view of what the Home Assistant Marketplace manages, the icon cache, one coordinator
per config entry (one per Gitea server) and the blueprint coordinator
(shared, because the blueprints folder is shared). The update entities,
the sensors and the panel all go through it.
"""

import asyncio
from dataclasses import dataclass
import logging
from typing import TYPE_CHECKING

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_send

from .check import CURRENT_CHECK, ManualCheck
from .const import DOMAIN, REF_TYPE_BRANCH, REF_TYPE_RELEASE, REF_TYPE_TAG, SIGNAL_INSTALLED_CHANGED
from .coordinator import GiteaMarketplaceCoordinator
from .ha_marketplace import HaMarketplaceEntry, HaMarketplaceRegistry
from .icons import IconCache
from .installer import HaMarketplaceManagedError, Installer, InstallError, ProgressCallback
from .models import AvailableRef, InstallRecord, Integration, Repository
from .repository import development_version, pending_update
from .storage import InstalledStore
from .version import version_from_tag

if TYPE_CHECKING:
    from .blueprints import BlueprintCoordinator

_LOGGER = logging.getLogger(__name__)


@dataclass(slots=True)
class IntegrationLocation:
    """Where an integration comes from."""

    coordinator: GiteaMarketplaceCoordinator
    repository: Repository
    integration: Integration


class GiteaMarketplace:
    """Shared state: install records, installer and coordinators."""

    def __init__(self, hass: HomeAssistant, store: InstalledStore) -> None:
        """Hold the install records; coordinators register themselves as entries load."""
        self.hass = hass
        self.store = store
        self.installer = Installer(hass, store)
        self.ha_marketplace = HaMarketplaceRegistry(hass)
        self.icons = IconCache(hass)
        self.coordinators: dict[str, GiteaMarketplaceCoordinator] = {}
        # Follows the saved blueprints; None while "Follow blueprint
        # updates" is off on every entry (see blueprints.py).
        self.blueprints: BlueprintCoordinator | None = None
        # One installation at a time: two installs of the same domain must
        # never race on the same directory.
        self._lock = asyncio.Lock()
        # The last check the panel's "Check for updates" started, running
        # or done (see async_check_for_updates).
        self.last_check: asyncio.Task[None] | None = None
        # Its progress, for the panel.
        self.check_progress = ManualCheck()

    # ------------------------------------------------------------------
    # Checking for updates
    # ------------------------------------------------------------------

    def async_check_for_updates(self) -> asyncio.Task[None]:
        """Read every server and blueprint source again; return the running check.

        Runs in the background, so it finishes even when the panel that
        asked is closed. While a check runs, asking again joins it instead
        of starting a second one. The servers and the blueprints are read at
        the same time.
        """
        if self.last_check is None or self.last_check.done():
            self.check_progress = ManualCheck()
            self.last_check = self.hass.async_create_background_task(
                self._async_check_for_updates(), "gitea_marketplace check for updates"
            )
        return self.last_check

    async def _async_check_for_updates(self) -> None:
        # Seen by everything this check runs (see check.py).
        CURRENT_CHECK.set(self.check_progress)
        checks = [coordinator.async_refresh() for coordinator in self.coordinators.values()]
        if self.blueprints is not None:
            checks.append(self.blueprints.async_refresh())
        await asyncio.gather(*checks)
        await self.ha_marketplace.async_refresh(self.hass)

    # ------------------------------------------------------------------
    # Lookups
    # ------------------------------------------------------------------

    def repositories(self) -> list[Repository]:
        """Return the repositories of every Gitea instance together."""
        found: list[Repository] = []
        for coordinator in self.coordinators.values():
            found.extend((coordinator.data or {}).values())
        return found

    def find_integration(self, integration_id: str) -> IntegrationLocation | None:
        """Find an integration by its id: "<instance>/<owner>/<repo>#<domain>"."""
        repo_id, _, domain = integration_id.rpartition("#")
        for coordinator in self.coordinators.values():
            repository = coordinator.find_repository(repo_id)
            if repository is None:
                continue
            for integration in repository.integrations:
                if integration.domain == domain:
                    return IntegrationLocation(coordinator, repository, integration)
        return None

    def coordinator_for_record(self, record: InstallRecord) -> GiteaMarketplaceCoordinator | None:
        """Return the coordinator that follows an installed integration.

        The one that has its repository, otherwise the first one for the
        same Gitea instance.
        """
        for coordinator in self.coordinators.values():
            if coordinator.find_repository(record.repository_id) is not None:
                return coordinator
        for coordinator in self.coordinators.values():
            if coordinator.instance == record.instance:
                return coordinator
        return None

    def repository_for_record(self, record: InstallRecord) -> Repository | None:
        """Return the repository an install record came from, if its instance is loaded."""
        coordinator = self.coordinator_for_record(record)
        if coordinator is None:
            return None
        return coordinator.find_repository(record.repository_id)

    def has_update(self, record: InstallRecord) -> bool:
        """Whether a newer version is offered for an install record."""
        return pending_update(record, self.repository_for_record(record))

    def ha_marketplace_entry(self, domain: str) -> HaMarketplaceEntry | None:
        """Return the Home Assistant Marketplace's entry if it, not Gitea Marketplace, manages domain.

        The Home Assistant Marketplace must list it as installed and
        custom_components/<domain> must exist. An install record of Gitea
        Marketplace wins: it is written when someone takes control of an
        integration the Home Assistant Marketplace had installed.
        Call ha_marketplace.async_refresh() first for an up to date answer.
        """
        if self.store.get(domain) is not None:
            return None
        entry = self.ha_marketplace.get(domain)
        if entry is None or not self.installer.is_present(domain):
            return None
        return entry

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    async def async_resolve_ref(
        self, location: IntegrationLocation, ref: str | None
    ) -> tuple[AvailableRef, str | None]:
        """Turn a requested ref into what will be installed, plus its commit.

        No ref means the available version (latest release by default).
        Otherwise the ref is matched against releases, then tags, then
        branches.
        """
        repository = location.repository
        if ref is None:
            if repository.available is None:
                raise InstallError(f"{repository.full_name} has nothing to install")
            ref = repository.available.ref
            if repository.available.ref_type != REF_TYPE_BRANCH:
                return repository.available, None

        for release in repository.releases:
            if release.tag == ref:
                return AvailableRef(release.tag, REF_TYPE_RELEASE, release.version), None
        if ref in await location.coordinator.async_load_tags(repository):
            return AvailableRef(ref, REF_TYPE_TAG, version_from_tag(ref)), None

        if ref == repository.default_branch and repository.hacs.hide_default_branch:
            raise InstallError(f"{repository.full_name} does not offer its default branch")
        client = location.coordinator.client
        branch = await client.get_branch(repository.owner, repository.name, ref)
        commit = (branch.get("commit") or {}).get("id")
        return AvailableRef(ref, REF_TYPE_BRANCH, development_version(ref, commit)), commit

    async def async_install(
        self,
        integration_id: str,
        ref: str | None = None,
        overwrite_existing: bool = False,
        take_over_from_ha_marketplace: bool = False,
        progress: ProgressCallback | None = None,
    ) -> InstallRecord:
        """Install or update an integration. Raises InstallError on failure.

        An integration the Home Assistant Marketplace manages is refused
        (HaMarketplaceManagedError) unless
        take_over_from_ha_marketplace is set, which also replaces the existing
        directory. The Home Assistant Marketplace's own data is not changed.
        """
        location = self.find_integration(integration_id)
        if location is None:
            raise InstallError(f"Unknown integration: {integration_id}")
        domain = location.integration.domain
        await self.ha_marketplace.async_refresh(self.hass)
        if self.ha_marketplace_entry(domain) is not None:
            if not take_over_from_ha_marketplace:
                raise HaMarketplaceManagedError(
                    f"{domain} is managed by the Home Assistant Marketplace. Update it "
                    "there, or take control of it in Gitea Marketplace (not recommended)."
                )
            overwrite_existing = True
        async with self._lock:
            available, commit = await self.async_resolve_ref(location, ref)
            record = await self.installer.async_install(
                location.coordinator.client,
                location.repository,
                location.integration.domain,
                available,
                commit=commit,
                overwrite_existing=overwrite_existing,
                progress=progress,
            )
        self._installed_changed()
        return record

    async def async_rollback(self, domain: str) -> InstallRecord:
        """Go back to the version installed before the last update (see Installer.async_rollback)."""
        record = self.store.get(domain)
        if record is None:
            raise InstallError(f"{domain} was not installed by Gitea Marketplace")
        location = self.find_integration(f"{record.repository_id}#{domain}")
        name = location.integration.name if location is not None else domain
        async with self._lock:
            rolled_back = await self.installer.async_rollback(domain, name)
        self._installed_changed()
        return rolled_back

    async def async_create_backup(self) -> None:
        """Make a full Home Assistant backup, with the settings of the automatic backups.

        Offered before an update (the "Back up" switch of the update
        dialog). Raises HomeAssistantError when the backup integration is
        not set up or the backup fails.
        """
        if not self.hass.services.has_service("backup", "create_automatic"):
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="backup_unavailable")
        await self.hass.services.async_call("backup", "create_automatic", {}, blocking=True)

    async def async_uninstall(self, domain: str) -> InstallRecord:
        """Remove an integration that Gitea Marketplace installed."""
        async with self._lock:
            record = await self.installer.async_uninstall(domain)
        self._installed_changed()
        return record

    def _installed_changed(self) -> None:
        async_dispatcher_send(self.hass, SIGNAL_INSTALLED_CHANGED)
        for coordinator in self.coordinators.values():
            coordinator.async_update_listeners()
