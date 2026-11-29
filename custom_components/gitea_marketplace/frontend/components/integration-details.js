// The details view of one integration: description, repository, versions,
// release history and the install and update controls.

import { escapeHtml, link, actionButton } from "../lib/html.js";
import { cardActions, statusText } from "./repository-card.js";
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
  if (refs.length === 0) {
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

export function integrationDetails(details) {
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
      ${actionButton("back", "Back", {}, "secondary")}
      <h2>${escapeHtml(details.name)}</h2>
      <p class="description">${escapeHtml(details.description)}</p>
      <dl>${rows}</dl>
      <div class="actions">${cardActions(details, { withDetails: false })}</div>
      ${versionPicker(details)}
      <h3>Releases</h3>
      ${releaseList(details)}
    </section>`;
}
