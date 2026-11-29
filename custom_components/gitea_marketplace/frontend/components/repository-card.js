// One integration as a card in the Repositories and Installed views.

import { actionButton, escapeHtml, formatDate } from "../lib/html.js";
import { integrationIcon } from "./icon.js";

/** The status line: installed version, available version, development flag. */
export function statusText(integration) {
  if (integration.ha_marketplace_managed) {
    return integration.ha_marketplace_version
      ? `Managed by the Home Assistant Marketplace (${integration.ha_marketplace_version})`
      : "Managed by the Home Assistant Marketplace";
  }
  if (integration.installed) {
    const installed = `Installed ${integration.installed_version}`;
    if (integration.update_available) {
      return `${installed}, ${integration.available_version} available`;
    }
    return integration.development ? `${installed} (development)` : installed;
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
export function cardActions(integration, { withDetails = true } = {}) {
  const data = { id: integration.id };
  const actions = [];
  if (withDetails) {
    actions.push(actionButton("details", "Details", data, "secondary"));
  }
  if (integration.ha_marketplace_managed) {
    return actions.join("");
  }
  if (!integration.installed && integration.available_version) {
    actions.push(actionButton("install", "Install", data, "primary"));
  }
  if (integration.installed && integration.update_available) {
    actions.push(actionButton("update", "Update", data, "primary"));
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
  if (integration.update_available) {
    found.push('<span class="badge update">Update</span>');
  }
  if (integration.existing_unmanaged && !integration.ha_marketplace_managed) {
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

export function repositoryCard(integration, icons = {}) {
  const released = formatDate(integration.latest_release_date);
  const hint = integration.ha_marketplace_managed
    ? '<p class="hint ha-marketplace-hint">Update it in the Home Assistant Marketplace.</p>'
    : "";
  return `
    <article class="card" data-integration="${escapeHtml(integration.id)}">
      <header class="card-head">
        ${integrationIcon(integration, icons[integration.id])}
        <div class="title">
          <h3>${escapeHtml(integration.name)}</h3>
          <p class="meta"><code>${escapeHtml(integration.domain)}</code> · ${escapeHtml(integration.repository)}
            <span class="instance">@ ${escapeHtml(integration.instance)}</span></p>
        </div>
      </header>
      ${badges(integration)}
      <p class="description">${escapeHtml(integration.description) || '<span class="empty">No description.</span>'}</p>
      ${hint}
      <footer class="card-foot">
        <p class="status">${escapeHtml(statusText(integration))}${
          released ? `<span class="date"> · released ${escapeHtml(released)}</span>` : ""
        }</p>
        <div class="actions">${cardActions(integration)}</div>
      </footer>
    </article>`;
}

export function cardList(integrations, emptyText, icons = {}) {
  if (integrations.length === 0) {
    return `<div class="empty-state"><p>${escapeHtml(emptyText)}</p></div>`;
  }
  return `<div class="cards">${integrations.map((item) => repositoryCard(item, icons)).join("")}</div>`;
}
