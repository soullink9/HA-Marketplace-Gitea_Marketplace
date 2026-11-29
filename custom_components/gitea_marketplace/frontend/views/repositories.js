// Repositories: every discovered integration, with search and a status filter.

import { cardList } from "../components/repository-card.js";
import {
  FILTER_ALL,
  FILTER_INSTALLED,
  FILTER_NOT_INSTALLED,
  FILTER_UPDATES,
  filterIntegrations,
} from "../lib/filter.js";
import { escapeHtml } from "../lib/html.js";

const FILTERS = [
  [FILTER_ALL, "All"],
  [FILTER_NOT_INSTALLED, "Not installed"],
  [FILTER_INSTALLED, "Installed"],
  [FILTER_UPDATES, "Updates"],
];

/** The search field, with the status filter unless filter is null. */
export function searchBar(search, filter) {
  const input = `<input type="search" name="search" placeholder="Search integrations" value="${escapeHtml(search)}" data-input="search">`;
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
      <select name="filter" data-input="filter">${options}</select>
    </div>`;
}

export function repositoriesView(state) {
  const shown = filterIntegrations(state.integrations, state.search, state.filter);
  const empty =
    state.integrations.length === 0
      ? "No integrations found yet. Check the settings, or refresh."
      : "No integrations match the search.";
  return `${searchBar(state.search, state.filter)}${cardList(shown, empty)}`;
}
