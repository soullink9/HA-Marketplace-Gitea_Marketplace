// Searching and filtering the list of integrations.
//
// Kept apart from the views so the same rules apply on every tab and can
// be tested without a browser.

export const FILTER_ALL = "all";
export const FILTER_INSTALLED = "installed";
export const FILTER_NOT_INSTALLED = "not_installed";
export const FILTER_UPDATES = "updates";
export const FILTER_HA_MARKETPLACE = "ha_marketplace";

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

/** True if the integration fits the status filter. */
export function matchesFilter(integration, filter) {
  switch (filter) {
    case FILTER_INSTALLED:
      return integration.installed;
    case FILTER_NOT_INSTALLED:
      return !integration.installed && !integration.ha_marketplace_managed;
    case FILTER_UPDATES:
      return integration.installed && integration.update_available;
    case FILTER_HA_MARKETPLACE:
      return Boolean(integration.ha_marketplace_managed);
    default:
      return true;
  }
}

/** The integrations matching both the search text and the status filter. */
export function filterIntegrations(integrations, search, filter = FILTER_ALL) {
  return integrations.filter(
    (integration) => matchesSearch(integration, search) && matchesFilter(integration, filter),
  );
}

export function installedIntegrations(integrations) {
  return integrations.filter((integration) => integration.installed);
}

export function haMarketplaceIntegrations(integrations) {
  return integrations.filter((integration) => integration.ha_marketplace_managed);
}

export function blueprintsWithUpdates(blueprints) {
  return (blueprints || []).filter((blueprint) => blueprint.update_available);
}

export function integrationsWithUpdates(integrations) {
  return integrations.filter((integration) => integration.installed && integration.update_available);
}
