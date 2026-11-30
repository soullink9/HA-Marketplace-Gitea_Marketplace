"""Diagnostics never contain the access token, the server's address or the account."""

import json

from homeassistant.core import HomeAssistant

from custom_components.gitea_marketplace.diagnostics import async_get_config_entry_diagnostics

from .conftest import setup_entry
from .fake_gitea import INSTANCE, TOKEN, USERNAME, FakeGitea, FakeRepo, integration_files


async def test_token_is_redacted(hass: HomeAssistant, gitea: FakeGitea, config_dir: str) -> None:
    repo = gitea.add(FakeRepo("owner", "example"))
    repo.set_branch("main", integration_files("example"), "a" * 40)
    entry = await setup_entry(hass)

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)

    dumped = json.dumps(diagnostics)
    for secret in (TOKEN, INSTANCE):
        assert secret not in dumped
    # The test account is called "homeassistant", a word hacs.json uses too,
    # so the username is checked where it would appear.
    assert diagnostics["entry"]["data"]["username"] == "**REDACTED**"
    assert USERNAME not in json.dumps(diagnostics["installed"])
    assert diagnostics["repositories"][0]["repository"] == "owner/example"
    assert diagnostics["repositories"][0]["integrations"] == ["example"]
