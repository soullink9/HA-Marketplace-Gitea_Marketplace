"""Installing, updating, rolling back and removing integrations, cards and themes.

An installation goes through these steps:

  1. check the domain, and that an existing directory may be replaced,
  2. read hacs.json at the chosen ref and check the Home Assistant version,
  3. download the source archive (or the zip_release attachment),
  4. extract the integration into a staging directory, refusing unsafe
     paths, links and oversized archives,
  5. check manifest.json, the domain and the package structure,
  6. move the old directory to a backup and the new one into place, and put
     the backup back if anything fails,
  7. record the installation (with the version it replaced, for a roll
     back) and ask for a restart.

Dashboard cards and themes take the same path into their own folders
(www/gitea_marketplace/<folder> and themes/<folder>, see models.py):
a card's module comes from a release attachment (the file, or a ZIP with
it) or from the root or dist/ of the source archive, and is then added as
a dashboard resource; a theme's YAML files come from themes/ in the source
archive, are checked the way the frontend reads them, and the themes are
reloaded. Neither needs a restart.

The newest backup of each item is kept. Rolling back swaps it with the
installed version, so a roll back can itself be rolled back.

Downloaded code is never imported or run, and no shell commands are used.
Staging and backups live in <config>/.gitea_marketplace, on the same file
system as custom_components, so the swap is an atomic rename (a move
across file systems where www or themes are elsewhere).
"""

from collections.abc import Callable
from datetime import UTC, datetime
import errno
import io
import logging
import os
from pathlib import Path, PurePosixPath
import shutil
import stat
import uuid
import zipfile

from homeassistant.components.frontend import CONF_THEMES, CONFIG_SCHEMA as FRONTEND_CONFIG_SCHEMA
from homeassistant.const import __version__ as HA_VERSION
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
import probatio
import yaml

from .api import GiteaClient
from .const import (
    BACKUP_DIRECTORY,
    CARD_DIST_DIRECTORY,
    CARDS_DIRECTORY,
    CUSTOM_COMPONENTS,
    DOMAIN,
    HACS_JSON,
    KIND_CARD,
    KIND_INTEGRATION,
    KIND_THEME,
    MANIFEST_JSON,
    MAX_ARCHIVE_BYTES,
    MAX_ARCHIVE_ENTRIES,
    MAX_EXTRACTED_BYTES,
    REF_TYPE_RELEASE,
    STAGING_DIRECTORY,
    THEMES_DIRECTORY,
    WORK_DIRECTORY,
)
from .dashboard import async_reload_themes, async_remove_card_resource, async_set_card_resource
from .models import AvailableRef, HacsManifest, InstallRecord, Integration, Repository, split_item_key
from .repository import (
    InvalidMetadataError,
    card_filenames,
    card_release_source,
    is_safe_name,
    is_valid_domain,
    parse_hacs_json,
    parse_manifest,
)
from .storage import InstalledStore
from .version import is_at_least

_LOGGER = logging.getLogger(__name__)

# Progress callback: a percentage from 0 to 100.
ProgressCallback = Callable[[int], None]


class InstallError(Exception):
    """Installing, updating or removing failed. The message is shown to people."""


class ExistingInstallationError(InstallError):
    """The target directory exists and was not installed from this repository."""


class HaMarketplaceManagedError(InstallError):
    """The Home Assistant Marketplace manages it and taking control was not asked for."""


class IncompatibleError(InstallError):
    """The integration needs a newer Home Assistant."""


class UnsafeArchiveError(InstallError):
    """The archive has unsafe paths, links, or is too large."""


class NotManagedError(InstallError):
    """The integration was not installed by Gitea Marketplace."""


class NothingToRollBackError(InstallError):
    """No previous version, or its backup, is there to go back to."""


def is_valid_key(key: str) -> bool:
    """Return True for an integration domain or a card's or theme's key with a safe folder."""
    kind, folder = split_item_key(key)
    return is_valid_domain(folder) if kind == KIND_INTEGRATION else is_safe_name(folder)


# Every "Restart required" repair issue id starts with this; repairs.py
# offers a restart for them.
RESTART_ISSUE_PREFIX = "restart_required_"


def restart_issue_id(domain: str) -> str:
    """Return the repair issue id asking for a restart after a change to a domain."""
    return f"{RESTART_ISSUE_PREFIX}{domain}"


class Installer:
    """Installs integrations into <config>/custom_components."""

    def __init__(self, hass: HomeAssistant, store: InstalledStore) -> None:
        """Keep Home Assistant and the install records the installer updates."""
        self._hass = hass
        self._store = store
        self._config_dir = Path(hass.config.path())
        self._custom_components = self._config_dir / CUSTOM_COMPONENTS
        self._work_dir = self._config_dir / WORK_DIRECTORY

    def target_path(self, domain: str) -> Path:
        """Return where an item lives: custom_components/<domain>, www/gitea_marketplace/<folder> or themes/<folder>."""
        kind, folder = split_item_key(domain)
        if kind == KIND_CARD:
            return self._config_dir / CARDS_DIRECTORY / folder
        if kind == KIND_THEME:
            return self._config_dir / THEMES_DIRECTORY / folder
        return self._custom_components / domain

    def is_present(self, domain: str) -> bool:
        """Return True if the item's directory exists on disk."""
        return self.target_path(domain).exists()

    def backup_exists(self, record: InstallRecord) -> bool:
        """Return True if the backup a record names is still on disk (the panel offers a roll back then)."""
        return record.can_roll_back and (self._work_dir / BACKUP_DIRECTORY / str(record.backup)).is_dir()

    # ------------------------------------------------------------------
    # Install and update
    # ------------------------------------------------------------------

    async def async_install(
        self,
        client: GiteaClient,
        repository: Repository,
        domain: str,
        ref: AvailableRef,
        commit: str | None = None,
        overwrite_existing: bool = False,
        progress: ProgressCallback | None = None,
    ) -> InstallRecord:
        """Install or update one integration of a repository at a ref."""

        def report(percent: int) -> None:
            if progress is not None:
                progress(percent)

        if not is_valid_key(domain):
            what = "integration domain" if split_item_key(domain)[0] == KIND_INTEGRATION else "folder name"
            raise InstallError(f"Invalid {what}: {domain!r}")
        integration = next((item for item in repository.integrations if item.domain == domain), None)
        if integration is None:
            raise InstallError(f"{repository.full_name} has no {domain!r}")
        self._check_existing(repository, domain, overwrite_existing)
        report(5)

        hacs_raw = await client.get_file(repository.owner, repository.name, HACS_JSON, ref.ref)
        try:
            hacs = parse_hacs_json(hacs_raw)
        except InvalidMetadataError as err:
            raise InstallError(str(err)) from err
        if hacs.homeassistant and not is_at_least(HA_VERSION, hacs.homeassistant):
            raise IncompatibleError(
                f"{integration.name} {ref.version} needs Home Assistant "
                f"{hacs.homeassistant} or newer (this is {HA_VERSION})"
            )
        report(10)

        staging = self._work_dir / STAGING_DIRECTORY / uuid.uuid4().hex
        themes: list[str] | None = None
        filename: str | None = None
        try:
            if integration.kind == KIND_CARD:
                staged, filename = await self._async_stage_card(client, repository, integration, hacs, ref, staging)
            elif integration.kind == KIND_THEME:
                archive = await client.download_archive(repository.owner, repository.name, ref.ref, MAX_ARCHIVE_BYTES)
                report(50)
                staged, themes = await self._hass.async_add_executor_job(
                    _extract_theme, archive, staging / integration.folder, integration, hacs.content_in_root
                )
            else:
                staged = await self._async_stage_integration(
                    client, repository, domain, integration, hacs, ref, staging
                )
            report(70)
            backup = await self._hass.async_add_executor_job(
                self._swap_in,
                staged,
                domain,
                hacs.persistent_directory if integration.kind == KIND_INTEGRATION else None,
            )
        finally:
            await self._hass.async_add_executor_job(shutil.rmtree, staging, True)
        report(90)

        previous = self._store.get(domain)
        record = InstallRecord(
            domain=domain,
            repository=repository.full_name,
            repository_id=repository.id,
            instance=repository.instance,
            installed_version=ref.version,
            installed_ref=ref.ref,
            ref_type=ref.ref_type,
            installed_at=_now(),
            installed_commit=commit,
            kind=integration.kind,
            filename=filename,
            themes=themes,
        )
        # Only the version this repository installed before can be gone back
        # to: a copy installed by hand or from elsewhere has no version to name.
        if previous is not None and backup is not None and previous.repository_id == repository.id:
            record.previous_version = previous.installed_version
            record.previous_ref = previous.installed_ref
            record.previous_ref_type = previous.ref_type
            record.previous_commit = previous.installed_commit
            record.backup = backup.name
        await self._store.async_set(record)
        await self._async_after_change(record, integration.name)
        report(100)
        _LOGGER.info("Installed %s %s from %s", domain, ref.version, repository.full_name)
        return record

    async def _async_stage_integration(
        self,
        client: GiteaClient,
        repository: Repository,
        domain: str,
        integration: Integration,
        hacs: HacsManifest,
        ref: AvailableRef,
        staging: Path,
    ) -> Path:
        """Download an integration and extract it into staging."""
        use_release_asset = hacs.zip_release and hacs.filename is not None and ref.ref_type == REF_TYPE_RELEASE
        if use_release_asset:
            assert hacs.filename is not None
            archive = await client.download_release_asset(
                repository.owner, repository.name, ref.ref, hacs.filename, MAX_ARCHIVE_BYTES
            )
            # A zip_release attachment holds the integration's own files.
            candidates = ["", f"{CUSTOM_COMPONENTS}/{domain}"]
        else:
            archive = await client.download_archive(repository.owner, repository.name, ref.ref, MAX_ARCHIVE_BYTES)
            candidates = [integration.path] if not hacs.content_in_root else [""]
        staged: Path = await self._hass.async_add_executor_job(self._extract, archive, staging, domain, candidates)
        return staged

    async def _async_stage_card(
        self,
        client: GiteaClient,
        repository: Repository,
        integration: Integration,
        hacs: HacsManifest,
        ref: AvailableRef,
        staging: Path,
    ) -> tuple[Path, str]:
        """Download a card and put its files into staging; return them and its module's name.

        The release's attachment wins, as in the Home Assistant Marketplace;
        otherwise the module comes from the source archive.
        """
        filenames = tuple(name for name in card_filenames(repository.name, hacs) if is_safe_name(name))
        target = staging / integration.folder
        release = next((item for item in repository.releases if item.tag == ref.ref), None)
        source = None
        if ref.ref_type == REF_TYPE_RELEASE and not hacs.content_in_root:
            source = card_release_source(filenames, release)
        if source is not None:
            attachment, module = source
            data = await client.download_release_asset(
                repository.owner, repository.name, ref.ref, attachment, MAX_ARCHIVE_BYTES
            )
            if attachment == module:
                await self._hass.async_add_executor_job(_write_file, target / module, data)
            else:
                await self._hass.async_add_executor_job(_extract_card_zip, data, target, module)
            return target, module
        archive = await client.download_archive(repository.owner, repository.name, ref.ref, MAX_ARCHIVE_BYTES)
        module = await self._hass.async_add_executor_job(
            _extract_card_archive, archive, target, filenames, hacs.content_in_root
        )
        return target, module

    async def _async_after_change(self, record: InstallRecord, name: str) -> None:
        """What follows a change on disk: a restart, the dashboard resource, or the themes."""
        if record.kind == KIND_CARD:
            folder = split_item_key(record.domain)[1]
            await async_set_card_resource(
                self._hass, folder, record.filename or "", record.installed_commit or record.installed_version
            )
        elif record.kind == KIND_THEME:
            await async_reload_themes(self._hass, record.themes or [])
        else:
            self._ask_for_restart(record.domain, name)

    def _check_existing(self, repository: Repository, domain: str, overwrite_existing: bool) -> None:
        """Refuse to replace a directory this repository didn't install.

        Replacing one is only allowed with explicit confirmation
        (overwrite_existing), which also hands it over to Gitea Marketplace.
        """
        if overwrite_existing:
            return
        record = self._store.get(domain)
        if record is not None and record.repository_id != repository.id:
            raise ExistingInstallationError(
                f"{domain} is installed from {record.repository}; confirm to replace it with {repository.full_name}"
            )
        if record is None and self.is_present(domain):
            where = self.target_path(domain).relative_to(self._config_dir).as_posix()
            raise ExistingInstallationError(
                f"{where} already exists and was not installed by Gitea Marketplace; confirm to replace it"
            )

    # ------------------------------------------------------------------
    # Extraction (runs in the executor)
    # ------------------------------------------------------------------

    @staticmethod
    def _extract(archive: bytes, staging: Path, domain: str, candidates: list[str]) -> Path:
        """Extract the integration directory from the archive into staging.

        Returns the staged integration directory. Every entry is checked
        before anything is written.
        """
        with _open_zip(archive) as zip_file:
            files = _checked_files(zip_file)
            names = {member.filename for member in files}
            root = _find_integration_root(names, candidates)
            if root is None:
                raise InstallError(f"Unexpected archive structure: no {MANIFEST_JSON} for {domain} found")

            target = staging / domain
            target.mkdir(parents=True)
            prefix = f"{root}/" if root else ""
            for member in files:
                if not member.filename.startswith(prefix):
                    continue
                relative = member.filename[len(prefix) :]
                destination = (target / relative).resolve()
                # Belt and braces after _check_member: whatever the name,
                # the file must end up inside the staging directory.
                if not destination.is_relative_to(target.resolve()):
                    raise UnsafeArchiveError(f"Unsafe path in archive: {member.filename}")
                destination.parent.mkdir(parents=True, exist_ok=True)
                with zip_file.open(member) as source, open(destination, "wb") as sink:
                    shutil.copyfileobj(source, sink)

        _check_package(target, domain)
        return target

    # ------------------------------------------------------------------
    # Swapping directories (runs in the executor)
    # ------------------------------------------------------------------

    def _swap_in(self, staged: Path, domain: str, persistent_directory: str | None) -> Path | None:
        """Move the staged directory into place, keeping a backup; return the backup.

        If anything fails after the old directory was moved away, it is put
        back, so a failed update never leaves a broken integration behind.
        """
        target = self.target_path(domain)
        target.parent.mkdir(parents=True, exist_ok=True)
        backup: Path | None = None

        if target.exists():
            if persistent_directory:
                _keep_persistent_directory(target, staged, persistent_directory)
            backup = self._backup_path(domain)
            backup.parent.mkdir(parents=True, exist_ok=True)
            _move(target, backup)

        try:
            _move(staged, target)
        except Exception:
            _LOGGER.error("Installing %s failed; restoring the previous version", domain)
            if target.exists():
                shutil.rmtree(target, ignore_errors=True)
            if backup is not None:
                _move(backup, target)
            raise

        if backup is not None:
            self._prune_backups(domain, keep=backup)
        return backup

    def _backup_path(self, domain: str) -> Path:
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f")
        return self._work_dir / BACKUP_DIRECTORY / f"{_backup_prefix(domain)}-{stamp}"

    def _prune_backups(self, domain: str, keep: Path) -> None:
        """Keep only the newest backup of an item."""
        prefix = _backup_prefix(domain)
        for path in (self._work_dir / BACKUP_DIRECTORY).glob(f"{prefix}-*"):
            if path != keep and path.name.rsplit("-", 1)[0] == prefix:
                shutil.rmtree(path, ignore_errors=True)

    # ------------------------------------------------------------------
    # Rolling back
    # ------------------------------------------------------------------

    async def async_rollback(self, domain: str, name: str) -> InstallRecord:
        """Put the version from before the last update back, from its backup.

        The installed version becomes the backup in turn, so the record
        swaps its installed and previous versions and the roll back can be
        undone the same way.
        """
        record = self._store.get(domain)
        if record is None:
            raise NotManagedError(f"{domain} was not installed by Gitea Marketplace")
        if not self.backup_exists(record):
            raise NothingToRollBackError(f"There is no earlier version of {name} to go back to")
        assert record.backup is not None
        backup = self._work_dir / BACKUP_DIRECTORY / record.backup
        target = self.target_path(domain)

        def swap() -> Path:
            new_backup = self._backup_path(domain)
            if target.exists():
                _move(target, new_backup)
            try:
                _move(backup, target)
            except Exception:
                _LOGGER.error("Rolling back %s failed; keeping the installed version", domain)
                if new_backup.exists():
                    _move(new_backup, target)
                raise
            return new_backup

        new_backup = await self._hass.async_add_executor_job(swap)
        assert record.previous_version is not None and record.previous_ref is not None
        assert record.previous_ref_type is not None
        rolled_back = InstallRecord(
            domain=record.domain,
            repository=record.repository,
            repository_id=record.repository_id,
            instance=record.instance,
            installed_version=record.previous_version,
            installed_ref=record.previous_ref,
            ref_type=record.previous_ref_type,
            installed_at=_now(),
            installed_commit=record.previous_commit,
            kind=record.kind,
            filename=record.filename,
            themes=record.themes,
            previous_version=record.installed_version,
            previous_ref=record.installed_ref,
            previous_ref_type=record.ref_type,
            previous_commit=record.installed_commit,
            backup=new_backup.name,
        )
        if rolled_back.kind == KIND_CARD:
            # The module's name may differ between versions.
            rolled_back.filename = await self._hass.async_add_executor_job(_card_module, target, record.filename)
        await self._store.async_set(rolled_back)
        await self._async_after_change(rolled_back, name)
        _LOGGER.info("Rolled %s back to %s", domain, rolled_back.installed_version)
        return rolled_back

    # ------------------------------------------------------------------
    # Removal
    # ------------------------------------------------------------------

    async def async_uninstall(self, domain: str) -> InstallRecord:
        """Remove an integration that Gitea Marketplace installed.

        The directory is moved to the backups (the newest backup per domain
        is kept), and the install record is removed. Config entries of the
        integration are left alone; the caller warns about them.
        """
        record = self._store.get(domain)
        if record is None:
            raise NotManagedError(f"{domain} was not installed by Gitea Marketplace")

        target = self.target_path(domain)

        def remove() -> None:
            if not target.exists():
                return
            backup = self._backup_path(domain)
            backup.parent.mkdir(parents=True, exist_ok=True)
            _move(target, backup)
            self._prune_backups(domain, keep=backup)

        await self._hass.async_add_executor_job(remove)
        await self._store.async_remove(domain)
        if record.kind == KIND_CARD:
            await async_remove_card_resource(self._hass, split_item_key(domain)[1])
        elif record.kind == KIND_THEME:
            await async_reload_themes(self._hass, [])
        else:
            self._ask_for_restart(domain, domain)
        _LOGGER.info("Removed %s", domain)
        return record

    # ------------------------------------------------------------------

    def _ask_for_restart(self, domain: str, name: str) -> None:
        """Raise a repair issue: the new code only runs after a restart.

        Gitea Marketplace never reloads integrations or restarts by itself;
        the issue's fix (repairs.py) restarts Home Assistant when asked to.
        """
        ir.async_create_issue(
            self._hass,
            DOMAIN,
            restart_issue_id(domain),
            is_fixable=True,
            is_persistent=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="restart_required",
            translation_placeholders={"name": name, "domain": domain},
        )


# ----------------------------------------------------------------------
# Helpers (no Home Assistant objects, so they are easy to test)
# ----------------------------------------------------------------------


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _backup_prefix(domain: str) -> str:
    """The start of an item's backup folder names: the domain, or "card.<folder>" / "theme.<folder>"."""
    kind, folder = split_item_key(domain)
    return folder if kind == KIND_INTEGRATION else f"{kind}.{folder}"


def _checked_files(zip_file: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    """The files of an archive, after refusing unsafe names, links and oversized content."""
    members = zip_file.infolist()
    if len(members) > MAX_ARCHIVE_ENTRIES:
        raise UnsafeArchiveError("The archive has too many files")
    total = 0
    for member in members:
        _check_member(member)
        total += member.file_size
    if total > MAX_EXTRACTED_BYTES:
        raise UnsafeArchiveError("The archive is too large when extracted")
    return [member for member in members if not member.is_dir()]


def _open_zip(data: bytes) -> zipfile.ZipFile:
    try:
        return zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as err:
        raise UnsafeArchiveError("The download is not a valid zip archive") from err


def _archive_prefix(names: set[str]) -> str:
    """ "<top>/" when everything sits in one top-level folder (as in source archives), else ""."""
    tops = {name.split("/", 1)[0] for name in names if "/" in name}
    if len(tops) == 1 and not any("/" not in name for name in names):
        return f"{next(iter(tops))}/"
    return ""


def _copy_members(zip_file: zipfile.ZipFile, members: list[zipfile.ZipInfo], prefix: str, target: Path) -> None:
    """Write the members below prefix into target, keeping their paths below it."""
    target.mkdir(parents=True, exist_ok=True)
    root = target.resolve()
    for member in members:
        relative = member.filename[len(prefix) :]
        destination = (target / relative).resolve()
        if not destination.is_relative_to(root) or destination == root:
            raise UnsafeArchiveError(f"Unsafe path in archive: {member.filename}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        with zip_file.open(member) as source, open(destination, "wb") as sink:
            shutil.copyfileobj(source, sink)


def _write_file(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _extract_card_archive(archive: bytes, target: Path, filenames: tuple[str, ...], content_in_root: bool) -> str:
    """Put a card's files from a source archive into target; return its module's name.

    The Home Assistant Marketplace's layout: the module in the root (with
    the other .js files there), or in dist/ (with everything in dist/). With
    content_in_root only the module itself, from the root.
    """
    with _open_zip(archive) as zip_file:
        files = _checked_files(zip_file)
        names = {member.filename for member in files}
        prefix = _archive_prefix(names)
        directories = ("",) if content_in_root else ("", f"{CARD_DIST_DIRECTORY}/")
        for directory in directories:
            base = f"{prefix}{directory}"
            module = next((name for name in filenames if f"{base}{name}" in names), None)
            if module is None:
                continue
            if content_in_root:
                chosen = [member for member in files if member.filename == f"{base}{module}"]
            elif directory:
                chosen = [member for member in files if member.filename.startswith(base)]
            else:
                chosen = [
                    member
                    for member in files
                    if member.filename.startswith(base)
                    and "/" not in member.filename[len(base) :]
                    and member.filename.endswith(".js")
                ]
            _copy_members(zip_file, chosen, base, target)
            return module
    raise InstallError(f"Unexpected archive structure: none of {', '.join(filenames)} found in the root or dist/")


def _extract_card_zip(data: bytes, target: Path, module: str) -> None:
    """Put the files of a card's ZIP attachment into target: those next to its module."""
    with _open_zip(data) as zip_file:
        files = _checked_files(zip_file)
        names = {member.filename for member in files}
        if module in names:
            prefix = ""
        else:
            # Often wrapped in one folder, like dist/.
            folders = [name.split("/")[0] for name in names if name.count("/") == 1 and name.endswith(f"/{module}")]
            if len(folders) != 1:
                raise InstallError(f"The attachment has no {module}")
            prefix = f"{folders[0]}/"
        _copy_members(zip_file, [member for member in files if member.filename.startswith(prefix)], prefix, target)


def _card_module(folder: Path, fallback: str | None) -> str | None:
    """The module of a card folder: the recorded one when it is there, else the only .js file."""
    if fallback and (folder / fallback).is_file():
        return fallback
    modules = sorted(path.name for path in folder.glob("*.js"))
    return modules[0] if len(modules) == 1 else fallback


def _extract_theme(archive: bytes, target: Path, item: Integration, content_in_root: bool) -> tuple[Path, list[str]]:
    """Put a theme's YAML files into target, check them; return target and the themes' names.

    Themes are read through configuration.yaml, so a broken file would stop
    Home Assistant from loading its configuration at the next start; each
    is checked here the way the frontend reads it. YAML tags (!include,
    !secret) are refused: a theme is served to every user.
    """
    with _open_zip(archive) as zip_file:
        files = _checked_files(zip_file)
        prefix = _archive_prefix({member.filename for member in files})
        if content_in_root:
            chosen = [member for member in files if member.filename == f"{prefix}{item.filename}"]
            base = prefix
        else:
            base = f"{prefix}{THEMES_DIRECTORY}/"
            chosen = [member for member in files if member.filename.startswith(base)]
        if not any(member.filename.endswith(".yaml") for member in chosen):
            raise InstallError(f"Unexpected archive structure: no theme in {THEMES_DIRECTORY}/")
        _copy_members(zip_file, chosen, base, target)

    names: list[str] = []
    for path in sorted(target.rglob("*.yaml")):
        try:
            themes = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (yaml.YAMLError, UnicodeDecodeError) as err:
            raise InstallError(f"The theme file {path.name} is not valid YAML: {err}") from err
        if not isinstance(themes, dict):
            continue
        try:
            FRONTEND_CONFIG_SCHEMA({"frontend": {CONF_THEMES: themes}})
        except probatio.Invalid as err:
            raise InstallError(f"The theme file {path.name} is not a valid theme: {err}") from err
        names.extend(str(name) for name in themes)
    if not names:
        raise InstallError("The theme files hold no theme")
    return target, names


def _check_member(member: zipfile.ZipInfo) -> None:
    """Refuse absolute paths, "..", backslash tricks and links."""
    name = member.filename
    if "\\" in name or "\x00" in name:
        raise UnsafeArchiveError(f"Unsafe path in archive: {name!r}")
    path = PurePosixPath(name)
    if path.is_absolute() or (path.parts and ":" in path.parts[0]):
        raise UnsafeArchiveError(f"Unsafe path in archive: {name!r}")
    if ".." in path.parts:
        raise UnsafeArchiveError(f"Unsafe path in archive: {name!r}")
    mode = member.external_attr >> 16
    if stat.S_ISLNK(mode):
        raise UnsafeArchiveError(f"Links are not allowed in archives: {name!r}")


def _find_integration_root(names: set[str], candidates: list[str]) -> str | None:
    """Return the archive path of the integration directory, or None.

    Gitea's source archives put everything in one top-level directory
    (<repository>/); release attachments usually don't. Both are tried.
    """
    tops = {name.split("/", 1)[0] for name in names if "/" in name}
    has_root_files = any("/" not in name for name in names)
    prefixes = [""]
    if len(tops) == 1 and not has_root_files:
        prefixes.insert(0, next(iter(tops)))

    for prefix in prefixes:
        for candidate in candidates:
            root = "/".join(part for part in (prefix, candidate) if part)
            manifest = f"{root}/{MANIFEST_JSON}" if root else MANIFEST_JSON
            if manifest in names:
                return root
    return None


def _check_package(directory: Path, domain: str) -> None:
    """Check the extracted integration before it goes anywhere near Home Assistant."""
    manifest_path = directory / MANIFEST_JSON
    if not manifest_path.is_file():
        raise InstallError(f"{MANIFEST_JSON} is missing")
    try:
        parse_manifest(manifest_path.read_bytes(), domain)
    except InvalidMetadataError as err:
        raise InstallError(str(err)) from err
    if not (directory / "__init__.py").is_file():
        raise InstallError(f"{domain} has no __init__.py; it is not an integration package")


def _keep_persistent_directory(current: Path, staged: Path, relative: str) -> None:
    """Copy hacs.json's persistent_directory from the old install into the new one."""
    path = PurePosixPath(relative)
    if path.is_absolute() or ".." in path.parts:
        raise UnsafeArchiveError(f"Unsafe persistent_directory: {relative!r}")
    source = current / relative
    if source.is_dir():
        shutil.copytree(source, staged / relative, dirs_exist_ok=True, symlinks=True)


def _move(source: Path, destination: Path) -> None:
    """Rename a directory; copy and delete only across file systems."""
    try:
        os.replace(source, destination)
    except OSError as err:
        if err.errno != errno.EXDEV:
            raise
        shutil.move(str(source), str(destination))
