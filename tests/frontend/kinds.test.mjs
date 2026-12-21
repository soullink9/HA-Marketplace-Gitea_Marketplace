// Frontend tests: the Dashboard cards and Themes tabs, and rolling back.
// Run with: node --test tests/frontend/*.test.mjs

import { test } from "node:test";
import assert from "node:assert/strict";

import { kindInfo, kindOf, kindOfTab, ofKind, tabOf } from "../../custom_components/gitea_marketplace/frontend/lib/kinds.js";
import { queryFromView, viewFromQuery } from "../../custom_components/gitea_marketplace/frontend/lib/route.js";
import {
  RESTART_NOTE,
  changeNote,
  installConfirmation,
  itemPath,
  rollbackConfirmation,
  uninstallConfirmation,
} from "../../custom_components/gitea_marketplace/frontend/lib/confirm.js";
import { integrationDetails, setupNotice } from "../../custom_components/gitea_marketplace/frontend/components/integration-details.js";
import { cardActions } from "../../custom_components/gitea_marketplace/frontend/components/status.js";
import { integrationsView } from "../../custom_components/gitea_marketplace/frontend/views/integrations.js";

import { details, integration, state } from "./fixtures.mjs";

const CARD = integration({
  id: "gitea.example.com/owner/fancy-card#card:fancy-card",
  domain: "card:fancy-card",
  folder: "fancy-card",
  kind: "card",
  name: "Fancy Card",
  restart_required: false,
});
const THEME = integration({
  id: "gitea.example.com/owner/night#theme:night",
  domain: "theme:night",
  folder: "night",
  kind: "theme",
  name: "Night Theme",
  restart_required: false,
});
const EXAMPLE = integration();

test("kinds: rows without a kind are integrations", () => {
  assert.equal(kindOf(EXAMPLE), "integration");
  assert.equal(kindOf(CARD), "card");
  assert.equal(kindOf({ kind: "bogus" }), "integration");
  assert.equal(kindOfTab("cards"), "card");
  assert.equal(kindOfTab("blueprints"), null);
  assert.equal(tabOf(THEME), "themes");
  assert.equal(kindInfo("nope").label, "Integrations");
  assert.deepEqual(ofKind([EXAMPLE, CARD, THEME], "theme"), [THEME]);
});

test("each tab lists its own kind", () => {
  const all = [EXAMPLE, CARD, THEME];
  const cards = integrationsView(state({ tab: "cards", integrations: all }));
  assert.ok(cards.includes("Fancy Card"));
  assert.ok(!cards.includes("Night Theme"));
  assert.ok(!cards.includes(">Example<"));
  const integrations = integrationsView(state({ tab: "integrations", integrations: all }));
  assert.ok(integrations.includes("Example"));
  assert.ok(!integrations.includes("Fancy Card"));
  assert.ok(integrationsView(state({ tab: "themes", integrations: [EXAMPLE] })).includes("No themes found yet"));
  assert.ok(integrationsView(state({ tab: "themes", integrations: all, search: "zzz" })).includes("No themes match"));
});

test("routes keep the card and theme tabs", () => {
  const view = { tab: "cards", integration: CARD.id, blueprint: null };
  assert.deepEqual(viewFromQuery(queryFromView(view)), view);
  assert.equal(queryFromView({ tab: "themes" }), "?tab=themes");
});

test("confirmations speak about the kind", () => {
  const card = installConfirmation(CARD, "1.0.0", "v1.0.0");
  assert.ok(card.lines[1].includes("dashboard resource"));
  assert.ok(card.warnings.some((line) => line.includes("browser")));
  const theme = installConfirmation({ ...THEME, existing_unmanaged: true }, "1.0.0", "v1.0.0");
  assert.ok(theme.warnings[0].startsWith("themes/night already exists"));
  assert.ok(theme.lines[1].includes("No restart is needed"));
  assert.equal(itemPath(CARD), "www/gitea_marketplace/fancy-card");
  assert.equal(itemPath(EXAMPLE), "custom_components/example");

  const removeCard = uninstallConfirmation(CARD);
  assert.ok(removeCard.lines[0].includes("www/gitea_marketplace/fancy-card"));
  assert.ok(removeCard.lines[1].includes("dashboard resource"));
  assert.ok(uninstallConfirmation(THEME).warnings[0].includes("default theme"));
  assert.ok(uninstallConfirmation(EXAMPLE).lines.join(" ").includes("restarted"));
});

test("roll back: a button on the details and a confirmation", () => {
  const installed = details({ installed: true, installed_version: "2.0.0", installed_ref: "v2.0.0", previous_version: "1.0.0" });
  const html = integrationDetails(installed);
  assert.ok(html.includes('data-action="rollback"'));
  assert.ok(html.includes("Roll back to 1.0.0"));
  assert.ok(html.includes("Before the last update"));
  // Not on a list row, nor without a previous version.
  assert.ok(!cardActions(installed).includes("rollback"));
  assert.ok(!integrationDetails(details({ installed: true, installed_version: "2.0.0" })).includes('data-action="rollback"'));

  const confirmation = rollbackConfirmation(installed);
  assert.equal(confirmation.title, "Roll Example back to 1.0.0?");
  assert.ok(confirmation.lines[0].startsWith("2.0.0 → 1.0.0"));
  assert.ok(confirmation.lines[1].includes("restarted"));
});

test("what to say after a change", () => {
  assert.equal(changeNote({ restart_required: true }), RESTART_NOTE);
  assert.equal(changeNote(null), RESTART_NOTE);
  assert.ok(changeNote({ restart_required: false, resource_url: "/x", resource_listed: true }).includes("reload open dashboards"));
  assert.ok(changeNote({ restart_required: false, resource_url: "/x", resource_listed: null }).includes("Add /x"));
  assert.ok(changeNote({ restart_required: false, themes: ["Night"], themes_loaded: true }).includes("profile"));
  assert.ok(changeNote({ restart_required: false, themes: ["Night"], themes_loaded: false }).includes("configuration.yaml"));
  assert.equal(changeNote({ restart_required: false }), "");
});

test("cards and themes show what they still need", () => {
  const card = { ...CARD, installed: true, resource_url: "/gitea_marketplace_files/fancy-card/fancy-card.js?v=1" };
  assert.equal(setupNotice({ ...card, resource_listed: true }), "");
  assert.ok(setupNotice({ ...card, resource_listed: false }).includes("Settings &gt; Dashboards &gt; Resources"));
  assert.ok(setupNotice({ ...card, resource_listed: null }).includes("kept in YAML"));
  assert.ok(setupNotice({ ...THEME, installed: true, themes_loaded: false }).includes("include_dir_merge_named"));
  assert.equal(setupNotice({ ...THEME, installed: true, themes_loaded: true }), "");
  assert.equal(setupNotice({ ...CARD, installed: false }), "");

  const html = integrationDetails({ ...details(), ...card, resource_listed: true, filename: "fancy-card.js" });
  assert.ok(html.includes("Dashboard resource"));
  assert.ok(html.includes("<code>fancy-card.js</code>"));
  assert.ok(!html.includes(">Domain<"));
  const theme = integrationDetails({ ...details(), ...THEME, installed: true, themes: ["Night", "Night Blue"], filename: "night.yaml" });
  assert.ok(theme.includes("Night, Night Blue"));
  assert.ok(theme.includes("Theme file"));
});
