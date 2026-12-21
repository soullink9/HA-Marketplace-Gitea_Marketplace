// What Gitea Marketplace installs: integrations, dashboard cards and
// themes. Each has its own tab and its own words; everything else (rows,
// details, releases, sources) is shared. A row's `kind` comes from the
// backend; rows without one are integrations.

export const KIND_INTEGRATION = "integration";
export const KIND_CARD = "card";
export const KIND_THEME = "theme";

const KINDS = {
  [KIND_INTEGRATION]: {
    tab: "integrations",
    label: "Integrations",
    one: "integration",
    empty: "No integrations found yet. Add a Gitea server or GitHub account under Settings &gt; Devices &amp; services, or check its options.",
    noMatch: "No integrations match the search.",
  },
  [KIND_CARD]: {
    tab: "cards",
    label: "Dashboard cards",
    // The tab's name on a phone, where all four tabs have to fit.
    shortLabel: "Cards",
    one: "dashboard card",
    empty: "No dashboard cards found yet. A repository is offered as a card when it has a hacs.json and a JavaScript module named after it, in its root, in dist/ or attached to its release.",
    noMatch: "No dashboard cards match the search.",
  },
  [KIND_THEME]: {
    tab: "themes",
    label: "Themes",
    one: "theme",
    empty: "No themes found yet. A repository is offered as a theme when it has a hacs.json and its themes in themes/*.yaml.",
    noMatch: "No themes match the search.",
  },
};

/** The kind of a row (integration when the backend sent none). */
export function kindOf(item) {
  return (item && KINDS[item.kind] && item.kind) || KIND_INTEGRATION;
}

/** The words and tab of a kind. */
export function kindInfo(kind) {
  return KINDS[kind] || KINDS[KIND_INTEGRATION];
}

/** The kind a tab lists, or null for a tab that lists none (Blueprints). */
export function kindOfTab(tab) {
  const found = Object.entries(KINDS).find(([, info]) => info.tab === tab);
  return found ? found[0] : null;
}

/** The tab a row belongs to. */
export function tabOf(item) {
  return kindInfo(kindOf(item)).tab;
}

/** The rows of one kind. */
export function ofKind(items, kind) {
  return (items || []).filter((item) => kindOf(item) === kind);
}
