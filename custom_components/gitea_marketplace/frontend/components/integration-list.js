// The compact list of the Integrations tab: one row per integration with
// its icon, its name, what manages it and a Details button (and Update,
// when an installed integration has one). Everything else is on the
// details page.

import { actionButton, escapeHtml } from "../lib/html.js";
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

export function integrationRow(integration, icon = null) {
  const data = { id: integration.id };
  const update =
    integration.installed && integration.update_available && !integration.ha_marketplace_managed
      ? actionButton("update", "Update", data, "primary")
      : "";
  const label = integration.update_available && integration.installed
    ? `${managedBy(integration)} · ${integration.available_version} available`
    : managedBy(integration);
  return `
    <li class="row" data-integration="${escapeHtml(integration.id)}">
      ${integrationIcon(integration, icon, "small")}
      <div class="row-text">
        <span class="row-name">${escapeHtml(integration.name)}</span>
        <span class="row-managed">${escapeHtml(label)}</span>
      </div>
      <div class="actions">${update}${actionButton("details", "Details", data, "secondary")}</div>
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
