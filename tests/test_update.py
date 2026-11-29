"""Update entities, synchronisation and the restart notice."""

from __future__ import annotations

from datetime import timedelta

import pytest
from homeassistant.components.update import ATTR_LATEST_VERSION, ATTR_RELEASE_SUMMARY, ATTR_RELEASE_URL
from homeassistant.const import ATTR_ENTITY_ID, STATE_OFF, STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.gitea_marketplace.api import GiteaConnectionError
from custom_components.gitea_marketplace.const import CONF_DISCOVERY, CONF_INCLUDE_PRERELEASES, DOMAIN
from custom_components.gitea_marketplace.installer import restart_issue_id
from custom_components.gitea_marketplace.manager import GiteaMarketplace
from custom_components.gitea_marketplace.models import integration_id

from .conftest import setup_entry
from .fake_gitea import INSTANCE, FakeGitea, FakeRepo, integration_files, make_zip

EXAMPLE_ID = integration_id(f"{INSTANCE}/owner/example", "example")


def example_repo(gitea: FakeGitea) -> FakeRepo:
    repo = gitea.add(FakeRepo("owner", "example"))
    repo.set_branch("main", integration_files("example", "1.3.0-dev"), "a" * 40)
    repo.add_release("v1.2.0", integration_files("example", "1.2.0"), body="First release")
    return repo


async def refresh(hass: HomeAssistant) -> None:
    for coordinator in hass.data[DOMAIN].coordinators.values():
        await coordinator.async_refresh()
    await hass.async_block_till_done()


async def install(hass: HomeAssistant, ref: str | None = None) -> None:
    marketplace: GiteaMarketplace = hass.data[DOMAIN]
    await marketplace.async_install(EXAMPLE_ID, ref=ref)
    await hass.async_block_till_done()


async def test_entity_per_managed_integration(hass: HomeAssistant, gitea: FakeGitea, config_dir: str) -> None:
    example_repo(gitea)
    await setup_entry(hass)
    assert hass.states.get("update.example") is None  # discovered, not installed

    await install(hass)

    state = hass.states.get("update.example")
    assert state.state == STATE_OFF
    assert state.attributes["installed_version"] == "1.2.0"
    assert state.attributes[ATTR_LATEST_VERSION] == "1.2.0"
    assert state.attributes["repository"] == "owner/example"


async def test_new_release_detection(hass: HomeAssistant, gitea: FakeGitea, config_dir: str) -> None:
    repo = example_repo(gitea)
    await setup_entry(hass)
    await install(hass)

    repo.add_release("v1.3.0", integration_files("example", "1.3.0"), body="Fixed sensor availability")
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(hours=25))
    # Scheduled refreshes run as background tasks.
    await hass.async_block_till_done(wait_background_tasks=True)

    state = hass.states.get("update.example")
    assert state.state == STATE_ON
    assert state.attributes[ATTR_LATEST_VERSION] == "1.3.0"
    assert state.attributes[ATTR_RELEASE_SUMMARY] == "Fixed sensor availability"
    assert state.attributes[ATTR_RELEASE_URL].endswith("/owner/example/releases/tag/v1.3.0")


async def test_no_update_available(hass: HomeAssistant, gitea: FakeGitea, config_dir: str) -> None:
    repo = example_repo(gitea)
    await setup_entry(hass)
    await install(hass)
    # An older release appearing later is never offered (no downgrades).
    repo.add_release("v1.0.0", integration_files("example", "1.0.0"))
    await refresh(hass)
    assert hass.states.get("update.example").state == STATE_OFF


async def test_prerelease_detection(hass: HomeAssistant, gitea: FakeGitea, config_dir: str) -> None:
    repo = example_repo(gitea)
    repo.add_release("v1.3.0b1", integration_files("example", "1.3.0b1"), prerelease=True)

    await setup_entry(hass)
    await install(hass)
    assert hass.states.get("update.example").state == STATE_OFF

    entry = hass.config_entries.async_entries(DOMAIN)[0]
    hass.config_entries.async_update_entry(entry, options={**entry.options, CONF_INCLUDE_PRERELEASES: True})
    # As the panel does it: the running coordinator syncs with the new options.
    await entry.runtime_data.async_apply_options()
    await hass.async_block_till_done()

    state = hass.states.get("update.example")
    assert state.state == STATE_ON
    assert state.attributes[ATTR_LATEST_VERSION] == "1.3.0b1"


async def test_branch_based_installation(hass: HomeAssistant, gitea: FakeGitea, config_dir: str) -> None:
    repo = example_repo(gitea)
    await setup_entry(hass)
    await install(hass, ref="main")

    state = hass.states.get("update.example")
    assert state.attributes["installed_version"] == "main@aaaaaaa"
    assert state.attributes["development"] is True

    repo.set_branch("main", integration_files("example", "1.3.0-dev"), "b" * 40)
    await refresh(hass)

    state = hass.states.get("update.example")
    assert state.state == STATE_ON
    assert state.attributes[ATTR_LATEST_VERSION] == "main@bbbbbbb"


async def test_install_update_and_restart_notice(hass: HomeAssistant, gitea: FakeGitea, config_dir: str) -> None:
    repo = example_repo(gitea)
    await setup_entry(hass)
    await install(hass)
    ir.async_get(hass).async_delete(DOMAIN, restart_issue_id("example"))
    repo.add_release("v1.3.0", integration_files("example", "1.3.0"))
    await refresh(hass)

    await hass.services.async_call("update", "install", {ATTR_ENTITY_ID: "update.example"}, blocking=True)
    await hass.async_block_till_done()

    state = hass.states.get("update.example")
    assert state.state == STATE_OFF
    assert state.attributes["installed_version"] == "1.3.0"
    assert ir.async_get(hass).async_get_issue(DOMAIN, restart_issue_id("example")) is not None


async def test_failed_update_is_reported(hass: HomeAssistant, gitea: FakeGitea, config_dir: str) -> None:
    repo = example_repo(gitea)
    await setup_entry(hass)
    await install(hass)
    repo.add_release("v1.3.0", integration_files("example", "1.3.0"))
    repo.archive_override["v1.3.0"] = make_zip({"README.md": b"nothing here"}, top="example")
    await refresh(hass)

    with pytest.raises(HomeAssistantError, match="Updating example failed"):
        await hass.services.async_call("update", "install", {ATTR_ENTITY_ID: "update.example"}, blocking=True)

    state = hass.states.get("update.example")
    assert state.attributes["installed_version"] == "1.2.0"
    assert state.attributes["in_progress"] is False


async def test_uninstall_removes_entity(hass: HomeAssistant, gitea: FakeGitea, config_dir: str) -> None:
    example_repo(gitea)
    await setup_entry(hass)
    await install(hass)

    await hass.data[DOMAIN].async_uninstall("example")
    await hass.async_block_till_done()

    assert hass.states.get("update.example") is None


async def test_installed_repositories_followed_without_discovery(
    hass: HomeAssistant, gitea: FakeGitea, config_dir: str
) -> None:
    repo = example_repo(gitea)
    await setup_entry(hass)
    await install(hass)

    entry = hass.config_entries.async_entries(DOMAIN)[0]
    hass.config_entries.async_update_entry(entry, options={**entry.options, CONF_DISCOVERY: False})
    await hass.async_block_till_done()
    repo.add_release("v1.3.0", integration_files("example", "1.3.0"))
    await refresh(hass)

    assert hass.states.get("update.example").state == STATE_ON


async def test_temporary_failure_keeps_entities(hass: HomeAssistant, gitea: FakeGitea, config_dir: str) -> None:
    example_repo(gitea)
    await setup_entry(hass)
    await install(hass)

    gitea.fail_with = GiteaConnectionError("down")
    await refresh(hass)
    assert hass.states.get("update.example").state == "unavailable"

    gitea.fail_with = None
    await refresh(hass)
    assert hass.states.get("update.example").state == STATE_OFF


async def test_status_sensors(hass: HomeAssistant, gitea: FakeGitea, config_dir: str) -> None:
    repo = example_repo(gitea)
    await setup_entry(hass)
    await install(hass)
    repo.add_release("v1.3.0", integration_files("example", "1.3.0"))
    await refresh(hass)

    integrations = [s for s in hass.states.async_all("sensor") if s.entity_id.endswith("_integrations")]
    updates = [s for s in hass.states.async_all("sensor") if s.entity_id.endswith("_updates")]
    assert integrations[0].state == "1"
    assert updates[0].state == "1"
    assert updates[0].attributes["domains"] == ["example"]
