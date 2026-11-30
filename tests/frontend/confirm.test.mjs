// Frontend tests: Confirmations before installing, updating, removing and taking control, and the dialog that shows them.
// Run with: node --test tests/frontend/*.test.mjs

import { test } from "node:test";
import assert from "node:assert/strict";

import { installConfirmation, takeOverConfirmation, uninstallConfirmation } from "../../custom_components/gitea_marketplace/frontend/lib/confirm.js";
import { confirmDialog } from "../../custom_components/gitea_marketplace/frontend/components/confirm-dialog.js";

import { HA_MARKETPLACE_MANAGED, INSTALLED, integration } from "./fixtures.mjs";

// Confirmations

test("install confirmation warns about trust and needs a restart", () => {
  const confirmation = installConfirmation(integration(), "1.3.0", "v1.3.0");
  assert.equal(confirmation.title, "Install Example?");
  assert.equal(confirmation.confirmLabel, "Install");
  assert.equal(confirmation.overwrite, false);
  assert.ok(confirmation.lines.join(" ").includes("restarted"));
  assert.ok(confirmation.warnings.some((warning) => warning.includes("trust")));
});

test("install confirmation over an unmanaged directory asks to replace it", () => {
  const confirmation = installConfirmation(integration({ existing_unmanaged: true }), "1.3.0", "v1.3.0");
  assert.equal(confirmation.overwrite, true);
  assert.ok(confirmation.warnings[0].includes("already exists"));

  const other = installConfirmation(
    integration({ existing_unmanaged: true, managed_from: "someone/else" }),
    "1.3.0",
    "v1.3.0",
  );
  assert.ok(other.warnings[0].includes("someone/else"));
});

test("install confirmation warns about downgrades and development versions", () => {
  const downgrade = installConfirmation(INSTALLED, "0.9.0", "v0.9.0");
  assert.equal(downgrade.title, "Update Weather Station?");
  assert.ok(downgrade.warnings.some((warning) => warning.includes("older")));

  const branch = installConfirmation(integration(), "main", "main", true);
  assert.ok(branch.warnings.some((warning) => warning.includes("development")));
});

test("uninstall confirmation warns that configuration entries remain", () => {
  const one = uninstallConfirmation(INSTALLED, 1);
  assert.equal(one.title, "Remove Weather Station?");
  assert.equal(one.confirmLabel, "Remove");
  assert.ok(one.warnings[0].includes("1 configuration entry"));
  assert.ok(uninstallConfirmation(INSTALLED, 2).warnings[0].includes("2 configuration entries"));
  assert.ok(uninstallConfirmation(INSTALLED, 0).warnings[0].includes("stay"));
});

test("the dialog shows the question with Cancel and Confirm", () => {
  const html = confirmDialog(uninstallConfirmation(INSTALLED, 1));
  assert.ok(html.includes('role="dialog"'));
  assert.ok(html.includes('data-action="cancel"'));
  assert.ok(html.includes('data-action="confirm"'));
  assert.ok(html.includes("Remove Weather Station?"));
  assert.equal(confirmDialog(null), "");
});

test("taking control warns that it is not recommended", () => {
  const confirmation = takeOverConfirmation(HA_MARKETPLACE_MANAGED, "1.3.0");
  assert.equal(confirmation.takeOver, true);
  assert.equal(confirmation.overwrite, true);
  assert.equal(confirmation.danger, true);
  assert.ok(confirmation.warnings[0].startsWith("Not recommended"));
  assert.ok(confirmation.lines[0].includes("someone/marketplace_thing"));
  const html = confirmDialog(confirmation);
  assert.ok(html.includes('class="danger filled"'));
  assert.equal(installConfirmation(integration(), "1.3.0", "v1.3.0").takeOver, false);
});

