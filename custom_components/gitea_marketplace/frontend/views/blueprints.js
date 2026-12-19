// Blueprints: every saved blueprint Gitea Marketplace follows (one with a
// source link), in a section per kind (automation, script, template), those
// with an update first; under "Not installed", the other blueprints found
// in the repositories of the followed ones, with an Install button; and the
// details of one. A followed blueprint is named by its key
// ("automation/<path>"), one not installed by its source link.

import { actionButton, escapeHtml, link } from "../lib/html.js";
import { isIconUrl } from "../components/icon.js";
import { sortBlueprints } from "../lib/filter.js";
import { listSection } from "../components/integration-list.js";
import { releaseNotes } from "../components/release-list.js";
import { toolbar } from "./integrations.js";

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

export function blueprintRow(blueprint) {
  const data = { key: blueprint.key };
  const update = blueprint.update_available ? actionButton("update-blueprint", "Update", data, "primary") : "";
  const parts = [blueprintKind(blueprint), sourceText(blueprint)];
  if (blueprint.update_available) {
    parts.push(`${blueprint.available_version} available`);
  }
  const label = parts.filter(Boolean).join(" · ");
  const problem = blueprint.problem
    ? ` <span class="badge warning" title="${escapeHtml(blueprint.problem)}">Source unavailable</span>`
    : "";
  return `
    <li class="row" data-blueprint="${escapeHtml(blueprint.key)}">
      ${blueprintIcon(blueprint)}
      <div class="row-text">
        <span class="row-name">${escapeHtml(blueprint.name)}${problem}</span>
        <span class="row-managed">${escapeHtml(label)}</span>
      </div>
      <div class="actions">${update}${actionButton("blueprint-details", "Details", data, "secondary")}</div>
    </li>`;
}

/** A blueprint that could be installed: its kind and source, Install and Details. */
export function availableRow(blueprint) {
  const data = { key: blueprint.source_url };
  const label = [blueprintKind(blueprint), sourceText(blueprint)].filter(Boolean).join(" · ");
  return `
    <li class="row" data-available="${escapeHtml(blueprint.source_url)}">
      ${blueprintIcon(blueprint)}
      <div class="row-text">
        <span class="row-name">${escapeHtml(blueprint.name)}</span>
        <span class="row-managed">${escapeHtml(label)}</span>
      </div>
      <div class="actions">${actionButton("install-blueprint", "Install", data, "primary")}${actionButton("blueprint-details", "Details", data, "secondary")}</div>
    </li>`;
}

/** A section per kind, each row drawn by row(). */
function kindSections(blueprints, row) {
  return blueprintGroups(blueprints).map(([domain, items]) =>
    listSection(`${DOMAIN_NAMES[domain] || domain} blueprints`, items.map(row)),
  ).join("");
}

/** state.blueprintsEnabled is false while "Follow blueprint updates" is off. */
export function blueprintsView(state) {
  if (state.blueprintsEnabled === false) {
    return `<div class="empty-state"><p>Blueprint updates are turned off. Turn on <strong>Follow blueprint updates</strong> in Settings &gt; Devices &amp; services &gt; Gitea Marketplace &gt; Configure.</p></div>`;
  }
  const shown = sortBlueprints(state.blueprints).filter((item) => matches(item, state.search));
  const available = (state.availableBlueprints || []).filter((item) => matches(item, state.search));
  if (shown.length === 0 && available.length === 0) {
    const empty =
      (state.blueprints || []).length === 0
        ? "No followed blueprints yet. Blueprints imported from a link (Settings &gt; Automations &amp; scenes &gt; Blueprints &gt; Import) show up here."
        : "No blueprints match the search.";
    return `${toolbar(state.search, state.checking)}<div class="empty-state"><p>${empty}</p></div>`;
  }
  if (available.length === 0) {
    return `${toolbar(state.search, state.checking)}${kindSections(shown, blueprintRow)}`;
  }
  // Installed first, then what else the followed repositories have.
  const installed = shown.length
    ? `<h2 class="group-title">Installed</h2>${kindSections(shown, blueprintRow)}`
    : "";
  return `${toolbar(state.search, state.checking)}${installed}<h2 class="group-title">Not installed</h2>${kindSections(available, availableRow)}`;
}

/** The details of a blueprint that could be installed. */
export function availableDetails(blueprint) {
  const facts = [
    ["Kind", escapeHtml(blueprintKind(blueprint))],
    ["From", escapeHtml(sourceText(blueprint))],
    ["Version", escapeHtml(blueprint.version)],
    ["Repository", `${escapeHtml(blueprint.repository)}: <code>${escapeHtml(blueprint.path)}</code>`],
    ["Saved as", `<code>blueprints/${escapeHtml(blueprint.domain)}/${escapeHtml(blueprint.target_path)}</code>`],
    ["Source", link(blueprint.source_url, blueprint.source_url)],
  ];
  const rows = facts.map(([label, value]) => `<dt>${escapeHtml(label)}</dt><dd>${value}</dd>`).join("");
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
          <p class="description">${escapeHtml(blueprintKind(blueprint))} · ${escapeHtml(sourceText(blueprint))} · Not installed</p>
        </div>
        <div class="actions">${actionButton("install-blueprint", "Install", { key: blueprint.source_url }, "primary")}</div>
      </header>
      <div class="card facts"><dl>${rows}</dl></div>
      ${about}
    </section>`;
}

export function blueprintDetails(blueprint) {
  const facts = [
    ["Kind", escapeHtml(blueprintKind(blueprint))],
    ["File", `<code>blueprints/${escapeHtml(blueprint.domain)}/${escapeHtml(blueprint.path)}</code>`],
    ["From", escapeHtml(sourceText(blueprint))],
    ["Installed", escapeHtml(blueprint.installed_version)],
    ["Source", link(blueprint.source_url, blueprint.source_url)],
  ];
  if (blueprint.update_available) {
    facts.splice(4, 0, ["Available", `<strong>${escapeHtml(blueprint.available_version)}</strong>`]);
  }
  if (blueprint.problem) {
    facts.push(["Problem", escapeHtml(blueprint.problem)]);
  }
  const rows = facts.map(([label, value]) => `<dt>${escapeHtml(label)}</dt><dd>${value}</dd>`).join("");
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
        </div>
        <div class="actions">${update}</div>
      </header>
      <div class="card facts"><dl>${rows}</dl></div>
      ${notes}
    </section>`;
}
