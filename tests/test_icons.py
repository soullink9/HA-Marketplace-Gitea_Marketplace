"""Icons of integrations, cards and themes: data: URLs for the panel, pictures for the update entities."""

import base64
from http import HTTPStatus
from pathlib import Path

from homeassistant.const import ATTR_ENTITY_PICTURE
from homeassistant.core import HomeAssistant
import pytest

from custom_components.gitea_marketplace.api import GiteaResponseError
from custom_components.gitea_marketplace.const import DOMAIN, MAX_ICON_BYTES
from custom_components.gitea_marketplace.icons import OWN_ICON, PNG_SIGNATURE, png_data_url
from custom_components.gitea_marketplace.models import integration_id

from .conftest import setup_entry
from .fake_gitea import INSTANCE, FakeGitea, FakeRepo, integration_files
from .test_cards_themes import HACS, THEME_HACS, theme_yaml

EXAMPLE_ID = integration_id(f"{INSTANCE}/owner/example", "example")
ICON = PNG_SIGNATURE + b"remote icon"
CARD_KEY = "card:fancy-card"
CARD_ID = integration_id(f"{INSTANCE}/owner/fancy-card", CARD_KEY)
THEME_ID = integration_id(f"{INSTANCE}/owner/night-theme", "theme:night")
CARD_FILES = {"hacs.json": HACS, "fancy-card.js": b"// card"}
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
        await client.send_json({"id": next(counter), "type": f"{DOMAIN}/icon", "integration_id": identifier})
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


# ----------------------------------------------------------------------
# Cards and themes: icon.png or brand/icon.png in their repository


@pytest.fixture
async def card(hass: HomeAssistant, gitea: FakeGitea, config_dir: str) -> FakeRepo:
    """A card with releases to add icons to; the tests set the entry up themselves."""
    repo = gitea.add(FakeRepo("owner", "fancy-card"))
    repo.add_release("v1.0.0", dict(CARD_FILES))
    return repo


async def install(hass: HomeAssistant, identifier: str) -> None:
    await hass.data[DOMAIN].async_install(identifier)
    await hass.async_block_till_done()


@pytest.mark.parametrize("path", ["icon.png", "brand/icon.png"])
async def test_card_icon_in_the_panel(hass: HomeAssistant, hass_ws_client, gitea, card: FakeRepo, path: str) -> None:
    card.files["v1.0.0"][path] = ICON
    await setup_entry(hass)
    client = await hass_ws_client(hass)
    for number in (1, 2):
        await client.send_json({"id": number, "type": f"{DOMAIN}/icon", "integration_id": CARD_ID})
        assert (await client.receive_json())["result"]["icon"] == data_url(ICON)
    # Kept after the first request.
    assert icon_reads(gitea) == (1 if path == "icon.png" else 2)


async def test_card_icon_falls_back_to_brand(hass: HomeAssistant, card: FakeRepo) -> None:
    """An icon.png that is no PNG does not hide a good brand/icon.png."""
    card.files["v1.0.0"] |= {"icon.png": b"<svg/>", "brand/icon.png": ICON}
    await setup_entry(hass)
    marketplace = hass.data[DOMAIN]
    assert await marketplace.icons.async_icon(marketplace.find_integration(CARD_ID)) == data_url(ICON)


async def test_card_without_icon(hass: HomeAssistant, gitea: FakeGitea, card: FakeRepo) -> None:
    await setup_entry(hass)
    marketplace = hass.data[DOMAIN]
    for _ in range(2):
        assert await marketplace.icons.async_icon(marketplace.find_integration(CARD_ID)) is None
    assert icon_reads(gitea) == 2  # both places, once


async def test_theme_update_picture(
    hass: HomeAssistant, hass_client_no_auth, gitea: FakeGitea, config_dir: str
) -> None:
    repo = gitea.add(FakeRepo("owner", "night-theme"))
    files = {"hacs.json": THEME_HACS, "themes/night.yaml": theme_yaml(), "brand/icon.png": ICON}
    repo.add_release("v1.0.0", files)
    await setup_entry(hass)
    await install(hass, THEME_ID)
    picture = hass.states.get("update.theme_night").attributes[ATTR_ENTITY_PICTURE]
    assert picture.startswith(f"/api/{DOMAIN}/picture/theme/night.png?v=1.0.0&authSig=")
    response = await (await hass_client_no_auth()).get(picture)
    assert response.status == HTTPStatus.OK
    assert await response.read() == ICON


async def test_card_update_picture_follows_the_offer(
    hass: HomeAssistant, hass_client_no_auth, gitea: FakeGitea, card: FakeRepo
) -> None:
    await setup_entry(hass)
    await install(hass, CARD_ID)
    client = await hass_client_no_auth()

    # Without an icon: Gitea Marketplace's own, which the browser doesn't keep.
    picture = hass.states.get("update.card_fancy_card").attributes[ATTR_ENTITY_PICTURE]
    response = await client.get(picture)
    assert await response.read() == OWN_ICON.read_bytes()
    assert response.headers["Cache-Control"] == "no-store"
    # Not without the signature.
    response = await client.get(picture.split("&authSig=")[0])
    assert response.status == HTTPStatus.UNAUTHORIZED

    # The new release brings one.
    card.add_release("v2.0.0", {**CARD_FILES, "icon.png": ICON})
    for coordinator in hass.data[DOMAIN].coordinators.values():
        await coordinator.async_refresh()
    await hass.async_block_till_done()
    picture = hass.states.get("update.card_fancy_card").attributes[ATTR_ENTITY_PICTURE]
    assert "?v=2.0.0&" in picture
    response = await client.get(picture)
    assert await response.read() == ICON


async def test_card_icon_error_is_not_kept(
    hass: HomeAssistant, gitea: FakeGitea, card: FakeRepo, monkeypatch: pytest.MonkeyPatch
) -> None:
    card.files["v1.0.0"]["icon.png"] = ICON
    await setup_entry(hass)
    marketplace = hass.data[DOMAIN]
    location = marketplace.find_integration(CARD_ID)

    async def fail(*args: object, **kwargs: object) -> bytes:
        raise GiteaResponseError("down")

    with monkeypatch.context() as patched:
        patched.setattr(gitea, "get_file", fail)
        assert await marketplace.icons.async_icon(location) is None
    assert await marketplace.icons.async_icon(location) == data_url(ICON)


async def test_no_picture_for_cards_not_installed(hass: HomeAssistant, hass_client, card: FakeRepo) -> None:
    await setup_entry(hass)
    client = await hass_client()
    for name in ("card/fancy-card", "theme/night", "other/thing"):
        response = await client.get(f"/api/{DOMAIN}/picture/{name}.png")
        assert response.status == HTTPStatus.NOT_FOUND
