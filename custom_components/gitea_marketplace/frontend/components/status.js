// What an integration's state is, in words, badges and buttons. Used by the
// details view; the list rows (integration-list.js) show less.

import { actionButton, escapeHtml } from "../lib/html.js";

/** The status line: installed version, available version, development flag. */
export function statusText(integration) {
  if (integration.ha_marketplace_managed) {
    const managed = integration.ha_marketplace_version
      ? `Managed by the Home Assistant Marketplace (${integration.ha_marketplace_version})`
      : "Managed by the Home Assistant Marketplace";
    const found = [managed];
    if (integration.ha_marketplace_update_available) {
      found.push(`${integration.ha_marketplace_latest_version || "update"} available there`);
    }
    const newer = integration.ha_marketplace_newer_source;
    if (newer) {
      found.push(`${newer.version} on ${newer.instance}`);
    }
    return found.join(", ");
  }
  if (integration.installed) {
    const installed = `Installed ${integration.installed_version}`;
    if (integration.update_available) {
      return `${installed}, ${integration.available_version} available`;
    }
    return integration.development ? `${installed} (development)` : installed;
  }
  if (integration.managed_from) {
    // Another repository of the same integration (see Sources) installed it.
    const here = integration.available_version ? `; ${integration.available_version} here` : "";
    return `Installed from ${integration.managed_from}${here}`;
  }
  if (!integration.available_version) {
    return "Nothing to install";
  }
  const development = integration.available_development ? " (development)" : "";
  return `Not installed, ${integration.available_version}${development} available`;
}

/**
 * The buttons offered for an integration, depending on its state.
 * The details view leaves out its own "Details" button. An integration
 * the Home Assistant Marketplace manages gets no install or update
 * button: it is updated there.
 */
export function cardActions(integration, { withDetails = true, withInstall = true, withRollback = false } = {}) {
  const data = { id: integration.id };
  const actions = [];
  if (withDetails) {
    actions.push(actionButton("details", "Details", data, "secondary"));
  }
  if (integration.ha_marketplace_managed) {
    return actions.join("");
  }
  if (withInstall && !integration.installed && integration.available_version) {
    actions.push(actionButton("install", "Install", data, "primary"));
  }
  if (integration.installed && integration.update_available) {
    actions.push(actionButton("update", "Update", data, "primary"));
  }
  if (withRollback && integration.installed && integration.previous_version) {
    actions.push(actionButton("rollback", `Roll back to ${integration.previous_version}`, data, "secondary"));
  }
  if (integration.installed) {
    actions.push(actionButton("uninstall", "Remove", { ...data, domain: integration.domain }, "danger"));
  }
  return actions.join("");
}

/** The status badges of an integration. */
export function badges(integration) {
  const found = [];
  if (integration.ha_marketplace_managed) {
    found.push('<span class="badge ha-marketplace" title="Installed and updated by the Home Assistant Marketplace">Home Assistant Marketplace</span>');
  } else if (integration.installed) {
    found.push('<span class="badge installed">Installed</span>');
  }
  if (integration.ha_marketplace_managed && integration.ha_marketplace_update_available) {
    found.push('<span class="badge update" title="Install it in the Home Assistant Marketplace">Update there</span>');
  } else if (integration.ha_marketplace_managed && integration.ha_marketplace_newer_source) {
    found.push(`<span class="badge update">Update on ${escapeHtml(integration.ha_marketplace_newer_source.instance)}</span>`);
  } else if (integration.update_available) {
    found.push('<span class="badge update">Update</span>');
  }
  if (integration.managed_from && !integration.ha_marketplace_managed) {
    found.push('<span class="badge installed">Installed from another source</span>');
  } else if (integration.existing_unmanaged && !integration.ha_marketplace_managed) {
    found.push('<span class="badge warning">Not managed</span>');
  }
  if (integration.development) {
    found.push('<span class="badge">Development</span>');
  }
  if (!integration.reachable) {
    found.push('<span class="badge warning">Repository unavailable</span>');
  }
  return found.length ? `<div class="badges">${found.join("")}</div>` : "";
}
