// The confirmation dialog shown before every install, update, removal and
// take-over from the Home Assistant Marketplace. Risky actions get a red confirm button.

import { actionButton, escapeHtml } from "../lib/html.js";

export function confirmDialog(confirmation) {
  if (!confirmation) {
    return "";
  }
  const lines = confirmation.lines.map((line) => `<p>${escapeHtml(line)}</p>`).join("");
  const warnings = confirmation.warnings
    .map((warning) => `<li>${escapeHtml(warning)}</li>`)
    .join("");
  return `
    <div class="dialog-backdrop">
      <div class="dialog${confirmation.danger ? " danger" : ""}" role="dialog" aria-modal="true" aria-labelledby="confirm-title" tabindex="-1">
        <h2 id="confirm-title">${escapeHtml(confirmation.title)}</h2>
        ${lines}
        ${warnings ? `<ul class="warnings">${warnings}</ul>` : ""}
        <div class="dialog-actions">
          ${actionButton("cancel", "Cancel", {}, "secondary")}
          ${actionButton("confirm", confirmation.confirmLabel, {}, confirmation.danger ? "danger filled" : "primary")}
        </div>
      </div>
    </div>`;
}
