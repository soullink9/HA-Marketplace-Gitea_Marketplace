"""Brand icons of integrations, served to the panel as data: URLs."""

from __future__ import annotations

import base64
from pathlib import Path

import pytest
from homeassistant.core import HomeAssistant

from custom_components.gitea_marketplace.const import DOMAIN, MAX_ICON_BYTES
from custom_components.gitea_marketplace.icons import PNG_SIGNATURE, png_data_url
from custom_components.gitea_marketplace.models import integration_id

from .conftest import setup_entry
from .fake_gitea import INSTANCE, FakeGitea, FakeRepo, integration_files

EXAMPLE_ID = integration_id(f"{INSTANCE}/owner/example", "example")
ICON = PNG_SIGNATURE + b"remote icon"
LOCAL_ICON = PNG_SIGNATURE + b"local icon"


def data_url(data: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(data).decode()


def test_only_small_pngs_are_accepted() -> None:
    assert png_data_url(ICON) == data_url(ICON)
    assert png_data_url(None) is None
    assert png_data_url(b"<svg onload=alert(1)>") is None
    assert png_data_url(PNG_SIGNATURE + b"x" * MAX_ICON_BYTES) is None


@pytest.fixture
async def setup(hass: HomeAssistant, hass_ws_client, gitea: FakeGitea, config_dir: str):
    repo = gitea.add(FakeRepo("owner", "example"))
    files = integration_files("example", "1.2.0")
    files["custom_components/example/brand/icon.png"] = ICON
    repo.set_branch("main", integration_files("example"), "a" * 40)
    repo.add_release("v1.2.0", files)
    await setup_entry(hass)
    client = await hass_ws_client(hass)
    counter = iter(range(1, 1000))

    async def icon(identifier: str):
        await client.send_json(
            {"id": next(counter), "type": f"{DOMAIN}/icon", "integration_id": identifier}
        )
        response = await client.receive_json()
        assert response["success"]
        return response["result"]["icon"]

    return icon, gitea, repo


def icon_reads(gitea: FakeGitea) -> int:
    return sum(1 for name, args in gitea.calls if name == "get_file" and args[2].endswith("icon.png"))


async def test_icon_from_gitea_is_cached(setup) -> None:
    icon, gitea, _repo = setup
    assert await icon(EXAMPLE_ID) == data_url(ICON)
    assert await icon(EXAMPLE_ID) == data_url(ICON)
    assert icon_reads(gitea) == 1
    [call] = [args for name, args in gitea.calls if name == "get_file" and args[2].endswith("icon.png")]
    assert call == ("owner", "example", "custom_components/example/brand/icon.png", "v1.2.0")


async def test_no_icon(setup) -> None:
    icon, gitea, repo = setup
    del repo.files["v1.2.0"]["custom_components/example/brand/icon.png"]
    assert await icon(EXAMPLE_ID) is None
    assert await icon(EXAMPLE_ID) is None
    assert icon_reads(gitea) == 1


async def test_local_icon_wins(setup, config_dir: str) -> None:
    icon, gitea, _repo = setup
    brand = Path(config_dir) / "custom_components" / "example" / "brand"
    brand.mkdir(parents=True)
    (brand / "icon.png").write_bytes(LOCAL_ICON)
    assert await icon(EXAMPLE_ID) == data_url(LOCAL_ICON)
    assert icon_reads(gitea) == 0


async def test_unknown_integration(setup, config_dir: str) -> None:
    icon, _gitea, _repo = setup
    assert await icon(f"{INSTANCE}/owner/gone#gone") is None
    # A domain that isn't a valid domain never reaches the file system.
    assert await icon(f"{INSTANCE}/owner/gone#../../secrets") is None
