// The release history of an integration, with release notes.

import { actionButton, downloadsText, escapeHtml, formatDate, link } from "../lib/html.js";

/**
 * Release notes are shown as plain text with their line breaks kept.
 * They are third-party text, so they are never rendered as HTML.
 */
export function releaseNotes(body) {
  if (!body || !body.trim()) {
    return '<p class="notes empty">No release notes.</p>';
  }
  return `<div class="notes">${escapeHtml(body.trim())}</div>`;
}

export function releaseList(details) {
  const rows = (details.releases || []).map((release) => {
    const badges = [];
    if (release.prerelease) {
      badges.push('<span class="badge warning">Pre-release</span>');
    }
    if (details.installed && release.tag === details.installed_ref) {
      badges.push('<span class="badge installed">Installed</span>');
    }
    const date = formatDate(release.published_at);
    const downloads = downloadsText(release.downloads);
    // The Home Assistant Marketplace manages it: versions are chosen there.
    const install = details.ha_marketplace_managed
      ? ""
      : actionButton("install-ref", "Install this version", { id: details.id, ref: release.tag }, "secondary");
    return `
      <li class="release card">
        <header>
          <h4>${link(release.url, release.name || release.tag)}</h4>
          <span class="version">${escapeHtml(release.version)}</span>
          ${date ? `<span class="date">${escapeHtml(date)}</span>` : ""}
          ${downloads ? `<span class="downloads">${escapeHtml(downloads)}</span>` : ""}
          <div class="badges">${badges.join("")}</div>
          <span class="spacer"></span>
          ${install}
        </header>
        ${releaseNotes(release.body)}
      </li>`;
  });
  if (rows.length === 0) {
    return '<div class="empty-state"><p>This repository has no releases.</p></div>';
  }
  return `<ul class="releases">${rows.join("")}</ul>`;
}
