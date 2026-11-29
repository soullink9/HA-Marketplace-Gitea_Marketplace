// The confirmation dialog shown before every install, update and removal.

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
      <div class="dialog" role="dialog" aria-modal="true" aria-labelledby="confirm-title">
        <h2 id="confirm-title">${escapeHtml(confirmation.title)}</h2>
        ${lines}
        ${warnings ? `<ul class="warnings">${warnings}</ul>` : ""}
        <div class="actions">
          ${actionButton("cancel", "Cancel", {}, "secondary")}
          ${actionButton("confirm", confirmation.confirmLabel, {}, confirmation.confirmLabel === "Remove" ? "danger" : "primary")}
        </div>
      </div>
    </div>`;
}
