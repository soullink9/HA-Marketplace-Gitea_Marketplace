// Where the panel is (tab, and the integration or blueprint whose details
// are open), kept in the address bar's query, so the browser's Back and
// Forward buttons move inside the panel and a link opens the same view.
//
//   ?tab=blueprints                       the Blueprints tab
//   ?integration=<id>                     an integration's details
//   ?tab=blueprints&blueprint=<key>       a blueprint's details (the key of a
//                                         followed one, or the source link of
//                                         one that is not installed)
//
// No query is the Integrations tab.

export const TAB_INTEGRATIONS = "integrations";
export const TAB_BLUEPRINTS = "blueprints";
const TABS = [TAB_INTEGRATIONS, TAB_BLUEPRINTS];

/** The view in a location.search string. Unknown values fall back to the list. */
export function viewFromQuery(search) {
  const params = new URLSearchParams(search || "");
  const tab = TABS.includes(params.get("tab")) ? params.get("tab") : TAB_INTEGRATIONS;
  return {
    tab,
    integration: tab === TAB_INTEGRATIONS ? params.get("integration") : null,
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
  } else if (view.integration) {
    params.set("integration", view.integration);
  }
  const query = params.toString();
  return query ? `?${query}` : "";
}
