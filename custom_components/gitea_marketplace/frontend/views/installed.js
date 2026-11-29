// Installed: the integrations Gitea Marketplace manages.

import { cardList } from "../components/repository-card.js";
import { filterIntegrations, installedIntegrations } from "../lib/filter.js";
import { actionButton } from "../lib/html.js";
import { searchBar } from "./repositories.js";

export function installedView(state) {
  const shown = filterIntegrations(installedIntegrations(state.integrations), state.search);
  return `
    <div class="toolbar">${actionButton("refresh", "Check for updates", {}, "secondary")}</div>
    ${searchBar(state.search, null)}
    ${cardList(shown, "Nothing is installed through Gitea Marketplace yet.", state.icons)}`;
}
