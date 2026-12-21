// Integrations, Dashboard cards and Themes: every item of the tab's kind in
// three sections. Installed by Gitea Marketplace at the top (those with an
// update first), everything else in the middle, and integrations the Home
// Assistant Marketplace manages at the bottom.

import { integrationRow, listSection, loadingRows } from "../components/integration-list.js";
import { integrationSections } from "../lib/filter.js";
import { actionButton, escapeHtml } from "../lib/html.js";
import { KIND_INTEGRATION, kindInfo, kindOfTab, ofKind } from "../lib/kinds.js";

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

/**
 * What stands in for the lists until they were read: grey rows while they
 * load, or a way to try again when that failed. "" once they are there.
 */
export function loadingView(state) {
  if (state.loading) {
    return `${toolbar(state.search, state.checking)}${loadingRows()}`;
  }
  if (state.loadFailed) {
    return `<div class="empty-state"><p>The list could not be loaded.</p>${actionButton("reload", "Try again", {}, "primary")}</div>`;
  }
  return "";
}

export function integrationsView(state) {
  const loading = loadingView(state);
  if (loading) {
    return loading;
  }
  const icons = state.icons || {};
  const kind = kindOfTab(state.tab) || KIND_INTEGRATION;
  const items = ofKind(state.integrations, kind);
  const sections = integrationSections(items, state.search);
  const rows = (items) => items.map((item) => integrationRow(item, icons[item.id], state.working));
  const body = [
    listSection("Installed", rows(sections.installed)),
    listSection("Available", rows(sections.available)),
    listSection("Managed by the Home Assistant Marketplace", rows(sections.haMarketplace), "ha-marketplace"),
  ].join("");
  if (body) {
    return `${toolbar(state.search, state.checking)}${body}`;
  }
  const info = kindInfo(kind);
  const empty = items.length === 0 ? info.empty : info.noMatch;
  return `${toolbar(state.search, state.checking)}<div class="empty-state"><p>${empty}</p></div>`;
}
