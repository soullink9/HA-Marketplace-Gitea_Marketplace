// Frontend tests: updates the Home Assistant Marketplace offers for the
// integrations it manages, flagged in the panel.
// Run with: node --test tests/frontend/*.test.mjs

import { test } from "node:test";
import assert from "node:assert/strict";

import { integrationRow } from "../../custom_components/gitea_marketplace/frontend/components/integration-list.js";
import { integrationDetails } from "../../custom_components/gitea_marketplace/frontend/components/integration-details.js";
import { badges, statusText } from "../../custom_components/gitea_marketplace/frontend/components/status.js";
import { haMarketplaceUpdates, integrationSections } from "../../custom_components/gitea_marketplace/frontend/lib/filter.js";
import { haMarketplacePath } from "../../custom_components/gitea_marketplace/frontend/lib/route.js";

import { HA_MARKETPLACE_MANAGED, HA_MARKETPLACE_UPDATE, details, integration, textOf } from "./fixtures.mjs";

test("a row with an update in the Home Assistant Marketplace says so and opens its page", () => {
  const html = integrationRow(HA_MARKETPLACE_UPDATE);
  assert.ok(textOf(html).includes("Home Assistant Marketplace · 1.0.0 available"));
  assert.ok(html.includes('data-action="open-ha-marketplace"'));
  assert.ok(html.includes('data-url="/marketplace/repository/123"'));
  assert.ok(html.includes("Open to update"));
  assert.ok(!html.includes('data-action="update"'));
});

test("a row without an update there has no button but Details", () => {
  const html = integrationRow(HA_MARKETPLACE_MANAGED);
  assert.ok(!html.includes("open-ha-marketplace"));
  assert.ok(!html.includes("available"));
});

test("an update whose version isn't known still shows", () => {
  const html = integrationRow({ ...HA_MARKETPLACE_UPDATE, ha_marketplace_latest_version: null });
  assert.ok(textOf(html).includes("Home Assistant Marketplace · Update available"));
});

test("status and badges name the update in the Home Assistant Marketplace", () => {
  assert.equal(
    statusText(HA_MARKETPLACE_UPDATE),
    "Managed by the Home Assistant Marketplace (0.9.0), 1.0.0 available there",
  );
  assert.ok(badges(HA_MARKETPLACE_UPDATE).includes("Update there"));
  assert.ok(!badges(HA_MARKETPLACE_MANAGED).includes("badge update"));
});

test("details offer opening the Home Assistant Marketplace and taking control", () => {
  const html = integrationDetails(details({ ...HA_MARKETPLACE_UPDATE, releases: [] }));
  assert.ok(html.includes("Version 1.0.0 is available in the Home Assistant Marketplace"));
  assert.ok(html.includes("Open in the Home Assistant Marketplace"));
  assert.ok(html.includes('data-action="take-control"'));
  assert.ok(html.includes("install 1.3.0 from owner/marketplace_thing instead"));
  // Nothing installs it here without taking control first.
  assert.ok(!html.includes('data-action="update"'));
  assert.ok(!html.includes('data-action="install"'));
});

test("without a version to install here, only the Home Assistant Marketplace is offered", () => {
  const html = integrationDetails(details({ ...HA_MARKETPLACE_UPDATE, available_version: null, releases: [] }));
  assert.ok(html.includes("Open in the Home Assistant Marketplace"));
  assert.ok(!html.includes("take-control"));
});

test("updates there come first in their section and count for the tab", () => {
  const quiet = { ...HA_MARKETPLACE_MANAGED, id: "a", name: "Aaa" };
  const sections = integrationSections([quiet, HA_MARKETPLACE_UPDATE]);
  assert.deepEqual(
    sections.haMarketplace.map((item) => item.id),
    [HA_MARKETPLACE_UPDATE.id, "a"],
  );
  assert.equal(haMarketplaceUpdates([quiet, HA_MARKETPLACE_UPDATE, integration()]).length, 1);
});

test("only Home Assistant Marketplace pages are opened", () => {
  assert.equal(haMarketplacePath("/marketplace/repository/123"), "/marketplace/repository/123");
  assert.equal(haMarketplacePath("/marketplace"), "/marketplace");
  assert.equal(haMarketplacePath("https://example.com/"), "/marketplace");
  assert.equal(haMarketplacePath("/marketplace/../config"), "/marketplace");
  assert.equal(haMarketplacePath(null), "/marketplace");
});
