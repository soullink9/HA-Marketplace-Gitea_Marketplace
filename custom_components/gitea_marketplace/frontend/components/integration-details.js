// The details view of one integration: what it is, its versions, links and
// the install and update controls first, then its releases (one at a time,
// see release-list.js), and the README and the technical details folded away
// at the end.

import { downloadsText, escapeHtml, factsCard, link, actionButton, safeUrl, workingLabel } from "../lib/html.js";
import { badges, cardActions, statusText } from "./status.js";
import { integrationIcon } from "./icon.js";
import { haMarketplaceButton, isWorkingOn, updatesInHaMarketplace } from "./integration-list.js";
import { readmeCard } from "./readme.js";
import { releaseList } from "./release-list.js";
import { haMarketplaceUpdate } from "../lib/filter.js";
import { KIND_CARD, KIND_THEME, kindOf } from "../lib/kinds.js";

/**
 * What an installed card or theme still needs: a card that is not a
 * dashboard resource (resources kept in YAML, or removed by hand), or
 * themes the frontend has not loaded (configuration.yaml does not include
 * the themes folder).
 */
export function setupNotice(details) {
  const kind = kindOf(details);
  if (!details.installed) {
    return "";
  }
  if (kind === KIND_CARD && details.resource_url && details.resource_listed !== true) {
    const how =
      details.resource_listed === null || details.resource_listed === undefined
        ? "Your dashboard resources are kept in YAML, which Gitea Marketplace doesn't edit. Add it under <code>lovelace: resources:</code>"
        : "It is not a dashboard resource right now. Add it under Settings &gt; Dashboards &gt; Resources";
    return `
    <aside class="notice setup-notice">
      <p><strong>Dashboards don't load this card yet.</strong> ${how} as a JavaScript module:</p>
      <pre><code>url: ${escapeHtml(details.resource_url)}
type: module</code></pre>
    </aside>`;
  }
  if (kind === KIND_THEME && details.themes_loaded === false) {
    return `
    <aside class="notice setup-notice">
      <p><strong>Home Assistant has not loaded this theme.</strong> Its files are in <code>themes/${escapeHtml(details.folder)}</code>;
        Home Assistant reads that folder when <code>configuration.yaml</code> has these lines. Add them, then restart Home Assistant:</p>
      <pre><code>frontend:
  themes: !include_dir_merge_named themes</code></pre>
    </aside>`;
  }
  return "";
}

/** The facts that differ by kind: the domain of an integration, the file of a card or theme. */
function kindFacts(details) {
  const kind = kindOf(details);
  if (kind === KIND_CARD) {
    const facts = [];
    if (details.filename) {
      facts.push(["Module", `<code>${escapeHtml(details.filename)}</code>`]);
    }
    if (details.installed && details.resource_url) {
      facts.push(["Dashboard resource", `<code>${escapeHtml(details.resource_url)}</code>`]);
    }
    return facts;
  }
  if (kind === KIND_THEME) {
    const facts = [];
    if (details.filename) {
      facts.push(["Theme file", `<code>${escapeHtml(details.filename)}</code>`]);
    }
    if (details.installed && (details.themes || []).length) {
      facts.push(["Themes", escapeHtml(details.themes.join(", "))]);
    }
    return facts;
  }
  return [["Domain", `<code>${escapeHtml(details.domain)}</code>`]];
}

/**
 * What a repository that is ahead of the Home Assistant Marketplace has, and
 * why the Home Assistant Marketplace doesn't offer it. "" without one.
 */
function newerSourceText(details) {
  const newer = details.ha_marketplace_newer_source;
  if (!newer) {
    return "";
  }
  const found = `Version ${escapeHtml(newer.version)} is on ${escapeHtml(newer.instance)} (${escapeHtml(newer.repository)})`;
  if (newer.same_repository) {
    return ` ${found}; the Home Assistant Marketplace has not noticed it yet.`;
  }
  const followed = details.ha_marketplace_repository
    ? `${escapeHtml(details.ha_marketplace_repository)} on GitHub`
    : "the GitHub repository it installed from";
  return ` ${found}. The Home Assistant Marketplace only checks ${followed}, so it offers this version once it is released there.`;
}

/**
 * The notice for an integration the Home Assistant Marketplace manages:
 * update it there. Taking control is offered, but only as a small link,
 * because it is not recommended (see lib/confirm.js for the warning it
 * shows first). When there is an update for it, the notice says where: in
 * the Home Assistant Marketplace (its page is one click away), in a
 * repository that is ahead of it, or both. Taking control then installs the
 * newest of them that a repository has.
 */
export function haMarketplaceNotice(details) {
  if (!details.ha_marketplace_managed) {
    return "";
  }
  const from = details.ha_marketplace_repository ? ` from ${escapeHtml(details.ha_marketplace_repository)}` : "";
  const version = details.ha_marketplace_version ? ` ${escapeHtml(details.ha_marketplace_version)}` : "";
  const installed = version || from ? ` It installed${version}${from}.` : "";
  if (haMarketplaceUpdate(details)) {
    const newer = details.ha_marketplace_newer_source;
    const there = updatesInHaMarketplace(details);
    const title = there ? "Update in the Home Assistant Marketplace." : `Update on ${escapeHtml(newer.instance)}.`;
    let offered = "";
    if (details.ha_marketplace_update_available) {
      offered = details.ha_marketplace_latest_version
        ? ` Version ${escapeHtml(details.ha_marketplace_latest_version)} is available in the Home Assistant Marketplace.`
        : " An update is available in the Home Assistant Marketplace.";
    }
    const installThere = there ? " Install it there, so the two don't overwrite each other." : "";
    // What taking control installs: the newest version found, else the one on offer here.
    const target = newer || { id: details.id, version: details.available_version, repository: details.repository };
    const here = target.version
      ? ` ${there ? "Or let" : "To have it now, let"} Gitea Marketplace take control and install ${escapeHtml(target.version)} from ${escapeHtml(target.repository)}${there ? " instead" : ""}.`
      : "";
    const takeControl = target.version
      ? actionButton("take-control", "Take control in Gitea Marketplace…", { id: target.id }, "secondary")
      : "";
    return `
    <aside class="notice ha-marketplace-notice update">
      <p><strong>${title}</strong>${offered}${newerSourceText(details)}${installed}${installThere}${here}</p>
      <div class="actions notice-actions">
        ${there ? haMarketplaceButton(details, "Open in the Home Assistant Marketplace") : ""}
        ${takeControl}
      </div>
    </aside>`;
  }
  const takeControl = details.available_version
    ? `<button type="button" class="link subtle" data-action="take-control" data-id="${escapeHtml(details.id)}">Take control in Gitea Marketplace…</button>`
    : "";
  return `
    <aside class="notice ha-marketplace-notice">
      <p><strong>Managed by the Home Assistant Marketplace.</strong>${installed}
        Install and update it in the Home Assistant Marketplace (Settings &gt; Marketplace), so the two don't overwrite each other.</p>
      ${takeControl}
    </aside>`;
}

/**
 * Every repository the integration is in, when there is more than one
 * (a Gitea repository and its GitHub mirror, say): where it is installed
 * from, and a button to install from, or switch to, each other one.
 * Clicking a source shows its own details (versions, releases, notes,
 * downloads) below; the one shown is marked.
 */
export function sourcesCard(details) {
  const sources = details.sources || [];
  if (sources.length < 2) {
    return "";
  }
  const installedAnywhere = sources.some((source) => source.installed);
  const newer = details.ha_marketplace_managed ? details.ha_marketplace_newer_source : null;
  const items = sources.map((source) => {
    const version = source.available_version
      ? `${escapeHtml(source.available_version)}${source.available_development ? " (development)" : ""}`
      : "nothing to install";
    let action = "";
    if (source.installed) {
      action = '<span class="badge installed">Installed from here</span>';
    } else if (newer && newer.id === source.id) {
      action = '<span class="badge update">Update</span>';
    } else if (!details.ha_marketplace_managed && source.available_version && source.reachable) {
      action = actionButton(
        "install-source",
        installedAnywhere ? "Switch to this source" : "Install from here",
        { id: source.id },
        installedAnywhere ? "secondary" : "primary",
      );
    }
    const shown = source.id === details.id;
    return `
      <li class="row source${shown ? " selected" : ""}" data-source="${escapeHtml(source.id)}">
        <button type="button" class="row-text source-pick" data-action="view-source" data-id="${escapeHtml(source.id)}"
          aria-pressed="${shown}" title="${shown ? "Shown below" : "Show this source's details below"}">
          <span class="row-name">${escapeHtml(source.instance)}${shown ? ' <span class="badge shown">Shown below</span>' : ""}</span>
          <span class="row-managed">${escapeHtml(source.repository)} · ${version}${source.downloads_total != null ? ` · ${escapeHtml(downloadsText(source.downloads_total))} in all` : ""}</span>
        </button>
        <div class="actions">${action}</div>
      </li>`;
  });
  let where = "Pick the one to install from; updates come from that one.";
  if (details.ha_marketplace_managed) {
    where = "Each is checked for a newer version than the Home Assistant Marketplace has.";
  } else if (installedAnywhere) {
    where = "Updates come from the one it is installed from.";
  }
  const intro = `It is in more than one repository. ${where} Click a source to see its details below.`;
  return `
    <h3 class="section-title">Sources</h3>
    <p class="hint sources-hint">${intro}</p>
    <ul class="rows sources">${items.join("")}</ul>`;
}

/**
 * The Downloads fact: the release on offer and all releases together, as
 * Gitea or GitHub count them (attachment downloads only). Read from the
 * server; Gitea Marketplace counts nothing itself.
 */
export function downloadsFact(details) {
  if ((details.releases || []).length === 0) {
    return null;
  }
  if (details.downloads_total === null || details.downloads_total === undefined) {
    return "Not counted (its releases have no attachments; source archive downloads aren't counted)";
  }
  const latest = downloadsText(details.downloads_latest);
  const total = `${downloadsText(details.downloads_total)} across all releases`;
  return latest ? `${latest} of this release · ${total}` : total;
}

/** Documentation and repository, as links under the name. */
function detailLinks(details) {
  const links = [link(details.repository_url, "Repository")];
  // Only a usable address: link() would leave a bare word otherwise.
  if (safeUrl(details.documentation)) {
    links.unshift(link(details.documentation, "Documentation"));
  }
  return `<p class="links">${links.join("")}</p>`;
}

/** The server, the Home Assistant it needs and its downloads, in one line. */
function detailSummary(details) {
  const parts = [details.instance];
  if (details.homeassistant) {
    parts.push(`Needs Home Assistant ${details.homeassistant}`);
  }
  if (details.downloads_total) {
    parts.push(downloadsText(details.downloads_total));
  }
  return parts.filter(Boolean).join(" · ");
}

/**
 * The details page. `pickedRef` is the version picked in the Releases
 * drop-down; without one, the release on offer is shown. `working` is the
 * change running now (see isWorkingOn) and `factsOpen` and
 * `readmeOpen` whether the technical details and the README are unfolded.
 */
export function integrationDetails(details, icon = null, pickedRef = null, { working = null, factsOpen = false, readmeOpen = false } = {}) {
  const facts = [
    ...kindFacts(details),
    ["Repository", link(details.repository_url, details.repository)],
    ["Server", escapeHtml(details.instance)],
  ];
  if (details.installed) {
    facts.push(["Installed from", escapeHtml(details.installed_ref)]);
  }
  if (details.installed && details.previous_version) {
    facts.push(["Before the last update", escapeHtml(details.previous_version)]);
  }
  const downloads = downloadsFact(details);
  if (downloads) {
    facts.push(["Downloads", escapeHtml(downloads)]);
  }
  if (details.homeassistant) {
    facts.push(["Needs Home Assistant", escapeHtml(details.homeassistant)]);
  }
  if (details.documentation) {
    facts.push(["Documentation", link(details.documentation, details.documentation)]);
  }
  const actions = isWorkingOn(details, working)
    ? workingLabel(working.label)
    : cardActions(details, { withDetails: false, withInstall: (details.sources || []).length < 2, withRollback: true });
  return `
    <section class="details">
      <button type="button" class="back" data-action="back">← Back</button>
      <header class="hero card">
        ${integrationIcon(details, icon, "large")}
        <div class="title">
          <h2>${escapeHtml(details.name)}</h2>
          <p class="description">${escapeHtml(details.description)}</p>
          ${badges(details)}
          <p class="status-line">${escapeHtml(statusText(details))}</p>
          <p class="summary">${escapeHtml(detailSummary(details))}</p>
          ${detailLinks(details)}
        </div>
        <div class="actions">${actions}</div>
      </header>
      ${haMarketplaceNotice(details)}
      ${setupNotice(details)}
      ${sourcesCard(details)}
      <h3 class="section-title">Releases</h3>
      ${releaseList(details, pickedRef)}
      ${readmeCard(details, readmeOpen)}
      ${factsCard(facts, factsOpen)}
    </section>`;
}
