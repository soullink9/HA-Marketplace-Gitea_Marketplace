"""Registration of the Gitea Marketplace sidebar panel.

The panel is a plain JavaScript web component in frontend/, served as
static files by Home Assistant's own web server and registered through
panel_custom, the supported way for integrations to add a panel. Home
Assistant Core and the Marketplace's own panel are left untouched.
"""

from __future__ import annotations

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
    return manifest["version"]


async def async_register_panel(hass: HomeAssistant) -> None:
    """Serve frontend/ and brand/, and add the panel to the sidebar (administrators only)."""
    version = await hass.async_add_executor_job(_version)
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(STATIC_URL, str(FRONTEND_DIRECTORY), cache_headers=False),
            StaticPathConfig(BRAND_URL, str(BRAND_DIRECTORY), cache_headers=False),
        ]
    )
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL_PATH,
        webcomponent_name=PANEL_COMPONENT,
        sidebar_title=PANEL_TITLE,
        sidebar_icon=PANEL_ICON,
        # The version in the URL makes browsers load the new panel after an
        # update instead of a cached copy.
        module_url=f"{STATIC_URL}/{ENTRY_MODULE}?v={version}",
        require_admin=True,
        config={},
    )
