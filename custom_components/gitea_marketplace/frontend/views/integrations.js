// Integrations: every integration in three sections. Installed by Gitea
// Marketplace at the top (those with an update first), everything else in
// the middle, and those the Home Assistant Marketplace manages at the
// bottom.

import { integrationRow, listSection } from "../components/integration-list.js";
import { integrationSections } from "../lib/filter.js";
import { actionButton, escapeHtml } from "../lib/html.js";

/**
 * The label of the Check for updates button. checking is false, or the
 * running check's progress ({ done, total }, total 0 until it is known).
 */
export function checkLabel(checking) {
  if (!checking) {
    return "Check for updates";
  }
  const { done = 0, total = 0 } = checking === true ? {} : checking;
  return total > 0 ? `Checking for updates… ${Math.min(done, total)} of ${total}` : "Checking for updates…";
}

// checking: see checkLabel. While it runs only the button waits; the rest
// of the panel stays usable.
export function toolbar(search, checking = false) {
  const check = actionButton("refresh", checkLabel(checking), {}, "secondary", { disabled: Boolean(checking) });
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
