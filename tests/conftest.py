"""Shared fixtures."""

from __future__ import annotations

from collections.abc import Generator
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.gitea_marketplace.const import (
    CONF_DISCOVERY,
    CONF_INCLUDE_PRERELEASES,
    CONF_REPOSITORIES,
    CONF_TOKEN,
    CONF_UPDATE_INTERVAL,
    CONF_URL,
    CONF_USERNAME,
    CONF_VERIFY_SSL,
    DOMAIN,
)

from .fake_gitea import BASE_URL, INSTANCE, TOKEN, USERNAME, FakeGitea

pytest_plugins = "pytest_homeassistant_custom_component"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Load custom_components/ from this repository in every test."""
    yield


@pytest.fixture
def config_dir(hass: HomeAssistant, tmp_path) -> str:
    """Give Home Assistant an empty configuration directory per test."""
    hass.config.config_dir = str(tmp_path)
    return str(tmp_path)


@pytest.fixture
def gitea() -> Generator[FakeGitea]:
    """A fake Gitea that replaces GiteaClient wherever it is created."""
    fake = FakeGitea()

    def create(session, base_url, token):
        fake.token = token
        return fake

    with patch("custom_components.gitea_marketplace.GiteaClient", side_effect=create):
        yield fake


def make_entry(options: dict | None = None) -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title=f"{USERNAME} @ {INSTANCE}",
        unique_id=f"{INSTANCE}:{USERNAME}",
        data={
            CONF_URL: BASE_URL,
            CONF_USERNAME: USERNAME,
            CONF_TOKEN: TOKEN,
            CONF_VERIFY_SSL: True,
        },
        options={
            CONF_UPDATE_INTERVAL: 24,
            CONF_DISCOVERY: True,
            CONF_INCLUDE_PRERELEASES: False,
            CONF_REPOSITORIES: [],
            **(options or {}),
        },
    )


async def setup_entry(hass: HomeAssistant, options: dict | None = None) -> MockConfigEntry:
    entry = make_entry(options)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry
