// Updates: installed integrations with a newer version, its release notes
// and a link to the release on Gitea, and blueprints whose source has a
// newer version.

import { blueprintsWithUpdates, integrationsWithUpdates } from "../lib/filter.js";
import { actionButton, escapeHtml, link } from "../lib/html.js";
import { releaseNotes } from "../components/release-list.js";
import { integrationIcon } from "../components/icon.js";

/**
 * The release an update would install, from the integration's details.
 * Returns undefined when nothing is loaded yet, null for a branch update.
 */
export function pendingRelease(integration, details) {
  if (!details) {
    return undefined;
  }
  const release = (details.releases || []).find((item) => item.tag === integration.available_ref);
  return release || null;
}

export function updateRow(integration, release, icon = null) {
  let notes;
  if (release === undefined) {
    notes = '<p class="notes empty">Loading release notes…</p>';
  } else if (release === null) {
    notes = '<p class="notes empty">New commits on the development branch; there are no release notes.</p>';
  } else {
    notes = releaseNotes(release.body);
  }
  const releaseLink = release ? ` · ${link(release.url, "Release on Gitea")}` : "";
  return `
    <article class="card update-card" data-integration="${escapeHtml(integration.id)}">
      <header class="card-head">
        ${integrationIcon(integration, icon)}
        <div class="title">
          <h3>${escapeHtml(integration.name)}</h3>
          <p class="meta"><code>${escapeHtml(integration.domain)}</code> · ${escapeHtml(integration.repository)}</p>
        </div>
      </header>
      <p class="status version-change">
        <span class="from">${escapeHtml(integration.installed_version)}</span> → <strong>${escapeHtml(integration.available_version)}</strong>${releaseLink}
      </p>
      ${notes}
      <div class="actions">
        ${actionButton("details", "Details", { id: integration.id }, "secondary")}
        ${actionButton("update", "Update", { id: integration.id }, "primary")}
      </div>
    </article>`;
}

/** A blueprint with a newer version at its source. */
export function blueprintRow(blueprint) {
  const notes = blueprint.notes ? releaseNotes(blueprint.notes) : '<p class="notes empty">No description.</p>';
  return `
    <article class="card update-card blueprint" data-blueprint="${escapeHtml(blueprint.key)}">
      <header class="card-head">
        <div class="icon placeholder blueprint-icon" aria-hidden="true">B</div>
        <div class="title">
          <h3>${escapeHtml(blueprint.name)}</h3>
          <p class="meta">${escapeHtml(blueprint.domain)} blueprint · ${escapeHtml(blueprint.path)}</p>
        </div>
      </header>
      <p class="status version-change">
        <span class="from">${escapeHtml(blueprint.installed_version)}</span> → <strong>${escapeHtml(blueprint.available_version)}</strong> · ${link(blueprint.source_url, "Source")}
      </p>
      ${notes}
      <div class="actions">
        ${actionButton("update-blueprint", "Update", { key: blueprint.key }, "primary")}
      </div>
    </article>`;
}

/** state.details maps an integration id to its loaded details. */
export function updatesView(state) {
  const updates = integrationsWithUpdates(state.integrations);
  const blueprints = blueprintsWithUpdates(state.blueprints);
  const toolbar = `<div class="toolbar">${actionButton("refresh", "Check for updates", {}, "secondary")}</div>`;
  if (updates.length === 0 && blueprints.length === 0) {
    return `${toolbar}<div class="empty-state"><p>Everything is up to date.</p></div>`;
  }
  const blueprintSection = blueprints.length
    ? `<h3 class="section-title">Blueprints</h3><div class="cards">${blueprints.map(blueprintRow).join("")}</div>`
    : "";
  if (updates.length === 0) {
    return `${toolbar}${blueprintSection}`;
  }
  const rows = updates.map((integration) =>
    updateRow(
      integration,
      pendingRelease(integration, state.details[integration.id]),
      (state.icons || {})[integration.id],
    ),
  );
  const heading = blueprints.length ? '<h3 class="section-title">Integrations</h3>' : "";
  return `${toolbar}${heading}<div class="cards">${rows.join("")}</div>${blueprintSection}`;
}
