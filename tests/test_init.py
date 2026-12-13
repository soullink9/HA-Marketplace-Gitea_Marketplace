"""Setting up, unloading and migrating a config entry."""

from unittest.mock import patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant

from custom_components.gitea_marketplace.api import GiteaAuthError, GiteaConnectionError
from custom_components.gitea_marketplace.const import (
    CONF_DISCOVERY,
    CONF_NAME,
    CONF_OWNER,
    CONF_REF,
    CONF_REPOSITORIES,
    DOMAIN,
)

from .conftest import make_entry, setup_entry
from .fake_gitea import INSTANCE, FakeGitea, FakeRepo, integration_files


async def test_setup_and_unload(hass: HomeAssistant, gitea: FakeGitea, config_dir: str) -> None:
    entry = await setup_entry(hass)
    assert entry.state is ConfigEntryState.LOADED
    assert hass.data[DOMAIN].coordinators[entry.entry_id] is entry.runtime_data

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert entry.entry_id not in hass.data[DOMAIN].coordinators


async def test_unreachable_server_retries_later(hass: HomeAssistant, gitea: FakeGitea, config_dir: str) -> None:
    gitea.fail_with = GiteaConnectionError("down")
    entry = make_entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY
    # The reason shown in Home Assistant comes from the translations.
    assert entry.reason is not None
    assert "Could not read the repositories from Gitea" in entry.reason


async def test_rejected_token_needs_reauthentication(hass: HomeAssistant, gitea: FakeGitea, config_dir: str) -> None:
    gitea.valid_token = "rotated-token"
    entry = make_entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert [flow["context"]["source"] for flow in hass.config_entries.flow.async_progress()] == ["reauth"]


async def test_current_entry_version_needs_no_migration(hass: HomeAssistant, gitea: FakeGitea, config_dir: str) -> None:
    entry = make_entry()
    entry.add_to_hass(hass)
    assert (entry.version, entry.minor_version) == (1, 1)
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.LOADED


async def test_entry_from_a_newer_version_is_refused(hass: HomeAssistant, gitea: FakeGitea, config_dir: str) -> None:
    """After a downgrade, an entry saved in a newer format is not guessed at."""
    entry = make_entry()
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(entry, version=2)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.MIGRATION_ERROR


async def test_token_rejected_while_reading_a_repository(
    hass: HomeAssistant, gitea: FakeGitea, config_dir: str
) -> None:
    gitea.add(FakeRepo("team", "thing")).set_branch("main", integration_files("thing"), "a" * 40)
    entry = await setup_entry(
        hass, {CONF_DISCOVERY: False, CONF_REPOSITORIES: [{CONF_OWNER: "team", CONF_NAME: "thing", CONF_REF: None}]}
    )

    gitea.valid_token = "rotated-token"
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert not entry.runtime_data.last_update_success
    assert [flow["context"]["source"] for flow in hass.config_entries.flow.async_progress()] == ["reauth"]


async def test_token_rejected_while_scanning(hass: HomeAssistant, gitea: FakeGitea, config_dir: str) -> None:
    gitea.add(FakeRepo("team", "thing")).set_branch("main", integration_files("thing"), "a" * 40)
    entry = await setup_entry(hass)

    with patch.object(gitea, "list_releases", side_effect=GiteaAuthError("rejected")):
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()

    assert not entry.runtime_data.last_update_success
    assert [flow["context"]["source"] for flow in hass.config_entries.flow.async_progress()] == ["reauth"]


async def test_one_unreadable_repository_keeps_its_last_state(
    hass: HomeAssistant, gitea: FakeGitea, config_dir: str
) -> None:
    gitea.add(FakeRepo("team", "thing")).set_branch("main", integration_files("thing"), "a" * 40)
    gitea.add(FakeRepo("team", "other")).set_branch("main", integration_files("other"), "b" * 40)
    entry = await setup_entry(hass)
    coordinator = entry.runtime_data
    before = coordinator.find_repository(f"{INSTANCE}/team/thing")

    real = gitea.list_releases

    async def flaky(owner: str, name: str):
        if name == "thing":
            raise GiteaConnectionError("down")
        return await real(owner, name)

    with patch.object(gitea, "list_releases", side_effect=flaky):
        await coordinator.async_refresh()

    assert coordinator.last_update_success
    assert coordinator.find_repository(f"{INSTANCE}/team/thing") is before
    assert coordinator.find_repository(f"{INSTANCE}/team/other") is not None
