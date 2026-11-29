// Repositories: every discovered integration, with search and a status filter.

import { cardList } from "../components/repository-card.js";
import {
  FILTER_ALL,
  FILTER_HA_MARKETPLACE,
  FILTER_INSTALLED,
  FILTER_NOT_INSTALLED,
  FILTER_UPDATES,
  filterIntegrations,
  haMarketplaceIntegrations,
  installedIntegrations,
  integrationsWithUpdates,
} from "../lib/filter.js";
import { escapeHtml } from "../lib/html.js";

const FILTERS = [
  [FILTER_ALL, "All"],
  [FILTER_NOT_INSTALLED, "Not installed"],
  [FILTER_INSTALLED, "Installed"],
  [FILTER_UPDATES, "Updates"],
  [FILTER_HA_MARKETPLACE, "Managed by the Home Assistant Marketplace"],
];

/** Counts at the top of the list; each one sets the status filter. */
export function summary(integrations, filter) {
  const items = [
    [FILTER_ALL, integrations.length, "integrations"],
    [FILTER_INSTALLED, installedIntegrations(integrations).length, "installed"],
    [FILTER_UPDATES, integrationsWithUpdates(integrations).length, "updates"],
    [FILTER_HA_MARKETPLACE, haMarketplaceIntegrations(integrations).length, "managed by the Home Assistant Marketplace"],
  ];
  const chips = items
    .filter(([value, number]) => value === FILTER_ALL || number > 0)
    .map(([value, number, label]) => {
      const active = value === filter ? " active" : "";
      return `<button type="button" class="stat${active}" data-action="filter" data-filter="${value}"><strong>${number}</strong> ${escapeHtml(label)}</button>`;
    });
  return `<div class="summary">${chips.join("")}</div>`;
}

/** The search field, with the status filter unless filter is null. */
export function searchBar(search, filter) {
  const input = `<input type="search" name="search" placeholder="Search integrations" aria-label="Search integrations" value="${escapeHtml(search)}" data-input="search">`;
  if (filter === null) {
    return `<div class="search">${input}</div>`;
  }
  const options = FILTERS.map(
    ([value, label]) =>
      `<option value="${value}"${value === filter ? " selected" : ""}>${escapeHtml(label)}</option>`,
  ).join("");
  return `
    <div class="search">
      ${input}
      <select name="filter" data-input="filter" aria-label="Status">${options}</select>
    </div>`;
}

export function repositoriesView(state) {
  const shown = filterIntegrations(state.integrations, state.search, state.filter);
  const empty =
    state.integrations.length === 0
      ? "No integrations found yet. Check the settings, or refresh."
      : "No integrations match the search.";
  return `${summary(state.integrations, state.filter)}${searchBar(state.search, state.filter)}${cardList(shown, empty, state.icons)}`;
}
