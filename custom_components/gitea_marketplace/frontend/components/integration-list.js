// The compact list of the Integrations tab: one row per integration with
// its icon, its name, what manages it and a Details button (and Update,
// when an installed integration has one). Clicking anywhere else on a row
// opens the details too (data-open, see gitea-marketplace.js). Everything
// else is on the details page.

import { actionButton, escapeHtml, workingLabel } from "../lib/html.js";
import { haMarketplaceUpdate } from "../lib/filter.js";
import { integrationIcon } from "./icon.js";

/** The number of repositories an integration is in (a Gitea repository and its GitHub mirror are two). */
export function sourceCount(integration) {
  return Math.max(1, (integration.sources || []).length);
}

/**
 * Who installs and updates an integration, in a few words; for one
 * installed here, also the server it came from ("Gitea Marketplace ·
 * git.home.lan").
 */
export function managedBy(integration) {
  if (integration.installed) {
    return `Gitea Marketplace · ${integration.instance}`;
  }
  if (integration.ha_marketplace_managed) {
    return "Home Assistant Marketplace";
  }
  if (integration.existing_unmanaged) {
    return "Installed by hand";
  }
  const count = sourceCount(integration);
  return count > 1 ? `Not installed · ${count} sources` : "Not installed";
}

/**
 * What is newer than the installed version, and where: "1.3.0 available"
 * in the Home Assistant Marketplace ("Update available" when the version
 * isn't known), "1.4.0 on git.home.lan" in a repository that is ahead of
 * it, or both.
 */
function haMarketplaceUpdateText(integration) {
  const found = [];
  if (integration.ha_marketplace_update_available) {
    const version = integration.ha_marketplace_latest_version;
    found.push(version ? `${version} available` : "Update available");
  }
  const newer = integration.ha_marketplace_newer_source;
  if (newer) {
    found.push(`${newer.version} on ${newer.instance}`);
  }
  return found.join(" · ");
}

/**
 * True when the update is installed in the Home Assistant Marketplace: it
 * offers one, or the repository it follows has one it has not noticed yet.
 * Otherwise only another repository (a Gitea server, say) has it, and its
 * page there has nothing to install.
 */
export function updatesInHaMarketplace(integration) {
  const newer = integration.ha_marketplace_newer_source;
  return Boolean(integration.ha_marketplace_update_available || (newer && newer.same_repository));
}

/**
 * The button that opens an integration's page in the Home Assistant
 * Marketplace, where its update is installed.
 */
export function haMarketplaceButton(integration, label, kind = "primary") {
  return actionButton("open-ha-marketplace", label, { url: integration.ha_marketplace_url || "/marketplace" }, kind);
}

/**
 * True when the change running now (state.working: { key, label }) is to
 * this integration, from whichever of its repositories.
 */
export function isWorkingOn(integration, working) {
  return Boolean(
    working && (working.key === integration.id || (integration.sources || []).some((source) => source.id === working.key)),
  );
}

/**
 * The second line of a row. The version on offer is its own element, so a
 * narrow screen shortens what comes before it, never the version.
 */
export function rowLabel(label, version = "") {
  const offer = version ? `<span class="row-version"><span class="separator"> · </span>${escapeHtml(version)}</span>` : "";
  return `<span class="row-managed"><span class="row-source">${escapeHtml(label)}</span>${offer}</span>`;
}

/** Grey rows shown until the lists are read for the first time. */
export function loadingRows(count = 5) {
  const row = `
    <li class="row loading-row">
      <div class="icon small"></div>
      <div class="row-text"><span class="bar"></span><span class="bar short"></span></div>
    </li>`;
  return `
    <div role="status" aria-label="Loading">
      <ul class="rows loading" aria-hidden="true">${row.repeat(count)}</ul>
    </div>`;
}

export function integrationRow(integration, icon = null, working = null) {
  const data = { id: integration.id };
  let update = "";
  let version = "";
  let details = actionButton("details", "Details", data, "secondary");
  if (haMarketplaceUpdate(integration)) {
    if (updatesInHaMarketplace(integration)) {
      update = haMarketplaceButton(integration, "Open to update");
    } else {
      // Nothing to install there yet: the details say what to do.
      details = actionButton("details", "See update", data, "primary");
    }
    version = haMarketplaceUpdateText(integration);
  } else if (integration.installed && integration.update_available && !integration.ha_marketplace_managed) {
    update = actionButton("update", "Update", data, "primary");
    version = `${integration.available_version} available`;
  }
  const actions = isWorkingOn(integration, working)
    ? workingLabel(working.label)
    : `${update}${details}`;
  return `
    <li class="row" data-open="details" data-integration="${escapeHtml(integration.id)}">
      ${integrationIcon(integration, icon, "small")}
      <div class="row-text">
        <span class="row-name">${escapeHtml(integration.name)}</span>
        ${rowLabel(managedBy(integration), version)}
      </div>
      <div class="actions">${actions}</div>
    </li>`;
}

/** A titled section of rows; nothing at all when it has no rows. */
export function listSection(title, rows, extraClass = "") {
  if (rows.length === 0) {
    return "";
  }
  const className = extraClass ? `list-section ${extraClass}` : "list-section";
  return `
    <section class="${className}">
      <h3 class="section-title">${escapeHtml(title)} <span class="section-count">${rows.length}</span></h3>
      <ul class="rows">${rows.join("")}</ul>
    </section>`;
}
