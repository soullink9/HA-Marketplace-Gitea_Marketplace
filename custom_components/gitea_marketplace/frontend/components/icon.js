// The icon of an integration, card or theme, or a coloured letter tile while
// it loads or when there is none.
//
// Icons come from the gitea_marketplace/icon command as PNG data: URLs.
// Anything else is ignored, so no other kind of URL ever reaches an <img>.

import { escapeHtml } from "../lib/html.js";

const PNG_DATA_URL = /^data:image\/png;base64,[A-Za-z0-9+/]+=*$/;

/** True if value is a PNG data: URL as the backend sends it. */
export function isIconUrl(value) {
  return typeof value === "string" && PNG_DATA_URL.test(value);
}

/** A stable hue (0-359) for a domain, so each letter tile keeps its colour. */
export function hueFor(text) {
  let hash = 0;
  for (const character of String(text || "")) {
    hash = (hash * 31 + character.codePointAt(0)) % 360;
  }
  return hash;
}

/**
 * The icon of an integration. size is "" (cards) or "large" (details).
 * icon is the data: URL, or null/undefined when there is none (yet).
 */
export function integrationIcon(integration, icon, size = "") {
  const className = size ? `icon ${size}` : "icon";
  if (isIconUrl(icon)) {
    return `<img class="${className}" src="${escapeHtml(icon)}" alt="" loading="lazy">`;
  }
  const letter = (integration.name || integration.domain || "?").trim().charAt(0).toUpperCase();
  return `<div class="${className} placeholder" style="--hue: ${hueFor(integration.domain)}" aria-hidden="true">${escapeHtml(letter)}</div>`;
}

/**
 * The icon for an integration's details: its own source's, else that of
 * another repository it is in (a GitHub mirror without one shows the
 * Gitea repository's), else null for the letter tile.
 */
export function iconForDetails(icons, details) {
  if (icons[details.id]) {
    return icons[details.id];
  }
  for (const source of details.sources || []) {
    if (icons[source.id]) {
      return icons[source.id];
    }
  }
  return null;
}
