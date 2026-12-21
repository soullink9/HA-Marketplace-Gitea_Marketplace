"""Dashboard resources for cards, and the theme reload for themes.

A card is installed to <config>/www/gitea_marketplace/<folder>/ and served
by Home Assistant at /gitea_marketplace_files/<folder>/ (registered in
__init__.py, so a new card works without a restart). Dashboards only load a
card that is listed as a dashboard resource, so installing one adds

    /gitea_marketplace_files/<folder>/<module>?v=<version>

as a JavaScript module resource, an update changes the version in it (so
browsers load the new file instead of a cached one) and removing the card
removes the resource. This is the same list Settings > Dashboards >
Resources edits by hand.

Resources can only be changed this way when they are kept in storage, the
default. With `lovelace: resource_mode: yaml` they are in YAML, which Gitea
Marketplace never edits: the panel shows the line to add instead.

A theme is installed to <config>/themes/<folder>/. The frontend reads that
folder when configuration.yaml has

    frontend:
      themes: !include_dir_merge_named themes

and reload_themes picks up a new or changed theme without a restart.
"""

import logging
from pathlib import Path
from typing import Any
from urllib.parse import quote

from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .const import CARDS_DIRECTORY, CARDS_URL

_LOGGER = logging.getLogger(__name__)

# hass.data keys of the frontend and dashboards (lovelace) integrations.
# Read by name, so this works across Home Assistant versions without
# importing their internals.
LOVELACE_DATA = "lovelace"
FRONTEND_THEMES = "frontend_themes"


async def async_serve_card_files(hass: HomeAssistant) -> None:
    """Serve www/gitea_marketplace at /gitea_marketplace_files, creating the folder if needed.

    Like /local (which serves www/), without a login: dashboards load
    resources before anyone is signed in. Registered by Gitea Marketplace
    itself because /local only exists when www/ existed at startup, which
    would make the first card need a restart.
    """
    directory = Path(hass.config.path(CARDS_DIRECTORY))
    await hass.async_add_executor_job(lambda: directory.mkdir(parents=True, exist_ok=True))
    await hass.http.async_register_static_paths([StaticPathConfig(CARDS_URL, str(directory), cache_headers=False)])


def resource_namespace(folder: str) -> str:
    """The address all files of a card start with, ending in a slash.

    The slash matters: without it the card "button" would also match
    "button-card".
    """
    return f"{CARDS_URL}/{quote(folder)}/"


def resource_url(folder: str, filename: str, version: str) -> str:
    """The dashboard resource of a card, with its version to bust browser caches."""
    return f"{resource_namespace(folder)}{quote(filename)}?v={quote(version, safe='')}"


def _resources(hass: HomeAssistant) -> Any | None:
    """The dashboard resources kept in storage, or None in YAML mode (or without dashboards)."""
    data = hass.data.get(LOVELACE_DATA)
    resources = getattr(data, "resources", None) if data is not None else None
    if resources is None or getattr(data, "resource_mode", "storage") != "storage":
        return None
    # Only the storage collection can be changed; YAML resources have no store.
    if not hasattr(resources, "async_create_item") or getattr(resources, "store", None) is None:
        return None
    return resources


async def async_set_card_resource(hass: HomeAssistant, folder: str, filename: str, version: str) -> bool:
    """Add or update a card's dashboard resource. False when resources are in YAML.

    One resource per card: an existing one (any file of its folder) is
    changed to the new address rather than added a second time.
    """
    resources = _resources(hass)
    if resources is None:
        return False
    if not resources.loaded:
        await resources.async_load()
        resources.loaded = True
    namespace = resource_namespace(folder)
    url = resource_url(folder, filename, version)
    for item in resources.async_items():
        if str(item.get("url", "")).startswith(namespace):
            if item["url"] != url:
                _LOGGER.debug("Changing the dashboard resource %s to %s", item["url"], url)
                await resources.async_update_item(item["id"], {"url": url})
            return True
    _LOGGER.debug("Adding the dashboard resource %s", url)
    await resources.async_create_item({"res_type": "module", "url": url})
    return True


async def async_remove_card_resource(hass: HomeAssistant, folder: str) -> None:
    """Remove a card's dashboard resources, if they are kept in storage."""
    resources = _resources(hass)
    if resources is None:
        return
    if not resources.loaded:
        await resources.async_load()
        resources.loaded = True
    namespace = resource_namespace(folder)
    # A copy: deleting changes the list.
    for item in list(resources.async_items()):
        if str(item.get("url", "")).startswith(namespace):
            _LOGGER.debug("Removing the dashboard resource %s", item["url"])
            await resources.async_delete_item(item["id"])


async def async_load_resources(hass: HomeAssistant) -> None:
    """Read the dashboard resources from storage, so card_resource_listed can answer."""
    resources = _resources(hass)
    if resources is not None and not resources.loaded:
        await resources.async_load()
        resources.loaded = True


def card_resource_listed(hass: HomeAssistant, folder: str) -> bool | None:
    """Whether a card is a dashboard resource; None when that can't be told (YAML mode, not loaded yet)."""
    resources = _resources(hass)
    if resources is None or not resources.loaded:
        return None
    namespace = resource_namespace(folder)
    return any(str(item.get("url", "")).startswith(namespace) for item in resources.async_items())


def themes_loaded(hass: HomeAssistant, names: list[str]) -> bool:
    """Whether the frontend has loaded every one of these themes."""
    loaded = hass.data.get(FRONTEND_THEMES) or {}
    return all(name in loaded for name in names)


async def async_reload_themes(hass: HomeAssistant, names: list[str]) -> bool:
    """Reload the frontend's themes; return whether every named theme is loaded now.

    False means configuration.yaml does not include the themes folder (or a
    theme has an error the frontend logged). An empty list of names only
    reloads.
    """
    if not hass.services.has_service("frontend", "reload_themes"):
        return themes_loaded(hass, names)
    try:
        await hass.services.async_call("frontend", "reload_themes", {}, blocking=True)
    except HomeAssistantError as err:
        _LOGGER.warning("Reloading the themes failed: %s", err)
        return False
    return themes_loaded(hass, names)
