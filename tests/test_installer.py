"""Installer: install, update, removal, safety checks and rollback."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from custom_components.gitea_marketplace.const import DOMAIN, REF_TYPE_BRANCH, REF_TYPE_RELEASE
from custom_components.gitea_marketplace.installer import (
    ExistingInstallationError,
    IncompatibleError,
    InstallError,
    Installer,
    NotManagedError,
    UnsafeArchiveError,
    restart_issue_id,
)
from custom_components.gitea_marketplace.models import AvailableRef, Repository
from custom_components.gitea_marketplace.repository import RepositoryScanner
from custom_components.gitea_marketplace.storage import InstalledStore

from .fake_gitea import INSTANCE, FakeGitea, FakeRepo, integration_files, make_zip, manifest

V1 = AvailableRef("v1.0.0", REF_TYPE_RELEASE, "1.0.0")
V2 = AvailableRef("v2.0.0", REF_TYPE_RELEASE, "2.0.0")


@pytest.fixture
async def installer(hass: HomeAssistant, config_dir: str) -> Installer:
    store = InstalledStore(hass)
    await store.async_load()
    return Installer(hass, store)


@pytest.fixture
def gitea() -> FakeGitea:
    return FakeGitea()


def example_repo(gitea: FakeGitea, name: str = "example", domain: str = "example") -> FakeRepo:
    repo = gitea.add(FakeRepo("owner", name))
    repo.set_branch("main", integration_files(domain, "2.1.0-dev"), "a" * 40)
    repo.add_release("v1.0.0", integration_files(domain, "1.0.0"))
    v2 = integration_files(domain, "2.0.0")
    v2[f"custom_components/{domain}/new_platform.py"] = b"# new in 2.0.0\n"
    repo.add_release("v2.0.0", v2)
    return repo


async def scan(gitea: FakeGitea, repo: FakeRepo) -> Repository:
    result = await RepositoryScanner(gitea, INSTANCE, "entry").async_scan(repo.as_json(), False)  # type: ignore[arg-type]
    assert result is not None
    return result


def target(config_dir: str, domain: str = "example") -> Path:
    return Path(config_dir) / "custom_components" / domain


async def test_successful_installation(
    hass: HomeAssistant, installer: Installer, gitea: FakeGitea, config_dir: str
) -> None:
    repo = example_repo(gitea)
    progress: list[int] = []

    record = await installer.async_install(gitea, await scan(gitea, repo), "example", V1, progress=progress.append)

    installed = target(config_dir)
    assert json.loads((installed / "manifest.json").read_text())["version"] == "1.0.0"
    assert (installed / "__init__.py").is_file()
    assert record.installed_version == "1.0.0"
    assert record.installed_ref == "v1.0.0"
    assert record.repository == "owner/example"
    assert record.source == DOMAIN
    assert installer._store.get("example") == record
    assert progress[-1] == 100
    # A restart is requested; nothing is reloaded.
    assert ir.async_get(hass).async_get_issue(DOMAIN, restart_issue_id("example")) is not None
    # Staging is cleaned up.
    assert not any((Path(config_dir) / ".gitea_marketplace" / "staging").iterdir())


async def test_successful_update_keeps_a_backup(
    installer: Installer, gitea: FakeGitea, config_dir: str
) -> None:
    repo = example_repo(gitea)
    repository = await scan(gitea, repo)
    await installer.async_install(gitea, repository, "example", V1)

    record = await installer.async_install(gitea, repository, "example", V2)

    assert record.installed_version == "2.0.0"
    assert (target(config_dir) / "new_platform.py").is_file()
    backups = list((Path(config_dir) / ".gitea_marketplace" / "backups").iterdir())
    assert len(backups) == 1
    assert json.loads((backups[0] / "manifest.json").read_text())["version"] == "1.0.0"


async def test_persistent_directory_survives_updates(
    installer: Installer, gitea: FakeGitea, config_dir: str
) -> None:
    repo = example_repo(gitea)
    for ref in ("v1.0.0", "v2.0.0"):
        repo.files[ref]["hacs.json"] = b'{"persistent_directory": "userfiles"}'
    repository = await scan(gitea, repo)
    await installer.async_install(gitea, repository, "example", V1)
    (target(config_dir) / "userfiles").mkdir()
    (target(config_dir) / "userfiles" / "settings.yaml").write_text("keep: me")

    await installer.async_install(gitea, repository, "example", V2)

    assert (target(config_dir) / "userfiles" / "settings.yaml").read_text() == "keep: me"


async def test_successful_removal(
    hass: HomeAssistant, installer: Installer, gitea: FakeGitea, config_dir: str
) -> None:
    repo = example_repo(gitea)
    await installer.async_install(gitea, await scan(gitea, repo), "example", V1)

    await installer.async_uninstall("example")

    assert not target(config_dir).exists()
    assert installer._store.get("example") is None


async def test_removal_refuses_unmanaged_integrations(installer: Installer, config_dir: str) -> None:
    manual = target(config_dir, "handmade")
    manual.mkdir(parents=True)
    (manual / "manifest.json").write_bytes(manifest("handmade"))

    with pytest.raises(NotManagedError):
        await installer.async_uninstall("handmade")
    assert manual.exists()


async def test_invalid_archive(installer: Installer, gitea: FakeGitea, config_dir: str) -> None:
    repo = example_repo(gitea)
    repo.archive_override["v1.0.0"] = b"this is not a zip"

    with pytest.raises(UnsafeArchiveError):
        await installer.async_install(gitea, await scan(gitea, repo), "example", V1)
    assert not target(config_dir).exists()


async def test_missing_manifest(installer: Installer, gitea: FakeGitea, config_dir: str) -> None:
    repo = example_repo(gitea)
    files = integration_files("example")
    del files["custom_components/example/manifest.json"]
    repo.archive_override["v1.0.0"] = make_zip(files, top="example")

    with pytest.raises(InstallError, match="Unexpected archive structure"):
        await installer.async_install(gitea, await scan(gitea, repo), "example", V1)
    assert not target(config_dir).exists()


async def test_manifest_with_other_domain(installer: Installer, gitea: FakeGitea, config_dir: str) -> None:
    repo = example_repo(gitea)
    files = integration_files("example")
    files["custom_components/example/manifest.json"] = manifest("unrelated")
    repo.archive_override["v1.0.0"] = make_zip(files, top="example")

    with pytest.raises(InstallError, match="does not match"):
        await installer.async_install(gitea, await scan(gitea, repo), "example", V1)
    assert not target(config_dir).exists()


async def test_missing_init_is_not_a_package(installer: Installer, gitea: FakeGitea, config_dir: str) -> None:
    repo = example_repo(gitea)
    files = integration_files("example")
    del files["custom_components/example/__init__.py"]
    repo.archive_override["v1.0.0"] = make_zip(files, top="example")

    with pytest.raises(InstallError, match="__init__.py"):
        await installer.async_install(gitea, await scan(gitea, repo), "example", V1)


async def test_invalid_integration_domain(installer: Installer, gitea: FakeGitea) -> None:
    repo = example_repo(gitea)
    with pytest.raises(InstallError, match="Invalid integration domain"):
        await installer.async_install(gitea, await scan(gitea, repo), "../evil", V1)


@pytest.mark.parametrize(
    "evil_name",
    [
        "example/custom_components/example/../../../../escaped.py",
        "/etc/escaped.py",
        "example\\..\\escaped.py",
    ],
)
async def test_path_traversal_is_refused(
    installer: Installer, gitea: FakeGitea, config_dir: str, evil_name: str
) -> None:
    repo = example_repo(gitea)
    files = {f"example/{path}": content for path, content in integration_files("example").items()}
    files[evil_name] = b"owned"
    repo.archive_override["v1.0.0"] = make_zip(files)

    with pytest.raises(UnsafeArchiveError):
        await installer.async_install(gitea, await scan(gitea, repo), "example", V1)
    assert not (Path(config_dir) / "escaped.py").exists()
    assert not target(config_dir).exists()


async def test_links_are_refused(installer: Installer, gitea: FakeGitea, config_dir: str) -> None:
    repo = example_repo(gitea)
    repo.archive_override["v1.0.0"] = make_zip(
        integration_files("example"),
        top="example",
        symlinks={"custom_components/example/secrets.yaml": "../../secrets.yaml"},
    )
    with pytest.raises(UnsafeArchiveError, match="Links"):
        await installer.async_install(gitea, await scan(gitea, repo), "example", V1)


async def test_existing_unmanaged_integration_is_protected(
    installer: Installer, gitea: FakeGitea, config_dir: str
) -> None:
    manual = target(config_dir)
    manual.mkdir(parents=True)
    (manual / "manifest.json").write_bytes(manifest("example", "0.0.1"))
    repository = await scan(gitea, example_repo(gitea))

    with pytest.raises(ExistingInstallationError):
        await installer.async_install(gitea, repository, "example", V1)
    assert json.loads((manual / "manifest.json").read_text())["version"] == "0.0.1"

    # With explicit confirmation it is replaced and managed from now on.
    record = await installer.async_install(gitea, repository, "example", V1, overwrite_existing=True)
    assert record.installed_version == "1.0.0"


async def test_unrelated_repository_cannot_take_over(
    installer: Installer, gitea: FakeGitea, config_dir: str
) -> None:
    first = await scan(gitea, example_repo(gitea, name="example"))
    impostor = await scan(gitea, example_repo(gitea, name="impostor", domain="example"))
    await installer.async_install(gitea, first, "example", V1)

    with pytest.raises(ExistingInstallationError, match="installed from owner/example"):
        await installer.async_install(gitea, impostor, "example", V2)
    assert installer._store.get("example").repository == "owner/example"


async def test_failed_update_rolls_back(
    installer: Installer, gitea: FakeGitea, config_dir: str
) -> None:
    repository = await scan(gitea, example_repo(gitea))
    await installer.async_install(gitea, repository, "example", V1)

    from custom_components.gitea_marketplace import installer as installer_module

    real_move = installer_module._move
    calls = 0

    def failing_move(source: Path, destination: Path) -> None:
        nonlocal calls
        calls += 1
        if calls == 2:  # the move of the new version into place
            raise OSError("disk full")
        real_move(source, destination)

    with patch.object(installer_module, "_move", side_effect=failing_move), pytest.raises(OSError):
        await installer.async_install(gitea, repository, "example", V2)

    assert json.loads((target(config_dir) / "manifest.json").read_text())["version"] == "1.0.0"
    assert installer._store.get("example").installed_version == "1.0.0"


async def test_multiple_integrations_in_one_repository(
    installer: Installer, gitea: FakeGitea, config_dir: str
) -> None:
    repo = gitea.add(FakeRepo("owner", "bundle"))
    files = {**integration_files("integration_one"), **integration_files("integration_two")}
    repo.set_branch("main", files, "a" * 40)
    repository = await scan(gitea, repo)
    branch = AvailableRef("main", REF_TYPE_BRANCH, "main@aaaaaaa")

    await installer.async_install(gitea, repository, "integration_one", branch, commit="a" * 40)
    await installer.async_install(gitea, repository, "integration_two", branch, commit="a" * 40)

    assert (target(config_dir, "integration_one") / "manifest.json").is_file()
    assert (target(config_dir, "integration_two") / "manifest.json").is_file()
    # Only each integration's own directory is installed.
    assert not (target(config_dir, "integration_one") / "custom_components").exists()
    assert installer._store.get("integration_one").is_development


async def test_zip_release_asset(installer: Installer, gitea: FakeGitea, config_dir: str) -> None:
    repo = example_repo(gitea)
    repo.files["v1.0.0"]["hacs.json"] = b'{"zip_release": true, "filename": "example.zip"}'
    flat = {path.split("/", 2)[2]: content for path, content in integration_files("example", "1.0.0").items()}
    repo.assets[("v1.0.0", "example.zip")] = make_zip(flat)

    await installer.async_install(gitea, await scan(gitea, repo), "example", V1)

    assert ("download_release_asset", ("owner", "example", "v1.0.0", "example.zip")) in gitea.calls
    assert (target(config_dir) / "manifest.json").is_file()


async def test_content_in_root(installer: Installer, gitea: FakeGitea, config_dir: str) -> None:
    repo = gitea.add(FakeRepo("owner", "rooted"))
    files = {**integration_files("rooted", root=""), "hacs.json": b'{"content_in_root": true}'}
    repo.add_release("1.0.0", files)
    repo.set_branch("main", files, "a" * 40)

    await installer.async_install(
        gitea, await scan(gitea, repo), "rooted", AvailableRef("1.0.0", REF_TYPE_RELEASE, "1.0.0")
    )

    assert (target(config_dir, "rooted") / "manifest.json").is_file()


async def test_home_assistant_too_old(installer: Installer, gitea: FakeGitea, config_dir: str) -> None:
    repo = example_repo(gitea)
    repo.files["v1.0.0"]["hacs.json"] = b'{"homeassistant": "2099.1.0"}'

    with pytest.raises(IncompatibleError, match="2099.1.0"):
        await installer.async_install(gitea, await scan(gitea, repo), "example", V1)
    assert not target(config_dir).exists()


async def test_downloaded_code_is_never_imported(
    installer: Installer, gitea: FakeGitea, config_dir: str
) -> None:
    repo = example_repo(gitea)
    files = integration_files("example")
    files["custom_components/example/__init__.py"] = b"raise SystemExit('executed')\n"
    repo.archive_override["v1.0.0"] = make_zip(files, top="example")

    await installer.async_install(gitea, await scan(gitea, repo), "example", V1)

    assert (target(config_dir) / "__init__.py").read_bytes().startswith(b"raise SystemExit")
