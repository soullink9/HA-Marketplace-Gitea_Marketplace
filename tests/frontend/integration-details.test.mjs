// Frontend tests: the details page: version picker and the Home Assistant Marketplace notice.
// Run with: node --test tests/frontend/*.test.mjs

import { test } from "node:test";
import assert from "node:assert/strict";

import { integrationDetails } from "../../custom_components/gitea_marketplace/frontend/components/integration-details.js";

import { HA_MARKETPLACE_MANAGED, details, integration } from "./fixtures.mjs";

test("details show one release with a version drop-down, no separate picker", () => {
  const html = integrationDetails(details());
  assert.ok(html.includes('data-input="release"'));
  assert.ok(!html.includes('data-action="install-selected"'));
  assert.equal(html.split('class="release card"').length - 1, 1);
  assert.ok(html.includes('data-action="install"'));
  assert.ok(!html.includes('data-action="details"'));
  assert.ok(integrationDetails(details(), null, "v1.4.0b1").includes("Pre-release"));
});

test("details of a Home Assistant Marketplace integration: notice, discreet take control, no install buttons", () => {
  const html = integrationDetails(details({ ...HA_MARKETPLACE_MANAGED }));
  assert.ok(html.includes("ha-marketplace-notice"));
  assert.ok(html.includes("someone/marketplace_thing"));
  assert.ok(html.includes('class="link subtle" data-action="take-control"'));
  assert.ok(!html.includes('data-action="install-selected"'));
  assert.ok(!html.includes('data-action="install-ref"'));
  assert.ok(!html.includes('data-action="install"'));
  // Nothing to install: nothing to take control with either.
  const none = integrationDetails(details({ ...HA_MARKETPLACE_MANAGED, available_version: null }));
  assert.ok(!none.includes("take-control"));
  assert.ok(!integrationDetails(details()).includes("take-control"));
});
