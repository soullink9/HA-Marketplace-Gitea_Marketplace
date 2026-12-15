// Searching the integrations and sorting them into the panel's sections.
//
// Kept apart from the views so the same rules apply everywhere and can be
// tested without a browser.

/** True if every word of the search appears in the integration's text. */
export function matchesSearch(integration, search) {
  const words = String(search || "")
    .toLowerCase()
    .split(/\s+/)
    .filter((word) => word.length > 0);
  if (words.length === 0) {
    return true;
  }
  const text = [
    integration.name,
    integration.domain,
    integration.repository,
    integration.repository_name,
    integration.description,
    integration.instance,
  ]
    .filter(Boolean)
    .join(" ")
    .toLowerCase();
  return words.every((word) => text.includes(word));
}

/** The integrations matching the search text. */
export function filterIntegrations(integrations, search) {
  return integrations.filter((integration) => matchesSearch(integration, search));
}

const byName = (left, right) =>
  String(left.name || left.domain).localeCompare(String(right.name || right.domain), undefined, { sensitivity: "base" });

/**
 * The three sections of the Integrations tab, each sorted by name:
 *   installed      installed by Gitea Marketplace; those with an update first
 *   available      everything else: not installed, or installed by hand
 *   haMarketplace  installed and updated by the Home Assistant Marketplace
 */
export function integrationSections(integrations, search = "") {
  const shown = filterIntegrations(integrations, search);
  const installed = shown.filter((item) => item.installed).sort(byName);
  return {
    installed: [
      ...installed.filter((item) => item.update_available),
      ...installed.filter((item) => !item.update_available),
    ],
    available: shown.filter((item) => !item.installed && !item.ha_marketplace_managed).sort(byName),
    haMarketplace: shown.filter((item) => !item.installed && item.ha_marketplace_managed).sort(byName),
  };
}

/** The followed blueprints, those with an update first, then by name. */
export function sortBlueprints(blueprints) {
  const sorted = [...(blueprints || [])].sort(byName);
  return [...sorted.filter((item) => item.update_available), ...sorted.filter((item) => !item.update_available)];
}

export function blueprintsWithUpdates(blueprints) {
  return (blueprints || []).filter((blueprint) => blueprint.update_available);
}

export function integrationsWithUpdates(integrations) {
  return integrations.filter((integration) => integration.installed && integration.update_available);
}
