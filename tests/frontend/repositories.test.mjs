// Frontend tests: the Repositories view: listing, and the install, update and remove controls on each card.
// Run with: node --test tests/frontend/*.test.mjs

import { test } from "node:test";
import assert from "node:assert/strict";

import { FILTER_HA_MARKETPLACE, FILTER_NOT_INSTALLED, filterIntegrations } from "../../custom_components/gitea_marketplace/frontend/lib/filter.js";
import { escapeHtml } from "../../custom_components/gitea_marketplace/frontend/lib/html.js";
import { repositoriesView } from "../../custom_components/gitea_marketplace/frontend/views/repositories.js";
import { installedView } from "../../custom_components/gitea_marketplace/frontend/views/installed.js";

import { ALL, state, count, HA_MARKETPLACE_MANAGED, INSTALLED, UP_TO_DATE, details, integration } from "./fixtures.mjs";

// Repository listing

test("repositories view lists every integration with its details", () => {
  const html = repositoriesView(state());
  for (const item of ALL) {
    assert.ok(html.includes(escapeHtml(item.name)), item.name);
    assert.ok(html.includes(item.domain), item.domain);
    assert.ok(html.includes(item.repository), item.repository);
  }
  assert.ok(html.includes("Not installed, 1.3.0 available"));
  assert.ok(html.includes("Installed 1.0.0, 1.1.0 available"));
  assert.equal(count(html, 'class="card"'), 3);
});

test("an empty list explains what to do", () => {
  assert.ok(repositoriesView(state({ integrations: [] })).includes("No integrations found yet"));
});

// Installation and update controls

test("not installed: Install, no Update or Remove", () => {
  const html = repositoriesView(state({ integrations: [integration()] }));
  assert.ok(html.includes('data-action="install"'));
  assert.ok(!html.includes('data-action="update"'));
  assert.ok(!html.includes('data-action="uninstall"'));
});

test("installed with an update: Update and Remove, no Install", () => {
  const html = repositoriesView(state({ integrations: [INSTALLED] }));
  assert.ok(html.includes('data-action="update"'));
  assert.ok(html.includes('data-action="uninstall"'));
  assert.ok(!html.includes('data-action="install"'));
});

test("installed and up to date: no Update", () => {
  const html = installedView(state({ integrations: [UP_TO_DATE] }));
  assert.ok(!html.includes('data-action="update"'));
  assert.ok(html.includes('data-action="refresh"'));
});

test("nothing installable: no Install button", () => {
  const html = repositoriesView(
    state({ integrations: [integration({ available_version: null, available_ref: null })] }),
  );
  assert.ok(!html.includes('data-action="install"'));
  assert.ok(html.includes("Nothing to install"));
});

// Integrations managed by the Home Assistant Marketplace

test("an integration the Home Assistant Marketplace manages has a badge and no install or update", () => {
  const html = repositoriesView(state({ integrations: [HA_MARKETPLACE_MANAGED] }));
  assert.ok(html.includes('class="badge ha-marketplace"'));
  assert.ok(html.includes("Managed by the Home Assistant Marketplace (0.9.0)"));
  assert.ok(html.includes("Update it in the Home Assistant Marketplace"));
  assert.ok(html.includes('data-action="details"'));
  assert.ok(!html.includes('data-action="install"'));
  assert.ok(!html.includes('data-action="update"'));
  assert.ok(!html.includes('data-action="uninstall"'));
  assert.ok(!html.includes("Not managed"));
});

test("Home Assistant Marketplace filter, and its integrations are not 'not installed'", () => {
  const all = [...ALL, HA_MARKETPLACE_MANAGED];
  assert.deepEqual(filterIntegrations(all, "", FILTER_HA_MARKETPLACE).map((i) => i.domain), ["marketplace_thing"]);
  assert.ok(!filterIntegrations(all, "", FILTER_NOT_INSTALLED).some((i) => i.ha_marketplace_managed));
  assert.ok(repositoriesView(state({ integrations: all })).includes("managed by the Home Assistant Marketplace"));
});
