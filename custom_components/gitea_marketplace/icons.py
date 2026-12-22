"""Icons of integrations, cards and themes, for the panel and the update entities.

An integration's icon is <integration>/brand/icon.png, the same file Home
Assistant shows for a custom integration. It is read from
custom_components/<domain>/brand/icon.png when the integration is on disk,
otherwise from the repository on Gitea at the version that would be
installed. A dashboard card or a theme has its icon in its repository, as
icon.png or brand/icon.png, read at the version on offer; it is not part of
the installed files. Icons are handed to the panel as data: URLs through the
WebSocket API, so the browser never talks to Gitea (and never needs the
access token) and no outside icon service is asked.

Only PNG files up to MAX_ICON_BYTES are accepted. Results, including "no
icon", are kept in memory per item and version, so each icon is fetched from
Gitea at most once per version.

The update entities show a picture in Settings > Updates. Without one, Home
Assistant shows the brand icon of the integration that owns the entity,
which is Gitea Marketplace for every update. So each integration update
shows the installed integration's own brand/icon.png (the integration
picture from images/ when it has none) and each blueprint update shows its own
icon (a PNG next to the blueprint file, see blueprints.py) or the generic
blueprint picture. A card or theme update shows the icon from its
repository, or Gitea Marketplace's own icon. All of them come from this Home
Assistant through PictureView; nothing is asked of Home Assistant's brands
server or any other outside service. A browser loads an entity picture without the access token, so
the entities hand out signed paths, the way Home Assistant's own media
links work. The signing secret lives only as long as Home Assistant runs,
and the entities write their state again after every start.
"""

import base64
from datetime import timedelta
import hashlib
from http import HTTPStatus
import logging
from pathlib import Path, PurePosixPath
import time
from typing import TYPE_CHECKING
from urllib.parse import quote, urlencode

from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from homeassistant.components.http.auth import async_sign_path
from homeassistant.core import HomeAssistant, callback

from .api import GiteaError
from .const import (
    BLUEPRINT_PICTURE,
    BRAND_ICON_PATH,
    CUSTOM_COMPONENTS,
    DOMAIN,
    IMAGES_DIRECTORY,
    INTEGRATION_PICTURE,
    KIND_CARD,
    KIND_INTEGRATION,
    KIND_THEME,
    MAX_ICON_BYTES,
    PICTURE_URL,
    REPOSITORY_ICON_PATHS,
)
from .models import integration_id, item_key, split_item_key
from .repository import is_valid_domain

if TYPE_CHECKING:
    from .manager import GiteaMarketplace, IntegrationLocation
    from .models import Integration

_LOGGER = logging.getLogger(__name__)

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

IMAGES = Path(__file__).parent / IMAGES_DIRECTORY
# Gitea Marketplace's own icon, for a card or theme without one.
OWN_ICON = Path(__file__).parent / BRAND_ICON_PATH

# A signed picture path is valid this long, and is signed again on the first
# state write after RESIGN_AFTER. The longest update interval is a week, so a
# path is always renewed well before it runs out.
SIGNATURE_LIFETIME = timedelta(days=30)
RESIGN_AFTER = timedelta(days=1)


def accepted_png(data: bytes | None) -> bytes | None:
    """Return data if it is an acceptable PNG, else None."""
    if not data or len(data) > MAX_ICON_BYTES or not data.startswith(PNG_SIGNATURE):
        return None
    return data


def png_data_url(data: bytes | None) -> str | None:
    """Return a data: URL for a PNG, or None if data is not an acceptable PNG."""
    if (data := accepted_png(data)) is None:
        return None
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


def _read_local(path: Path) -> bytes | None:
    try:
        if path.stat().st_size > MAX_ICON_BYTES:
            return None
        return path.read_bytes()
    except OSError:
        return None


class IconCache:
    """Finds and remembers the icons of integrations, cards and themes."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Start with an empty cache; icons are fetched on first request."""
        self._hass = hass
        self._custom_components = Path(hass.config.path(CUSTOM_COMPONENTS))
        self._cache: dict[tuple[str, str], bytes | None] = {}

    async def async_local_png(self, domain: str) -> bytes | None:
        """The PNG in custom_components/<domain>/brand, if it is there."""
        if not is_valid_domain(domain):
            return None
        local = await self._hass.async_add_executor_job(_read_local, self._custom_components / domain / BRAND_ICON_PATH)
        # Not cached: the file changes whenever the integration is updated.
        return accepted_png(local)

    async def async_local_icon(self, domain: str) -> str | None:
        """The icon in custom_components/<domain>/brand as a data: URL, if it is there."""
        return png_data_url(await self.async_local_png(domain))

    async def async_icon(self, location: IntegrationLocation) -> str | None:
        """Return an integration's, card's or theme's icon as a data: URL, or None if it has none."""
        if location.integration.kind == KIND_INTEGRATION:
            local = await self.async_local_icon(location.integration.domain)
            if local is not None:
                return local
        return png_data_url(await self.async_repository_png(location))

    async def async_repository_png(self, location: IntegrationLocation) -> bytes | None:
        """The icon in the repository at the version on offer, read once per version."""
        repository = location.repository
        available = repository.available
        ref = available.ref if available else repository.default_branch
        # By version, not ref: a branch keeps its name while its commits change.
        key = (integration_id(repository.id, location.integration.domain), available.version if available else ref)
        if key in self._cache:
            return self._cache[key]

        failed = False
        for path in repository_icon_paths(location.integration):
            try:
                data = await location.coordinator.client.get_file(
                    repository.owner, repository.name, path, ref, max_bytes=MAX_ICON_BYTES
                )
            except GiteaError as err:
                _LOGGER.debug("Could not read the icon %s of %s: %s", path, key[0], err)
                failed = True
                continue
            if (icon := accepted_png(data)) is not None:
                self._cache[key] = icon
                return icon
        if not failed:
            # After an error nothing is kept, so the next view tries again.
            self._cache[key] = None
        return None


def repository_icon_paths(item: Integration) -> list[str]:
    """Where an item's icon may be in its repository, in the order they are tried."""
    if item.kind == KIND_INTEGRATION:
        # The integration's directory in the repository ("" for content_in_root).
        return [str(PurePosixPath(item.path or ".", BRAND_ICON_PATH))]
    return list(REPOSITORY_ICON_PATHS)


# ----------------------------------------------------------------------
# Pictures of the update entities


def integration_picture_path(domain: str) -> str:
    """The unsigned path of an integration update's picture."""
    return f"{PICTURE_URL}/integration/{domain}.png"


def item_picture_path(key: str) -> str:
    """The unsigned path of a card's or theme's update picture, from its key ("card:<folder>")."""
    kind, folder = split_item_key(key)
    return f"{PICTURE_URL}/{kind}/{quote(folder)}.png"


def blueprint_picture_path(key: str | None = None, icon: bytes | None = None) -> str:
    """The unsigned path of a blueprint update's picture.

    With the blueprint's own icon, the path names the blueprint and a hash of
    the icon, so a new icon gets a new path; without one it is the generic
    blueprint picture.
    """
    if key is None or icon is None:
        return f"{PICTURE_URL}/{BLUEPRINT_PICTURE}"
    digest = hashlib.sha256(icon).hexdigest()[:12]
    return f"{PICTURE_URL}/{BLUEPRINT_PICTURE}?{urlencode({'blueprint': key, 'v': digest})}"


class SignedPicture:
    """An entity picture path, signed so a browser can load it without a token.

    The signed path is kept while the path stays the same, so writing the
    entity's state does not change the picture every time, and is renewed
    once a day.
    """

    def __init__(self) -> None:
        """Start without a signed path."""
        self._path: str | None = None
        self._signed: str | None = None
        self._signed_at = 0.0

    @callback
    def url(self, hass: HomeAssistant, path: str) -> str:
        """Return path, signed for the Home Assistant content user."""
        now = time.monotonic()
        if self._signed is None or path != self._path or now - self._signed_at > RESIGN_AFTER.total_seconds():
            self._signed = async_sign_path(hass, path, SIGNATURE_LIFETIME, use_content_user=True)
            self._path = path
            self._signed_at = now
        return self._signed


def _png_response(data: bytes | None, cache: str = "private, max-age=3600") -> web.Response:
    """A PNG, or "not found" without data.

    The pictures' paths change with the version, so a short private cache
    is safe.
    """
    if data is None:
        return web.Response(status=HTTPStatus.NOT_FOUND)
    return web.Response(body=data, content_type="image/png", headers={"Cache-Control": cache})


class PictureView(HomeAssistantView):
    """Serve the pictures of the update entities.

    Requests need Home Assistant's authentication; the entities hand out
    signed paths. Only what Gitea Marketplace installed has a picture here,
    so the view tells nothing about other integrations.
    """

    url = f"{PICTURE_URL}/integration/{{domain}}.png"
    extra_urls = [
        f"{PICTURE_URL}/{BLUEPRINT_PICTURE}",
        f"{PICTURE_URL}/{{kind:{KIND_CARD}|{KIND_THEME}}}/{{folder}}.png",
    ]
    name = f"api:{DOMAIN}:picture"
    requires_auth = True

    def __init__(self, hass: HomeAssistant) -> None:
        """Serve pictures for this Home Assistant."""
        self._hass = hass
        self._bundled: dict[Path, bytes | None] = {}

    async def _bundled_picture(self, path: Path) -> bytes | None:
        if path not in self._bundled:
            self._bundled[path] = await self._hass.async_add_executor_job(_read_local, path)
        return self._bundled[path]

    async def _item_picture(self, key: str) -> web.Response:
        """The icon of an installed card or theme, else Gitea Marketplace's own."""
        marketplace: GiteaMarketplace | None = self._hass.data.get(DOMAIN)
        record = marketplace.store.get(key) if marketplace is not None else None
        if marketplace is None or record is None:
            return web.Response(status=HTTPStatus.NOT_FOUND)
        location = marketplace.find_integration(integration_id(record.repository_id, key))
        data = await marketplace.icons.async_repository_png(location) if location is not None else None
        if data is not None:
            return _png_response(data)
        # Not kept by the browser: the server may only be out of reach now.
        return _png_response(await self._bundled_picture(OWN_ICON), cache="no-store")

    async def get(
        self, request: web.Request, domain: str | None = None, kind: str | None = None, folder: str | None = None
    ) -> web.Response:
        """Return the picture as a PNG."""
        if kind is not None and folder is not None:
            return await self._item_picture(item_key(kind, folder))
        if domain is None:
            # A blueprint's own icon (see blueprints.py), else the generic picture.
            data = None
            marketplace = self._hass.data.get(DOMAIN)
            key = request.query.get("blueprint")
            if key and marketplace is not None and marketplace.blueprints is not None:
                tracked = (marketplace.blueprints.data or {}).get(key)
                data = tracked.icon if tracked is not None else None
            if data is None:
                data = await self._bundled_picture(IMAGES / BLUEPRINT_PICTURE)
        else:
            marketplace = self._hass.data.get(DOMAIN)
            if not is_valid_domain(domain) or marketplace is None or marketplace.store.get(domain) is None:
                return web.Response(status=HTTPStatus.NOT_FOUND)
            data = await marketplace.icons.async_local_png(domain)
            if data is None:
                data = await self._bundled_picture(IMAGES / INTEGRATION_PICTURE)
        return _png_response(data)
