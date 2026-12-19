// The releases of an integration on its details page: one version at a
// time, with a drop-down to show (and install) any other.

import { actionButton, downloadsText, escapeHtml, formatDate, link } from "../lib/html.js";
import { renderMarkdown } from "../lib/markdown.js";

/**
 * Release notes (and blueprint descriptions) rendered as Markdown, the way
 * Gitea and GitHub show them. They are third-party text: lib/markdown.js
 * escapes everything and makes only http and https links.
 */
export function releaseNotes(body) {
  if (!body || !body.trim()) {
    return '<p class="notes empty">No release notes.</p>';
  }
  return `<div class="notes markdown">${renderMarkdown(body.trim())}</div>`;
}

/** Every ref that can be installed: releases (newest first), other tags, and the default branch. */
export function installableRefs(details) {
  const refs = (details.releases || []).map((release) => ({
    ref: release.tag,
    kind: "release",
    label: `${release.version}${release.prerelease ? " (pre-release)" : ""}`,
  }));
  for (const tag of details.tags || []) {
    refs.push({ ref: tag, kind: "tag", label: `${tag} (tag)` });
  }
  if (details.default_branch) {
    refs.push({ ref: details.default_branch, kind: "branch", label: `${details.default_branch} (development)` });
  }
  return refs;
}

/**
 * The ref shown when none was picked: the release on offer (the newest one,
 * or the newest stable one when pre-releases are off), else the newest release.
 */
export function defaultRef(details) {
  const releases = details.releases || [];
  if (releases.some((release) => release.tag === details.available_ref)) {
    return details.available_ref;
  }
  if (releases.length > 0) {
    return releases[0].tag;
  }
  const refs = installableRefs(details);
  return refs.length > 0 ? refs[0].ref : null;
}

function picker(details, refs, shown) {
  const installed = details.installed ? details.installed_ref : null;
  const option = (item) => {
    const extra = [];
    if (item.ref === details.available_ref && item.kind === "release") {
      extra.push("latest");
    }
    if (item.ref === installed) {
      extra.push("installed");
    }
    const label = extra.length ? `${item.label} · ${extra.join(", ")}` : item.label;
    const selected = item.ref === shown ? " selected" : "";
    return `<option value="${escapeHtml(item.ref)}"${selected}>${escapeHtml(label)}</option>`;
  };
  const group = (kind, title) => {
    const items = refs.filter((item) => item.kind === kind);
    return items.length ? `<optgroup label="${escapeHtml(title)}">${items.map(option).join("")}</optgroup>` : "";
  };
  const count = (details.releases || []).length;
  return `
    <div class="release-picker">
      <label>Version
        <select data-input="release" data-id="${escapeHtml(details.id)}">
          ${group("release", "Releases")}${group("tag", "Other tags")}${group("branch", "Default branch")}
        </select>
      </label>
      ${count > 1 ? `<span class="hint">${count} releases</span>` : ""}
    </div>`;
}

function installButton(details, ref) {
  // The Home Assistant Marketplace manages it: versions are chosen there.
  if (details.ha_marketplace_managed) {
    return "";
  }
  return actionButton("install-ref", "Install this version", { id: details.id, ref }, "secondary");
}

function releaseCard(details, release) {
  const badges = [];
  if (release.prerelease) {
    badges.push('<span class="badge warning">Pre-release</span>');
  }
  if (details.installed && release.tag === details.installed_ref) {
    badges.push('<span class="badge installed">Installed</span>');
  }
  const date = formatDate(release.published_at);
  const downloads = downloadsText(release.downloads);
  return `
    <article class="release card">
      <header>
        <h4>${link(release.url, release.name || release.tag)}</h4>
        <span class="version">${escapeHtml(release.version)}</span>
        ${date ? `<span class="date">${escapeHtml(date)}</span>` : ""}
        ${downloads ? `<span class="downloads">${escapeHtml(downloads)}</span>` : ""}
        <div class="badges">${badges.join("")}</div>
        <span class="spacer"></span>
        ${installButton(details, release.tag)}
      </header>
      ${releaseNotes(release.body)}
    </article>`;
}

function refCard(details, item) {
  const installed = details.installed && item.ref === details.installed_ref
    ? '<span class="badge installed">Installed</span>'
    : "";
  const text = item.kind === "branch"
    ? "The newest code on the default branch, not a release. It may not be finished."
    : "A tag without a release, so it has no release notes.";
  return `
    <article class="release card">
      <header>
        <h4>${escapeHtml(item.label)}</h4>
        <div class="badges">${installed}</div>
        <span class="spacer"></span>
        ${installButton(details, item.ref)}
      </header>
      <p class="notes empty">${escapeHtml(text)}</p>
    </article>`;
}

/**
 * The Releases section: the version picked in the drop-down (by default
 * the release on offer), its notes, and a button to install it.
 */
export function releaseList(details, picked = null) {
  const refs = installableRefs(details);
  if (refs.length === 0) {
    return '<div class="empty-state"><p>This repository has no releases.</p></div>';
  }
  const shown = refs.some((item) => item.ref === picked) ? picked : defaultRef(details);
  const release = (details.releases || []).find((item) => item.tag === shown);
  const card = release ? releaseCard(details, release) : refCard(details, refs.find((item) => item.ref === shown));
  const none = (details.releases || []).length === 0
    ? '<p class="hint">This repository has no releases yet; a tag or the default branch can be installed.</p>'
    : "";
  return `${picker(details, refs, shown)}${none}${card}`;
}
