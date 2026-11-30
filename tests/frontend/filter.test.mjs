// Frontend tests: Search and the status filters.
// Run with: node --test tests/frontend/*.test.mjs

import { test } from "node:test";
import assert from "node:assert/strict";

import { FILTER_INSTALLED, FILTER_NOT_INSTALLED, FILTER_UPDATES, filterIntegrations } from "../../custom_components/gitea_marketplace/frontend/lib/filter.js";
import { repositoriesView } from "../../custom_components/gitea_marketplace/frontend/views/repositories.js";

import { ALL, state, count } from "./fixtures.mjs";

// Search and filtering

test("search matches name, domain, repository and description, every word", () => {
  assert.deepEqual(filterIntegrations(ALL, "weather").map((i) => i.domain), ["weather_station"]);
  assert.deepEqual(filterIntegrations(ALL, "team/lights").map((i) => i.domain), ["lights"]);
  assert.deepEqual(filterIntegrations(ALL, "LOCAL weather").map((i) => i.domain), ["weather_station"]);
  assert.deepEqual(filterIntegrations(ALL, "local lights"), []);
  assert.equal(filterIntegrations(ALL, "   ").length, 3);
});

test("status filters", () => {
  assert.deepEqual(filterIntegrations(ALL, "", FILTER_INSTALLED).map((i) => i.domain), ["weather_station", "lights"]);
  assert.deepEqual(filterIntegrations(ALL, "", FILTER_NOT_INSTALLED).map((i) => i.domain), ["example"]);
  assert.deepEqual(filterIntegrations(ALL, "", FILTER_UPDATES).map((i) => i.domain), ["weather_station"]);
});

test("the view shows only matching integrations", () => {
  const html = repositoriesView(state({ search: "lights" }));
  assert.equal(count(html, 'class="card"'), 1);
  assert.ok(repositoriesView(state({ search: "nothing-matches" })).includes("No integrations match"));
});

