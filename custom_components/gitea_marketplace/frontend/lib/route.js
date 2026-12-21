// Where the panel is (tab, and the integration, card, theme or blueprint
// whose details are open), kept in the address bar's query, so the
// browser's Back and Forward buttons move inside the panel and a link
// opens the same view.
//
//   ?tab=cards                            the Dashboard cards tab (themes: ?tab=themes)
//   ?integration=<id>                     an integration's details
//   ?tab=cards&integration=<id>           a card's details (a theme's on ?tab=themes)
//   ?tab=blueprints                       the Blueprints tab
//   ?tab=blueprints&blueprint=<key>       a blueprint's details (the key of a
//                                         followed one, or the source link of
//                                         one that is not installed)
//
// No query is the Integrations tab.

export const TAB_INTEGRATIONS = "integrations";
export const TAB_CARDS = "cards";
export const TAB_THEMES = "themes";
export const TAB_BLUEPRINTS = "blueprints";
const TABS = [TAB_INTEGRATIONS, TAB_CARDS, TAB_THEMES, TAB_BLUEPRINTS];

/** The view in a location.search string. Unknown values fall back to the list. */
export function viewFromQuery(search) {
  const params = new URLSearchParams(search || "");
  const tab = TABS.includes(params.get("tab")) ? params.get("tab") : TAB_INTEGRATIONS;
  return {
    tab,
    integration: tab === TAB_BLUEPRINTS ? null : params.get("integration"),
    blueprint: tab === TAB_BLUEPRINTS ? params.get("blueprint") : null,
  };
}

/** The query string ("" or "?...") for a view. */
export function queryFromView(view) {
  const params = new URLSearchParams();
  if (view.tab === TAB_BLUEPRINTS) {
    params.set("tab", TAB_BLUEPRINTS);
    if (view.blueprint) {
      params.set("blueprint", view.blueprint);
    }
  } else {
    if (TABS.includes(view.tab) && view.tab !== TAB_INTEGRATIONS) {
      params.set("tab", view.tab);
    }
    if (view.integration) {
      params.set("integration", view.integration);
    }
  }
  const query = params.toString();
  return query ? `?${query}` : "";
}

/**
 * The path of a Home Assistant Marketplace page to open: /marketplace or a
 * page under it, anything else falls back to /marketplace, so a link
 * from the panel never leads anywhere else.
 */
export function haMarketplacePath(url) {
  const path = String(url || "");
  return /^\/marketplace(\/repository\/[A-Za-z0-9_.-]+)?$/.test(path) ? path : "/marketplace";
}
