"""WebSocket commands used by the Gitea Marketplace panel.

All commands are for administrators only. Responses carry names, versions
and release notes, never an access token. There are no settings commands:
settings live in the integration's options (config_flow.py).
"""

import asyncio
import logging
from typing import Any

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
import probatio

from .api import GiteaError
from .blueprints import AvailableBlueprint, BlueprintUpdateError, TrackedBlueprint
from .const import (
    CHECK_FOR_UPDATES_WAIT_SECONDS,
    DOMAIN,
    GITHUB_INSTANCE,
    KIND_CARD,
    KIND_INTEGRATION,
    KIND_THEME,
    SILENT_SERVER_SECONDS,
)
from .dashboard import async_load_resources, card_resource_listed, resource_url, themes_loaded
from .ha_marketplace import ha_marketplace_update, is_newer_than_ha_marketplace
from .icons import png_data_url
from .installer import ExistingInstallationError, HaMarketplaceManagedError, InstallError
from .manager import GiteaMarketplace, IntegrationLocation
from .models import InstallRecord, Integration, Repository, integration_id
from .readme import async_read_image, async_read_readme
from .repository import download_totals, pending_update
from .version import is_newer

_LOGGER = logging.getLogger(__name__)

PREFIX = DOMAIN


@callback
def async_register_commands(hass: HomeAssistant) -> None:
    """Register the panel's WebSocket commands."""
    for command in (
        ws_integrations,
        ws_integration,
        ws_icon,
        ws_readme,
        ws_readme_image,
        ws_blueprints,
        ws_blueprint_update,
        ws_blueprint_install,
        ws_install,
        ws_rollback,
        ws_uninstall,
        ws_refresh,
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
    downloads_latest, downloads_total = download_totals(repository.releases, latest) if repository else (None, None)
    installed = record if managed_here else None
    present = marketplace.installer.is_present(domain)
    kind = integration.kind if integration else (record.kind if record else KIND_INTEGRATION)
    ha_marketplace = marketplace.ha_marketplace_entry(domain) if kind == KIND_INTEGRATION else None
    ha_marketplace_pending = ha_marketplace_update(marketplace.hass, ha_marketplace) if ha_marketplace else None
    folder = integration.folder if integration else domain.partition(":")[2] or domain

    return {
        **source,
        "domain": domain,
        "kind": kind,
        "folder": folder,
        # Only integrations need a restart; cards and themes work right away.
        "restart_required": kind == KIND_INTEGRATION,
        # The version before the last update, while its backup is kept: the
        # panel offers to roll back to it.
        "previous_version": (
            installed.previous_version if installed and marketplace.installer.backup_exists(installed) else None
        ),
        **_kind_details(marketplace, kind, folder, installed),
        "name": integration.name if integration else domain,
        "installed": installed is not None,
        "installed_version": installed.installed_version if installed else None,
        "installed_ref": installed.installed_ref if installed else None,
        "development": installed.is_development if installed else False,
        "available_version": available.version if available else None,
        "available_ref": available.ref if available else None,
        "available_development": available.is_development if available else False,
        "latest_release_date": latest.published_at if latest else None,
        # Read from Gitea or GitHub (release attachments only); never counted or sent by us.
        "downloads_latest": downloads_latest,
        "downloads_total": downloads_total,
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
        # Its update there, if it has one: the panel flags it and links to
        # the Home Assistant Marketplace's page for it (or offers to take control).
        "ha_marketplace_update_available": ha_marketplace_pending is not None,
        "ha_marketplace_latest_version": ha_marketplace_pending.latest_version if ha_marketplace_pending else None,
        "ha_marketplace_url": ha_marketplace.url if ha_marketplace else None,
        "reachable": repository is not None,
    }


def _kind_details(
    marketplace: GiteaMarketplace, kind: str, folder: str, installed: InstallRecord | None
) -> dict[str, Any]:
    """What an installed card or theme needs to work: its dashboard resource, or the themes include."""
    if installed is None:
        return {}
    if kind == KIND_CARD and installed.filename:
        version = installed.installed_commit or installed.installed_version
        return {
            "resource_url": resource_url(folder, installed.filename, version),
            # None in YAML mode: the panel shows the line to add by hand.
            "resource_listed": card_resource_listed(marketplace.hass, folder),
        }
    if kind == KIND_THEME:
        themes = installed.themes or []
        return {"themes": themes, "themes_loaded": themes_loaded(marketplace.hass, themes)}
    return {}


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
    return [
        {**row, "ha_marketplace_newer_source": _ha_marketplace_newer_source(marketplace, row)}
        for row in _merge_sources(rows)
    ]


def _ha_marketplace_newer_source(marketplace: GiteaMarketplace, row: dict[str, Any]) -> dict[str, Any] | None:
    """The source with a newer release than the Home Assistant Marketplace knows of, or None.

    For an integration the Home Assistant Marketplace manages. It only
    checks the GitHub repository it installed from; this looks at every
    repository the integration is in, so a release that is on Gitea but
    not on GitHub yet shows too. Development versions don't count.
    """
    entry = marketplace.ha_marketplace_entry(row["domain"]) if row["ha_marketplace_managed"] else None
    if entry is None:
        return None
    best: dict[str, Any] | None = None
    for source in row["sources"]:
        version = source["available_version"]
        if version is None or source["available_development"]:
            continue
        if not is_newer_than_ha_marketplace(marketplace.hass, entry, version):
            continue
        # The repository the Home Assistant Marketplace itself follows. With
        # the same version in several repositories it is the one to name:
        # the update can then be installed there after all.
        same_repository = (
            source["instance"] == GITHUB_INSTANCE
            and entry.repository is not None
            and source["repository"].lower() == entry.repository.lower()
        )
        if (
            best is None
            or is_newer(version, best["version"])
            or (same_repository and not is_newer(best["version"], version))
        ):
            best = {
                "id": source["id"],
                "instance": source["instance"],
                "repository": source["repository"],
                "version": version,
                "same_repository": same_repository,
            }
    return best


# Fields of a row that describe one source of an integration (see _merge_sources).
SOURCE_FIELDS = (
    "id",
    "instance",
    "repository",
    "repository_url",
    "installed",
    "available_version",
    "available_ref",
    "available_development",
    "downloads_latest",
    "downloads_total",
    "reachable",
)


def _source_rank(row: dict[str, Any]) -> tuple[bool, bool, bool]:
    """Sort key of the rows of one domain: the row that is shown comes first.

    The source it is installed from; else one that has something to
    install; else a Gitea server before GitHub (a GitHub copy is often a
    push mirror of a Gitea repository). Versions are compared in _primary.
    """
    return (not row["installed"], row["available_version"] is None, row["instance"] == GITHUB_INSTANCE)


def _primary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The row shown for a domain found in several repositories."""
    best = min(rows, key=_source_rank)
    if best["installed"]:
        return best
    for row in rows:
        # A newer version elsewhere wins over the Gitea-first preference.
        if (
            row["available_version"]
            and best["available_version"]
            and is_newer(row["available_version"], best["available_version"])
        ):
            best = row
    return best


def _merge_sources(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One row per integration domain, with every repository it is in as "sources".

    custom_components/<domain> can only hold one copy, so the same
    integration in two repositories (a Gitea repository and its GitHub
    mirror, say) is one row. Its fields are those of the source it is
    installed from, or of the best source to install from; "sources" lists
    all of them, that one first, so the panel can offer a choice.
    """
    by_domain: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        by_domain.setdefault(row["domain"], []).append(row)
    merged: list[dict[str, Any]] = []
    for row in rows:
        group = by_domain.get(row["domain"])
        if group is None:
            continue  # already merged into an earlier row
        del by_domain[row["domain"]]
        primary = _primary(group)
        others = sorted((other for other in group if other is not primary), key=_source_rank)
        merged.append(
            {**primary, "sources": [{key: source[key] for key in SOURCE_FIELDS} for source in [primary, *others]]}
        )
    return merged


def _across_sources(marketplace: GiteaMarketplace, domain: str) -> dict[str, Any]:
    """What the integration list knows of one domain from all its repositories together."""
    for row in _all_integrations(marketplace):
        if row["domain"] == domain:
            return {key: row[key] for key in ("sources", "ha_marketplace_newer_source")}
    return {"sources": [], "ha_marketplace_newer_source": None}


# ----------------------------------------------------------------------
# Commands
# ----------------------------------------------------------------------


@websocket_api.require_admin
@websocket_api.websocket_command({probatio.Required("type"): f"{PREFIX}/integrations"})
@websocket_api.async_response
async def ws_integrations(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """List every integration, card and theme of every Gitea instance, installed or not."""
    marketplace = _marketplace(hass)
    await marketplace.ha_marketplace.async_refresh(hass)
    await async_load_resources(hass)
    connection.send_result(msg["id"], {"integrations": _all_integrations(marketplace)})


async def _tags(location: IntegrationLocation) -> list[str]:
    """The repository's tags for the Version drop-down; without them when the server doesn't answer soon.

    The rest of the details is already known, so it is shown either way.
    """
    repository = location.repository
    try:
        async with asyncio.timeout(SILENT_SERVER_SECONDS):
            return await location.coordinator.async_load_tags(repository)
    except (GiteaError, TimeoutError) as err:
        _LOGGER.debug("Could not read the tags of %s: %s", repository.full_name, err)
        return []


@websocket_api.require_admin
@websocket_api.websocket_command(
    {probatio.Required("type"): f"{PREFIX}/integration", probatio.Required("integration_id"): str}
)
@websocket_api.async_response
async def ws_integration(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Details of one integration, card or theme: versions, release history and notes."""
    marketplace = _marketplace(hass)
    await marketplace.ha_marketplace.async_refresh(hass)
    await async_load_resources(hass)
    location = marketplace.find_integration(msg["integration_id"])
    if location is None:
        connection.send_error(msg["id"], "not_found", "Unknown integration")
        return
    repository = location.repository
    domain = location.integration.domain
    record = marketplace.store.get(domain)
    summary = _integration_summary(marketplace, repository, location.integration, record, domain)
    tags = await _tags(location)
    tags_with_release = {release.tag for release in repository.releases}
    connection.send_result(
        msg["id"],
        {
            **summary,
            "documentation": location.integration.documentation,
            "default_branch": None if repository.hacs.hide_default_branch else repository.default_branch,
            "releases": [release.as_dict() for release in repository.releases],
            "tags": [tag for tag in tags if tag not in tags_with_release],
            "config_entries": (
                len(hass.config_entries.async_entries(domain)) if location.integration.kind == KIND_INTEGRATION else 0
            ),
            "filename": location.integration.filename,
            "homeassistant": repository.hacs.homeassistant,
            # Every repository this integration is in, to pick where to
            # install from, and the one that is ahead of the Home Assistant Marketplace.
            **_across_sources(marketplace, domain),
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
    """Install or update an integration, card or theme (explicitly confirmed)."""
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
    connection.send_result(msg["id"], _change_result(hass, record))


def _change_result(hass: HomeAssistant, record: InstallRecord) -> dict[str, Any]:
    """The answer to an install or a roll back: the record, and what the change still needs."""
    marketplace = _marketplace(hass)
    folder = record.domain.partition(":")[2] or record.domain
    return {
        "record": record.as_dict(),
        "restart_required": record.kind == KIND_INTEGRATION,
        **_kind_details(marketplace, record.kind, folder, record),
    }


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        probatio.Required("type"): f"{PREFIX}/rollback",
        probatio.Required("domain"): str,
        # The panel asks first, as for every install.
        probatio.Required("confirm"): True,
    }
)
@websocket_api.async_response
async def ws_rollback(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Go back to the version installed before the last update (explicitly confirmed)."""
    try:
        record = await _marketplace(hass).async_rollback(msg["domain"])
    except InstallError as err:
        connection.send_error(msg["id"], "rollback_failed", str(err))
        return
    await async_load_resources(hass)
    connection.send_result(msg["id"], _change_result(hass, record))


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
        record = await _marketplace(hass).async_uninstall(domain)
    except InstallError as err:
        connection.send_error(msg["id"], "uninstall_failed", str(err))
        return
    connection.send_result(
        msg["id"],
        {
            "domain": domain,
            "restart_required": record.kind == KIND_INTEGRATION,
            # Config entries are not removed; the panel says so.
            "config_entries": len(hass.config_entries.async_entries(domain)),
        },
    )


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        probatio.Required("type"): f"{PREFIX}/refresh",
        # Asking again after `done: false`: wait for that check, never start
        # a second one when it has just ended.
        probatio.Optional("follow_up", default=False): bool,
    }
)
@websocket_api.async_response
async def ws_refresh(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Check every server and blueprint source for updates now.

    With many repositories a check can take minutes, so this waits at most
    CHECK_FOR_UPDATES_WAIT_SECONDS. `done` is false when the check is still
    running; the panel then asks again with follow_up, which joins it.
    """
    marketplace = _marketplace(hass)
    await async_load_resources(hass)
    check = marketplace.last_check
    if not msg["follow_up"] or check is None:
        check = marketplace.async_check_for_updates()
    # asyncio.wait never cancels the check, unlike asyncio.timeout.
    await asyncio.wait({check}, timeout=CHECK_FOR_UPDATES_WAIT_SECONDS)
    if check.done() and (error := check.exception()) is not None:
        raise error
    connection.send_result(
        msg["id"],
        {
            "integrations": _all_integrations(marketplace),
            "done": check.done(),
            "progress": marketplace.check_progress.as_dict(),
        },
    )


@websocket_api.require_admin
@websocket_api.websocket_command(
    {probatio.Required("type"): f"{PREFIX}/icon", probatio.Required("integration_id"): str}
)
@websocket_api.async_response
async def ws_icon(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """An integration's, card's or theme's icon as a data: URL, or null when it has none."""
    marketplace = _marketplace(hass)
    location = marketplace.find_integration(msg["integration_id"])
    if location is None:
        # An installed integration whose repository can't be read right now
        # may still have its icon on disk.
        domain = msg["integration_id"].rpartition("#")[2]
        icon = await marketplace.icons.async_local_icon(domain)
    else:
        icon = await marketplace.icons.async_icon(location)
    connection.send_result(msg["id"], {"icon": icon})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {probatio.Required("type"): f"{PREFIX}/readme", probatio.Required("integration_id"): str}
)
@websocket_api.async_response
async def ws_readme(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """The README of an item's repository at the version on offer, or null when it has none."""
    location = _marketplace(hass).find_integration(msg["integration_id"])
    if location is None:
        connection.send_error(msg["id"], "not_found", "Unknown integration")
        return
    try:
        readme = await async_read_readme(location)
    except GiteaError as err:
        connection.send_error(msg["id"], "readme_failed", str(err))
        return
    connection.send_result(msg["id"], {"readme": readme})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        probatio.Required("type"): f"{PREFIX}/readme/image",
        probatio.Required("integration_id"): str,
        # A path from the repository's root, or a full link (see readme.repository_image).
        probatio.Required("source"): str,
    }
)
@websocket_api.async_response
async def ws_readme_image(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """An image in a README as a data: URL, or null when it isn't one of the repository's files."""
    location = _marketplace(hass).find_integration(msg["integration_id"])
    image = await async_read_image(location, msg["source"]) if location is not None else None
    connection.send_result(msg["id"], {"image": image})


def _blueprint_summary(tracked: TrackedBlueprint, source_of: tuple[str | None, str]) -> dict[str, Any]:
    """One followed blueprint, as the Blueprints view shows it."""
    source = tracked.source
    has_update = tracked.has_update
    owner, site = source_of
    return {
        "key": tracked.key,
        "name": tracked.saved.name,
        "domain": tracked.domain,
        "path": tracked.path,
        "source_url": tracked.source_url,
        # Where it comes from, as in "soullink9" on "Gitea" or "Home Assistant Core" on "GitHub".
        "source_owner": owner,
        "source_site": site,
        "installed_version": tracked.saved.version,
        "available_version": source.version if has_update and source else tracked.saved.version,
        "update_available": has_update,
        # The new description is where authors note what changed.
        "notes": (source.metadata.get("description") or "") if has_update and source else "",
        "problem": tracked.problem,
        # The PNG next to the blueprint at its source, as a data: URL, or None.
        "icon": png_data_url(tracked.icon),
    }


def _all_blueprints(marketplace: GiteaMarketplace) -> list[dict[str, Any]]:
    if marketplace.blueprints is None:
        return []
    blueprints = marketplace.blueprints
    rows = [
        _blueprint_summary(tracked, blueprints.source_of(tracked.source_url))
        for tracked in (blueprints.data or {}).values()
    ]
    rows.sort(key=lambda row: row["name"].lower())
    return rows


def _available_summary(item: AvailableBlueprint, source_of: tuple[str | None, str]) -> dict[str, Any]:
    """One blueprint that could be installed, as the Blueprints view shows it."""
    owner, site = source_of
    return {
        # It has no saved file yet; its link names it.
        "source_url": item.source_url,
        "name": item.copy.name,
        "domain": item.domain,
        "repository": f"{item.owner}/{item.repository}",
        "path": item.path,
        # Where it would be saved in blueprints/<domain>.
        "target_path": item.target_path,
        "source_owner": owner,
        "source_site": site,
        "version": item.copy.version,
        "description": item.copy.metadata.get("description") or "",
        "icon": png_data_url(item.icon),
    }


def _available_blueprints(marketplace: GiteaMarketplace) -> list[dict[str, Any]]:
    if marketplace.blueprints is None:
        return []
    blueprints = marketplace.blueprints
    rows = [_available_summary(item, blueprints.source_of(item.source_url)) for item in blueprints.available.values()]
    rows.sort(key=lambda row: (row["name"].lower(), row["source_url"]))
    return rows


def _blueprints_result(marketplace: GiteaMarketplace) -> dict[str, Any]:
    """What the Blueprints view shows: the followed ones and the ones that could be installed."""
    return {
        "enabled": marketplace.blueprints is not None,
        "blueprints": _all_blueprints(marketplace),
        "available": _available_blueprints(marketplace),
    }


@websocket_api.require_admin
@websocket_api.websocket_command({probatio.Required("type"): f"{PREFIX}/blueprints"})
@callback
def ws_blueprints(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """The followed blueprints, and more from their repositories (none while "Follow blueprint updates" is off)."""
    connection.send_result(msg["id"], _blueprints_result(_marketplace(hass)))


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
    connection.send_result(msg["id"], _blueprints_result(marketplace))


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        probatio.Required("type"): f"{PREFIX}/blueprint/install",
        probatio.Required("source_url"): str,
        # The panel asks first, as for integrations.
        probatio.Required("confirm"): True,
    }
)
@websocket_api.async_response
async def ws_blueprint_install(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Save a blueprint found next to a followed one (explicitly confirmed), and follow it."""
    marketplace = _marketplace(hass)
    if marketplace.blueprints is None:
        connection.send_error(msg["id"], "not_found", "Blueprint updates are turned off")
        return
    try:
        tracked = await marketplace.blueprints.async_install_new(msg["source_url"])
    except BlueprintUpdateError as err:
        connection.send_error(msg["id"], "install_failed", str(err))
        return
    connection.send_result(msg["id"], {"key": tracked.key, **_blueprints_result(marketplace)})
