"""The panel's WebSocket commands and the panel registration."""

from pathlib import Path
from unittest.mock import AsyncMock, patch

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
import pytest

from custom_components.gitea_marketplace.const import (
    CONF_INCLUDE_PUBLIC_REPOSITORIES,
    CONF_REPOSITORIES,
    DOMAIN,
)
from custom_components.gitea_marketplace.installer import InstallError
from custom_components.gitea_marketplace.models import integration_id

from .conftest import setup_entry
from .fake_gitea import INSTANCE, TOKEN, FakeGitea, FakeRepo, integration_files, manifest

EXAMPLE_ID = integration_id(f"{INSTANCE}/owner/example", "example")


def example_repo(gitea: FakeGitea) -> FakeRepo:
    repo = gitea.add(FakeRepo("owner", "example", description="An example"))
    repo.set_branch("main", integration_files("example"), "a" * 40)
    repo.add_release("v1.2.0", integration_files("example", "1.2.0"), body="Fixed sensor availability")
    return repo


@pytest.fixture
async def ws(hass: HomeAssistant, hass_ws_client, gitea: FakeGitea, config_dir: str):
    example_repo(gitea)
    await setup_entry(hass)
    client = await hass_ws_client(hass)
    counter = iter(range(1, 1000))

    async def call(message_type: str, **data):
        await client.send_json({"id": next(counter), "type": f"{DOMAIN}/{message_type}", **data})
        return await client.receive_json()

    return call


async def test_repository_listing(ws) -> None:
    response = await ws("integrations")
    assert response["success"]
    [row] = response["result"]["integrations"]
    assert row["id"] == EXAMPLE_ID
    assert row["name"] == "Example"
    assert row["description"] == "An example"
    assert row["installed"] is False
    assert row["available_version"] == "1.2.0"
    assert row["latest_release_date"] == "2026-11-20T00:00:00Z"


async def test_details_with_release_notes(ws) -> None:
    response = await ws("integration", integration_id=EXAMPLE_ID)
    result = response["result"]
    assert result["releases"][0]["body"] == "Fixed sensor availability"
    assert result["default_branch"] == "main"
    assert result["config_entries"] == 0


async def test_install_requires_confirmation(ws, config_dir: str) -> None:
    response = await ws("install", integration_id=EXAMPLE_ID)
    assert not response["success"]
    assert not (Path(config_dir) / "custom_components" / "example").exists()

    response = await ws("install", integration_id=EXAMPLE_ID, confirm=True)
    assert response["success"]
    assert response["result"]["restart_required"] is True
    assert (Path(config_dir) / "custom_components" / "example" / "manifest.json").is_file()

    [row] = (await ws("integrations"))["result"]["integrations"]
    assert row["installed"] is True
    assert row["installed_version"] == "1.2.0"


async def test_install_over_existing_directory(ws, config_dir: str) -> None:
    existing = Path(config_dir) / "custom_components" / "example"
    existing.mkdir(parents=True)
    (existing / "manifest.json").write_bytes(manifest("example", "0.0.1"))

    [row] = (await ws("integrations"))["result"]["integrations"]
    assert row["existing_unmanaged"] is True

    response = await ws("install", integration_id=EXAMPLE_ID, confirm=True)
    assert response["error"]["code"] == "existing_installation"

    response = await ws("install", integration_id=EXAMPLE_ID, confirm=True, overwrite_existing=True)
    assert response["success"]


async def test_uninstall_requires_confirmation(ws, config_dir: str) -> None:
    await ws("install", integration_id=EXAMPLE_ID, confirm=True)

    assert not (await ws("uninstall", domain="example"))["success"]
    response = await ws("uninstall", domain="example", confirm=True)
    assert response["success"]
    assert response["result"]["config_entries"] == 0
    assert not (Path(config_dir) / "custom_components" / "example").exists()


async def test_uninstall_refuses_unmanaged(ws) -> None:
    response = await ws("uninstall", domain="handmade", confirm=True)
    assert response["error"]["code"] == "uninstall_failed"


async def test_settings_never_contain_the_token(ws) -> None:
    response = await ws("settings")
    [instance] = response["result"]["instances"]
    assert instance["instance"] == INSTANCE
    assert instance["update_interval"] == 24
    assert instance["include_public_repositories"] is True
    assert TOKEN not in str(response)


async def test_change_settings(ws, hass: HomeAssistant) -> None:
    entry_id = (await ws("settings"))["result"]["instances"][0]["entry_id"]
    response = await ws("settings/update", entry_id=entry_id, update_interval=6, include_prereleases=True)
    assert response["success"]
    entry = hass.config_entries.async_get_entry(entry_id)
    assert entry.options["update_interval"] == 6
    assert entry.options["include_prereleases"] is True

    response = await ws("settings/update", entry_id=entry_id, include_public_repositories=False)
    assert entry.options[CONF_INCLUDE_PUBLIC_REPOSITORIES] is False

    response = await ws("settings/update", entry_id=entry_id, update_interval=0)
    assert not response["success"]


async def test_add_and_remove_repository(ws, hass: HomeAssistant, gitea: FakeGitea) -> None:
    repo = gitea.add(FakeRepo("team", "extra"))
    repo.set_branch("main", integration_files("extra"), "e" * 40)
    entry_id = (await ws("settings"))["result"]["instances"][0]["entry_id"]

    assert (await ws("repository/add", entry_id=entry_id, owner="team", name="missing"))["error"]["code"] == (
        "repository_not_found"
    )
    response = await ws("repository/add", entry_id=entry_id, owner="team", name="extra")
    assert response["success"]
    assert hass.config_entries.async_get_entry(entry_id).options[CONF_REPOSITORIES][0]["name"] == "extra"

    response = await ws("repository/remove", entry_id=entry_id, owner="team", name="extra")
    assert response["success"]
    assert hass.config_entries.async_get_entry(entry_id).options[CONF_REPOSITORIES] == []


async def test_repository_changes_answer_without_reloading(ws, hass: HomeAssistant, gitea: FakeGitea) -> None:
    # Removing a repository used to wait for all of Home Assistant to be
    # idle (and reload the entry), which left the panel busy. Now only this
    # instance syncs, and the answer already reflects the change.
    repo = gitea.add(FakeRepo("team", "extra", member=False))
    repo.set_branch("main", integration_files("extra"), "e" * 40)
    entry_id = (await ws("settings"))["result"]["instances"][0]["entry_id"]
    entry = hass.config_entries.async_get_entry(entry_id)
    coordinator = entry.runtime_data

    with patch.object(hass, "async_block_till_done", side_effect=AssertionError("waited for everything")):
        assert (await ws("repository/add", entry_id=entry_id, owner="team", name="extra"))["success"]
        domains = {row["domain"] for row in (await ws("integrations"))["result"]["integrations"]}
        assert "extra" in domains

        response = await ws("repository/remove", entry_id=entry_id, owner="team", name="extra")
        assert response["success"]
        assert response["result"]["instances"][0]["repositories"] == []
        domains = {row["domain"] for row in (await ws("integrations"))["result"]["integrations"]}
        assert "extra" not in domains

    # The same coordinator kept running: nothing was reloaded.
    assert entry.runtime_data is coordinator


async def test_refresh(ws, gitea: FakeGitea) -> None:
    repo = gitea.add(FakeRepo("owner", "second"))
    repo.set_branch("main", integration_files("second"), "f" * 40)
    response = await ws("refresh")
    assert {row["domain"] for row in response["result"]["integrations"]} == {"example", "second"}


async def test_public_repositories_of_other_accounts(ws, hass: HomeAssistant, gitea: FakeGitea) -> None:
    public = gitea.add(FakeRepo("stranger", "shared", private=False, member=False))
    public.set_branch("main", integration_files("shared"), "c" * 40)
    hidden = gitea.add(FakeRepo("stranger", "secret", member=False))
    hidden.set_branch("main", integration_files("secret"), "d" * 40)

    response = await ws("refresh")
    assert {row["domain"] for row in response["result"]["integrations"]} == {"example", "shared"}

    # Ticked off: only the account's own repositories.
    entry_id = (await ws("settings"))["result"]["instances"][0]["entry_id"]
    await ws("settings/update", entry_id=entry_id, include_public_repositories=False)
    response = await ws("integrations")
    assert {row["domain"] for row in response["result"]["integrations"]} == {"example"}


async def test_installed_integration_without_repository_still_listed(ws, gitea: FakeGitea) -> None:
    await ws("install", integration_id=EXAMPLE_ID, confirm=True)
    del gitea.repos["owner/example"]
    await ws("refresh")

    [row] = (await ws("integrations"))["result"]["integrations"]
    assert row["installed"] is True
    # The last known state is kept while the repository can't be read.
    assert row["domain"] == "example"


async def test_commands_need_an_administrator(
    hass: HomeAssistant, hass_ws_client, hass_read_only_access_token, gitea: FakeGitea, config_dir: str
) -> None:
    example_repo(gitea)
    await setup_entry(hass)
    client = await hass_ws_client(hass, hass_read_only_access_token)
    await client.send_json({"id": 1, "type": f"{DOMAIN}/integrations"})
    response = await client.receive_json()
    assert response["error"]["code"] == "unauthorized"


async def test_panel_is_registered(hass: HomeAssistant, config_dir: str) -> None:
    hass.config.components.add("frontend")
    # The real frontend isn't installed in tests: the web server and
    # panel_custom are stand-ins, and the call to them is checked.
    hass.http = type("FakeHttp", (), {"async_register_static_paths": AsyncMock()})()
    with patch(
        "custom_components.gitea_marketplace.panel.panel_custom.async_register_panel",
        new=AsyncMock(),
    ) as register:
        assert await async_setup_component(hass, DOMAIN, {})

    kwargs = register.await_args.kwargs
    assert kwargs["frontend_url_path"] == "gitea-marketplace"
    assert kwargs["sidebar_title"] == "Gitea Marketplace"
    assert kwargs["webcomponent_name"] == "gitea-marketplace-panel"
    assert kwargs["require_admin"] is True
    assert kwargs["module_url"].startswith("/gitea_marketplace_static/gitea-marketplace.js?v=")


async def test_unknown_integration_and_instance(ws) -> None:
    assert (await ws("integration", integration_id="nowhere/owner/repo/none"))["error"]["code"] == "not_found"
    for command, data in (
        ("settings/update", {"update_interval": 6}),
        ("repository/add", {"owner": "team", "name": "extra"}),
        ("repository/remove", {"owner": "team", "name": "extra"}),
    ):
        response = await ws(command, entry_id="not-an-entry", **data)
        assert response["error"]["code"] == "not_found", command


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (InstallError("The archive is broken"), "The archive is broken"),
        (RuntimeError("Something unexpected"), "RuntimeError: Something unexpected"),
    ],
)
async def test_failed_install_is_reported_to_the_panel(ws, hass: HomeAssistant, error: Exception, message: str) -> None:
    with patch.object(hass.data[DOMAIN], "async_install", side_effect=error):
        response = await ws("install", integration_id=EXAMPLE_ID, confirm=True)
    assert response["error"] == {"code": "install_failed", "message": message}


async def test_integration_whose_repository_is_gone_after_a_restart(ws, hass: HomeAssistant, gitea: FakeGitea) -> None:
    await ws("install", integration_id=EXAMPLE_ID, confirm=True)
    del gitea.repos["owner/example"]
    # A reload starts without the last known state, like a restart.
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    [row] = (await ws("integrations"))["result"]["integrations"]
    assert row["installed"] is True
    assert row["repository"] == "owner/example"
    assert row["repository_url"] is None
    # Its update entity is still there, named after the domain.
    assert hass.states.get("update.example").name == "example"


async def test_install_a_chosen_release_or_tag(ws, gitea: FakeGitea) -> None:
    repo = gitea.repos["owner/example"]
    repo.files["v1.0.0"] = integration_files("example", "1.0.0")
    repo.tags.append("v1.0.0")
    await ws("refresh")

    response = await ws("install", integration_id=EXAMPLE_ID, ref="v1.2.0", confirm=True)
    assert response["result"]["record"]["ref_type"] == "release"
    response = await ws("install", integration_id=EXAMPLE_ID, ref="v1.0.0", confirm=True)
    assert response["result"]["record"]["ref_type"] == "tag"
    assert response["result"]["record"]["installed_version"] == "1.0.0"


async def test_install_an_unknown_integration(ws) -> None:
    response = await ws("install", integration_id="nowhere/owner/repo/none", confirm=True)
    assert response["error"] == {"code": "install_failed", "message": "Unknown integration: nowhere/owner/repo/none"}
