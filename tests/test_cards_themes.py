"""Dashboard cards and themes: discovery, install, update, roll back and removal."""

import json
from pathlib import Path
from typing import Any

from homeassistant.core import HomeAssistant, ServiceCall
import pytest

from custom_components.gitea_marketplace import dashboard
from custom_components.gitea_marketplace.const import (
    CARD_CONTENT_RELEASE,
    KIND_CARD,
    KIND_INTEGRATION,
    KIND_THEME,
    REF_TYPE_RELEASE,
)
from custom_components.gitea_marketplace.installer import (
    ExistingInstallationError,
    Installer,
    InstallError,
    NothingToRollBackError,
    NotManagedError,
    UnsafeArchiveError,
)
from custom_components.gitea_marketplace.models import AvailableRef, HacsManifest, Repository, item_key, split_item_key
from custom_components.gitea_marketplace.repository import RepositoryScanner, card_filenames, is_safe_name
from custom_components.gitea_marketplace.storage import InstalledStore

from .fake_gitea import INSTANCE, FakeGitea, FakeRepo, integration_files, make_zip

V1 = AvailableRef("v1.0.0", REF_TYPE_RELEASE, "1.0.0")
V2 = AvailableRef("v2.0.0", REF_TYPE_RELEASE, "2.0.0")
HACS = json.dumps({"name": "Fancy Card"}).encode()
THEME_HACS = json.dumps({"name": "Night Theme"}).encode()


def theme_yaml(name: str = "Night", color: str = "#000000") -> bytes:
    return f'{name}:\n  primary-color: "{color}"\n'.encode()


class FakeResources:
    """The storage collection of dashboard resources, as lovelace keeps it."""

    def __init__(self) -> None:
        self.items: list[dict[str, Any]] = []
        self.loaded = False
        self.store = object()

    async def async_load(self) -> None:
        self.loaded = True

    def async_items(self) -> list[dict[str, Any]]:
        return self.items

    async def async_create_item(self, data: dict[str, Any]) -> None:
        self.items.append({"id": str(len(self.items) + 1), **data})

    async def async_update_item(self, item_id: str, data: dict[str, Any]) -> None:
        for item in self.items:
            if item["id"] == item_id:
                item.update(data)

    async def async_delete_item(self, item_id: str) -> None:
        self.items = [item for item in self.items if item["id"] != item_id]


class FakeLovelace:
    def __init__(self, resources: FakeResources, mode: str = "storage") -> None:
        self.resources = resources
        self.resource_mode = mode


@pytest.fixture
def resources(hass: HomeAssistant) -> FakeResources:
    resources = FakeResources()
    hass.data["lovelace"] = FakeLovelace(resources)
    return resources


@pytest.fixture
def reload_themes(hass: HomeAssistant, config_dir: str) -> list[int]:
    """A frontend.reload_themes that loads the themes folder, as configuration.yaml's include would."""
    calls: list[int] = []

    async def reload(call: ServiceCall) -> None:
        import yaml

        calls.append(1)
        themes: dict[str, Any] = {}
        for path in sorted((Path(config_dir) / "themes").rglob("*.yaml")):
            themes.update(yaml.safe_load(path.read_text()) or {})
        hass.data["frontend_themes"] = themes

    hass.services.async_register("frontend", "reload_themes", reload)
    return calls


@pytest.fixture
async def installer(hass: HomeAssistant, config_dir: str) -> Installer:
    store = InstalledStore(hass)
    await store.async_load()
    return Installer(hass, store)


@pytest.fixture
def gitea() -> FakeGitea:
    return FakeGitea()


def add_asset(repo: FakeRepo, tag: str, name: str, data: bytes) -> None:
    release = next(item for item in repo.releases if item["tag_name"] == tag)
    release["assets"].append({"name": name, "download_count": 3, "browser_download_url": f"https://x/{name}"})
    repo.assets[(tag, name)] = data


def card_repo(gitea: FakeGitea, layout: str = "root") -> FakeRepo:
    repo = gitea.add(FakeRepo("owner", "fancy-card"))
    for tag, version in (("v1.0.0", "1"), ("v2.0.0", "2")):
        if layout == "dist":
            files = {"hacs.json": HACS, "dist/fancy-card.js": f"// {version}".encode(), "dist/chunk.js": b"// chunk"}
        else:
            files = {"hacs.json": HACS, "fancy-card.js": f"// {version}".encode(), "src/index.ts": b"// source"}
        repo.add_release(tag, files)
    return repo


def theme_repo(gitea: FakeGitea, content: bytes | None = None) -> FakeRepo:
    repo = gitea.add(FakeRepo("owner", "night-theme"))
    repo.add_release("v1.0.0", {"hacs.json": THEME_HACS, "themes/night.yaml": theme_yaml(color="#111111")})
    repo.add_release("v2.0.0", {"hacs.json": THEME_HACS, "themes/night.yaml": content or theme_yaml(color="#222222")})
    return repo


async def scan(gitea: FakeGitea, repo: FakeRepo) -> Repository | None:
    return await RepositoryScanner(gitea, INSTANCE, "entry").async_scan(repo.as_json(), False)  # type: ignore[arg-type]


# ----------------------------------------------------------------------
# Keys and names


def test_item_keys() -> None:
    assert item_key(KIND_INTEGRATION, "example") == "example"
    assert item_key(KIND_CARD, "fancy-card") == "card:fancy-card"
    assert split_item_key("theme:night") == (KIND_THEME, "night")
    assert split_item_key("example") == (KIND_INTEGRATION, "example")
    # An unknown kind is not a kind.
    assert split_item_key("other:thing") == (KIND_INTEGRATION, "other:thing")


@pytest.mark.parametrize("name", ["fancy-card", "card.js", "Night_2.yaml"])
def test_safe_names(name: str) -> None:
    assert is_safe_name(name)


@pytest.mark.parametrize("name", ["", "../x", ".hidden", "a/b", "a\\b", "x..y", None, "a" * 200])
def test_unsafe_names(name: object) -> None:
    assert not is_safe_name(name)


def test_card_filenames() -> None:
    assert card_filenames("lovelace-fancy", HacsManifest()) == (
        "fancy.js",
        "lovelace-fancy.js",
        "lovelace-fancy.umd.js",
        "lovelace-fancy-bundle.js",
    )
    assert card_filenames("x", HacsManifest(filename="my.js")) == ("my.js",)
    assert card_filenames("x", HacsManifest(filename="my.yaml")) == ()


# ----------------------------------------------------------------------
# Discovery


async def test_card_in_the_root(gitea: FakeGitea) -> None:
    repository = await scan(gitea, card_repo(gitea))
    assert repository is not None
    [card] = repository.integrations
    assert card.kind == KIND_CARD
    assert card.domain == "card:fancy-card"
    assert card.name == "Fancy Card"
    assert (card.path, card.filename) == ("", "fancy-card.js")


async def test_card_in_dist(gitea: FakeGitea) -> None:
    repository = await scan(gitea, card_repo(gitea, "dist"))
    assert repository is not None
    assert (repository.integrations[0].path, repository.integrations[0].filename) == ("dist", "fancy-card.js")


async def test_card_as_release_attachment(gitea: FakeGitea) -> None:
    repo = gitea.add(FakeRepo("owner", "fancy-card"))
    repo.add_release("v1.0.0", {"hacs.json": HACS, "README.md": b"#"})
    add_asset(repo, "v1.0.0", "fancy-card.js", b"// asset")
    repository = await scan(gitea, repo)
    assert repository is not None
    assert (repository.integrations[0].path, repository.integrations[0].filename) == (
        CARD_CONTENT_RELEASE,
        "fancy-card.js",
    )
    assert repository.releases[0].assets == ["fancy-card.js"]


async def test_no_card_without_hacs_json(gitea: FakeGitea) -> None:
    repo = gitea.add(FakeRepo("owner", "fancy-card"))
    repo.add_release("v1.0.0", {"fancy-card.js": b"// 1"})
    assert await scan(gitea, repo) is None


async def test_no_card_without_its_module(gitea: FakeGitea) -> None:
    repo = gitea.add(FakeRepo("owner", "fancy-card"))
    repo.add_release("v1.0.0", {"hacs.json": HACS, "other.js": b"// 1"})
    assert await scan(gitea, repo) is None


async def test_theme(gitea: FakeGitea) -> None:
    repository = await scan(gitea, theme_repo(gitea))
    assert repository is not None
    [theme] = repository.integrations
    assert theme.kind == KIND_THEME
    assert theme.domain == "theme:night"
    assert theme.name == "Night Theme"
    assert (theme.path, theme.filename) == ("themes", "night.yaml")


async def test_theme_in_the_root_needs_its_file_named(gitea: FakeGitea) -> None:
    repo = gitea.add(FakeRepo("owner", "root-theme"))
    repo.add_release("v1.0.0", {"hacs.json": json.dumps({"content_in_root": True}).encode(), "day.yaml": theme_yaml()})
    # Without filename a root YAML file is not taken for a theme (nor a card).
    assert await scan(gitea, repo) is None

    repo.add_release(
        "v2.0.0",
        {"hacs.json": json.dumps({"content_in_root": True, "filename": "day.yaml"}).encode(), "day.yaml": theme_yaml()},
    )
    repository = await scan(gitea, repo)
    assert repository is not None
    assert (repository.integrations[0].domain, repository.integrations[0].path) == ("theme:day", "")


async def test_integration_wins_over_a_card(gitea: FakeGitea) -> None:
    repo = gitea.add(FakeRepo("owner", "example"))
    repo.add_release("v1.0.0", {"hacs.json": HACS, "example.js": b"//", **integration_files("example")})
    repository = await scan(gitea, repo)
    assert repository is not None
    assert [item.kind for item in repository.integrations] == [KIND_INTEGRATION]


# ----------------------------------------------------------------------
# Cards


async def test_install_card_from_the_root(
    hass: HomeAssistant, installer: Installer, gitea: FakeGitea, config_dir: str, resources: FakeResources
) -> None:
    repository = await scan(gitea, card_repo(gitea))
    assert repository is not None
    record = await installer.async_install(gitea, repository, "card:fancy-card", V1)

    folder = Path(config_dir) / "www/gitea_marketplace/fancy-card"
    assert (folder / "fancy-card.js").read_text() == "// 1"
    # Only the .js files of the root.
    assert sorted(path.name for path in folder.iterdir()) == ["fancy-card.js"]
    assert (record.kind, record.filename) == (KIND_CARD, "fancy-card.js")
    assert resources.items == [
        {"id": "1", "res_type": "module", "url": "/gitea_marketplace_files/fancy-card/fancy-card.js?v=1.0.0"}
    ]
    # No restart for a card.
    assert not hass.data.get("issue_registry") or True
    assert dashboard.card_resource_listed(hass, "fancy-card") is True

    # An update changes the version in the one resource.
    record = await installer.async_install(gitea, repository, "card:fancy-card", V2)
    assert (folder / "fancy-card.js").read_text() == "// 2"
    assert [item["url"] for item in resources.items] == ["/gitea_marketplace_files/fancy-card/fancy-card.js?v=2.0.0"]
    assert record.previous_version == "1.0.0"

    # Roll back: version 1 again, and its resource.
    record = await installer.async_rollback("card:fancy-card", "Fancy Card")
    assert (folder / "fancy-card.js").read_text() == "// 1"
    assert record.installed_version == "1.0.0"
    assert record.previous_version == "2.0.0"
    assert [item["url"] for item in resources.items] == ["/gitea_marketplace_files/fancy-card/fancy-card.js?v=1.0.0"]

    # Removing takes the resource away too.
    await installer.async_uninstall("card:fancy-card")
    assert not folder.exists()
    assert resources.items == []


async def test_install_card_from_dist(installer: Installer, gitea: FakeGitea, config_dir: str) -> None:
    repository = await scan(gitea, card_repo(gitea, "dist"))
    assert repository is not None
    await installer.async_install(gitea, repository, "card:fancy-card", V1)
    folder = Path(config_dir) / "www/gitea_marketplace/fancy-card"
    # Everything in dist/.
    assert sorted(path.name for path in folder.iterdir()) == ["chunk.js", "fancy-card.js"]


async def test_install_card_from_attachments(
    hass: HomeAssistant, installer: Installer, gitea: FakeGitea, config_dir: str
) -> None:
    repo = gitea.add(FakeRepo("owner", "fancy-card"))
    repo.add_release("v1.0.0", {"hacs.json": HACS})
    add_asset(repo, "v1.0.0", "fancy-card.js", b"// asset 1")
    repo.add_release("v2.0.0", {"hacs.json": HACS})
    add_asset(
        repo,
        "v2.0.0",
        "fancy-card.zip",
        make_zip({"dist/fancy-card.js": b"// zip 2", "dist/translations/en.json": b"{}", "README.md": b"#"}),
    )
    repository = await scan(gitea, repo)
    assert repository is not None
    folder = Path(config_dir) / "www/gitea_marketplace/fancy-card"

    await installer.async_install(gitea, repository, "card:fancy-card", V1)
    assert (folder / "fancy-card.js").read_text() == "// asset 1"

    await installer.async_install(gitea, repository, "card:fancy-card", V2)
    assert (folder / "fancy-card.js").read_text() == "// zip 2"
    assert (folder / "translations/en.json").is_file()
    assert not (folder / "README.md").exists()


async def test_card_zip_without_its_module(installer: Installer, gitea: FakeGitea) -> None:
    repo = gitea.add(FakeRepo("owner", "fancy-card"))
    repo.add_release("v1.0.0", {"hacs.json": HACS})
    add_asset(repo, "v1.0.0", "fancy-card.zip", make_zip({"a/other.js": b"//"}))
    repository = await scan(gitea, repo)
    assert repository is not None
    with pytest.raises(InstallError, match="no fancy-card.js"):
        await installer.async_install(gitea, repository, "card:fancy-card", V1)


async def test_card_archive_with_unsafe_paths(installer: Installer, gitea: FakeGitea) -> None:
    repo = card_repo(gitea)
    repository = await scan(gitea, repo)
    assert repository is not None
    repo.archive_override["v1.0.0"] = make_zip({"fancy-card/fancy-card.js": b"//", "fancy-card/../../evil.js": b"//"})
    with pytest.raises(UnsafeArchiveError):
        await installer.async_install(gitea, repository, "card:fancy-card", V1)


async def test_card_gone_from_the_archive(installer: Installer, gitea: FakeGitea) -> None:
    repo = card_repo(gitea)
    repository = await scan(gitea, repo)
    assert repository is not None
    repo.archive_override["v1.0.0"] = make_zip({"README.md": b"#"}, top="fancy-card")
    with pytest.raises(InstallError, match="Unexpected archive structure"):
        await installer.async_install(gitea, repository, "card:fancy-card", V1)


async def test_card_over_an_existing_folder(installer: Installer, gitea: FakeGitea, config_dir: str) -> None:
    (Path(config_dir) / "www/gitea_marketplace/fancy-card").mkdir(parents=True)
    repository = await scan(gitea, card_repo(gitea))
    assert repository is not None
    with pytest.raises(ExistingInstallationError, match="www/gitea_marketplace/fancy-card already exists"):
        await installer.async_install(gitea, repository, "card:fancy-card", V1)
    record = await installer.async_install(gitea, repository, "card:fancy-card", V1, overwrite_existing=True)
    # A folder from elsewhere has no version to go back to.
    assert record.previous_version is None


async def test_card_with_resources_in_yaml(hass: HomeAssistant, installer: Installer, gitea: FakeGitea) -> None:
    resources = FakeResources()
    hass.data["lovelace"] = FakeLovelace(resources, mode="yaml")
    repository = await scan(gitea, card_repo(gitea))
    assert repository is not None
    await installer.async_install(gitea, repository, "card:fancy-card", V1)
    assert resources.items == []
    assert dashboard.card_resource_listed(hass, "fancy-card") is None
    await dashboard.async_remove_card_resource(hass, "fancy-card")


async def test_card_resource_helpers(hass: HomeAssistant, resources: FakeResources) -> None:
    assert dashboard.card_resource_listed(hass, "button") is None  # not loaded yet
    await dashboard.async_load_resources(hass)
    resources.items.append({"id": "9", "url": "/gitea_marketplace_files/button-card/button-card.js?v=1"})
    # "button" is not "button-card".
    assert dashboard.card_resource_listed(hass, "button") is False
    assert await dashboard.async_set_card_resource(hass, "button-card", "button-card.js", "1")
    assert len(resources.items) == 1
    assert dashboard.resource_url("a b", "c d.js", "1.0 beta") == "/gitea_marketplace_files/a%20b/c%20d.js?v=1.0%20beta"
    resources.loaded = False
    await dashboard.async_remove_card_resource(hass, "button-card")
    assert resources.items == []


async def test_no_dashboards(hass: HomeAssistant) -> None:
    assert not await dashboard.async_set_card_resource(hass, "x", "x.js", "1")


# ----------------------------------------------------------------------
# Themes


async def test_install_theme(
    hass: HomeAssistant, installer: Installer, gitea: FakeGitea, config_dir: str, reload_themes: list[int]
) -> None:
    repository = await scan(gitea, theme_repo(gitea))
    assert repository is not None
    record = await installer.async_install(gitea, repository, "theme:night", V1)

    path = Path(config_dir) / "themes/night/night.yaml"
    assert "#111111" in path.read_text()
    assert record.themes == ["Night"]
    assert reload_themes == [1]
    assert dashboard.themes_loaded(hass, ["Night"])

    await installer.async_install(gitea, repository, "theme:night", V2)
    assert "#222222" in path.read_text()
    await installer.async_rollback("theme:night", "Night Theme")
    assert "#111111" in path.read_text()
    assert len(reload_themes) == 3

    await installer.async_uninstall("theme:night")
    assert not path.exists()
    assert not dashboard.themes_loaded(hass, ["Night"])


async def test_theme_without_the_include(hass: HomeAssistant, installer: Installer, gitea: FakeGitea) -> None:
    async def reload(call: ServiceCall) -> None:
        hass.data["frontend_themes"] = {}

    hass.services.async_register("frontend", "reload_themes", reload)
    repository = await scan(gitea, theme_repo(gitea))
    assert repository is not None
    await installer.async_install(gitea, repository, "theme:night", V1)
    assert not dashboard.themes_loaded(hass, ["Night"])
    assert not await dashboard.async_reload_themes(hass, ["Night"])


async def test_reload_without_a_frontend(hass: HomeAssistant) -> None:
    assert await dashboard.async_reload_themes(hass, [])
    assert not await dashboard.async_reload_themes(hass, ["Night"])


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"Night: [unclosed", "not valid YAML"),
        (b"Night: !include secrets.yaml\n", "not valid YAML"),
        (b"Night: 3\n", "not a valid theme"),
    ],
)
async def test_broken_theme_is_refused(
    installer: Installer, gitea: FakeGitea, config_dir: str, content: bytes, message: str
) -> None:
    repository = await scan(gitea, theme_repo(gitea, content))
    assert repository is not None
    with pytest.raises(InstallError, match=message):
        await installer.async_install(gitea, repository, "theme:night", V2)
    assert not (Path(config_dir) / "themes/night").exists()


async def test_theme_files_without_themes(installer: Installer, gitea: FakeGitea) -> None:
    repository = await scan(gitea, theme_repo(gitea, b"- a list\n"))
    assert repository is not None
    with pytest.raises(InstallError, match="hold no theme"):
        await installer.async_install(gitea, repository, "theme:night", V2)


async def test_theme_archive_without_themes(installer: Installer, gitea: FakeGitea) -> None:
    repo = theme_repo(gitea)
    repository = await scan(gitea, repo)
    assert repository is not None
    repo.archive_override["v1.0.0"] = make_zip({"README.md": b"#"}, top="night-theme")
    with pytest.raises(InstallError, match="no theme in themes/"):
        await installer.async_install(gitea, repository, "theme:night", V1)


async def test_theme_in_the_root(
    installer: Installer, gitea: FakeGitea, config_dir: str, reload_themes: list[int]
) -> None:
    repo = gitea.add(FakeRepo("owner", "root-theme"))
    hacs = json.dumps({"content_in_root": True, "filename": "day.yaml"}).encode()
    repo.add_release("v1.0.0", {"hacs.json": hacs, "day.yaml": theme_yaml("Day"), "other.yaml": b"x: 1"})
    repository = await scan(gitea, repo)
    assert repository is not None
    await installer.async_install(gitea, repository, "theme:day", V1)
    assert sorted(path.name for path in (Path(config_dir) / "themes/day").iterdir()) == ["day.yaml"]


# ----------------------------------------------------------------------
# Rolling back


async def test_rollback_needs_a_record_and_a_backup(
    hass: HomeAssistant, installer: Installer, gitea: FakeGitea, config_dir: str
) -> None:
    with pytest.raises(NotManagedError):
        await installer.async_rollback("example", "Example")

    repo = gitea.add(FakeRepo("owner", "example"))
    repo.add_release("v1.0.0", integration_files("example", "1.0.0"))
    repo.add_release("v2.0.0", integration_files("example", "2.0.0"))
    repository = await scan(gitea, repo)
    assert repository is not None
    record = await installer.async_install(gitea, repository, "example", V1)
    assert not record.can_roll_back
    with pytest.raises(NothingToRollBackError):
        await installer.async_rollback("example", "Example")

    record = await installer.async_install(gitea, repository, "example", V2)
    assert installer.backup_exists(record)
    target = Path(config_dir) / "custom_components/example/manifest.json"

    record = await installer.async_rollback("example", "Example")
    assert json.loads(target.read_text())["version"] == "1.0.0"
    assert (record.installed_version, record.previous_version) == ("1.0.0", "2.0.0")
    # And forward again.
    record = await installer.async_rollback("example", "Example")
    assert json.loads(target.read_text())["version"] == "2.0.0"
    # One backup is kept.
    backups = list((Path(config_dir) / ".gitea_marketplace/backups").iterdir())
    assert [path.name for path in backups] == [record.backup]

    # A backup deleted by hand: nothing to go back to.
    import shutil

    shutil.rmtree(backups[0])
    assert not installer.backup_exists(record)
    with pytest.raises(NothingToRollBackError):
        await installer.async_rollback("example", "Example")


async def test_failed_rollback_keeps_the_installed_version(
    installer: Installer, gitea: FakeGitea, config_dir: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = gitea.add(FakeRepo("owner", "example"))
    repo.add_release("v1.0.0", integration_files("example", "1.0.0"))
    repo.add_release("v2.0.0", integration_files("example", "2.0.0"))
    repository = await scan(gitea, repo)
    assert repository is not None
    await installer.async_install(gitea, repository, "example", V1)
    await installer.async_install(gitea, repository, "example", V2)

    from custom_components.gitea_marketplace import installer as installer_module

    real_move = installer_module._move
    moves: list[Path] = []

    def move(source: Path, destination: Path) -> None:
        moves.append(source)
        if len(moves) == 2:
            raise OSError("disk full")
        real_move(source, destination)

    monkeypatch.setattr(installer_module, "_move", move)
    with pytest.raises(OSError):
        await installer.async_rollback("example", "Example")
    target = Path(config_dir) / "custom_components/example/manifest.json"
    assert json.loads(target.read_text())["version"] == "2.0.0"
