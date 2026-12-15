"""Blueprint updates: versions, sources, update entities and installing."""

from http import HTTPStatus
from pathlib import Path
from unittest.mock import Mock, patch

from aiohttp import ClientConnectionError, ClientResponseError
from homeassistant.components.update import ATTR_INSTALLED_VERSION, ATTR_LATEST_VERSION, ATTR_RELEASE_URL
from homeassistant.const import ATTR_ENTITY_ID, ATTR_ENTITY_PICTURE, STATE_OFF, STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util import yaml as yaml_util
import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.gitea_marketplace.api import gitea_file
from custom_components.gitea_marketplace.blueprints import (
    BlueprintCopy,
    blueprint_icon_paths,
    blueprint_version,
    describe_source,
    display_name,
    read_at_most,
    update_available,
)
from custom_components.gitea_marketplace.const import BLUEPRINT_PICTURE, CONF_TRACK_BLUEPRINTS, DOMAIN
from custom_components.gitea_marketplace.icons import IMAGES

from .conftest import setup_entry
from .fake_gitea import BASE_URL, FakeGitea, FakeRepo

SOURCE_URL = "https://github.com/soullink9/HA-Marketplace-Blueprints/blob/main/blueprints/lights/lights.yaml"
RAW_URL = "https://raw.githubusercontent.com/soullink9/HA-Marketplace-Blueprints/main/blueprints/lights/lights.yaml"
SAVED_PATH = "soullink9/lights.yaml"
ENTITY_ID = "update.blueprint_lights"


def blueprint_yaml(
    version: str | None = "0.15.0",
    source_url: str | None = SOURCE_URL,
    min_version: str = "2026.1.0",
    action: str = "light.turn_on",
    comment: str = "",
) -> str:
    """A small automation blueprint in the layout of the example repository."""
    name = "Adaptive Lights – Automatic Room Lighting"
    description = "Turns the lights on."
    if version:
        name = f"{name} · v{version}"
        description = f"**Version {version}** · [What's new](https://example.com/CHANGELOG.md)\n\n{description}"
    source = f"  source_url: {source_url}\n" if source_url else ""
    return (
        f"{comment}"
        "blueprint:\n"
        f"  name: {name}\n"
        f"  description: {description!r}\n"
        "  domain: automation\n"
        "  author: soullink9\n"
        f"{source}"
        "  homeassistant:\n"
        f'    min_version: "{min_version}"\n'
        "  input:\n"
        "    light:\n"
        "      name: Light\n"
        "      selector:\n"
        "        entity: {}\n"
        "triggers:\n"
        "  - trigger: homeassistant\n"
        "    event: start\n"
        "actions:\n"
        f"  - action: {action}\n"
        "    target:\n"
        "      entity_id: !input light\n"
    )


def copy_of(text: str) -> BlueprintCopy:
    return BlueprintCopy(yaml_util.parse_yaml(text))


def save_blueprint(config_dir: str, text: str, path: str = SAVED_PATH) -> Path:
    """Save a blueprint the way Home Assistant does: parsed and dumped again."""
    target = Path(config_dir, "blueprints", "automation", path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(yaml_util.dump(yaml_util.parse_yaml(text)), encoding="utf-8")
    return target


async def start(hass: HomeAssistant, options: dict | None = None, automations: list | None = None) -> None:
    """Set up automations (which loads the blueprints) and Gitea Marketplace."""
    assert await async_setup_component(hass, "automation", {"automation": automations or []})
    await setup_entry(hass, options)
    await hass.async_block_till_done()


RAW_ICON = RAW_URL.removesuffix(".yaml") + ".png"
RAW_FOLDER_ICON = RAW_URL.rsplit("/", 1)[0] + "/icon.png"
PNG = b"\x89PNG\r\n\x1a\n" + b"icon"
# The folder searched for more blueprints next to the followed one.
LISTING_URL = "https://api.github.com/repos/soullink9/HA-Marketplace-Blueprints/contents/blueprints"


def mock_no_icon(aioclient_mock: AiohttpClientMocker) -> None:
    """No icon next to the example source, and nothing more in its repository."""
    aioclient_mock.get(RAW_ICON, status=HTTPStatus.NOT_FOUND)
    aioclient_mock.get(RAW_FOLDER_ICON, status=HTTPStatus.NOT_FOUND)
    mock_no_listing(aioclient_mock)


def mock_no_listing(aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(LISTING_URL, params={"ref": "main"}, status=HTTPStatus.NOT_FOUND)


@pytest.fixture(autouse=True)
def no_icon_on_github(aioclient_mock: AiohttpClientMocker) -> None:
    """The example source has no icon unless a test gives it one."""
    mock_no_icon(aioclient_mock)


@pytest.fixture
def blueprints_dir(config_dir: str) -> str:
    # An existing folder keeps Home Assistant from copying in its examples.
    Path(config_dir, "blueprints", "automation").mkdir(parents=True)
    return config_dir


# ----------------------------------------------------------------------
# Versions and fingerprints
# ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("metadata", "expected"),
    [
        ({"name": "Adaptive Lights – Automatic Room Lighting · v0.15.0"}, "0.15.0"),
        ({"name": "Motion Light 1.2"}, "1.2"),
        ({"name": "Motion Light (v2.0.1)"}, "2.0.1"),
        ({"name": "Motion Light", "description": "**Version 0.13.1** · [What's new](x)"}, "0.13.1"),
        ({"name": "Motion Light", "description": "Version: 3.4\n\nMore"}, "3.4"),
        ({"name": "Motion Light 2"}, None),
        ({"name": "Motion Light", "description": "Turns lights on. Version 1.0 later."}, None),
        ({"name": "Motion Light"}, None),
    ],
)
def test_blueprint_version(metadata: dict, expected: str | None) -> None:
    assert blueprint_version(metadata) == expected


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Adaptive Lights – Automatic Room Lighting · v0.15.0", "Adaptive Lights – Automatic Room Lighting"),
        ("Dev 1.2", "Dev"),
        ("Motion Light (v2.0.1)", "Motion Light"),
        ("Motion Light", "Motion Light"),
    ],
)
def test_display_name(name: str, expected: str) -> None:
    assert display_name({"name": name}) == expected


def test_versions_decide_when_both_have_one() -> None:
    saved = copy_of(blueprint_yaml("0.15.0"))
    assert update_available(saved, copy_of(blueprint_yaml("0.16.0")))
    assert not update_available(saved, copy_of(blueprint_yaml("0.14.0")))  # never a downgrade
    # Same version, other content: the author didn't release it, so no update.
    assert not update_available(saved, copy_of(blueprint_yaml("0.15.0", action="light.toggle")))


def test_content_decides_without_versions() -> None:
    saved = copy_of(blueprint_yaml(None))
    # Formatting, comments and the source_url don't count.
    assert not update_available(saved, copy_of(blueprint_yaml(None, comment="# a comment\n")))
    assert not update_available(saved, copy_of(blueprint_yaml(None, source_url=None)))
    assert update_available(saved, copy_of(blueprint_yaml(None, action="light.toggle")))
    assert saved.version == saved.fingerprint and len(saved.version) == 7


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (
            f"{BASE_URL}/owner/blueprints/src/branch/main/lights/lights.yaml",
            ("owner", "blueprints", "main", "lights/lights.yaml"),
        ),
        (f"{BASE_URL}/owner/blueprints/raw/tag/v1.0.0/lights.yaml", ("owner", "blueprints", "v1.0.0", "lights.yaml")),
        (f"{BASE_URL}/owner/blueprints/src/branch/main", None),
        (f"{BASE_URL}/owner/blueprints/blob/main/lights.yaml", None),
        ("https://github.com/owner/blueprints/src/branch/main/lights.yaml", None),
    ],
)
def test_gitea_file(url: str, expected: tuple | None) -> None:
    assert gitea_file(BASE_URL, url) == expected


def test_gitea_file_under_a_sub_path() -> None:
    base = "https://example.com/gitea"
    assert gitea_file(base, f"{base}/o/r/src/branch/main/a.yaml") == ("o", "r", "main", "a.yaml")
    assert gitea_file(base, "https://example.com/o/r/src/branch/main/a.yaml") is None


# ----------------------------------------------------------------------
# Update entities
# ----------------------------------------------------------------------


async def test_up_to_date(
    hass: HomeAssistant, gitea: FakeGitea, blueprints_dir: str, aioclient_mock: AiohttpClientMocker
) -> None:
    save_blueprint(blueprints_dir, blueprint_yaml("0.15.0"))
    aioclient_mock.get(RAW_URL, text=blueprint_yaml("0.15.0", comment="# v0.15.0\n"))
    await start(hass)

    state = hass.states.get(ENTITY_ID)
    assert state.state == STATE_OFF
    assert state.name == "Adaptive Lights – Automatic Room Lighting blueprint"
    assert state.attributes[ATTR_INSTALLED_VERSION] == "0.15.0"
    assert state.attributes[ATTR_LATEST_VERSION] == "0.15.0"
    assert state.attributes[ATTR_RELEASE_URL] == SOURCE_URL
    assert state.attributes["blueprint_path"] == f"automation/{SAVED_PATH}"


async def test_picture_is_the_blueprint_picture(
    hass: HomeAssistant,
    hass_client_no_auth,
    gitea: FakeGitea,
    blueprints_dir: str,
    aioclient_mock: AiohttpClientMocker,
) -> None:
    save_blueprint(blueprints_dir, blueprint_yaml("0.15.0"))
    aioclient_mock.get(RAW_URL, text=blueprint_yaml("0.16.0"))
    await start(hass)

    picture = hass.states.get(ENTITY_ID).attributes[ATTR_ENTITY_PICTURE]
    assert picture.startswith(f"/api/{DOMAIN}/picture/{BLUEPRINT_PICTURE}?authSig=")
    client = await hass_client_no_auth()
    response = await client.get(picture)
    assert response.status == HTTPStatus.OK
    assert await response.read() == (IMAGES / BLUEPRINT_PICTURE).read_bytes()


async def test_newer_version_is_offered_and_installed(
    hass: HomeAssistant, gitea: FakeGitea, blueprints_dir: str, aioclient_mock: AiohttpClientMocker
) -> None:
    saved = save_blueprint(blueprints_dir, blueprint_yaml("0.15.0"))
    aioclient_mock.get(RAW_URL, text=blueprint_yaml("0.16.0", action="light.toggle"))
    automation = {"id": "kitchen", "use_blueprint": {"path": SAVED_PATH, "input": {"light": "light.kitchen"}}}
    await start(hass, automations=[automation])

    state = hass.states.get(ENTITY_ID)
    assert state.state == STATE_ON
    assert state.attributes[ATTR_INSTALLED_VERSION] == "0.15.0"
    assert state.attributes[ATTR_LATEST_VERSION] == "0.16.0"

    await hass.services.async_call("update", "install", {ATTR_ENTITY_ID: ENTITY_ID}, blocking=True)
    await hass.async_block_till_done()

    state = hass.states.get(ENTITY_ID)
    assert state.state == STATE_OFF
    assert state.attributes[ATTR_INSTALLED_VERSION] == "0.16.0"
    written = yaml_util.load_yaml_dict(saved)
    assert written["blueprint"]["source_url"] == SOURCE_URL
    assert written["actions"][0]["action"] == "light.toggle"
    # The old copy is kept, and the automation using it still runs.
    backup = Path(blueprints_dir, f".{DOMAIN}", "backups", "blueprints", "automation", SAVED_PATH)
    assert "0.15.0" in backup.read_text(encoding="utf-8")
    automations = hass.states.async_all("automation")
    assert [state.state for state in automations] == ["on"]


async def test_release_notes_are_the_new_description(
    hass: HomeAssistant, gitea: FakeGitea, blueprints_dir: str, aioclient_mock: AiohttpClientMocker, hass_ws_client
) -> None:
    save_blueprint(blueprints_dir, blueprint_yaml("0.15.0"))
    aioclient_mock.get(RAW_URL, text=blueprint_yaml("0.16.0"))
    await start(hass)

    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": "update/release_notes", "entity_id": ENTITY_ID})
    result = await client.receive_json()
    assert result["result"].startswith("**Version 0.16.0**")


async def test_older_source_is_not_offered(
    hass: HomeAssistant, gitea: FakeGitea, blueprints_dir: str, aioclient_mock: AiohttpClientMocker
) -> None:
    save_blueprint(blueprints_dir, blueprint_yaml("0.15.0"))
    aioclient_mock.get(RAW_URL, text=blueprint_yaml("0.14.0"))
    await start(hass)
    assert hass.states.get(ENTITY_ID).state == STATE_OFF


async def test_changed_content_without_versions(
    hass: HomeAssistant, gitea: FakeGitea, blueprints_dir: str, aioclient_mock: AiohttpClientMocker
) -> None:
    save_blueprint(blueprints_dir, blueprint_yaml(None))
    aioclient_mock.get(RAW_URL, text=blueprint_yaml(None, action="light.toggle"))
    await start(hass)

    state = hass.states.get(ENTITY_ID)
    assert state.state == STATE_ON
    assert state.attributes[ATTR_INSTALLED_VERSION] != state.attributes[ATTR_LATEST_VERSION]
    assert state.name == "Adaptive Lights – Automatic Room Lighting blueprint"


async def test_needs_newer_home_assistant(
    hass: HomeAssistant, gitea: FakeGitea, blueprints_dir: str, aioclient_mock: AiohttpClientMocker
) -> None:
    save_blueprint(blueprints_dir, blueprint_yaml("0.15.0"))
    aioclient_mock.get(RAW_URL, text=blueprint_yaml("0.16.0", min_version="2099.1.0"))
    await start(hass)

    state = hass.states.get(ENTITY_ID)
    assert state.state == STATE_OFF
    assert state.attributes["problem"] == "Requires at least Home Assistant 2099.1.0"


async def test_unreachable_source(
    hass: HomeAssistant, gitea: FakeGitea, blueprints_dir: str, aioclient_mock: AiohttpClientMocker
) -> None:
    save_blueprint(blueprints_dir, blueprint_yaml("0.15.0"))
    # The mock ignores raise_for_status, so raise what aiohttp would.
    aioclient_mock.get(RAW_URL, exc=ClientResponseError(Mock(), (), status=404))
    await start(hass)

    state = hass.states.get(ENTITY_ID)
    assert state.state == STATE_OFF
    assert state.attributes["problem"] == "The source answered HTTP 404"
    with pytest.raises(HomeAssistantError, match="No update available"):
        await hass.services.async_call("update", "install", {ATTR_ENTITY_ID: ENTITY_ID}, blocking=True)


async def test_install_fails_when_the_source_breaks(
    hass: HomeAssistant, gitea: FakeGitea, blueprints_dir: str, aioclient_mock: AiohttpClientMocker
) -> None:
    saved = save_blueprint(blueprints_dir, blueprint_yaml("0.15.0"))
    before = saved.read_text(encoding="utf-8")
    aioclient_mock.get(RAW_URL, text=blueprint_yaml("0.16.0"))
    await start(hass)
    assert hass.states.get(ENTITY_ID).state == STATE_ON

    aioclient_mock.clear_requests()
    aioclient_mock.get(RAW_URL, exc=ClientResponseError(Mock(), (), status=500))
    with pytest.raises(HomeAssistantError, match="HTTP 500"):
        await hass.services.async_call("update", "install", {ATTR_ENTITY_ID: ENTITY_ID}, blocking=True)
    assert saved.read_text(encoding="utf-8") == before


async def test_source_that_is_not_a_blueprint(
    hass: HomeAssistant, gitea: FakeGitea, blueprints_dir: str, aioclient_mock: AiohttpClientMocker
) -> None:
    save_blueprint(blueprints_dir, blueprint_yaml("0.15.0"))
    aioclient_mock.get(RAW_URL, text="<html>Not found</html>")
    await start(hass)
    assert hass.states.get(ENTITY_ID).attributes["problem"] == "The source is not a blueprint"


async def test_source_on_a_gitea_server_uses_its_token(
    hass: HomeAssistant, gitea: FakeGitea, blueprints_dir: str
) -> None:
    url = f"{BASE_URL}/owner/blueprints/src/branch/main/lights/lights.yaml"
    repo = gitea.add(FakeRepo("owner", "blueprints", private=True))
    repo.set_branch("main", {"lights/lights.yaml": blueprint_yaml("0.16.0", source_url=url).encode()}, "b" * 40)
    save_blueprint(blueprints_dir, blueprint_yaml("0.15.0", source_url=url))
    await start(hass)

    assert ("get_file", ("owner", "blueprints", "lights/lights.yaml", "main")) in gitea.calls
    assert hass.states.get(ENTITY_ID).attributes[ATTR_LATEST_VERSION] == "0.16.0"


async def test_blueprints_without_a_source_are_left_alone(
    hass: HomeAssistant, gitea: FakeGitea, blueprints_dir: str, aioclient_mock: AiohttpClientMocker
) -> None:
    save_blueprint(blueprints_dir, blueprint_yaml("0.15.0", source_url=None))
    await start(hass)
    assert hass.states.async_entity_ids("update") == []
    assert aioclient_mock.call_count == 0


async def test_turned_off(
    hass: HomeAssistant, gitea: FakeGitea, blueprints_dir: str, aioclient_mock: AiohttpClientMocker
) -> None:
    save_blueprint(blueprints_dir, blueprint_yaml("0.15.0"))
    await start(hass, options={CONF_TRACK_BLUEPRINTS: False})
    assert hass.states.get(ENTITY_ID) is None
    assert hass.data[DOMAIN].blueprints is None
    assert aioclient_mock.call_count == 0


async def test_deleted_blueprint_loses_its_entity(
    hass: HomeAssistant, gitea: FakeGitea, blueprints_dir: str, aioclient_mock: AiohttpClientMocker
) -> None:
    saved = save_blueprint(blueprints_dir, blueprint_yaml("0.15.0"))
    aioclient_mock.get(RAW_URL, text=blueprint_yaml("0.15.0"))
    await start(hass)
    assert er.async_get(hass).async_get(ENTITY_ID) is not None

    saved.unlink()
    await hass.data["blueprint"]["automation"].async_reset_cache()
    await hass.data[DOMAIN].blueprints.async_refresh()
    await hass.async_block_till_done()

    assert hass.states.get(ENTITY_ID) is None
    assert er.async_get(hass).async_get(ENTITY_ID) is None


async def test_unload_stops_following(
    hass: HomeAssistant, gitea: FakeGitea, blueprints_dir: str, aioclient_mock: AiohttpClientMocker
) -> None:
    save_blueprint(blueprints_dir, blueprint_yaml("0.15.0"))
    aioclient_mock.get(RAW_URL, text=blueprint_yaml("0.15.0"))
    await start(hass)
    entry = hass.config_entries.async_entries(DOMAIN)[0]

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert hass.data[DOMAIN].blueprints is None


async def test_failed_save_puts_the_old_copy_back(
    hass: HomeAssistant, gitea: FakeGitea, blueprints_dir: str, aioclient_mock: AiohttpClientMocker
) -> None:
    saved = save_blueprint(blueprints_dir, blueprint_yaml("0.15.0"))
    before = saved.read_text(encoding="utf-8")
    aioclient_mock.get(RAW_URL, text=blueprint_yaml("0.16.0"))
    await start(hass)

    async def half_written(blueprint, path, allow_override=False):
        saved.write_text("broken", encoding="utf-8")
        raise OSError("disk full")

    domain_blueprints = hass.data["blueprint"]["automation"]
    with (
        patch.object(domain_blueprints, "async_add_blueprint", side_effect=half_written),
        pytest.raises(HomeAssistantError, match="disk full"),
    ):
        await hass.services.async_call("update", "install", {ATTR_ENTITY_ID: ENTITY_ID}, blocking=True)
    assert saved.read_text(encoding="utf-8") == before
    assert hass.states.get(ENTITY_ID).state == STATE_ON


# ----------------------------------------------------------------------
# The panel's Updates view
# ----------------------------------------------------------------------


async def test_panel_lists_and_updates_blueprints(
    hass: HomeAssistant, gitea: FakeGitea, blueprints_dir: str, aioclient_mock: AiohttpClientMocker, hass_ws_client
) -> None:
    saved = save_blueprint(blueprints_dir, blueprint_yaml("0.15.0"))
    aioclient_mock.get(RAW_URL, text=blueprint_yaml("0.16.0", action="light.toggle"))
    await start(hass)
    client = await hass_ws_client(hass)

    await client.send_json({"id": 1, "type": f"{DOMAIN}/blueprints"})
    result = (await client.receive_json())["result"]
    assert result["enabled"] is True
    [row] = result["blueprints"]
    assert row["key"] == f"automation/{SAVED_PATH}"
    assert row["name"] == "Adaptive Lights – Automatic Room Lighting"
    assert row["installed_version"] == "0.15.0"
    assert row["available_version"] == "0.16.0"
    assert row["update_available"] is True
    assert row["notes"].startswith("**Version 0.16.0**")
    assert row["source_url"] == SOURCE_URL

    # Like integrations, an update must be confirmed.
    await client.send_json({"id": 2, "type": f"{DOMAIN}/blueprint/update", "key": row["key"]})
    assert not (await client.receive_json())["success"]

    await client.send_json({"id": 3, "type": f"{DOMAIN}/blueprint/update", "key": row["key"], "confirm": True})
    response = await client.receive_json()
    assert response["success"]
    [row] = response["result"]["blueprints"]
    assert row["update_available"] is False
    assert row["installed_version"] == "0.16.0"
    assert yaml_util.load_yaml_dict(saved)["actions"][0]["action"] == "light.toggle"

    await client.send_json(
        {"id": 4, "type": f"{DOMAIN}/blueprint/update", "key": "automation/missing.yaml", "confirm": True}
    )
    assert (await client.receive_json())["error"]["code"] == "update_failed"


async def test_panel_without_blueprint_updates(
    hass: HomeAssistant, gitea: FakeGitea, blueprints_dir: str, hass_ws_client
) -> None:
    save_blueprint(blueprints_dir, blueprint_yaml("0.15.0"))
    await start(hass, {CONF_TRACK_BLUEPRINTS: False})
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": f"{DOMAIN}/blueprints"})
    assert (await client.receive_json())["result"] == {"enabled": False, "blueprints": [], "available": []}
    await client.send_json(
        {"id": 2, "type": f"{DOMAIN}/blueprint/update", "key": f"automation/{SAVED_PATH}", "confirm": True}
    )
    assert (await client.receive_json())["error"]["code"] == "not_found"


async def test_renamed_blueprint_renames_its_entity(
    hass: HomeAssistant, gitea: FakeGitea, blueprints_dir: str, aioclient_mock: AiohttpClientMocker
) -> None:
    save_blueprint(blueprints_dir, blueprint_yaml("0.15.0"))
    aioclient_mock.get(RAW_URL, text=blueprint_yaml("0.16.0").replace("Adaptive Lights", "Adaptive Lamps"))
    await start(hass)

    await hass.services.async_call("update", "install", {ATTR_ENTITY_ID: ENTITY_ID}, blocking=True)
    await hass.async_block_till_done()

    assert hass.states.get(ENTITY_ID).name == "Adaptive Lamps – Automatic Room Lighting blueprint"


async def test_short_outage_keeps_the_last_known_source(
    hass: HomeAssistant, gitea: FakeGitea, blueprints_dir: str, aioclient_mock: AiohttpClientMocker
) -> None:
    save_blueprint(blueprints_dir, blueprint_yaml("0.15.0"))
    aioclient_mock.get(RAW_URL, text=blueprint_yaml("0.16.0"))
    await start(hass)

    aioclient_mock.clear_requests()
    mock_no_icon(aioclient_mock)
    aioclient_mock.get(RAW_URL, exc=TimeoutError())
    await hass.data[DOMAIN].blueprints.async_refresh()
    await hass.async_block_till_done()

    assert hass.states.get(ENTITY_ID).attributes["problem"] == "The source did not answer in time"
    tracked = hass.data[DOMAIN].blueprints.data[f"automation/{SAVED_PATH}"]
    assert tracked.source.version == "0.16.0"


async def test_source_that_changed_its_domain(
    hass: HomeAssistant, gitea: FakeGitea, blueprints_dir: str, aioclient_mock: AiohttpClientMocker
) -> None:
    save_blueprint(blueprints_dir, blueprint_yaml("0.15.0"))
    aioclient_mock.get(RAW_URL, text=blueprint_yaml("0.16.0").replace("domain: automation", "domain: script"))
    await start(hass)

    assert hass.states.get(ENTITY_ID).attributes["problem"] == (
        "The source is now a script blueprint, not a automation blueprint"
    )


@pytest.mark.parametrize(
    ("files", "error"),
    [
        ({}, "lights/lights.yaml is not in owner/blueprints at main"),
        ({"lights/lights.yaml": b"- just a list"}, "The source is not a blueprint"),
        ({"lights/lights.yaml": b"\xff\xfe not text"}, "codec can't decode"),
    ],
)
async def test_broken_sources_on_a_gitea_server(
    hass: HomeAssistant, gitea: FakeGitea, blueprints_dir: str, files: dict[str, bytes], error: str
) -> None:
    url = f"{BASE_URL}/owner/blueprints/src/branch/main/lights/lights.yaml"
    repo = gitea.add(FakeRepo("owner", "blueprints"))
    repo.set_branch("main", files, "b" * 40)
    save_blueprint(blueprints_dir, blueprint_yaml("0.15.0", source_url=url))
    await start(hass)

    assert error in hass.states.get(ENTITY_ID).attributes["problem"]


async def test_unreachable_web_source(
    hass: HomeAssistant, gitea: FakeGitea, blueprints_dir: str, aioclient_mock: AiohttpClientMocker
) -> None:
    save_blueprint(blueprints_dir, blueprint_yaml("0.15.0"))
    aioclient_mock.get(RAW_URL, exc=ClientConnectionError("down"))
    await start(hass)

    assert hass.states.get(ENTITY_ID).attributes["problem"] == "Could not reach the source: ClientConnectionError"


# ----------------------------------------------------------------------
# Blueprint icons
# ----------------------------------------------------------------------


def test_icon_paths() -> None:
    assert blueprint_icon_paths("blueprints/lights/lights.yaml") == [
        "blueprints/lights/lights.png",
        "blueprints/lights/icon.png",
    ]
    assert blueprint_icon_paths("lights.yaml") == ["lights.png", "icon.png"]


async def test_icon_from_a_gitea_server_folder(
    hass: HomeAssistant, gitea: FakeGitea, blueprints_dir: str, hass_client
) -> None:
    url = f"{BASE_URL}/owner/blueprints/src/branch/main/lights/lights.yaml"
    repo = gitea.add(FakeRepo("owner", "blueprints", private=True))
    repo.set_branch(
        "main",
        {"lights/lights.yaml": blueprint_yaml("0.16.0", source_url=url).encode(), "lights/icon.png": PNG},
        "b" * 40,
    )
    save_blueprint(blueprints_dir, blueprint_yaml("0.15.0", source_url=url))
    await start(hass)

    key = f"automation/{SAVED_PATH}"
    assert hass.data[DOMAIN].blueprints.data[key].icon == PNG
    # The update entity's picture is the blueprint's own icon.
    picture = hass.states.get(ENTITY_ID).attributes[ATTR_ENTITY_PICTURE]
    assert "blueprint=automation/soullink9/lights.yaml" in picture
    client = await hass_client()
    response = await client.get(picture)
    assert await response.read() == PNG


async def test_icon_from_a_public_github_link(
    hass: HomeAssistant, gitea: FakeGitea, blueprints_dir: str, aioclient_mock: AiohttpClientMocker, hass_ws_client
) -> None:
    aioclient_mock.clear_requests()
    mock_no_listing(aioclient_mock)
    aioclient_mock.get(RAW_ICON, content=PNG)
    aioclient_mock.get(RAW_URL, text=blueprint_yaml("0.16.0"))
    save_blueprint(blueprints_dir, blueprint_yaml("0.15.0"))
    await start(hass)

    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": f"{DOMAIN}/blueprints"})
    [row] = (await client.receive_json())["result"]["blueprints"]
    assert row["icon"].startswith("data:image/png;base64,")


@pytest.mark.parametrize(
    "answer",
    [
        {"content": b"not a png"},
        {"content": b"\x89PNG\r\n\x1a\n" + b"x" * (512 * 1024)},
        {"exc": ClientConnectionError()},
    ],
)
async def test_unusable_icons_are_ignored(
    hass: HomeAssistant, gitea: FakeGitea, blueprints_dir: str, aioclient_mock: AiohttpClientMocker, answer: dict
) -> None:
    aioclient_mock.clear_requests()
    mock_no_listing(aioclient_mock)
    aioclient_mock.get(RAW_ICON, **answer)
    aioclient_mock.get(RAW_FOLDER_ICON, status=HTTPStatus.NOT_FOUND)
    aioclient_mock.get(RAW_URL, text=blueprint_yaml("0.16.0"))
    save_blueprint(blueprints_dir, blueprint_yaml("0.15.0"))
    await start(hass)

    assert hass.data[DOMAIN].blueprints.data[f"automation/{SAVED_PATH}"].icon is None
    assert f"/picture/{BLUEPRINT_PICTURE}?authSig=" in hass.states.get(ENTITY_ID).attributes[ATTR_ENTITY_PICTURE]


async def test_no_icon_for_other_links(hass: HomeAssistant, gitea: FakeGitea, blueprints_dir: str) -> None:
    await start(hass)
    assert await hass.data[DOMAIN].blueprints.async_fetch_icon("https://community.example.com/t/1.yaml") is None


@pytest.mark.parametrize(
    ("url", "server", "expected"),
    [
        (SOURCE_URL, None, ("soullink9", "GitHub")),
        (RAW_URL, None, ("soullink9", "GitHub")),
        (
            "https://github.com/home-assistant/core/blob/dev/homeassistant/components/automation/blueprints/motion_light.yaml",
            None,
            ("Home Assistant Core", "GitHub"),
        ),
        ("https://gist.github.com/someone/abc123", None, ("someone", "GitHub Gist")),
        ("https://community.home-assistant.io/t/some-blueprint/1234", None, (None, "Home Assistant Community")),
        ("https://example.com/a.yaml", None, (None, "example.com")),
        (f"{BASE_URL}/soul/blueprints/src/branch/main/a.yaml", ("Gitea", "soul", "blueprints"), ("soul", "Gitea")),
    ],
)
def test_describe_source(url: str, server: tuple | None, expected: tuple) -> None:
    assert describe_source(url, server) == expected


async def test_source_of_a_gitea_blueprint_in_the_panel(
    hass: HomeAssistant, gitea: FakeGitea, blueprints_dir: str, hass_ws_client
) -> None:
    url = f"{BASE_URL}/owner/blueprints/src/branch/main/lights/lights.yaml"
    repo = gitea.add(FakeRepo("owner", "blueprints"))
    repo.set_branch("main", {"lights/lights.yaml": blueprint_yaml("0.16.0", source_url=url).encode()}, "b" * 40)
    save_blueprint(blueprints_dir, blueprint_yaml("0.15.0", source_url=url))
    await start(hass)
    client = await hass_ws_client(hass)
    await client.send_json({"id": 1, "type": f"{DOMAIN}/blueprints"})
    [row] = (await client.receive_json())["result"]["blueprints"]
    assert (row["source_owner"], row["source_site"]) == ("owner", "Gitea")


async def test_icons_are_read_to_the_end() -> None:
    """An icon arriving in several pieces is read whole (it was cut after the first piece)."""

    class Content:
        async def iter_chunked(self, size):
            for piece in (b"\x89PNG", b"\r\n\x1a\n", b"rest"):
                yield piece

    response = Mock(content=Content())
    assert await read_at_most(response, 100) == b"\x89PNG\r\n\x1a\nrest"
    assert await read_at_most(response, 5) is None
