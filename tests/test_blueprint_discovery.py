"""Blueprints that are not installed yet: finding them in the repositories and installing them."""

from http import HTTPStatus
from pathlib import Path
from unittest.mock import patch

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.util import yaml as yaml_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.gitea_marketplace.blueprints import (
    DISCOVERY_MAX_FILES,
    AvailableBlueprint,
    BlueprintCopy,
    BlueprintUpdateError,
    blueprint_content,
    blueprint_place,
    without_copies,
)
from custom_components.gitea_marketplace.const import (
    CONF_DISCOVERY,
    CONF_TOKEN,
    CONF_TRACK_BLUEPRINTS,
    CONF_URL,
    CONF_USERNAME,
    DOMAIN,
)

from .fake_gitea import BASE_URL, FakeGitea, FakeRepo, integration_files
from .test_blueprints import LISTING_URL, PNG, SOURCE_URL, blueprint_yaml, save_blueprint, start

LINK = f"{BASE_URL}/owner/blueprints/src/branch/main/blueprints"
FOLLOWED_URL = f"{LINK}/lights/lights.yaml"
MOTION_URL = f"{LINK}/motion/motion.yaml"


def script_yaml() -> str:
    return (
        "blueprint:\n"
        "  name: Notify\n"
        "  domain: script\n"
        "  input: {}\n"
        "sequence:\n"
        "  - action: persistent_notification.create\n"
        "    data:\n"
        "      message: hi\n"
    )


def motion_yaml(source_url: str = MOTION_URL) -> str:
    return blueprint_yaml("1.0.0", source_url=source_url).replace("Adaptive Lights", "Motion Lights")


@pytest.fixture(autouse=True)
def mock_http(aioclient_mock: AiohttpClientMocker) -> None:
    """Every web request is answered by a mock (set up before Home Assistant makes its session)."""


@pytest.fixture
def blueprints_dir(config_dir: str) -> str:
    # An existing folder keeps Home Assistant from copying in its examples.
    Path(config_dir, "blueprints", "automation").mkdir(parents=True)
    return config_dir


@pytest.fixture
def repo(gitea: FakeGitea) -> FakeRepo:
    """A Gitea repository of blueprints, one of them followed here."""
    repo = gitea.add(FakeRepo("owner", "blueprints"))
    repo.set_branch(
        "main",
        {
            "README.md": b"# Blueprints\n",
            "blueprints/lights/lights.yaml": blueprint_yaml("0.15.0", source_url=FOLLOWED_URL).encode(),
            "blueprints/motion/motion.yaml": motion_yaml().encode(),
            "blueprints/motion/motion.png": PNG,
            "blueprints/notify/notify.yaml": script_yaml().encode(),
            "blueprints/settings.yaml": b"not_a_blueprint: true\n",
            "blueprints/broken.yaml": b"blueprint: [unclosed\n",
            "blueprints/invalid.yaml": b"blueprint:\n  name: No domain\n",
            "blueprints/deep/a/b/hidden.yaml": motion_yaml(f"{LINK}/deep/a/b/hidden.yaml").encode(),
        },
        "b" * 40,
    )
    return repo


@pytest.fixture
def followed(blueprints_dir: str) -> Path:
    return save_blueprint(blueprints_dir, blueprint_yaml("0.15.0", source_url=FOLLOWED_URL))


async def blueprints_view(hass: HomeAssistant, hass_ws_client) -> dict:
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": f"{DOMAIN}/blueprints"})
    return (await client.receive_json())["result"]


async def test_finds_more_blueprints_on_gitea(
    hass: HomeAssistant, gitea: FakeGitea, repo: FakeRepo, followed: Path, hass_ws_client
) -> None:
    await start(hass)
    result = await blueprints_view(hass, hass_ws_client)

    assert [row["source_url"] for row in result["blueprints"]] == [FOLLOWED_URL]
    # Not the followed one, not the script (scripts are not set up), not what
    # isn't a valid blueprint and not what is deeper than two folders.
    [row] = result["available"]
    assert row == {
        "source_url": MOTION_URL,
        "name": "Motion Lights – Automatic Room Lighting",
        "domain": "automation",
        "repository": "owner/blueprints",
        "path": "blueprints/motion/motion.yaml",
        "target_path": "owner/motion.yaml",
        "source_owner": "owner",
        "source_site": "Gitea",
        "version": "1.0.0",
        "description": row["description"],
        "icon": row["icon"],
    }
    assert row["icon"].startswith("data:image/png;base64,")
    assert row["description"].startswith("**Version 1.0.0**")


async def test_scripts_are_offered_once_scripts_are_set_up(
    hass: HomeAssistant, gitea: FakeGitea, repo: FakeRepo, followed: Path, blueprints_dir: str, hass_ws_client
) -> None:
    # An existing folder keeps Home Assistant from copying in its examples.
    Path(blueprints_dir, "blueprints", "script").mkdir()
    assert await async_setup_component(hass, "script", {})
    await start(hass)
    result = await blueprints_view(hass, hass_ws_client)
    assert sorted(row["domain"] for row in result["available"]) == ["automation", "script"]


async def test_unchanged_files_are_read_once(
    hass: HomeAssistant, gitea: FakeGitea, repo: FakeRepo, followed: Path
) -> None:
    await start(hass)
    reads = [
        call
        for call in gitea.calls
        if call == ("get_file", ("owner", "blueprints", "blueprints/motion/motion.yaml", "main"))
    ]
    assert len(reads) == 1

    await hass.data[DOMAIN].blueprints.async_refresh()
    reads = [
        call
        for call in gitea.calls
        if call == ("get_file", ("owner", "blueprints", "blueprints/motion/motion.yaml", "main"))
    ]
    assert len(reads) == 1

    # A changed file is read again.
    repo.files["main"]["blueprints/motion/motion.yaml"] = motion_yaml().replace("1.0.0", "1.1.0").encode()
    await hass.data[DOMAIN].blueprints.async_refresh()
    assert hass.data[DOMAIN].blueprints.available[MOTION_URL].copy.version == "1.1.0"


async def test_an_unreadable_file_is_tried_again(
    hass: HomeAssistant, gitea: FakeGitea, repo: FakeRepo, followed: Path
) -> None:
    repo.files["main"]["blueprints/motion/motion.yaml"] = b"x" * (300 * 1024)
    await start(hass)
    assert hass.data[DOMAIN].blueprints.available == {}

    repo.files["main"]["blueprints/motion/motion.yaml"] = motion_yaml().encode()
    await hass.data[DOMAIN].blueprints.async_refresh()
    assert MOTION_URL in hass.data[DOMAIN].blueprints.available


async def test_a_repository_at_the_root_is_searched_only_there(
    hass: HomeAssistant, gitea: FakeGitea, blueprints_dir: str
) -> None:
    url = f"{BASE_URL}/owner/flat/src/branch/main/lights.yaml"
    other = f"{BASE_URL}/owner/flat/src/branch/main/motion.yaml"
    repo = gitea.add(FakeRepo("owner", "flat"))
    repo.set_branch(
        "main",
        {
            "lights.yaml": blueprint_yaml("0.15.0", source_url=url).encode(),
            "motion.yaml": motion_yaml(other).encode(),
            "more/elsewhere.yaml": motion_yaml(f"{BASE_URL}/owner/flat/src/branch/main/more/elsewhere.yaml").encode(),
        },
        "c" * 40,
    )
    save_blueprint(blueprints_dir, blueprint_yaml("0.15.0", source_url=url))
    await start(hass)
    assert list(hass.data[DOMAIN].blueprints.available) == [other]


async def test_no_more_than_the_limit_is_read(
    hass: HomeAssistant, gitea: FakeGitea, repo: FakeRepo, followed: Path
) -> None:
    for number in range(DISCOVERY_MAX_FILES + 5):
        repo.files["main"][f"blueprints/many/{number:03}.yaml"] = b"x: 1\n"
    await start(hass)
    reads = [call for call in gitea.calls if call[0] == "get_file" and call[1][2].endswith(".yaml")]
    assert len(reads) <= DISCOVERY_MAX_FILES + 1  # + the followed source


async def test_a_server_that_fails_offers_nothing(
    hass: HomeAssistant, gitea: FakeGitea, repo: FakeRepo, followed: Path
) -> None:
    await start(hass)
    assert MOTION_URL in hass.data[DOMAIN].blueprints.available

    from custom_components.gitea_marketplace.api import GiteaConnectionError

    gitea.fail_with = GiteaConnectionError("down")
    await hass.data[DOMAIN].blueprints.async_refresh()
    assert hass.data[DOMAIN].blueprints.available == {}


async def test_install_a_found_blueprint(
    hass: HomeAssistant, gitea: FakeGitea, repo: FakeRepo, followed: Path, blueprints_dir: str, hass_ws_client
) -> None:
    await start(hass)
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": f"{DOMAIN}/blueprint/install", "source_url": MOTION_URL, "confirm": True})
    response = await client.receive_json()
    assert response["success"], response
    result = response["result"]
    assert result["key"] == "automation/owner/motion.yaml"
    assert sorted(row["source_url"] for row in result["blueprints"]) == [FOLLOWED_URL, MOTION_URL]
    assert result["available"] == []

    saved = Path(blueprints_dir, "blueprints", "automation", "owner", "motion.yaml")
    assert "Motion Lights" in saved.read_text(encoding="utf-8")
    assert MOTION_URL in saved.read_text(encoding="utf-8")


async def test_install_needs_confirmation(
    hass: HomeAssistant, gitea: FakeGitea, repo: FakeRepo, followed: Path, hass_ws_client
) -> None:
    await start(hass)
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": f"{DOMAIN}/blueprint/install", "source_url": MOTION_URL})
    assert not (await client.receive_json())["success"]


async def test_install_refuses_what_is_not_offered(
    hass: HomeAssistant, gitea: FakeGitea, repo: FakeRepo, followed: Path, hass_ws_client
) -> None:
    await start(hass)
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": f"{DOMAIN}/blueprint/install", "source_url": SOURCE_URL, "confirm": True})
    response = await client.receive_json()
    assert response["error"]["code"] == "install_failed"
    assert "not offered" in response["error"]["message"]


async def test_install_never_replaces_a_file(
    hass: HomeAssistant, gitea: FakeGitea, repo: FakeRepo, followed: Path, blueprints_dir: str
) -> None:
    await start(hass)
    target = Path(blueprints_dir, "blueprints", "automation", "owner", "motion.yaml")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("# mine\n", encoding="utf-8")
    with pytest.raises(BlueprintUpdateError, match="already saved"):
        await hass.data[DOMAIN].blueprints.async_install_new(MOTION_URL)
    assert target.read_text(encoding="utf-8") == "# mine\n"


async def test_install_refuses_a_source_that_changed_kind(
    hass: HomeAssistant, gitea: FakeGitea, repo: FakeRepo, followed: Path
) -> None:
    await start(hass)
    repo.files["main"]["blueprints/motion/motion.yaml"] = script_yaml().encode()
    with pytest.raises(BlueprintUpdateError, match="now a script blueprint"):
        await hass.data[DOMAIN].blueprints.async_install_new(MOTION_URL)


async def test_install_while_blueprints_are_off(hass: HomeAssistant, gitea: FakeGitea, hass_ws_client) -> None:
    await start(hass, {CONF_TRACK_BLUEPRINTS: False})
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": f"{DOMAIN}/blueprint/install", "source_url": MOTION_URL, "confirm": True})
    response = await client.receive_json()
    assert response["error"]["code"] == "not_found"
    await client.send_json({"id": 2, "type": f"{DOMAIN}/blueprints"})
    assert (await client.receive_json())["result"] == {"enabled": False, "blueprints": [], "available": []}


# ----------------------------------------------------------------------
# Public GitHub links: read through GitHub's API, without a token
# ----------------------------------------------------------------------

GITHUB_BASE = "https://github.com/soullink9/HA-Marketplace-Blueprints/blob/main"
GITHUB_API = "https://api.github.com/repos/soullink9/HA-Marketplace-Blueprints/contents"
RAW_BASE = "https://raw.githubusercontent.com/soullink9/HA-Marketplace-Blueprints/main"


@pytest.fixture
def github(aioclient_mock: AiohttpClientMocker, blueprints_dir: str) -> AiohttpClientMocker:
    """The example repository on GitHub, with a second blueprint next to the followed one."""
    aioclient_mock.clear_requests()
    ref = {"ref": "main"}
    aioclient_mock.get(
        LISTING_URL,
        params=ref,
        json=[
            {"type": "dir", "path": "blueprints/lights", "sha": "d1"},
            {"type": "dir", "path": "blueprints/motion", "sha": "d2"},
            {"type": "file", "path": "blueprints/README.md", "sha": "f0"},
        ],
    )
    aioclient_mock.get(
        f"{GITHUB_API}/blueprints/lights",
        params=ref,
        json=[{"type": "file", "path": "blueprints/lights/lights.yaml", "sha": "f1"}],
    )
    aioclient_mock.get(
        f"{GITHUB_API}/blueprints/motion",
        params=ref,
        json=[{"type": "file", "path": "blueprints/motion/motion.yml", "sha": "f2"}],
    )
    aioclient_mock.get(
        f"{GITHUB_API}/blueprints/motion/motion.yml",
        params=ref,
        text=motion_yaml(f"{GITHUB_BASE}/blueprints/motion/motion.yml"),
    )
    for icon in ("lights/lights.png", "lights/icon.png", "motion/motion.png", "motion/icon.png"):
        aioclient_mock.get(f"{RAW_BASE}/blueprints/{icon}", status=HTTPStatus.NOT_FOUND)
    aioclient_mock.get(f"{RAW_BASE}/blueprints/lights/lights.yaml", text=blueprint_yaml("0.15.0"))
    save_blueprint(blueprints_dir, blueprint_yaml("0.15.0"))
    return aioclient_mock


async def test_finds_more_blueprints_on_public_github(
    hass: HomeAssistant, gitea: FakeGitea, github: AiohttpClientMocker, hass_ws_client
) -> None:
    await start(hass)
    [row] = (await blueprints_view(hass, hass_ws_client))["available"]
    assert row["source_url"] == f"{GITHUB_BASE}/blueprints/motion/motion.yml"
    assert (row["source_owner"], row["source_site"]) == ("soullink9", "GitHub")
    assert row["target_path"] == "soullink9/motion.yml"
    assert row["icon"] is None

    listing = [call for call in github.mock_calls if str(call[1]).startswith(GITHUB_API)]
    # No token is sent for a public repository.
    assert all("Authorization" not in (call[3] or {}) for call in listing)


async def test_a_github_listing_that_fails_is_skipped(
    hass: HomeAssistant, gitea: FakeGitea, github: AiohttpClientMocker
) -> None:
    github.clear_requests()
    github.get(LISTING_URL, params={"ref": "main"}, status=HTTPStatus.INTERNAL_SERVER_ERROR)
    github.get(f"{RAW_BASE}/blueprints/lights/lights.yaml", text=blueprint_yaml("0.15.0"))
    for icon in ("lights/lights.png", "lights/icon.png"):
        github.get(f"{RAW_BASE}/blueprints/{icon}", status=HTTPStatus.NOT_FOUND)
    await start(hass)
    assert hass.data[DOMAIN].blueprints.available == {}
    assert hass.data[DOMAIN].blueprints.data  # the followed one is still checked


# ----------------------------------------------------------------------
# Repositories nothing is followed from
# ----------------------------------------------------------------------


@pytest.fixture
async def script_domain(hass: HomeAssistant, blueprints_dir: str) -> None:
    Path(blueprints_dir, "blueprints", "script").mkdir()
    assert await async_setup_component(hass, "script", {})


def offered(hass: HomeAssistant) -> list[str]:
    return sorted(hass.data[DOMAIN].blueprints.available)


async def test_every_listed_repository_is_searched(
    hass: HomeAssistant, gitea: FakeGitea, repo: FakeRepo, script_domain: None, blueprints_dir: str
) -> None:
    """Nothing is installed yet, and still the blueprints of the account's repositories are offered."""
    other = gitea.add(FakeRepo("owner", "thermostat"))
    other.set_branch(
        "main",
        {
            **integration_files("thermostat"),
            "blueprints/automation/thermostat/heat.yaml": motion_yaml().replace("Motion", "Heat").encode(),
            # Neither hidden files nor other folders are searched.
            ".github/motion.yaml": motion_yaml().encode(),
            "examples/motion.yaml": motion_yaml().encode(),
        },
        "d" * 40,
    )
    await start(hass)
    assert offered(hass) == [
        f"{LINK}/lights/lights.yaml",
        MOTION_URL,
        f"{LINK}/notify/notify.yaml",
        f"{BASE_URL}/owner/thermostat/src/branch/main/blueprints/automation/thermostat/heat.yaml",
    ]


async def test_any_folder_of_a_blueprint_repository_is_searched(
    hass: HomeAssistant, gitea: FakeGitea, blueprints_dir: str
) -> None:
    repo = gitea.add(FakeRepo("owner", "My-Blueprints"))
    files = {
        "at-root.yaml": "Root Lights",
        "motion/motion.yaml": "Motion Lights",
        ".hidden/motion.yaml": "Hidden Lights",
    }
    repo.set_branch(
        "main",
        {path: blueprint_yaml().replace("Adaptive Lights", name).encode() for path, name in files.items()},
        "d" * 40,
    )
    await start(hass)
    base = f"{BASE_URL}/owner/My-Blueprints/src/branch/main"
    assert offered(hass) == [f"{base}/at-root.yaml", f"{base}/motion/motion.yaml"]


async def test_install_from_a_repository_nothing_is_followed_from(
    hass: HomeAssistant, gitea: FakeGitea, repo: FakeRepo, blueprints_dir: str
) -> None:
    await start(hass)
    tracked = await hass.data[DOMAIN].blueprints.async_install_new(MOTION_URL)
    assert tracked.source_url == MOTION_URL
    assert offered(hass) == [f"{LINK}/lights/lights.yaml"]


async def test_discovery_off_and_archived_repositories(
    hass: HomeAssistant, gitea: FakeGitea, repo: FakeRepo, blueprints_dir: str
) -> None:
    await start(hass, {CONF_DISCOVERY: False})
    assert offered(hass) == []
    repo.archived = True
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    hass.config_entries.async_update_entry(entry, options={**entry.options, CONF_DISCOVERY: True})
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert offered(hass) == []


async def test_a_repository_without_blueprints_is_left_alone_until_it_changes(
    hass: HomeAssistant, gitea: FakeGitea, blueprints_dir: str
) -> None:
    repo = gitea.add(FakeRepo("owner", "notes"))
    repo.set_branch("main", {"mkdocs.yml": b"site_name: Notes\n"}, "d" * 40)
    await start(hass)
    blueprints = hass.data[DOMAIN].blueprints
    gitea.calls.clear()
    await blueprints.async_refresh()
    assert [call for call in gitea.calls if call[0] in ("list_directory", "get_file")] == []

    repo.files["main"]["blueprints/motion.yaml"] = motion_yaml().encode()
    repo.updated_at = "2026-12-01T00:00:00Z"
    await hass.data[DOMAIN].async_check_for_updates()
    assert offered(hass) == [f"{BASE_URL}/owner/notes/src/branch/main/blueprints/motion.yaml"]


async def test_a_removed_blueprint_is_offered_again(hass: HomeAssistant, gitea: FakeGitea, blueprints_dir: str) -> None:
    """Also when it was installed from the repository's copy elsewhere, so none of its files was read."""
    repo = gitea.add(FakeRepo("owner", "single"))
    repo.set_branch("main", {"blueprints/motion.yaml": motion_yaml().encode()}, "d" * 40)
    repo.set_branch("beta", {"blueprints/motion.yaml": motion_yaml().encode()}, "e" * 40)
    base = f"{BASE_URL}/owner/single/src/branch"
    saved = save_blueprint(blueprints_dir, motion_yaml(f"{base}/beta/blueprints/motion.yaml"))
    await start(hass)
    assert offered(hass) == []

    saved.unlink()
    for domain_blueprints in hass.data["blueprint"].values():
        await domain_blueprints.async_reset_cache()
    await hass.data[DOMAIN].blueprints.async_refresh()
    assert offered(hass) == [f"{base}/main/blueprints/motion.yaml"]


async def test_a_blueprint_saved_by_hand_is_not_offered(
    hass: HomeAssistant, gitea: FakeGitea, repo: FakeRepo, blueprints_dir: str
) -> None:
    save_blueprint(blueprints_dir, motion_yaml().replace(f"  source_url: {MOTION_URL}\n", ""))
    await start(hass)
    assert offered(hass) == [f"{LINK}/lights/lights.yaml"]


async def test_a_link_that_would_not_lead_back_is_not_offered(
    hass: HomeAssistant, gitea: FakeGitea, blueprints_dir: str
) -> None:
    repo = gitea.add(FakeRepo("owner", "slashes", default_branch="release/next"))
    repo.set_branch("release/next", {"blueprints/motion.yaml": motion_yaml().encode()}, "d" * 40)
    await start(hass)
    assert offered(hass) == []


def found_blueprint(
    owner: str = "me", version: str = "1.0.0", action: str = "light.turn_on", on_github: bool = False
) -> AvailableBlueprint:
    data = yaml_util.parse_yaml(blueprint_yaml(version, source_url=None, action=action))
    site = "https://github.com" if on_github else BASE_URL
    path = "blueprints/lights.yaml"
    return AvailableBlueprint(
        f"{site}/{owner}/{path}", owner, "blueprints", path, BlueprintCopy(data), on_github=on_github
    )


def test_a_mirrored_blueprint_is_offered_once() -> None:
    gitea_copy, github_copy = found_blueprint(), found_blueprint(on_github=True)
    # The one on Gitea, unless the one on GitHub is newer.
    assert list(without_copies([github_copy, gitea_copy], set()).values()) == [gitea_copy]
    newer = found_blueprint(version="1.1.0", on_github=True)
    assert list(without_copies([newer, gitea_copy], set()).values()) == [newer]
    # The mirror belongs to another account, but has the same content.
    renamed = found_blueprint(owner="Mirror", on_github=True)
    assert list(without_copies([renamed, gitea_copy], set()).values()) == [gitea_copy]
    # Another account's own version of it is a blueprint of its own.
    changed = found_blueprint(owner="other", action="light.toggle")
    assert len(without_copies([changed, gitea_copy], set())) == 2


def test_a_mirror_of_an_installed_blueprint_is_not_offered() -> None:
    installed = {blueprint_place("Me", "Blueprints", "blueprints/lights.yaml")}
    assert without_copies([found_blueprint(version="2.0.0")], installed) == {}
    assert without_copies([found_blueprint(owner="mirror")], {blueprint_content(found_blueprint().copy)}) == {}


async def test_a_server_added_later_is_searched_and_forgotten_again(
    hass: HomeAssistant, gitea: FakeGitea, repo: FakeRepo, blueprints_dir: str
) -> None:
    second = FakeGitea("https://second.example.com")
    second.add(FakeRepo("me", "blueprints")).set_branch(
        "main", {"blueprints/heat.yaml": motion_yaml().replace("Motion", "Heat").encode()}, "f" * 40
    )
    await start(hass)
    first_offer = offered(hass)
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="second",
        data={CONF_URL: second.base_url, CONF_USERNAME: "me", CONF_TOKEN: second.token},
        options={},
    )
    entry.add_to_hass(hass)
    with patch("custom_components.gitea_marketplace.GiteaClient", return_value=second):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)
    heat = "https://second.example.com/me/blueprints/src/branch/main/blueprints/heat.yaml"
    assert offered(hass) == sorted([*first_offer, heat])

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert offered(hass) == first_offer


async def test_two_accounts_on_one_server(
    hass: HomeAssistant, gitea: FakeGitea, repo: FakeRepo, blueprints_dir: str
) -> None:
    """A private repository is read with the token of the account that lists it."""
    other = FakeGitea()
    other.add(FakeRepo("other", "blueprints")).set_branch(
        "main", {"blueprints/heat.yaml": motion_yaml().replace("Motion", "Heat").encode()}, "f" * 40
    )
    await start(hass)
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="other",
        data={CONF_URL: BASE_URL, CONF_USERNAME: "other", CONF_TOKEN: other.token},
        options={},
    )
    entry.add_to_hass(hass)
    with patch("custom_components.gitea_marketplace.GiteaClient", return_value=other):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)
    url = f"{BASE_URL}/other/blueprints/src/branch/main/blueprints/heat.yaml"
    assert (await hass.data[DOMAIN].blueprints.async_install_new(url)).source_url == url
