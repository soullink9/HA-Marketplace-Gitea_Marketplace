// Integrations: every integration in three sections. Installed by Gitea
// Marketplace at the top (those with an update first), everything else in
// the middle, and those the Home Assistant Marketplace manages at the
// bottom.

import { integrationRow, listSection } from "../components/integration-list.js";
import { integrationSections } from "../lib/filter.js";
import { actionButton, escapeHtml } from "../lib/html.js";

// checking: a check for updates is running; the rest of the panel stays usable.
export function toolbar(search, checking = false) {
  const check = checking
    ? actionButton("refresh", "Checking for updates…", {}, "secondary", { disabled: true })
    : actionButton("refresh", "Check for updates", {}, "secondary");
  return `
    <div class="toolbar">
      <input type="search" name="search" placeholder="Search" aria-label="Search" value="${escapeHtml(search)}" data-input="search">
      ${check}
    </div>`;
}

export function integrationsView(state) {
  const icons = state.icons || {};
  const sections = integrationSections(state.integrations, state.search);
  const rows = (items) => items.map((item) => integrationRow(item, icons[item.id]));
  const body = [
    listSection("Installed", rows(sections.installed)),
    listSection("Available", rows(sections.available)),
    listSection("Managed by the Home Assistant Marketplace", rows(sections.haMarketplace), "ha-marketplace"),
  ].join("");
  if (body) {
    return `${toolbar(state.search, state.checking)}${body}`;
  }
  const empty =
    state.integrations.length === 0
      ? "No integrations found yet. Add a Gitea server or GitHub account under Settings &gt; Devices &amp; services, or check its options."
      : "No integrations match the search.";
  return `${toolbar(state.search, state.checking)}<div class="empty-state"><p>${empty}</p></div>`;
}
