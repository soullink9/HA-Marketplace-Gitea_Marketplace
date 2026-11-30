// Frontend tests: the details page: version picker and the Home Assistant Marketplace notice.
// Run with: node --test tests/frontend/*.test.mjs

import { test } from "node:test";
import assert from "node:assert/strict";

import { integrationDetails, installableRefs } from "../../custom_components/gitea_marketplace/frontend/components/integration-details.js";

import { HA_MARKETPLACE_MANAGED, details, integration } from "./fixtures.mjs";

test("details offer every release, other tags and the default branch", () => {
  const refs = installableRefs(details());
  assert.deepEqual(
    refs.map((item) => item.ref),
    ["v1.3.0", "v1.4.0b1", "v1.0.0", "main"],
  );
  assert.ok(refs[3].label.includes("development"));
  assert.deepEqual(
    installableRefs(details({ default_branch: null })).map((item) => item.ref),
    ["v1.3.0", "v1.4.0b1", "v1.0.0"],
  );
  const html = integrationDetails(details());
  assert.ok(html.includes('data-action="install-selected"'));
  assert.ok(html.includes('data-action="install"'));
  assert.ok(!html.includes('data-action="details"'));
});

test("details of a Home Assistant Marketplace integration: notice, discreet take control, no version picker", () => {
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
