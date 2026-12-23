"""Scheduled synchronisation of one Gitea instance.

Each config entry (one Gitea server and account) has its own coordinator.
On every sync it reads:
  - the account's repositories, when discovery is on,
  - every public repository on the server, when discovery and "Include
    public repositories" are on,
  - the manually added repositories,
  - the repositories of integrations installed from this server, so their
    updates are followed even with discovery off,
and keeps those that contain at least one integration. The list itself is
kept too (see async_listed_repositories): the blueprint coordinator searches
the same repositories for blueprints.
"""

import asyncio
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import GiteaAuthError, GiteaClient, GiteaError
from .check import add_work, work_done
from .const import (
    CONF_DISCOVERY,
    CONF_INCLUDE_PRERELEASES,
    CONF_INCLUDE_PUBLIC_REPOSITORIES,
    CONF_NAME,
    CONF_OWNER,
    CONF_REF,
    CONF_REPOSITORIES,
    CONF_UPDATE_INTERVAL,
    DEFAULT_DISCOVERY,
    DEFAULT_INCLUDE_PRERELEASES,
    DEFAULT_INCLUDE_PUBLIC_REPOSITORIES,
    DEFAULT_UPDATE_INTERVAL_HOURS,
    DOMAIN,
    update_interval,
)
from .models import Repository, repository_id
from .repository import RepositoryScanner, async_list_tag_names
from .storage import InstalledStore

_LOGGER = logging.getLogger(__name__)

# How many repositories are read at the same time; keeps the load on a small
# Gitea server low.
PARALLEL_SCANS = 4

# A repository to scan: its metadata, the ref preference and whether it was added by hand.
type _ToScan = tuple[dict[str, Any], str | None, bool]


class GiteaMarketplaceCoordinator(DataUpdateCoordinator[dict[str, Repository]]):
    """Keeps the repositories of one Gitea instance up to date.

    The data is a dict of repository id -> Repository.
    """

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: GiteaClient,
        instance: str,
        store: InstalledStore,
    ) -> None:
        """Set up the coordinator of one config entry; the interval comes from its options."""
        hours = entry.options.get(CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL_HOURS)
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {instance}",
            update_interval=update_interval(hours),
        )
        self.client = client
        self.instance = instance
        self._store = store
        self._scanner = RepositoryScanner(client, instance, entry.entry_id)
        # Repository id -> its metadata, for every repository of the last
        # list, with or without an integration (not empty or archived ones).
        self.listed_repositories: dict[str, dict[str, Any]] = {}
        # Unset while a sync is listing the repositories.
        self._listing_done = asyncio.Event()
        self._listing_done.set()

    @property
    def include_prereleases(self) -> bool:
        """Whether pre-releases are offered as updates."""
        return bool(self.config_entry.options.get(CONF_INCLUDE_PRERELEASES, DEFAULT_INCLUDE_PRERELEASES))

    @property
    def discovery(self) -> bool:
        """Whether the account's repositories are discovered automatically."""
        return bool(self.config_entry.options.get(CONF_DISCOVERY, DEFAULT_DISCOVERY))

    @property
    def include_public_repositories(self) -> bool:
        """Whether discovery also lists every public repository on the server."""
        return bool(
            self.config_entry.options.get(CONF_INCLUDE_PUBLIC_REPOSITORIES, DEFAULT_INCLUDE_PUBLIC_REPOSITORIES)
        )

    @property
    def manual_repositories(self) -> list[dict[str, Any]]:
        """The repositories added by hand, as owner/name/ref dicts."""
        return list(self.config_entry.options.get(CONF_REPOSITORIES, []))

    async def async_listed_repositories(self) -> dict[str, dict[str, Any]]:
        """The repositories of this server, waiting for a sync that is listing them right now.

        A check reads the servers and the blueprints at the same time, so
        without waiting a new repository would only be searched for
        blueprints in the check after. A list that failed leaves the last
        one in place.
        """
        await self._listing_done.wait()
        return self.listed_repositories

    async def _async_update_data(self) -> dict[str, Repository]:
        self._listing_done.clear()
        try:
            to_scan, unreadable = await self._async_repositories_to_scan()
            self.listed_repositories = {
                repo_id: data
                for repo_id, (data, _ref, manual) in to_scan.items()
                if not data.get("empty") and (manual or not data.get("archived"))
            }
        finally:
            self._listing_done.set()
        return await self._async_scan_repositories(to_scan, unreadable)

    async def _async_repositories_to_scan(self) -> tuple[dict[str, _ToScan], set[str]]:
        """What a sync reads, by repository id, and the ids of repositories that could not be read."""
        try:
            listed = await self._async_list_repositories()
        except GiteaAuthError as err:
            raise self._auth_failed() from err
        except GiteaError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
                translation_placeholders={"url": self.client.base_url, "error": str(err)},
            ) from err

        to_scan: dict[str, _ToScan] = {}
        for data in listed:
            full_name = data.get("full_name")
            if isinstance(full_name, str):
                to_scan[repository_id(self.instance, full_name)] = (data, None, False)

        wanted: list[tuple[str, str, str | None, bool]] = [
            (item[CONF_OWNER], item[CONF_NAME], item.get(CONF_REF) or None, True) for item in self.manual_repositories
        ]
        for record in self._store.all():
            if record.instance == self.instance:
                owner, name = record.repository.split("/", 1)
                # A branch install keeps following its branch, not releases.
                ref = record.installed_ref if record.is_development else None
                wanted.append((owner, name, ref, False))

        # Repositories that could not be read keep their last known state.
        unreadable: set[str] = set()
        for owner, name, ref, manual in wanted:
            repo_id = repository_id(self.instance, f"{owner}/{name}")
            if repo_id in to_scan:
                # Already listed: only add a ref preference it doesn't have
                # yet. Manual entries come first, so their preference wins.
                data, known_ref, known_manual = to_scan[repo_id]
                to_scan[repo_id] = (data, known_ref or ref, known_manual or manual)
                continue
            try:
                data = await self.client.get_repository(owner, name)
            except GiteaAuthError as err:
                raise self._auth_failed() from err
            except GiteaError as err:
                _LOGGER.warning("Could not read %s/%s: %s", owner, name, err)
                unreadable.add(repo_id)
                continue
            to_scan[repo_id] = (data, ref, manual)
        return to_scan, unreadable

    async def _async_scan_repositories(
        self, to_scan: dict[str, _ToScan], unreadable: set[str]
    ) -> dict[str, Repository]:
        """Read the repositories, a few at a time, and keep those with something to install."""
        semaphore = asyncio.Semaphore(PARALLEL_SCANS)
        previous = self.data or {}
        add_work(len(to_scan))

        async def scan(repo_id: str, item: _ToScan) -> Repository | None:
            data, ref, manual = item
            async with semaphore:
                try:
                    return await self._scanner.async_scan(data, self.include_prereleases, ref, manual)
                except GiteaAuthError:
                    raise
                except GiteaError as err:
                    # One unavailable repository doesn't stop the others; its
                    # last known state is kept.
                    _LOGGER.warning("Could not read %s: %s", data.get("full_name"), err)
                    return previous.get(repo_id)
                finally:
                    work_done()

        ids = list(to_scan)
        try:
            results = await asyncio.gather(*(scan(repo_id, to_scan[repo_id]) for repo_id in ids))
        except GiteaAuthError as err:
            raise self._auth_failed() from err

        repositories = {repo_id: result for repo_id, result in zip(ids, results, strict=True) if result}
        for repo_id in unreadable:
            if repo_id in previous and repo_id not in repositories:
                repositories[repo_id] = previous[repo_id]
        return repositories

    def _auth_failed(self) -> ConfigEntryAuthFailed:
        """Return the error that starts reauthentication, with translated text."""
        return ConfigEntryAuthFailed(
            translation_domain=DOMAIN,
            translation_key="auth_failed",
            translation_placeholders={"url": self.client.base_url},
        )

    async def _async_list_repositories(self) -> list[dict[str, Any]]:
        """The repositories discovery offers; empty with discovery off.

        The account's own repositories and the public ones overlap; both
        lists are kept as they are, and the repository id merges them.
        """
        if not self.discovery:
            return []
        listed = await self.client.list_repositories()
        if self.include_public_repositories:
            listed += await self.client.list_public_repositories()
        return listed

    async def async_load_tags(self, repository: Repository) -> list[str]:
        """Return a repository's tags, reading them the first time they are needed.

        A sync leaves them out: only the details' Version drop-down and
        installing a chosen tag use them. Raises GiteaError.
        """
        if repository.tags is None:
            repository.tags = await async_list_tag_names(self.client, repository.owner, repository.name)
        return repository.tags

    def find_repository(self, repo_id: str) -> Repository | None:
        """Return a repository of this instance by its id, if known."""
        return (self.data or {}).get(repo_id)
