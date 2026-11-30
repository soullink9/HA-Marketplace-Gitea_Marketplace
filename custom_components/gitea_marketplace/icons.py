"""Brand icons of integrations, for the panel.

An integration's icon is <integration>/brand/icon.png, the same file Home
Assistant shows for a custom integration. It is read from
custom_components/<domain>/brand/icon.png when the integration is on disk,
otherwise from the repository on Gitea at the version that would be
installed. Icons are handed to the panel as data: URLs through the
WebSocket API, so the browser never talks to Gitea (and never needs the
access token) and no outside icon service is asked.

Only PNG files up to MAX_ICON_BYTES are accepted. Results, including "no
icon", are kept in memory per integration and ref, so each icon is fetched
from Gitea at most once per version.
"""

import base64
import logging
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

from homeassistant.core import HomeAssistant

from .api import GiteaError
from .const import BRAND_ICON_PATH, CUSTOM_COMPONENTS, MAX_ICON_BYTES
from .repository import is_valid_domain

if TYPE_CHECKING:
    from .manager import IntegrationLocation

_LOGGER = logging.getLogger(__name__)

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def png_data_url(data: bytes | None) -> str | None:
    """Return a data: URL for a PNG, or None if data is not an acceptable PNG."""
    if not data or len(data) > MAX_ICON_BYTES or not data.startswith(PNG_SIGNATURE):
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
    """Finds and remembers integration icons."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Start with an empty cache; icons are fetched on first request."""
        self._hass = hass
        self._custom_components = Path(hass.config.path(CUSTOM_COMPONENTS))
        self._cache: dict[tuple[str, str], str | None] = {}

    async def async_local_icon(self, domain: str) -> str | None:
        """The icon in custom_components/<domain>/brand, if it is there."""
        if not is_valid_domain(domain):
            return None
        local = await self._hass.async_add_executor_job(_read_local, self._custom_components / domain / BRAND_ICON_PATH)
        # Not cached: the file changes whenever the integration is updated.
        return png_data_url(local)

    async def async_icon(self, location: IntegrationLocation, integration_id: str) -> str | None:
        """Return the integration's icon as a data: URL, or None if it has none."""
        local = await self.async_local_icon(location.integration.domain)
        if local is not None:
            return local

        repository = location.repository
        ref = repository.available.ref if repository.available else repository.default_branch
        key = (integration_id, ref)
        if key in self._cache:
            return self._cache[key]

        # The integration's directory in the repository ("" for content_in_root).
        path = str(PurePosixPath(location.integration.path or ".", BRAND_ICON_PATH))
        try:
            data = await location.coordinator.client.get_file(
                repository.owner, repository.name, path, ref, max_bytes=MAX_ICON_BYTES
            )
        except GiteaError as err:
            # Not cached, so the next view tries again.
            _LOGGER.debug("Could not read the icon of %s: %s", integration_id, err)
            return None
        icon = png_data_url(data)
        self._cache[key] = icon
        return icon
