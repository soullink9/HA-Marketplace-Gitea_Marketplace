"""Diagnostics never contain the access token."""

from __future__ import annotations

import json

from homeassistant.core import HomeAssistant

from custom_components.gitea_marketplace.diagnostics import async_get_config_entry_diagnostics

from .conftest import setup_entry
from .fake_gitea import TOKEN, FakeGitea, FakeRepo, integration_files


async def test_token_is_redacted(hass: HomeAssistant, gitea: FakeGitea, config_dir: str) -> None:
    repo = gitea.add(FakeRepo("owner", "example"))
    repo.set_branch("main", integration_files("example"), "a" * 40)
    entry = await setup_entry(hass)

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)

    assert TOKEN not in json.dumps(diagnostics)
    assert diagnostics["repositories"][0]["integrations"] == ["example"]
