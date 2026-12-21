// Small helpers for building HTML safely from strings.
//
// Every value that comes from a repository (names, descriptions, release
// notes) is third-party text, so it is always escaped before it is put into
// the page. Views build their HTML only through these helpers.

const ESCAPES = {
  "&": "&amp;",
  "<": "&lt;",
  ">": "&gt;",
  '"': "&quot;",
  "'": "&#39;",
};

/** Escape text for use in HTML content and attribute values. */
export function escapeHtml(value) {
  if (value === null || value === undefined) {
    return "";
  }
  return String(value).replace(/[&<>"']/g, (character) => ESCAPES[character]);
}

/**
 * Return the URL if it is http or https, otherwise an empty string.
 * Keeps "javascript:" and similar links out of the page.
 */
export function safeUrl(value) {
  if (typeof value !== "string") {
    return "";
  }
  try {
    const url = new URL(value);
    if (url.protocol === "http:" || url.protocol === "https:") {
      return url.href;
    }
  } catch (error) {
    // Not a URL at all.
  }
  return "";
}

/** A link that opens in a new tab, or plain text when the URL is not safe. */
export function link(url, text) {
  const href = safeUrl(url);
  if (!href) {
    return escapeHtml(text);
  }
  return `<a href="${escapeHtml(href)}" target="_blank" rel="noopener noreferrer">${escapeHtml(text)}</a>`;
}

/** Format an ISO date as a short local date, or "" when there is none. */
export function formatDate(value) {
  if (!value) {
    return "";
  }
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return "";
  }
  return date.toLocaleDateString();
}

/**
 * A download count in words: "1 download", "1,234 downloads". Gitea and
 * GitHub count downloads of release attachments only, so null (nothing
 * counted) is "" and the caller says so.
 */
export function downloadsText(count) {
  if (count === null || count === undefined) {
    return "";
  }
  return `${Number(count).toLocaleString("en-US")} download${count === 1 ? "" : "s"}`;
}

/** A button that triggers a panel action, with its data as attributes. */
export function actionButton(action, label, data = {}, kind = "", { disabled = false } = {}) {
  const attributes = Object.entries(data)
    .map(([key, value]) => ` data-${key}="${escapeHtml(value)}"`)
    .join("");
  const className = kind ? ` class="${escapeHtml(kind)}"` : "";
  const disabledAttribute = disabled ? " disabled" : "";
  return `<button type="button" data-action="${escapeHtml(action)}"${attributes}${className}${disabledAttribute}>${escapeHtml(label)}</button>`;
}

/**
 * What replaces an item's buttons while it is being changed: a spinner and
 * a word or two ("Updating…").
 */
export function workingLabel(label) {
  return `<span class="working"><span class="spinner" aria-hidden="true"></span>${escapeHtml(label)}</span>`;
}

/**
 * The facts of a details page, folded away: label and value (HTML) pairs.
 * open keeps it unfolded when the panel redraws.
 */
export function factsCard(facts, open = false) {
  const rows = facts.map(([label, value]) => `<dt>${escapeHtml(label)}</dt><dd>${value}</dd>`).join("");
  return `
    <details class="card facts" data-facts${open ? " open" : ""}>
      <summary>Technical details</summary>
      <dl>${rows}</dl>
    </details>`;
}
