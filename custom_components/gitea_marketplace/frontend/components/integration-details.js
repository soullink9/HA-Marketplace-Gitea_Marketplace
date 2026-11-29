// The details view of one integration: description, repository, versions,
// release history and the install and update controls.

import { escapeHtml, link, actionButton } from "../lib/html.js";
import { badges, cardActions, statusText } from "./repository-card.js";
import { integrationIcon } from "./icon.js";
import { releaseList } from "./release-list.js";

/** Every ref that can be installed: releases, other tags, and the default branch. */
export function installableRefs(details) {
  const refs = (details.releases || []).map((release) => ({
    ref: release.tag,
    label: `${release.version}${release.prerelease ? " (pre-release)" : ""}`,
  }));
  for (const tag of details.tags || []) {
    refs.push({ ref: tag, label: `${tag} (tag)` });
  }
  if (details.default_branch) {
    refs.push({ ref: details.default_branch, label: `${details.default_branch} (development)` });
  }
  return refs;
}

function versionPicker(details) {
  const refs = installableRefs(details);
  if (refs.length === 0 || details.ha_marketplace_managed) {
    return "";
  }
  const options = refs
    .map((item) => `<option value="${escapeHtml(item.ref)}">${escapeHtml(item.label)}</option>`)
    .join("");
  return `
    <form class="version-picker" data-action="install-selected" data-id="${escapeHtml(details.id)}">
      <label>Install a specific version
        <select name="ref">${options}</select>
      </label>
      <button type="submit" class="secondary">Install</button>
    </form>`;
}

/**
 * The notice for an integration the Home Assistant Marketplace manages:
 * update it there. Taking
 * control is offered, but only as a small link, because it is not
 * recommended (see lib/confirm.js for the warning it shows first).
 */
export function haMarketplaceNotice(details) {
  if (!details.ha_marketplace_managed) {
    return "";
  }
  const from = details.ha_marketplace_repository ? ` from ${escapeHtml(details.ha_marketplace_repository)}` : "";
  const version = details.ha_marketplace_version ? ` ${escapeHtml(details.ha_marketplace_version)}` : "";
  const installed = version || from ? ` It installed${version}${from}.` : "";
  const takeControl = details.available_version
    ? `<button type="button" class="link subtle" data-action="take-control" data-id="${escapeHtml(details.id)}">Take control in Gitea Marketplace…</button>`
    : "";
  return `
    <aside class="notice ha-marketplace-notice">
      <p><strong>Managed by the Home Assistant Marketplace.</strong>${installed}
        Install and update it in the Home Assistant Marketplace (Settings &gt; Marketplace), so the two don't overwrite each other.</p>
      ${takeControl}
    </aside>`;
}

export function integrationDetails(details, icon = null) {
  const facts = [
    ["Domain", `<code>${escapeHtml(details.domain)}</code>`],
    ["Repository", link(details.repository_url, details.repository)],
    ["Gitea", escapeHtml(details.instance)],
    ["Status", escapeHtml(statusText(details))],
  ];
  if (details.installed) {
    facts.push(["Installed from", escapeHtml(details.installed_ref)]);
  }
  if (details.homeassistant) {
    facts.push(["Needs Home Assistant", escapeHtml(details.homeassistant)]);
  }
  if (details.documentation) {
    facts.push(["Documentation", link(details.documentation, details.documentation)]);
  }
  const rows = facts.map(([label, value]) => `<dt>${escapeHtml(label)}</dt><dd>${value}</dd>`).join("");
  return `
    <section class="details">
      <button type="button" class="back" data-action="back">← Back</button>
      <header class="hero card">
        ${integrationIcon(details, icon, "large")}
        <div class="title">
          <h2>${escapeHtml(details.name)}</h2>
          <p class="description">${escapeHtml(details.description)}</p>
          ${badges(details)}
        </div>
        <div class="actions">${cardActions(details, { withDetails: false })}</div>
      </header>
      ${haMarketplaceNotice(details)}
      <div class="card facts">
        <dl>${rows}</dl>
        ${versionPicker(details)}
      </div>
      <h3 class="section-title">Releases</h3>
      ${releaseList(details)}
    </section>`;
}
