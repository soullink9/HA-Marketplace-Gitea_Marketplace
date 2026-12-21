"""Cards, themes, roll back and backups through the panel commands and the update entities."""

import json
from pathlib import Path
from typing import Any

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
import pytest

from custom_components.gitea_marketplace.const import DOMAIN
from custom_components.gitea_marketplace.installer import restart_issue_id
from custom_components.gitea_marketplace.manager import GiteaMarketplace
from custom_components.gitea_marketplace.models import integration_id

from .conftest import setup_entry
from .fake_gitea import INSTANCE, FakeGitea, FakeRepo, integration_files
from .test_cards_themes import HACS, THEME_HACS, FakeLovelace, FakeResources, theme_yaml

CARD_ID = integration_id(f"{INSTANCE}/owner/fancy-card", "card:fancy-card")
THEME_ID = integration_id(f"{INSTANCE}/owner/night-theme", "theme:night")
EXAMPLE_ID = integration_id(f"{INSTANCE}/owner/example", "example")


def add_repos(gitea: FakeGitea) -> dict[str, FakeRepo]:
    card = gitea.add(FakeRepo("owner", "fancy-card", description="A card"))
    card.add_release("v1.0.0", {"hacs.json": HACS, "fancy-card.js": b"// 1"}, body="First")
    theme = gitea.add(FakeRepo("owner", "night-theme"))
    theme.add_release("v1.0.0", {"hacs.json": THEME_HACS, "themes/night.yaml": theme_yaml()})
    example = gitea.add(FakeRepo("owner", "example"))
    example.add_release("v1.0.0", integration_files("example", "1.0.0"))
    return {"card": card, "theme": theme, "example": example}


@pytest.fixture
async def ws(hass: HomeAssistant, hass_ws_client, gitea: FakeGitea, config_dir: str):
    add_repos(gitea)
    resources = FakeResources()
    hass.data["lovelace"] = FakeLovelace(resources)
    await setup_entry(hass)
    client = await hass_ws_client(hass)
    counter = iter(range(1, 1000))

    async def call(message_type: str, **data: Any) -> dict[str, Any]:
        await client.send_json({"id": next(counter), "type": f"{DOMAIN}/{message_type}", **data})
        return await client.receive_json()

    call.resources = resources  # type: ignore[attr-defined]
    return call


async def refresh(hass: HomeAssistant) -> None:
    for coordinator in hass.data[DOMAIN].coordinators.values():
        await coordinator.async_refresh()
    await hass.async_block_till_done()


async def test_rows_have_their_kind(ws) -> None:
    rows = {row["id"]: row for row in (await ws("integrations"))["result"]["integrations"]}
    assert rows[CARD_ID]["kind"] == "card"
    assert rows[CARD_ID]["folder"] == "fancy-card"
    assert rows[CARD_ID]["restart_required"] is False
    assert rows[THEME_ID]["kind"] == "theme"
    assert rows[EXAMPLE_ID]["kind"] == "integration"
    assert rows[EXAMPLE_ID]["restart_required"] is True
    assert rows[EXAMPLE_ID]["ha_marketplace_managed"] is False


async def test_install_a_card(ws, hass: HomeAssistant, config_dir: str) -> None:
    details = (await ws("integration", integration_id=CARD_ID))["result"]
    assert details["filename"] == "fancy-card.js"
    assert details["config_entries"] == 0

    response = await ws("install", integration_id=CARD_ID, confirm=True)
    assert response["success"], response
    result = response["result"]
    assert result["restart_required"] is False
    assert result["resource_url"] == "/gitea_marketplace_files/fancy-card/fancy-card.js?v=1.0.0"
    assert result["resource_listed"] is True
    assert (Path(config_dir) / "www/gitea_marketplace/fancy-card/fancy-card.js").is_file()
    # No restart notice for a card.
    assert ir.async_get(hass).async_get_issue(DOMAIN, restart_issue_id("card:fancy-card")) is None

    row = next(row for row in (await ws("integrations"))["result"]["integrations"] if row["id"] == CARD_ID)
    assert row["installed"] is True
    assert row["resource_listed"] is True
    assert row["previous_version"] is None

    # The update entity: update.card_<folder>, without a picture of its own.
    state = hass.states.get("update.card_fancy_card")
    assert state is not None
    assert state.attributes["kind"] == "card"
    assert "entity_picture" not in state.attributes or state.attributes["entity_picture"] is None

    response = await ws("uninstall", domain="card:fancy-card", confirm=True)
    assert response["result"]["restart_required"] is False
    assert ws.resources.items == []


async def test_install_a_theme(ws, hass: HomeAssistant) -> None:
    async def reload(call: ServiceCall) -> None:
        hass.data["frontend_themes"] = {"Night": {}}

    hass.services.async_register("frontend", "reload_themes", reload)
    result = (await ws("install", integration_id=THEME_ID, confirm=True))["result"]
    assert result["themes"] == ["Night"]
    assert result["themes_loaded"] is True
    assert hass.states.get("update.theme_night") is not None


async def test_roll_back(ws, hass: HomeAssistant, gitea: FakeGitea, config_dir: str) -> None:
    assert (await ws("install", integration_id=CARD_ID, confirm=True))["success"]
    gitea.repos["owner/fancy-card"].add_release("v2.0.0", {"hacs.json": HACS, "fancy-card.js": b"// 2"})
    await refresh(hass)
    assert hass.states.get("update.card_fancy_card").state == "on"
    assert (await ws("install", integration_id=CARD_ID, confirm=True))["success"]

    row = next(row for row in (await ws("integrations"))["result"]["integrations"] if row["id"] == CARD_ID)
    assert row["previous_version"] == "1.0.0"

    assert not (await ws("rollback", domain="card:fancy-card"))["success"]  # not confirmed
    response = await ws("rollback", domain="card:fancy-card", confirm=True)
    assert response["success"], response
    assert response["result"]["record"]["installed_version"] == "1.0.0"
    assert response["result"]["resource_url"].endswith("?v=1.0.0")
    assert (Path(config_dir) / "www/gitea_marketplace/fancy-card/fancy-card.js").read_text() == "// 1"
    await hass.async_block_till_done()
    # 2.0.0 is offered again.
    assert hass.states.get("update.card_fancy_card").state == "on"

    response = await ws("rollback", domain="example", confirm=True)
    assert response["error"]["code"] == "rollback_failed"


async def test_roll_back_an_integration_asks_for_a_restart(ws, hass: HomeAssistant, gitea: FakeGitea) -> None:
    await ws("install", integration_id=EXAMPLE_ID, confirm=True)
    gitea.repos["owner/example"].add_release("v2.0.0", integration_files("example", "2.0.0"))
    await refresh(hass)
    await ws("install", integration_id=EXAMPLE_ID, confirm=True)
    ir.async_delete_issue(hass, DOMAIN, restart_issue_id("example"))

    result = (await ws("rollback", domain="example", confirm=True))["result"]
    assert result["restart_required"] is True
    assert ir.async_get(hass).async_get_issue(DOMAIN, restart_issue_id("example")) is not None


async def test_rows_without_a_repository_keep_their_kind(ws, hass: HomeAssistant, gitea: FakeGitea) -> None:
    await ws("install", integration_id=CARD_ID, confirm=True)
    # As after a restart with the repository gone.
    for coordinator in hass.data[DOMAIN].coordinators.values():
        coordinator.data.pop(f"{INSTANCE}/owner/fancy-card", None)
    row = next(
        row for row in (await ws("integrations"))["result"]["integrations"] if row["domain"] == "card:fancy-card"
    )
    assert row["reachable"] is False
    assert row["kind"] == "card"
    assert row["folder"] == "fancy-card"


async def test_icons_only_for_integrations(ws) -> None:
    assert (await ws("icon", integration_id=CARD_ID))["result"] == {"icon": None}


async def test_sensors_count_integrations_and_every_update(ws, hass: HomeAssistant) -> None:
    states = [state for state in hass.states.async_all("sensor") if state.entity_id.endswith("_integrations")]
    assert [state.state for state in states] == ["1"]


# ----------------------------------------------------------------------
# A full backup before an update


async def test_update_with_a_backup(ws, hass: HomeAssistant, gitea: FakeGitea) -> None:
    await ws("install", integration_id=EXAMPLE_ID, confirm=True)
    gitea.repos["owner/example"].add_release("v2.0.0", integration_files("example", "2.0.0"))
    await refresh(hass)

    # Without the Backup integration, nothing is installed.
    with pytest.raises(HomeAssistantError, match="Backup integration is not set up"):
        await hass.services.async_call(
            "update", "install", {"entity_id": "update.example", "backup": True}, blocking=True
        )
    marketplace: GiteaMarketplace = hass.data[DOMAIN]
    assert marketplace.store.get("example").installed_version == "1.0.0"

    backups: list[str] = []

    async def create(call: ServiceCall) -> None:
        backups.append(marketplace.store.get("example").installed_version)

    hass.services.async_register("backup", "create_automatic", create)
    await hass.services.async_call("update", "install", {"entity_id": "update.example", "backup": True}, blocking=True)
    # The backup came first, then the update.
    assert backups == ["1.0.0"]
    assert marketplace.store.get("example").installed_version == "2.0.0"


async def test_install_record_reads_older_records(hass: HomeAssistant) -> None:
    from custom_components.gitea_marketplace.models import InstallRecord

    record = InstallRecord.from_dict(
        json.loads(
            '{"domain": "x", "repository": "o/x", "repository_id": "i/o/x", "instance": "i",'
            ' "installed_version": "1", "installed_ref": "v1", "ref_type": "release", "installed_at": "t"}'
        )
    )
    assert record.kind == "integration"
    assert not record.can_roll_back
