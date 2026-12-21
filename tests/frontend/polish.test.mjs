// Frontend tests: loading, an item being changed, rows that open their
// details, the folded technical details, and focus in the dialog.
// Run with: node --test tests/frontend/*.test.mjs

import { test } from "node:test";
import assert from "node:assert/strict";

import { confirmDialog } from "../../custom_components/gitea_marketplace/frontend/components/confirm-dialog.js";
import { integrationDetails } from "../../custom_components/gitea_marketplace/frontend/components/integration-details.js";
import { integrationRow } from "../../custom_components/gitea_marketplace/frontend/components/integration-list.js";
import { restartConfirmation } from "../../custom_components/gitea_marketplace/frontend/lib/confirm.js";
import { focusSelector, wrapFocus } from "../../custom_components/gitea_marketplace/frontend/lib/dom.js";
import { availableDetails, blueprintDetails, blueprintsView } from "../../custom_components/gitea_marketplace/frontend/views/blueprints.js";
import { integrationsView } from "../../custom_components/gitea_marketplace/frontend/views/integrations.js";

import { INSTALLED, UP_TO_DATE, availableBlueprint, blueprint, count, details, state, textOf } from "./fixtures.mjs";

test("while the lists load, grey rows show instead of 'nothing found'", () => {
  for (const view of [integrationsView, blueprintsView]) {
    const html = view(state({ integrations: [], blueprints: [], loading: true }));
    assert.ok(count(html, "loading-row") > 1);
    assert.ok(!html.includes("found yet"));
    assert.ok(!html.includes("No followed blueprints"));
  }
});

test("lists that could not be loaded say so and can be tried again", () => {
  for (const view of [integrationsView, blueprintsView]) {
    const html = view(state({ integrations: [], blueprints: [], loadFailed: true }));
    assert.ok(html.includes('data-action="reload"'));
    assert.ok(!html.includes("found yet"));
  }
});

test("the item being changed says so in place of its buttons, others keep theirs", () => {
  const working = { key: INSTALLED.id, label: "Updating…" };
  const html = integrationsView(state({ integrations: [INSTALLED, UP_TO_DATE], working }));
  assert.equal(count(html, "Updating…"), 1);
  assert.equal(count(html, 'data-action="update"'), 0);
  assert.equal(count(html, 'data-action="details"'), 1);
  // Changed from another of its repositories: still this row.
  assert.ok(integrationRow({ ...UP_TO_DATE, sources: [{ id: UP_TO_DATE.id }, { id: INSTALLED.id }] }, null, working).includes("Updating…"));

  const page = integrationDetails(details(INSTALLED), null, null, { working });
  assert.ok(page.includes("Updating…"));
  assert.ok(!page.includes('data-action="uninstall"'));
});

test("a blueprint being updated or installed says so", () => {
  const followed = blueprint({ update_available: true });
  const offered = availableBlueprint();
  const lists = { blueprints: [followed], availableBlueprints: [offered] };
  const updating = blueprintsView(state({ ...lists, working: { key: followed.key, label: "Updating…" } }));
  assert.equal(count(updating, 'data-action="update-blueprint"'), 0);
  assert.equal(count(updating, 'data-action="install-blueprint"'), 1);
  const working = { key: offered.source_url, label: "Installing…" };
  assert.equal(count(blueprintsView(state({ ...lists, working })), 'data-action="install-blueprint"'), 0);
  assert.ok(availableDetails(offered, { working }).includes("Installing…"));
});

test("every row opens its details when clicked", () => {
  assert.equal(count(integrationsView(state()), 'data-open="details"'), 3);
  const html = blueprintsView(state({ blueprints: [blueprint()], availableBlueprints: [availableBlueprint()] }));
  assert.equal(count(html, 'data-open="blueprint-details"'), 2);
});

test("details start with versions and links; the technical details are folded away at the end", () => {
  const html = integrationDetails(details({ ...INSTALLED, homeassistant: "2026.12.0", downloads_total: 12 }));
  const hero = html.slice(0, html.indexOf("</header>"));
  assert.ok(textOf(hero).includes("Installed 1.0.0, 1.1.0 available"));
  assert.ok(textOf(hero).includes("gitea.example.com · Needs Home Assistant 2026.12.0 · 12 downloads"));
  assert.ok(hero.includes(">Documentation</a>"));
  assert.ok(hero.includes(">Repository</a>"));
  assert.ok(!textOf(hero).includes("weather_station"));
  assert.ok(html.indexOf(">Releases<") < html.indexOf("Technical details"));
  assert.ok(!html.includes("data-facts open"));
  assert.ok(integrationDetails(details(), null, null, { factsOpen: true }).includes("data-facts open"));
});

test("a documentation address that isn't http or https is left out", () => {
  const html = integrationDetails(details({ documentation: "javascript:alert(1)" }));
  assert.ok(!html.slice(0, html.indexOf("</header>")).includes("Documentation"));
});

test("a blueprint's versions and any problem are in plain sight", () => {
  const html = blueprintDetails(blueprint({ update_available: true, available_version: "1.1.0", problem: "HTTP <404>" }));
  const visible = html.slice(0, html.indexOf("<details"));
  assert.ok(visible.includes("Installed 1.0.0, 1.1.0 available"));
  assert.ok(visible.includes("HTTP &lt;404&gt;"));
});

test("a control is found again after a redraw by its data attributes", () => {
  assert.equal(focusSelector({ dataset: { action: "details", id: 'a"b' } }), '[data-action="details"][data-id="a\\"b"]');
  assert.equal(focusSelector({ dataset: { input: "search" } }), '[data-input="search"]');
  assert.equal(focusSelector({ dataset: {} }), null);
  assert.equal(focusSelector(null), null);
});

test("Tab stays inside the dialog", () => {
  const focused = [];
  const button = (name) => ({ name, focus: () => focused.push(name) });
  const [cancel, confirm] = [button("cancel"), button("confirm")];
  const dialog = { querySelectorAll: () => [cancel, confirm] };
  let prevented = 0;
  const press = (shiftKey, active) => wrapFocus({ shiftKey, preventDefault: () => (prevented += 1) }, dialog, active);
  press(false, confirm);
  press(true, cancel);
  press(true, dialog);
  assert.deepEqual(focused, ["cancel", "confirm", "confirm"]);
  // Between the two buttons the browser moves the focus itself.
  press(false, cancel);
  assert.equal(prevented, 3);
});

test("the dialog can take the focus, and restarting asks first", () => {
  const html = confirmDialog(restartConfirmation());
  assert.ok(html.includes('tabindex="-1"'));
  assert.ok(html.includes("Restart Home Assistant?"));
});
