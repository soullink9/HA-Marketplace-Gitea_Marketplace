"""Registration of the Gitea Marketplace sidebar panel.

The panel is a plain JavaScript web component in frontend/, served as
static files by Home Assistant's own web server and registered through
panel_custom, the supported way for integrations to add a panel. Home
Assistant Core and the Marketplace's own panel are left untouched.
"""

import json
from pathlib import Path

from homeassistant.components import panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant

from .const import (
    BRAND_URL,
    MANIFEST_JSON,
    PANEL_COMPONENT,
    PANEL_ICON,
    PANEL_TITLE,
    PANEL_URL_PATH,
    STATIC_URL,
)

FRONTEND_DIRECTORY = Path(__file__).parent / "frontend"
BRAND_DIRECTORY = Path(__file__).parent / "brand"
ENTRY_MODULE = "gitea-marketplace.js"


def _version() -> str:
    manifest = json.loads((Path(__file__).parent / MANIFEST_JSON).read_text(encoding="utf-8"))
    version: str = manifest["version"]
    return version


async def async_register_panel(hass: HomeAssistant) -> None:
    """Serve frontend/ and brand/, and add the panel to the sidebar (administrators only)."""
    version = await hass.async_add_executor_job(_version)
    # frontend/ is served under a path with the version in it, so every
    # module the panel imports (lib/filter.js, views/..., not only the entry
    # module) has a new URL after an update. A browser can then never mix
    # cached files of the old version with new ones, and the files can be
    # cached for as long as the browser likes.
    frontend_url = f"{STATIC_URL}/{version}"
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(frontend_url, str(FRONTEND_DIRECTORY), cache_headers=True),
            StaticPathConfig(BRAND_URL, str(BRAND_DIRECTORY), cache_headers=False),
        ]
    )
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL_PATH,
        webcomponent_name=PANEL_COMPONENT,
        sidebar_title=PANEL_TITLE,
        sidebar_icon=PANEL_ICON,
        module_url=f"{frontend_url}/{ENTRY_MODULE}",
        require_admin=True,
        config={},
    )
