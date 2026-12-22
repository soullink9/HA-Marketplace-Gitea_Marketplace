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

/** The same items, those with an update first; each part keeps its order. */
function updatesFirst(items, hasUpdate) {
  return [...items.filter(hasUpdate), ...items.filter((item) => !hasUpdate(item))];
}

const byName = (left, right) =>
  String(left.name || left.domain).localeCompare(String(right.name || right.domain), undefined, { sensitivity: "base" });

/**
 * True when there is a newer version of an integration the Home Assistant
 * Marketplace manages: the Home Assistant Marketplace offers it, or one of
 * the repositories the integration is in is ahead of it.
 */
export function haMarketplaceUpdate(integration) {
  return Boolean(
    integration.ha_marketplace_managed &&
      (integration.ha_marketplace_update_available || integration.ha_marketplace_newer_source),
  );
}

/**
 * The three sections of the Integrations tab, each sorted by name:
 *   installed      installed by Gitea Marketplace; those with an update first
 *   available      everything else: not installed, or installed by hand
 *   haMarketplace  installed and updated by the Home Assistant Marketplace;
 *                  those with an update, there or in a repository, first
 */
export function integrationSections(integrations, search = "") {
  const shown = filterIntegrations(integrations, search);
  const installed = shown.filter((item) => item.installed).sort(byName);
  return {
    installed: updatesFirst(installed, (item) => item.update_available),
    available: shown.filter((item) => !item.installed && !item.ha_marketplace_managed).sort(byName),
    haMarketplace: updatesFirst(
      shown.filter((item) => !item.installed && item.ha_marketplace_managed).sort(byName),
      haMarketplaceUpdate,
    ),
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

/**
 * The integrations the Home Assistant Marketplace manages that have an
 * update, there or in one of their repositories. The tab counts them too, so every update shows in one place, but
 * they are installed there (or by taking control), not here.
 */
export function haMarketplaceUpdates(integrations) {
  return integrations.filter(haMarketplaceUpdate);
}
