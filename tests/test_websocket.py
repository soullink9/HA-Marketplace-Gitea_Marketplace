"""The panel's WebSocket commands and the panel registration."""

import asyncio
import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
import pytest

from custom_components.gitea_marketplace.api import GiteaConnectionError
from custom_components.gitea_marketplace.const import (
    CONF_INCLUDE_PUBLIC_REPOSITORIES,
    DOMAIN,
)
from custom_components.gitea_marketplace.installer import InstallError
from custom_components.gitea_marketplace.models import integration_id

from .conftest import setup_entry
from .fake_gitea import INSTANCE, FakeGitea, FakeRepo, integration_files, manifest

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


async def test_no_settings_commands(ws) -> None:
    """Settings live in the integration's options; the panel can't change them."""
    for command in ("settings", "settings/update", "repository/add", "repository/remove"):
        response = await ws(command)
        assert response["error"]["code"] == "unknown_command", command


async def test_refresh(ws, gitea: FakeGitea) -> None:
    repo = gitea.add(FakeRepo("owner", "second"))
    repo.set_branch("main", integration_files("second"), "f" * 40)
    response = await ws("refresh")
    assert {row["domain"] for row in response["result"]["integrations"]} == {"example", "second"}
    assert response["result"]["done"] is True
    # Both repositories were counted and read.
    assert response["result"]["progress"] == {"done": 2, "total": 2}


async def test_slow_check_answers_early_and_goes_on(ws, hass: HomeAssistant) -> None:
    """A long check doesn't keep the panel waiting; asking again joins it."""
    release = asyncio.Event()
    started = 0

    async def slow_refresh() -> None:
        nonlocal started
        started += 1
        await release.wait()

    marketplace = hass.data[DOMAIN]
    [coordinator] = marketplace.coordinators.values()
    with (
        patch("custom_components.gitea_marketplace.websocket.CHECK_FOR_UPDATES_WAIT_SECONDS", 0.01),
        patch.object(coordinator, "async_refresh", slow_refresh),
    ):
        first = await ws("refresh")
        assert first["success"]
        assert first["result"]["done"] is False
        assert first["result"]["progress"] == {"done": 0, "total": 0}
        # What is known so far is still listed.
        assert [row["domain"] for row in first["result"]["integrations"]] == ["example"]

        # Pressing the button again joins the running check.
        second = await ws("refresh")
        assert second["result"]["done"] is False
        assert started == 1

        # The panel's follow-up after the check ended doesn't start another.
        release.set()
        await hass.async_block_till_done(wait_background_tasks=True)
        third = await ws("refresh", follow_up=True)
        assert third["result"]["done"] is True
        assert started == 1

        # A new press starts a new check.
        fourth = await ws("refresh")
        assert fourth["result"]["done"] is True
        assert started == 2


async def test_failed_check_is_reported(ws, hass: HomeAssistant) -> None:
    [coordinator] = hass.data[DOMAIN].coordinators.values()
    with patch.object(coordinator, "async_refresh", AsyncMock(side_effect=RuntimeError("boom"))):
        response = await ws("refresh")
    assert response["success"] is False


async def test_public_repositories_of_other_accounts(ws, hass: HomeAssistant, gitea: FakeGitea) -> None:
    public = gitea.add(FakeRepo("stranger", "shared", private=False, member=False))
    public.set_branch("main", integration_files("shared"), "c" * 40)
    hidden = gitea.add(FakeRepo("stranger", "secret", member=False))
    hidden.set_branch("main", integration_files("secret"), "d" * 40)

    response = await ws("refresh")
    assert {row["domain"] for row in response["result"]["integrations"]} == {"example", "shared"}

    # Ticked off in the options: only the account's own repositories.
    [entry] = hass.config_entries.async_entries(DOMAIN)
    hass.config_entries.async_update_entry(entry, options={**entry.options, CONF_INCLUDE_PUBLIC_REPOSITORIES: False})
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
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
    # The real frontend isn't installed in tests: panel_custom and the static
    # path registration are stand-ins, and the calls to them are checked.
    with (
        patch(
            "custom_components.gitea_marketplace.panel.panel_custom.async_register_panel",
            new=AsyncMock(),
        ) as register,
        patch(
            "homeassistant.components.http.HomeAssistantHTTP.async_register_static_paths", new=AsyncMock()
        ) as register_static_paths,
    ):
        assert await async_setup_component(hass, DOMAIN, {})

    kwargs = register.await_args.kwargs
    assert kwargs["frontend_url_path"] == "gitea-marketplace"
    assert kwargs["sidebar_title"] == "Gitea Marketplace"
    assert kwargs["webcomponent_name"] == "gitea-marketplace-panel"
    assert kwargs["require_admin"] is True
    version = json.loads(
        (Path(__file__).parent.parent / "custom_components/gitea_marketplace/manifest.json").read_text()
    )["version"]
    # Every panel file is under a versioned path, so an update never mixes cached old modules with new ones.
    assert kwargs["module_url"] == f"/gitea_marketplace_static/{version}/gitea-marketplace.js"
    [paths] = register_static_paths.await_args.args[-1:]
    assert paths[0].url_path == f"/gitea_marketplace_static/{version}"
    assert paths[0].cache_headers is True


async def test_unknown_integration(ws) -> None:
    assert (await ws("integration", integration_id="nowhere/owner/repo/none"))["error"]["code"] == "not_found"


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


async def test_details_read_the_tags(ws, gitea: FakeGitea) -> None:
    """A sync leaves the tags out; the details read them, and do without when that fails."""
    repo = gitea.repos["owner/example"]
    repo.tags.append("v1.0.0")
    await ws("refresh")
    assert "list_tags" not in {name for name, _ in gitea.calls}

    gitea.fail_with = GiteaConnectionError("down")
    details = (await ws("integration", integration_id=EXAMPLE_ID))["result"]
    assert details["tags"] == []
    assert details["releases"]

    gitea.fail_with = None
    gitea.calls.clear()
    for _ in range(2):
        assert (await ws("integration", integration_id=EXAMPLE_ID))["result"]["tags"] == ["v1.0.0"]
    # Kept until the next sync.
    assert [name for name, _ in gitea.calls].count("list_tags") == 1


async def test_install_an_unknown_integration(ws) -> None:
    response = await ws("install", integration_id="nowhere/owner/repo/none", confirm=True)
    assert response["error"] == {"code": "install_failed", "message": "Unknown integration: nowhere/owner/repo/none"}
