// What the panel asks before installing, updating or removing.
//
// Nothing is installed or removed without an explicit confirmation. These
// functions only build the question; the dialog shows it.

import { KIND_CARD, KIND_INTEGRATION, KIND_THEME, kindOf } from "./kinds.js";

export const RESTART_NOTE = "Restart Home Assistant to load the change (Settings > System > Repairs shows it too).";

/**
 * What to say after an install, update or roll back, from the answer of
 * Home Assistant: a restart for an integration; for a card, whether it is
 * a dashboard resource; for a theme, whether it is loaded.
 */
export function changeNote(result) {
  if (!result || result.restart_required !== false) {
    return RESTART_NOTE;
  }
  if (result.resource_url !== undefined) {
    return result.resource_listed === true
      ? "It is a dashboard resource now; reload open dashboards to use it."
      : `Add ${result.resource_url} as a dashboard resource (JavaScript module) to use it; its details say how.`;
  }
  if (result.themes !== undefined) {
    return result.themes_loaded
      ? "Pick it under your profile, or set it on a dashboard."
      : "Home Assistant has not loaded it: configuration.yaml needs to include the themes folder; its details say how.";
  }
  return "";
}

/** Where an item lives in the configuration folder. */
export function itemPath(item) {
  const kind = kindOf(item);
  const folder = item.folder || item.domain;
  if (kind === KIND_CARD) {
    return `www/gitea_marketplace/${folder}`;
  }
  if (kind === KIND_THEME) {
    return `themes/${folder}`;
  }
  return `custom_components/${item.domain}`;
}

/** What follows an install, an update or a roll back, by kind. */
function afterChange(item) {
  const kind = kindOf(item);
  if (kind === KIND_CARD) {
    return "It is added as a dashboard resource; reload open dashboards to use it. No restart is needed.";
  }
  if (kind === KIND_THEME) {
    return "Home Assistant reloads its themes; pick it under your profile. No restart is needed.";
  }
  return "Home Assistant must be restarted afterwards to load it.";
}

/** The warning about trusting what is installed, by kind (none for themes). */
function trustWarning(item) {
  const kind = kindOf(item);
  if (kind === KIND_CARD) {
    return ["A dashboard card's code runs in the browser of everyone who opens a dashboard. Only install cards you trust."];
  }
  if (kind === KIND_THEME) {
    return [];
  }
  return ["Repository code runs inside Home Assistant. Only install integrations you trust."];
}

/** "Name (domain)" for an integration, just the name for a card or theme. */
function title(item) {
  return kindOf(item) === KIND_INTEGRATION ? `${item.name} (${item.domain})` : item.name;
}

/** Compare two dotted versions roughly, to warn about a downgrade. */
function isOlder(candidate, current) {
  const parse = (value) =>
    String(value || "")
      .replace(/^v(?=\d)/i, "")
      .split(/[.\-+]/)
      .map((part) => Number.parseInt(part, 10));
  const left = parse(candidate);
  const right = parse(current);
  if (left.some(Number.isNaN) || right.some(Number.isNaN)) {
    return false;
  }
  for (let index = 0; index < Math.max(left.length, right.length); index += 1) {
    const a = left[index] || 0;
    const b = right[index] || 0;
    if (a !== b) {
      return a < b;
    }
  }
  return false;
}

/**
 * The confirmation for installing an integration at a version.
 * Returns { title, lines, warnings, confirmLabel, overwrite, takeOver, danger }.
 */
export function installConfirmation(integration, version, ref, development = false) {
  const warnings = [];
  const isUpdate = integration.installed;
  if (integration.existing_unmanaged) {
    if (integration.managed_from) {
      warnings.push(
        `${integration.name} is currently installed from ${integration.managed_from}. ` +
          "Installing replaces it with this repository's version.",
      );
    } else {
      warnings.push(
        `${itemPath(integration)} already exists and was not installed by ` +
          "Gitea Marketplace. Installing replaces it, and Gitea Marketplace manages it from then on.",
      );
    }
  }
  if (isUpdate && integration.installed_version && isOlder(version, integration.installed_version)) {
    warnings.push(`${version} is older than the installed ${integration.installed_version}.`);
  }
  if (development) {
    warnings.push(`${ref} is a branch: this installs a development version.`);
  }
  warnings.push(...trustWarning(integration));
  return {
    title: `${isUpdate ? "Update" : "Install"} ${integration.name}?`,
    lines: [`${title(integration)} ${version} from ${integration.repository}.`, afterChange(integration)],
    warnings,
    confirmLabel: isUpdate ? "Update" : "Install",
    overwrite: Boolean(integration.existing_unmanaged),
    takeOver: false,
    danger: false,
  };
}

/**
 * The confirmation for taking control of an integration the Home
 * Assistant Marketplace manages. Not recommended: it still lists it as installed and may update it
 * again, which overwrites this installation.
 */
export function takeOverConfirmation(integration, version) {
  const from = integration.ha_marketplace_repository ? ` (from ${integration.ha_marketplace_repository})` : "";
  return {
    title: `Take control of ${integration.name} from the Home Assistant Marketplace?`,
    lines: [
      `The Home Assistant Marketplace manages ${integration.domain}${from}. Gitea Marketplace would replace ` +
        `custom_components/${integration.domain} with ${version} from ${integration.repository} ` +
        "and manage it from then on.",
      "Home Assistant must be restarted afterwards to load it.",
    ],
    warnings: [
      "Not recommended. Keep updating it in the Home Assistant Marketplace unless you are moving it to Gitea for good.",
      "The Home Assistant Marketplace will still list it as installed and may offer its own updates, which would " +
        "overwrite this installation. Remove it there yourself if you continue.",
      "Repository code runs inside Home Assistant. Only install integrations you trust.",
    ],
    confirmLabel: "Take control",
    overwrite: true,
    takeOver: true,
    danger: true,
  };
}

/** The confirmation for updating a blueprint from its source. */
export function blueprintConfirmation(blueprint) {
  return {
    title: `Update the blueprint ${blueprint.name}?`,
    lines: [
      `${blueprint.installed_version} → ${blueprint.available_version}, from ${blueprint.source_url}.`,
      `This saves the new copy over blueprints/${blueprint.domain}/${blueprint.path}, keeping a backup, ` +
        "and reloads the automations and scripts that use it. No restart is needed.",
    ],
    warnings: [
      "Check what changed: a new version may have new inputs to fill in, in the automations and scripts that use it.",
    ],
    confirmLabel: "Update",
    overwrite: false,
    takeOver: false,
    danger: false,
  };
}

/** The confirmation for installing a blueprint found next to a followed one. */
export function newBlueprintConfirmation(blueprint) {
  return {
    title: `Install the blueprint ${blueprint.name}?`,
    lines: [
      `${blueprint.version} from ${blueprint.source_url}.`,
      `This saves it as blueprints/${blueprint.domain}/${blueprint.target_path}, as an import from its link ` +
        "would, and follows it for updates from then on. No restart is needed.",
    ],
    warnings: [
      "Automations and scripts made from a blueprint run in Home Assistant. Only install blueprints you trust.",
    ],
    confirmLabel: "Install",
    overwrite: false,
    takeOver: false,
    danger: false,
  };
}

/**
 * The confirmation for going back to the version installed before the
 * last update, from the copy kept then.
 */
export function rollbackConfirmation(item) {
  return {
    title: `Roll ${item.name} back to ${item.previous_version}?`,
    lines: [
      `${item.installed_version} → ${item.previous_version}, from the copy kept at the last update.`,
      kindOf(item) === KIND_CARD
        ? "Its dashboard resource follows; reload open dashboards. No restart is needed."
        : afterChange(item),
    ],
    warnings: [
      `${item.installed_version} is kept in its place, so you can go forward again the same way. ` +
        "Check for updates offers the newer version again too.",
    ],
    confirmLabel: "Roll back",
    overwrite: false,
    takeOver: false,
    danger: false,
  };
}

/** The confirmation for removing an integration, a card or a theme. */
export function uninstallConfirmation(integration, configEntries = 0) {
  const kind = kindOf(integration);
  if (kind !== KIND_INTEGRATION) {
    return {
      title: `Remove ${integration.name}?`,
      lines: [
        `This deletes ${itemPath(integration)}. A backup is kept in .gitea_marketplace/backups.`,
        kind === KIND_CARD
          ? "Its dashboard resource is removed too. No restart is needed."
          : "Home Assistant reloads its themes. No restart is needed.",
      ],
      warnings: [
        kind === KIND_CARD
          ? "Dashboards that use this card show an error in its place until you take it off them."
          : "Everyone who picked this theme goes back to the default theme.",
      ],
      confirmLabel: "Remove",
      overwrite: false,
      takeOver: false,
      danger: true,
    };
  }
  const warnings = [];
  if (configEntries > 0) {
    warnings.push(
      `${integration.name} has ${configEntries} configuration ${configEntries === 1 ? "entry" : "entries"}. ` +
        "They stay until you delete them under Settings > Devices & services.",
    );
  } else {
    warnings.push(
      "Configuration entries of this integration, if any, stay until you delete them " +
        "under Settings > Devices & services.",
    );
  }
  return {
    title: `Remove ${integration.name}?`,
    lines: [
      `This deletes custom_components/${integration.domain}. A backup is kept in .gitea_marketplace/backups.`,
      "Home Assistant must be restarted afterwards.",
    ],
    warnings,
    confirmLabel: "Remove",
    overwrite: false,
    takeOver: false,
    danger: true,
  };
}

/** The confirmation of the Restart button on a message (see gitea-marketplace.js). */
export function restartConfirmation() {
  return {
    title: "Restart Home Assistant?",
    lines: ["Home Assistant checks its configuration first, then restarts. Automations and dashboards stop until it is back."],
    warnings: [],
    confirmLabel: "Restart",
    overwrite: false,
    takeOver: false,
    danger: false,
  };
}
