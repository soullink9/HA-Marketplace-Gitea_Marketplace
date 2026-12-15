// Frontend tests: the Integrations tab: compact rows in three sections.
// Run with: node --test tests/frontend/*.test.mjs

import { test } from "node:test";
import assert from "node:assert/strict";

import { managedBy } from "../../custom_components/gitea_marketplace/frontend/components/integration-list.js";
import { integrationsView } from "../../custom_components/gitea_marketplace/frontend/views/integrations.js";

import { ALL, HA_MARKETPLACE_MANAGED, INSTALLED, UP_TO_DATE, count, integration, state } from "./fixtures.mjs";

test("rows show the name, what manages it and a Details button, nothing more", () => {
  const html = integrationsView(state({ integrations: [...ALL, HA_MARKETPLACE_MANAGED] }));
  assert.equal(count(html, 'class="row"'), 4);
  assert.equal(count(html, 'data-action="details"'), 4);
  for (const item of [...ALL, HA_MARKETPLACE_MANAGED]) {
    assert.ok(html.includes(item.name), item.name);
  }
  // Descriptions, repositories and Install or Remove buttons are on the details page only.
  assert.ok(!html.includes("Local weather"));
  assert.ok(!html.includes(">owner/weather"));
  assert.ok(!html.includes('data-action="install"'));
  assert.ok(!html.includes('data-action="uninstall"'));
});

test("sections are in order: Installed, Available, Home Assistant Marketplace", () => {
  const html = integrationsView(state({ integrations: [HA_MARKETPLACE_MANAGED, ...ALL] }));
  const installed = html.indexOf(">Installed <");
  const available = html.indexOf(">Available <");
  const marketplace = html.indexOf(">Managed by the Home Assistant Marketplace <");
  assert.ok(installed >= 0 && installed < available && available < marketplace);
  // Within Installed, the integration with an update is first.
  assert.ok(html.indexOf(INSTALLED.name) < html.indexOf(UP_TO_DATE.name));
});

test("only an installed integration with an update has an Update button", () => {
  const html = integrationsView(state({ integrations: [INSTALLED, UP_TO_DATE, integration()] }));
  assert.equal(count(html, 'data-action="update"'), 1);
  assert.ok(html.includes("Gitea Marketplace · 1.1.0 available"));
  assert.ok(integrationsView(state({ integrations: [HA_MARKETPLACE_MANAGED] })).includes("Home Assistant Marketplace"));
});

test("empty sections are left out, and an empty list explains what to do", () => {
  const html = integrationsView(state({ integrations: [integration()] }));
  assert.ok(!html.includes(">Installed <"));
  assert.ok(integrationsView(state({ integrations: [] })).includes("No integrations found yet"));
  assert.ok(integrationsView(state({ search: "nothing-matches" })).includes("No integrations match"));
  assert.ok(integrationsView(state()).includes('data-action="refresh"'));
});

test("what manages an integration", () => {
  assert.equal(managedBy(INSTALLED), "Gitea Marketplace");
  assert.equal(managedBy(HA_MARKETPLACE_MANAGED), "Home Assistant Marketplace");
  assert.equal(managedBy(integration({ existing_unmanaged: true })), "Installed by hand");
  assert.equal(managedBy(integration()), "Not installed");
});
