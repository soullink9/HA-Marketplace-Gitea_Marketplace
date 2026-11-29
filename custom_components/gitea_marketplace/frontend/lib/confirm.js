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
 * Returns { title, lines, warnings, confirmLabel, overwrite }.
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
  };
}
