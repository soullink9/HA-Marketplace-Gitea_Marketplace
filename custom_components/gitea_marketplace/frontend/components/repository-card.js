// One integration as a card in the Repositories, Installed and Updates views.

import { actionButton, escapeHtml, formatDate } from "../lib/html.js";

/** The status line: installed version, available version, development flag. */
export function statusText(integration) {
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
 * The details view leaves out its own "Details" button.
 */
export function cardActions(integration, { withDetails = true } = {}) {
  const data = { id: integration.id };
  const actions = [];
  if (withDetails) {
    actions.push(actionButton("details", "Details", data, "secondary"));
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

export function repositoryCard(integration) {
  const badges = [];
  if (integration.installed) {
    badges.push('<span class="badge installed">Installed</span>');
  }
  if (integration.update_available) {
    badges.push('<span class="badge update">Update</span>');
  }
  if (integration.existing_unmanaged) {
    badges.push('<span class="badge warning">Not managed</span>');
  }
  if (!integration.reachable) {
    badges.push('<span class="badge warning">Repository unavailable</span>');
  }
  const released = formatDate(integration.latest_release_date);
  return `
    <article class="card" data-integration="${escapeHtml(integration.id)}">
      <header>
        <h3>${escapeHtml(integration.name)}</h3>
        <div class="badges">${badges.join("")}</div>
      </header>
      <p class="meta">
        <code>${escapeHtml(integration.domain)}</code>
        · ${escapeHtml(integration.repository)}
        <span class="instance">@ ${escapeHtml(integration.instance)}</span>
      </p>
      <p class="description">${escapeHtml(integration.description)}</p>
      <p class="status">${escapeHtml(statusText(integration))}${
        released ? ` · released ${escapeHtml(released)}` : ""
      }</p>
      <div class="actions">${cardActions(integration)}</div>
    </article>`;
}

export function cardList(integrations, emptyText) {
  if (integrations.length === 0) {
    return `<p class="empty">${escapeHtml(emptyText)}</p>`;
  }
  return `<div class="cards">${integrations.map(repositoryCard).join("")}</div>`;
}
