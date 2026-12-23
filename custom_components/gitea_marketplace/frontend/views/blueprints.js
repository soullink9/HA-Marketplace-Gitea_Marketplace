// Blueprints: every saved blueprint Gitea Marketplace follows (one with a
// source link), in a section per kind (automation, script, template), those
// with an update first; under "Not installed", the blueprints found in
// the repositories of the servers set up here and of the followed ones, with
// an Install button; and the details of one. A followed blueprint is named by its key
// ("automation/<path>"), one not installed by its source link.

import { actionButton, escapeHtml, factsCard, link, workingLabel } from "../lib/html.js";
import { isIconUrl } from "../components/icon.js";
import { sortBlueprints } from "../lib/filter.js";
import { listSection, rowLabel } from "../components/integration-list.js";
import { releaseNotes } from "../components/release-list.js";
import { loadingView, toolbar } from "./integrations.js";

const DOMAIN_NAMES = { automation: "Automation", script: "Script", template: "Template" };
// The order of the sections; any other kind comes after these.
const DOMAIN_ORDER = ["automation", "script", "template"];

/** "Automation blueprint", "Script blueprint", or the domain as it is. */
export function blueprintKind(blueprint) {
  return `${DOMAIN_NAMES[blueprint.domain] || blueprint.domain} blueprint`;
}

/**
 * The blueprint's own icon (a PNG next to its file at the source, sent as a
 * data: URL), or the "B" tile when it has none.
 */
export function blueprintIcon(blueprint, size = "small") {
  if (isIconUrl(blueprint.icon)) {
    return `<img class="icon ${size}" src="${escapeHtml(blueprint.icon)}" alt="" loading="lazy">`;
  }
  return `<div class="icon ${size} placeholder blueprint-icon" aria-hidden="true">B</div>`;
}

/**
 * Where a blueprint comes from, as in "soullink9 · Gitea" or
 * "Home Assistant Core · GitHub"; just the site when the owner is unknown.
 */
export function sourceText(blueprint) {
  return [blueprint.source_owner, blueprint.source_site].filter(Boolean).join(" · ");
}

/** True if the blueprint matches every word of the search. */
function matches(blueprint, search) {
  const words = String(search || "").toLowerCase().split(/\s+/).filter(Boolean);
  const text = [blueprint.name, blueprint.domain, blueprint.path, sourceText(blueprint)].join(" ").toLowerCase();
  return words.every((word) => text.includes(word));
}

/**
 * A blueprint's buttons, or what is being done to it: working is
 * { key, label } with the key of a followed blueprint or the source link of
 * one that is not installed.
 */
function buttons(key, working, html) {
  return working && working.key === key ? workingLabel(working.label) : html;
}

/** The blueprints grouped by kind, in DOMAIN_ORDER, each group updates first. */
export function blueprintGroups(blueprints) {
  const groups = new Map();
  for (const blueprint of sortBlueprints(blueprints)) {
    if (!groups.has(blueprint.domain)) {
      groups.set(blueprint.domain, []);
    }
    groups.get(blueprint.domain).push(blueprint);
  }
  const rank = (domain) => {
    const index = DOMAIN_ORDER.indexOf(domain);
    return index === -1 ? DOMAIN_ORDER.length : index;
  };
  return [...groups.entries()].sort(([a], [b]) => rank(a) - rank(b) || a.localeCompare(b));
}

export function blueprintRow(blueprint, working = null) {
  const data = { key: blueprint.key };
  const update = blueprint.update_available ? actionButton("update-blueprint", "Update", data, "primary") : "";
  const label = [blueprintKind(blueprint), sourceText(blueprint)].filter(Boolean).join(" · ");
  const version = blueprint.update_available ? `${blueprint.available_version} available` : "";
  const problem = blueprint.problem
    ? ` <span class="badge warning" title="${escapeHtml(blueprint.problem)}">Source unavailable</span>`
    : "";
  return `
    <li class="row" data-open="blueprint-details" data-blueprint="${escapeHtml(blueprint.key)}">
      ${blueprintIcon(blueprint)}
      <div class="row-text">
        <span class="row-name">${escapeHtml(blueprint.name)}${problem}</span>
        ${rowLabel(label, version)}
      </div>
      <div class="actions">${buttons(blueprint.key, working, `${update}${actionButton("blueprint-details", "Details", data, "secondary")}`)}</div>
    </li>`;
}

/** A blueprint that could be installed: its kind and source, Install and Details. */
export function availableRow(blueprint, working = null) {
  const data = { key: blueprint.source_url };
  const label = [blueprintKind(blueprint), sourceText(blueprint)].filter(Boolean).join(" · ");
  return `
    <li class="row" data-open="blueprint-details" data-available="${escapeHtml(blueprint.source_url)}">
      ${blueprintIcon(blueprint)}
      <div class="row-text">
        <span class="row-name">${escapeHtml(blueprint.name)}</span>
        ${rowLabel(label)}
      </div>
      <div class="actions">${buttons(blueprint.source_url, working, `${actionButton("install-blueprint", "Install", data, "primary")}${actionButton("blueprint-details", "Details", data, "secondary")}`)}</div>
    </li>`;
}

/** A section per kind, each row drawn by row(). */
function kindSections(blueprints, row, working) {
  return blueprintGroups(blueprints).map(([domain, items]) =>
    listSection(`${DOMAIN_NAMES[domain] || domain} blueprints`, items.map((item) => row(item, working))),
  ).join("");
}

/** state.blueprintsEnabled is false while "Follow blueprint updates" is off. */
export function blueprintsView(state) {
  const loading = loadingView(state);
  if (loading) {
    return loading;
  }
  if (state.blueprintsEnabled === false) {
    return `<div class="empty-state"><p>Blueprint updates are turned off. Turn on <strong>Follow blueprint updates</strong> in Settings &gt; Devices &amp; services &gt; Gitea Marketplace &gt; Configure.</p></div>`;
  }
  const shown = sortBlueprints(state.blueprints).filter((item) => matches(item, state.search));
  const available = (state.availableBlueprints || []).filter((item) => matches(item, state.search));
  if (shown.length === 0 && available.length === 0) {
    const empty =
      (state.blueprints || []).length + (state.availableBlueprints || []).length === 0
        ? "No blueprints yet. Blueprints in your repositories show up here to install, and so do the ones you import from a link (Settings &gt; Automations &amp; scenes &gt; Blueprints &gt; Import)."
        : "No blueprints match the search.";
    return `${toolbar(state.search, state.checking)}<div class="empty-state"><p>${empty}</p></div>`;
  }
  if (available.length === 0) {
    return `${toolbar(state.search, state.checking)}${kindSections(shown, blueprintRow, state.working)}`;
  }
  // Installed first, then what else the repositories have.
  const installed = shown.length
    ? `<h2 class="group-title">Installed</h2>${kindSections(shown, blueprintRow, state.working)}`
    : "";
  return `${toolbar(state.search, state.checking)}${installed}<h2 class="group-title">Not installed</h2>${kindSections(available, availableRow, state.working)}`;
}

/** The link to a blueprint's source, under its name. */
function sourceLink(blueprint) {
  const source = link(blueprint.source_url, "Source");
  return `<p class="links">${source}</p>`;
}

/**
 * The details of a blueprint that could be installed. working: see
 * buttons(); factsOpen: see factsCard().
 */
export function availableDetails(blueprint, { working = null, factsOpen = false } = {}) {
  const facts = [
    ["Kind", escapeHtml(blueprintKind(blueprint))],
    ["From", escapeHtml(sourceText(blueprint))],
    ["Repository", `${escapeHtml(blueprint.repository)}: <code>${escapeHtml(blueprint.path)}</code>`],
    ["Saved as", `<code>blueprints/${escapeHtml(blueprint.domain)}/${escapeHtml(blueprint.target_path)}</code>`],
    ["Source", link(blueprint.source_url, blueprint.source_url)],
  ];
  const about = blueprint.description
    ? `<h3 class="section-title">About</h3>${releaseNotes(blueprint.description)}`
    : "";
  return `
    <section class="details">
      <button type="button" class="back" data-action="back">← Back</button>
      <header class="hero card">
        ${blueprintIcon(blueprint, "large")}
        <div class="title">
          <h2>${escapeHtml(blueprint.name)}</h2>
          <p class="description">${escapeHtml(blueprintKind(blueprint))} · ${escapeHtml(sourceText(blueprint))}</p>
          <p class="status-line">Not installed, ${escapeHtml(blueprint.version)} available</p>
          ${sourceLink(blueprint)}
        </div>
        <div class="actions">${buttons(blueprint.source_url, working, actionButton("install-blueprint", "Install", { key: blueprint.source_url }, "primary"))}</div>
      </header>
      ${about}
      ${factsCard(facts, factsOpen)}
    </section>`;
}

/** The details of a followed blueprint; the options are those of availableDetails(). */
export function blueprintDetails(blueprint, { working = null, factsOpen = false } = {}) {
  const facts = [
    ["Kind", escapeHtml(blueprintKind(blueprint))],
    ["File", `<code>blueprints/${escapeHtml(blueprint.domain)}/${escapeHtml(blueprint.path)}</code>`],
    ["From", escapeHtml(sourceText(blueprint))],
    ["Source", link(blueprint.source_url, blueprint.source_url)],
  ];
  const status = blueprint.update_available
    ? `Installed ${blueprint.installed_version}, ${blueprint.available_version} available`
    : `Installed ${blueprint.installed_version}`;
  const problem = blueprint.problem
    ? `<aside class="notice setup-notice"><p><strong>Its source can't be read.</strong> ${escapeHtml(blueprint.problem)}</p></aside>`
    : "";
  const update = blueprint.update_available
    ? actionButton("update-blueprint", "Update", { key: blueprint.key }, "primary")
    : "";
  const notes = blueprint.update_available && blueprint.notes
    ? `<h3 class="section-title">What's new</h3>${releaseNotes(blueprint.notes)}`
    : "";
  return `
    <section class="details">
      <button type="button" class="back" data-action="back">← Back</button>
      <header class="hero card">
        ${blueprintIcon(blueprint, "large")}
        <div class="title">
          <h2>${escapeHtml(blueprint.name)}</h2>
          <p class="description">${escapeHtml(blueprintKind(blueprint))} · ${escapeHtml(sourceText(blueprint))}</p>
          <p class="status-line">${escapeHtml(status)}</p>
          ${sourceLink(blueprint)}
        </div>
        <div class="actions">${buttons(blueprint.key, working, update)}</div>
      </header>
      ${problem}
      ${notes}
      ${factsCard(facts, factsOpen)}
    </section>`;
}
