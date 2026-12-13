"""WebSocket commands used by the Gitea Marketplace panel.

All commands are for administrators only. Responses carry names, versions,
release notes and settings, never an access token.
"""

import asyncio
from typing import Any

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
import probatio

from .blueprints import BlueprintUpdateError, TrackedBlueprint
from .config_flow import add_manual_repository, async_validate_repository
from .const import (
    CONF_DISCOVERY,
    CONF_INCLUDE_PRERELEASES,
    CONF_INCLUDE_PUBLIC_REPOSITORIES,
    CONF_NAME,
    CONF_OWNER,
    CONF_REF,
    CONF_REPOSITORIES,
    CONF_UPDATE_INTERVAL,
    CONF_URL,
    CONF_USERNAME,
    DEFAULT_DISCOVERY,
    DEFAULT_INCLUDE_PRERELEASES,
    DEFAULT_INCLUDE_PUBLIC_REPOSITORIES,
    DEFAULT_UPDATE_INTERVAL_HOURS,
    DOMAIN,
    MAX_UPDATE_INTERVAL_HOURS,
    MIN_UPDATE_INTERVAL_HOURS,
)
from .coordinator import GiteaMarketplaceCoordinator
from .installer import ExistingInstallationError, HaMarketplaceManagedError, InstallError
from .manager import GiteaMarketplace
from .models import InstallRecord, Integration, Repository, integration_id
from .repository import pending_update

PREFIX = DOMAIN


@callback
def async_register_commands(hass: HomeAssistant) -> None:
    """Register the panel's WebSocket commands."""
    for command in (
        ws_integrations,
        ws_integration,
        ws_icon,
        ws_blueprints,
        ws_blueprint_update,
        ws_install,
        ws_uninstall,
        ws_refresh,
        ws_settings,
        ws_settings_update,
        ws_repository_add,
        ws_repository_remove,
    ):
        websocket_api.async_register_command(hass, command)


def _marketplace(hass: HomeAssistant) -> GiteaMarketplace:
    marketplace: GiteaMarketplace = hass.data[DOMAIN]
    return marketplace


# ----------------------------------------------------------------------
# Building the responses
# ----------------------------------------------------------------------


def _integration_summary(
    marketplace: GiteaMarketplace,
    repository: Repository | None,
    integration: Integration | None,
    record: InstallRecord | None,
    domain: str,
) -> dict[str, Any]:
    """One row of the integration list.

    repository is None for an installed integration whose repository can't
    be read right now; the row is then built from its install record.
    """
    source: dict[str, Any]
    if repository is not None:
        source = {
            "id": integration_id(repository.id, domain),
            "description": repository.description,
            "repository": repository.full_name,
            "repository_name": repository.display_name,
            "repository_url": repository.url,
            "instance": repository.instance,
        }
        managed_here = record is not None and record.repository_id == repository.id
    else:
        assert record is not None
        source = {
            "id": integration_id(record.repository_id, domain),
            "description": "",
            "repository": record.repository,
            "repository_name": record.repository,
            "repository_url": None,
            "instance": record.instance,
        }
        managed_here = True

    available = repository.available if repository else None
    latest = repository.latest_release if repository else None
    installed = record if managed_here else None
    present = marketplace.installer.is_present(domain)
    ha_marketplace = marketplace.ha_marketplace_entry(domain)

    return {
        **source,
        "domain": domain,
        "name": integration.name if integration else domain,
        "installed": installed is not None,
        "installed_version": installed.installed_version if installed else None,
        "installed_ref": installed.installed_ref if installed else None,
        "development": installed.is_development if installed else False,
        "available_version": available.version if available else None,
        "available_ref": available.ref if available else None,
        "available_development": available.is_development if available else False,
        "latest_release_date": latest.published_at if latest else None,
        "update_available": installed is not None and pending_update(installed, repository),
        # custom_components/<domain> exists but isn't managed from this
        # repository: installing needs confirmation to replace it.
        "existing_unmanaged": present and installed is None,
        "managed_from": record.repository if record is not None and installed is None else None,
        # The Home Assistant Marketplace manages custom_components/<domain>:
        # the panel offers no
        # install or update, only a discreet "take control".
        "ha_marketplace_managed": ha_marketplace is not None,
        "ha_marketplace_repository": ha_marketplace.repository if ha_marketplace else None,
        "ha_marketplace_version": ha_marketplace.version if ha_marketplace else None,
        "reachable": repository is not None,
    }


def _all_integrations(marketplace: GiteaMarketplace) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    seen_records: set[str] = set()
    for repository in marketplace.repositories():
        for integration in repository.integrations:
            record = marketplace.store.get(integration.domain)
            if record is not None and record.repository_id == repository.id:
                seen_records.add(integration.domain)
            rows.append(_integration_summary(marketplace, repository, integration, record, integration.domain))
    # Installed integrations whose repository isn't listed right now (gone,
    # unreachable, or the integration was removed from it) still show up.
    for record in marketplace.store.all():
        if record.domain not in seen_records:
            rows.append(_integration_summary(marketplace, None, None, record, record.domain))
    rows.sort(key=lambda row: (row["name"].lower(), row["repository"].lower()))
    return rows


# ----------------------------------------------------------------------
# Commands
# ----------------------------------------------------------------------


@websocket_api.require_admin
@websocket_api.websocket_command({probatio.Required("type"): f"{PREFIX}/integrations"})
@websocket_api.async_response
async def ws_integrations(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """List every integration of every Gitea instance, installed or not."""
    marketplace = _marketplace(hass)
    await marketplace.ha_marketplace.async_refresh(hass)
    connection.send_result(msg["id"], {"integrations": _all_integrations(marketplace)})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {probatio.Required("type"): f"{PREFIX}/integration", probatio.Required("integration_id"): str}
)
@websocket_api.async_response
async def ws_integration(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Details of one integration: versions, release history and notes."""
    marketplace = _marketplace(hass)
    await marketplace.ha_marketplace.async_refresh(hass)
    location = marketplace.find_integration(msg["integration_id"])
    if location is None:
        connection.send_error(msg["id"], "not_found", "Unknown integration")
        return
    repository = location.repository
    domain = location.integration.domain
    record = marketplace.store.get(domain)
    summary = _integration_summary(marketplace, repository, location.integration, record, domain)
    tags_with_release = {release.tag for release in repository.releases}
    connection.send_result(
        msg["id"],
        {
            **summary,
            "documentation": location.integration.documentation,
            "default_branch": None if repository.hacs.hide_default_branch else repository.default_branch,
            "releases": [release.as_dict() for release in repository.releases],
            "tags": [tag for tag in repository.tags if tag not in tags_with_release],
            "config_entries": len(hass.config_entries.async_entries(domain)),
            "homeassistant": repository.hacs.homeassistant,
        },
    )


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        probatio.Required("type"): f"{PREFIX}/install",
        probatio.Required("integration_id"): str,
        probatio.Optional("ref"): probatio.Any(str, None),
        # The panel asks before every install; the backend insists on it.
        probatio.Required("confirm"): True,
        probatio.Optional("overwrite_existing", default=False): bool,
        # Install over an integration the Home Assistant Marketplace manages
        # (the panel warns first).
        probatio.Optional("take_over_from_ha_marketplace", default=False): bool,
    }
)
@websocket_api.async_response
async def ws_install(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Install or update an integration (explicitly confirmed)."""
    try:
        record = await _marketplace(hass).async_install(
            msg["integration_id"],
            ref=msg.get("ref"),
            overwrite_existing=msg["overwrite_existing"],
            take_over_from_ha_marketplace=msg["take_over_from_ha_marketplace"],
        )
    except HaMarketplaceManagedError as err:
        connection.send_error(msg["id"], "ha_marketplace_managed", str(err))
        return
    except ExistingInstallationError as err:
        connection.send_error(msg["id"], "existing_installation", str(err))
        return
    except InstallError as err:
        connection.send_error(msg["id"], "install_failed", str(err))
        return
    except Exception as err:  # noqa: BLE001 - reported to the panel, not raised
        connection.send_error(msg["id"], "install_failed", f"{type(err).__name__}: {err}")
        return
    connection.send_result(msg["id"], {"record": record.as_dict(), "restart_required": True})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        probatio.Required("type"): f"{PREFIX}/uninstall",
        probatio.Required("domain"): str,
        probatio.Required("confirm"): True,
    }
)
@websocket_api.async_response
async def ws_uninstall(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Remove an integration installed by Gitea Marketplace (explicitly confirmed)."""
    domain = msg["domain"]
    try:
        await _marketplace(hass).async_uninstall(domain)
    except InstallError as err:
        connection.send_error(msg["id"], "uninstall_failed", str(err))
        return
    connection.send_result(
        msg["id"],
        {
            "domain": domain,
            "restart_required": True,
            # Config entries are not removed; the panel says so.
            "config_entries": len(hass.config_entries.async_entries(domain)),
        },
    )


@websocket_api.require_admin
@websocket_api.websocket_command({probatio.Required("type"): f"{PREFIX}/refresh"})
@websocket_api.async_response
async def ws_refresh(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Read every Gitea instance again now."""
    marketplace = _marketplace(hass)
    coordinators = list(marketplace.coordinators.values())
    await asyncio.gather(*(coordinator.async_refresh() for coordinator in coordinators))
    if marketplace.blueprints is not None:
        await marketplace.blueprints.async_refresh()
    await marketplace.ha_marketplace.async_refresh(hass)
    connection.send_result(msg["id"], {"integrations": _all_integrations(marketplace)})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {probatio.Required("type"): f"{PREFIX}/icon", probatio.Required("integration_id"): str}
)
@websocket_api.async_response
async def ws_icon(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """An integration's brand icon as a data: URL, or null when it has none."""
    marketplace = _marketplace(hass)
    location = marketplace.find_integration(msg["integration_id"])
    if location is None:
        # An installed integration whose repository can't be read right now
        # may still have its icon on disk.
        domain = msg["integration_id"].rpartition("#")[2]
        icon = await marketplace.icons.async_local_icon(domain)
    else:
        icon = await marketplace.icons.async_icon(location, msg["integration_id"])
    connection.send_result(msg["id"], {"icon": icon})


def _blueprint_summary(tracked: TrackedBlueprint) -> dict[str, Any]:
    """One followed blueprint, as the Updates view shows it."""
    source = tracked.source
    has_update = tracked.has_update
    return {
        "key": tracked.key,
        "name": tracked.saved.name,
        "domain": tracked.domain,
        "path": tracked.path,
        "source_url": tracked.source_url,
        "installed_version": tracked.saved.version,
        "available_version": source.version if has_update and source else tracked.saved.version,
        "update_available": has_update,
        # The new description is where authors note what changed.
        "notes": (source.metadata.get("description") or "") if has_update and source else "",
        "problem": tracked.problem,
    }


def _all_blueprints(marketplace: GiteaMarketplace) -> list[dict[str, Any]]:
    if marketplace.blueprints is None:
        return []
    rows = [_blueprint_summary(tracked) for tracked in (marketplace.blueprints.data or {}).values()]
    rows.sort(key=lambda row: row["name"].lower())
    return rows


@websocket_api.require_admin
@websocket_api.websocket_command({probatio.Required("type"): f"{PREFIX}/blueprints"})
@callback
def ws_blueprints(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """The followed blueprints (none while "Follow blueprint updates" is off)."""
    marketplace = _marketplace(hass)
    connection.send_result(
        msg["id"],
        {"enabled": marketplace.blueprints is not None, "blueprints": _all_blueprints(marketplace)},
    )


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        probatio.Required("type"): f"{PREFIX}/blueprint/update",
        probatio.Required("key"): str,
        # The panel asks first, as for integrations.
        probatio.Required("confirm"): True,
    }
)
@websocket_api.async_response
async def ws_blueprint_update(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Save a blueprint's source copy over the saved one (explicitly confirmed)."""
    marketplace = _marketplace(hass)
    if marketplace.blueprints is None:
        connection.send_error(msg["id"], "not_found", "Blueprint updates are turned off")
        return
    try:
        await marketplace.blueprints.async_install(msg["key"])
    except BlueprintUpdateError as err:
        connection.send_error(msg["id"], "update_failed", str(err))
        return
    connection.send_result(msg["id"], {"blueprints": _all_blueprints(marketplace)})


def _instance_settings(hass: HomeAssistant) -> list[dict[str, Any]]:
    instances = []
    for entry_id, coordinator in _marketplace(hass).coordinators.items():
        entry = coordinator.config_entry
        instances.append(
            {
                "entry_id": entry_id,
                "title": entry.title,
                "instance": coordinator.instance,
                "url": entry.data[CONF_URL],
                "username": entry.data[CONF_USERNAME],
                "update_interval": entry.options.get(CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL_HOURS),
                "discovery": entry.options.get(CONF_DISCOVERY, DEFAULT_DISCOVERY),
                "include_public_repositories": entry.options.get(
                    CONF_INCLUDE_PUBLIC_REPOSITORIES, DEFAULT_INCLUDE_PUBLIC_REPOSITORIES
                ),
                "include_prereleases": entry.options.get(CONF_INCLUDE_PRERELEASES, DEFAULT_INCLUDE_PRERELEASES),
                "repositories": list(entry.options.get(CONF_REPOSITORIES, [])),
                "last_update_success": coordinator.last_update_success,
            }
        )
    return instances


@websocket_api.require_admin
@websocket_api.websocket_command({probatio.Required("type"): f"{PREFIX}/settings"})
@callback
def ws_settings(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Settings of every Gitea instance (without tokens)."""
    connection.send_result(msg["id"], {"instances": _instance_settings(hass)})


def _coordinator(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> GiteaMarketplaceCoordinator | None:
    coordinator = _marketplace(hass).coordinators.get(msg["entry_id"])
    if coordinator is None:
        connection.send_error(msg["id"], "not_found", "Unknown Gitea instance")
    return coordinator


async def _async_save_options(
    hass: HomeAssistant, coordinator: GiteaMarketplaceCoordinator, options: dict[str, Any]
) -> None:
    """Save an instance's options and sync with them before answering.

    The entry is not reloaded and nothing waits for Home Assistant as a
    whole (async_block_till_done), which on a running system can wait on
    unrelated tasks for a long time and left the panel busy; only this
    instance's sync is awaited.
    """
    hass.config_entries.async_update_entry(coordinator.config_entry, options=options)
    await coordinator.async_apply_options()


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        probatio.Required("type"): f"{PREFIX}/settings/update",
        probatio.Required("entry_id"): str,
        probatio.Optional(CONF_UPDATE_INTERVAL): probatio.All(
            int, probatio.Range(min=MIN_UPDATE_INTERVAL_HOURS, max=MAX_UPDATE_INTERVAL_HOURS)
        ),
        probatio.Optional(CONF_DISCOVERY): bool,
        probatio.Optional(CONF_INCLUDE_PUBLIC_REPOSITORIES): bool,
        probatio.Optional(CONF_INCLUDE_PRERELEASES): bool,
    }
)
@websocket_api.async_response
async def ws_settings_update(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Change an instance's settings; it syncs with them at once."""
    coordinator = _coordinator(hass, connection, msg)
    if coordinator is None:
        return
    entry = coordinator.config_entry
    options = dict(entry.options)
    for key in (
        CONF_UPDATE_INTERVAL,
        CONF_DISCOVERY,
        CONF_INCLUDE_PUBLIC_REPOSITORIES,
        CONF_INCLUDE_PRERELEASES,
    ):
        if key in msg:
            options[key] = msg[key]
    await _async_save_options(hass, coordinator, options)
    connection.send_result(msg["id"], {"instances": _instance_settings(hass)})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        probatio.Required("type"): f"{PREFIX}/repository/add",
        probatio.Required("entry_id"): str,
        probatio.Required(CONF_OWNER): probatio.All(str, probatio.Strip, probatio.Length(min=1)),
        probatio.Required(CONF_NAME): probatio.All(str, probatio.Strip, probatio.Length(min=1)),
        probatio.Optional(CONF_REF): probatio.Any(None, probatio.All(str, probatio.Strip)),
    }
)
@websocket_api.async_response
async def ws_repository_add(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Add a repository by hand, after checking the account can read it."""
    coordinator = _coordinator(hass, connection, msg)
    if coordinator is None:
        return
    ref = msg.get(CONF_REF) or None
    error = await async_validate_repository(coordinator.client, msg[CONF_OWNER], msg[CONF_NAME], ref)
    if error is not None:
        connection.send_error(msg["id"], error, error.replace("_", " "))
        return
    entry = coordinator.config_entry
    options = dict(entry.options)
    options[CONF_REPOSITORIES] = add_manual_repository(
        list(options.get(CONF_REPOSITORIES, [])), msg[CONF_OWNER], msg[CONF_NAME], ref
    )
    await _async_save_options(hass, coordinator, options)
    connection.send_result(msg["id"], {"instances": _instance_settings(hass)})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        probatio.Required("type"): f"{PREFIX}/repository/remove",
        probatio.Required("entry_id"): str,
        probatio.Required(CONF_OWNER): str,
        probatio.Required(CONF_NAME): str,
    }
)
@websocket_api.async_response
async def ws_repository_remove(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Remove a repository added by hand. Installed integrations stay."""
    coordinator = _coordinator(hass, connection, msg)
    if coordinator is None:
        return
    entry = coordinator.config_entry
    full_name = f"{msg[CONF_OWNER]}/{msg[CONF_NAME]}".lower()
    options = dict(entry.options)
    options[CONF_REPOSITORIES] = [
        item
        for item in options.get(CONF_REPOSITORIES, [])
        if f"{item[CONF_OWNER]}/{item[CONF_NAME]}".lower() != full_name
    ]
    await _async_save_options(hass, coordinator, options)
    connection.send_result(msg["id"], {"instances": _instance_settings(hass)})
