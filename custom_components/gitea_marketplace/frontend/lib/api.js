// The WebSocket commands of Gitea Marketplace (see websocket.py).
//
// Each function takes the panel's hass object and returns a promise. There
// are no settings commands: settings live in the integration's options.

const PREFIX = "gitea_marketplace";

export const listIntegrations = (hass) => hass.callWS({ type: `${PREFIX}/integrations` });

export const getIntegration = (hass, integrationId) =>
  hass.callWS({ type: `${PREFIX}/integration`, integration_id: integrationId });

export const install = (hass, integrationId, ref, overwriteExisting, takeOverFromHaMarketplace = false) =>
  hass.callWS({
    type: `${PREFIX}/install`,
    integration_id: integrationId,
    ref: ref || null,
    confirm: true,
    overwrite_existing: Boolean(overwriteExisting),
    take_over_from_ha_marketplace: Boolean(takeOverFromHaMarketplace),
  });

/** The icon of an integration, card or theme: { icon: "data:image/png;base64,..." | null }. */
export const getIcon = (hass, integrationId) =>
  hass.callWS({ type: `${PREFIX}/icon`, integration_id: integrationId });

/** The README of an item's repository: { readme: { text, path, files_url } | null }. */
export const getReadme = (hass, integrationId) =>
  hass.callWS({ type: `${PREFIX}/readme`, integration_id: integrationId });

/** An image in it, by its path from the root or its full address: { image: "data:image/..." | null }. */
export const getReadmeImage = (hass, integrationId, source) =>
  hass.callWS({ type: `${PREFIX}/readme/image`, integration_id: integrationId, source });

/** Go back to the version before the last update; answers like install. */
export const rollback = (hass, domain) => hass.callWS({ type: `${PREFIX}/rollback`, domain, confirm: true });

export const uninstall = (hass, domain) =>
  hass.callWS({ type: `${PREFIX}/uninstall`, domain, confirm: true });

/** The followed blueprints, and more from their repositories: { enabled, blueprints: [...], available: [...] }. */
export const listBlueprints = (hass) => hass.callWS({ type: `${PREFIX}/blueprints` });

export const updateBlueprint = (hass, key) =>
  hass.callWS({ type: `${PREFIX}/blueprint/update`, key, confirm: true });

/** Install a blueprint from "available"; answers { key, enabled, blueprints, available }. */
export const installBlueprint = (hass, sourceUrl) =>
  hass.callWS({ type: `${PREFIX}/blueprint/install`, source_url: sourceUrl, confirm: true });

// follow_up: ask again about the check an earlier call left running.
export const refresh = (hass, followUp = false) => hass.callWS({ type: `${PREFIX}/refresh`, follow_up: followUp });
