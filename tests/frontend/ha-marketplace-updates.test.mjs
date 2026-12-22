// Frontend tests: updates the Home Assistant Marketplace offers for the
// integrations it manages, flagged in the panel.
// Run with: node --test tests/frontend/*.test.mjs

import { test } from "node:test";
import assert from "node:assert/strict";

import { integrationRow } from "../../custom_components/gitea_marketplace/frontend/components/integration-list.js";
import { integrationDetails, sourcesCard } from "../../custom_components/gitea_marketplace/frontend/components/integration-details.js";
import { badges, statusText } from "../../custom_components/gitea_marketplace/frontend/components/status.js";
import { haMarketplaceUpdates, integrationSections } from "../../custom_components/gitea_marketplace/frontend/lib/filter.js";
import { haMarketplacePath } from "../../custom_components/gitea_marketplace/frontend/lib/route.js";

import { HA_MARKETPLACE_BEHIND, HA_MARKETPLACE_MANAGED, HA_MARKETPLACE_UPDATE, details, integration, textOf } from "./fixtures.mjs";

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

// Newer versions in one of the integration's repositories ---------------

const NEWER = HA_MARKETPLACE_BEHIND.ha_marketplace_newer_source;

test("a row says which server has a newer version than the Home Assistant Marketplace", () => {
  const html = integrationRow(HA_MARKETPLACE_BEHIND);
  assert.ok(textOf(html).includes("Home Assistant Marketplace · 1.3.0 on gitea.example.com"));
  // Its page there has nothing to install: the details explain instead.
  assert.ok(!html.includes("open-ha-marketplace"));
  assert.ok(html.includes("See update"));
  assert.equal(html.split('data-action="details"').length, 2);
});

test("a row with an update there and a newer one elsewhere names both", () => {
  const html = integrationRow({ ...HA_MARKETPLACE_UPDATE, ha_marketplace_newer_source: NEWER });
  assert.ok(textOf(html).includes("1.0.0 available · 1.3.0 on gitea.example.com"));
  assert.ok(html.includes("Open to update"));
});

test("a release the Home Assistant Marketplace has not noticed yet is installed there", () => {
  const newer = { ...NEWER, instance: "github.com", repository: "someone/marketplace_thing", same_repository: true };
  const item = { ...HA_MARKETPLACE_BEHIND, ha_marketplace_newer_source: newer };
  assert.ok(integrationRow(item).includes("Open to update"));
  const html = integrationDetails(details({ ...item, releases: [] }));
  assert.ok(html.includes("has not noticed it yet"));
  assert.ok(html.includes("Open in the Home Assistant Marketplace"));
});

test("details explain a version that is not on GitHub yet and take control from its source", () => {
  const newer = { ...NEWER, id: "other#marketplace_thing", repository: "team/marketplace_thing", version: "1.4.0" };
  const html = integrationDetails(details({ ...HA_MARKETPLACE_BEHIND, ha_marketplace_newer_source: newer, releases: [] }));
  assert.ok(html.includes("Update on gitea.example.com."));
  assert.ok(html.includes("Version 1.4.0 is on gitea.example.com (team/marketplace_thing)"));
  assert.ok(html.includes("only checks someone/marketplace_thing on GitHub"));
  assert.ok(html.includes("install 1.4.0 from team/marketplace_thing."));
  assert.ok(/data-action="take-control"[^>]*data-id="other#marketplace_thing"/.test(html));
  assert.ok(!html.includes("open-ha-marketplace"));
});

test("status, badges and sources point at the newer version", () => {
  assert.equal(
    statusText(HA_MARKETPLACE_BEHIND),
    "Managed by the Home Assistant Marketplace (0.9.0), 1.3.0 on gitea.example.com",
  );
  assert.ok(badges(HA_MARKETPLACE_BEHIND).includes("Update on gitea.example.com"));
  const source = { ...HA_MARKETPLACE_MANAGED, downloads_total: null };
  const html = sourcesCard({ ...HA_MARKETPLACE_BEHIND, sources: [source, { ...source, id: "b", instance: "github.com" }] });
  assert.equal(html.split('<span class="badge update">Update</span>').length, 2);
  assert.ok(html.includes("Each is checked for a newer version"));
});

test("a newer version elsewhere comes first and counts for the tab", () => {
  const quiet = { ...HA_MARKETPLACE_MANAGED, id: "a", name: "Aaa" };
  assert.equal(integrationSections([quiet, HA_MARKETPLACE_BEHIND]).haMarketplace[0], HA_MARKETPLACE_BEHIND);
  assert.equal(haMarketplaceUpdates([quiet, HA_MARKETPLACE_BEHIND]).length, 1);
});
