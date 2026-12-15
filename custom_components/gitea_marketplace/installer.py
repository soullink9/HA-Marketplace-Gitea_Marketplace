"""Installing, updating and removing integrations.

An installation goes through these steps:

  1. check the domain, and that an existing directory may be replaced,
  2. read hacs.json at the chosen ref and check the Home Assistant version,
  3. download the source archive (or the zip_release attachment),
  4. extract the integration into a staging directory, refusing unsafe
     paths, links and oversized archives,
  5. check manifest.json, the domain and the package structure,
  6. move the old directory to a backup and the new one into place, and put
     the backup back if anything fails,
  7. record the installation and ask for a restart.

Downloaded code is never imported or run, and no shell commands are used.
Staging and backups live in <config>/.gitea_marketplace, on the same file
system as custom_components, so the swap is an atomic rename.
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

from homeassistant.const import __version__ as HA_VERSION
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from .api import GiteaClient
from .const import (
    BACKUP_DIRECTORY,
    CUSTOM_COMPONENTS,
    DOMAIN,
    HACS_JSON,
    MANIFEST_JSON,
    MAX_ARCHIVE_BYTES,
    MAX_ARCHIVE_ENTRIES,
    MAX_EXTRACTED_BYTES,
    REF_TYPE_RELEASE,
    STAGING_DIRECTORY,
    WORK_DIRECTORY,
)
from .models import AvailableRef, InstallRecord, Repository
from .repository import InvalidMetadataError, is_valid_domain, parse_hacs_json, parse_manifest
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
        """Return <config>/custom_components/<domain>."""
        return self._custom_components / domain

    def is_present(self, domain: str) -> bool:
        """Return True if custom_components/<domain> exists on disk."""
        return self.target_path(domain).exists()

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

        if not is_valid_domain(domain):
            raise InstallError(f"Invalid integration domain: {domain!r}")
        integration = next((item for item in repository.integrations if item.domain == domain), None)
        if integration is None:
            raise InstallError(f"{repository.full_name} has no integration {domain!r}")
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
        report(50)

        staging = self._work_dir / STAGING_DIRECTORY / uuid.uuid4().hex
        try:
            staged = await self._hass.async_add_executor_job(self._extract, archive, staging, domain, candidates)
            report(70)
            await self._hass.async_add_executor_job(self._swap_in, staged, domain, hacs.persistent_directory)
        finally:
            await self._hass.async_add_executor_job(shutil.rmtree, staging, True)
        report(90)

        record = InstallRecord(
            domain=domain,
            repository=repository.full_name,
            repository_id=repository.id,
            instance=repository.instance,
            installed_version=ref.version,
            installed_ref=ref.ref,
            ref_type=ref.ref_type,
            installed_at=datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
            installed_commit=commit,
        )
        await self._store.async_set(record)
        self._ask_for_restart(domain, integration.name)
        report(100)
        _LOGGER.info(
            "Installed %s %s from %s; restart Home Assistant to load it",
            domain,
            ref.version,
            repository.full_name,
        )
        return record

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
            raise ExistingInstallationError(
                f"custom_components/{domain} already exists and was not installed by "
                "Gitea Marketplace; confirm to replace it"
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
        try:
            zip_file = zipfile.ZipFile(io.BytesIO(archive))
        except zipfile.BadZipFile as err:
            raise UnsafeArchiveError("The download is not a valid zip archive") from err

        with zip_file:
            members = zip_file.infolist()
            if len(members) > MAX_ARCHIVE_ENTRIES:
                raise UnsafeArchiveError("The archive has too many files")
            total = 0
            for member in members:
                _check_member(member)
                total += member.file_size
            if total > MAX_EXTRACTED_BYTES:
                raise UnsafeArchiveError("The archive is too large when extracted")

            files = [member for member in members if not member.is_dir()]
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

    def _swap_in(self, staged: Path, domain: str, persistent_directory: str | None) -> None:
        """Move the staged directory into custom_components, keeping a backup.

        If anything fails after the old directory was moved away, it is put
        back, so a failed update never leaves a broken integration behind.
        """
        target = self.target_path(domain)
        self._custom_components.mkdir(parents=True, exist_ok=True)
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

    def _backup_path(self, domain: str) -> Path:
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f")
        return self._work_dir / BACKUP_DIRECTORY / f"{domain}-{stamp}"

    def _prune_backups(self, domain: str, keep: Path) -> None:
        """Keep only the newest backup of a domain."""
        for path in (self._work_dir / BACKUP_DIRECTORY).glob(f"{domain}-*"):
            if path != keep and path.name.rsplit("-", 1)[0] == domain:
                shutil.rmtree(path, ignore_errors=True)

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
        self._ask_for_restart(domain, domain)
        _LOGGER.info("Removed %s; restart Home Assistant to unload it", domain)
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
