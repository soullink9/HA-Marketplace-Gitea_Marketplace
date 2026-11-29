// The WebSocket commands of Gitea Marketplace (see websocket.py).
//
// Each function takes the panel's hass object and returns a promise.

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

/** The brand icon of an integration: { icon: "data:image/png;base64,..." | null }. */
export const getIcon = (hass, integrationId) =>
  hass.callWS({ type: `${PREFIX}/icon`, integration_id: integrationId });

export const uninstall = (hass, domain) =>
  hass.callWS({ type: `${PREFIX}/uninstall`, domain, confirm: true });

/** The followed blueprints: { enabled, blueprints: [...] }. */
export const listBlueprints = (hass) => hass.callWS({ type: `${PREFIX}/blueprints` });

export const updateBlueprint = (hass, key) =>
  hass.callWS({ type: `${PREFIX}/blueprint/update`, key, confirm: true });

export const refresh = (hass) => hass.callWS({ type: `${PREFIX}/refresh` });

export const getSettings = (hass) => hass.callWS({ type: `${PREFIX}/settings` });

export const updateSettings = (hass, entryId, settings) =>
  hass.callWS({ type: `${PREFIX}/settings/update`, entry_id: entryId, ...settings });

export const addRepository = (hass, entryId, owner, name, ref) =>
  hass.callWS({ type: `${PREFIX}/repository/add`, entry_id: entryId, owner, name, ref: ref || null });

export const removeRepository = (hass, entryId, owner, name) =>
  hass.callWS({ type: `${PREFIX}/repository/remove`, entry_id: entryId, owner, name });
