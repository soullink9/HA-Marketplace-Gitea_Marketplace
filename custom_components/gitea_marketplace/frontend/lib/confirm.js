// What the panel asks before installing, updating or removing.
//
// Nothing is installed or removed without an explicit confirmation. These
// functions only build the question; the dialog shows it.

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
        `${integration.domain} is currently installed from ${integration.managed_from}. ` +
          "Installing replaces it with this repository's version.",
      );
    } else {
      warnings.push(
        `custom_components/${integration.domain} already exists and was not installed by ` +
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
  warnings.push("Repository code runs inside Home Assistant. Only install integrations you trust.");
  return {
    title: `${isUpdate ? "Update" : "Install"} ${integration.name}?`,
    lines: [
      `${integration.name} (${integration.domain}) ${version} from ${integration.repository}.`,
      "Home Assistant must be restarted afterwards to load it.",
    ],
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

/** The confirmation for removing an integration. */
export function uninstallConfirmation(integration, configEntries = 0) {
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
