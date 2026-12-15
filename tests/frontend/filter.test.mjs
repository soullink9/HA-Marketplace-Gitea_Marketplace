// Frontend tests: search, and sorting integrations into the three sections.
// Run with: node --test tests/frontend/*.test.mjs

import { test } from "node:test";
import assert from "node:assert/strict";

import {
  filterIntegrations,
  integrationSections,
  sortBlueprints,
} from "../../custom_components/gitea_marketplace/frontend/lib/filter.js";

import { ALL, HA_MARKETPLACE_MANAGED, UP_TO_DATE, blueprint, integration } from "./fixtures.mjs";

const domains = (items) => items.map((item) => item.domain);

test("search matches name, domain, repository and description, every word", () => {
  assert.deepEqual(domains(filterIntegrations(ALL, "weather")), ["weather_station"]);
  assert.deepEqual(domains(filterIntegrations(ALL, "team/lights")), ["lights"]);
  assert.deepEqual(domains(filterIntegrations(ALL, "LOCAL weather")), ["weather_station"]);
  assert.deepEqual(filterIntegrations(ALL, "local lights"), []);
  assert.equal(filterIntegrations(ALL, "   ").length, 3);
});

test("three sections: installed (updates first), available, Home Assistant Marketplace", () => {
  const aardvark = { ...UP_TO_DATE, id: "a", domain: "aardvark", name: "Aardvark" };
  const handmade = integration({ id: "h", domain: "handmade", name: "Handmade", existing_unmanaged: true });
  const sections = integrationSections([HA_MARKETPLACE_MANAGED, handmade, aardvark, ...ALL]);
  // Weather Station has an update, so it comes before the alphabetically earlier ones.
  assert.deepEqual(domains(sections.installed), ["weather_station", "aardvark", "lights"]);
  assert.deepEqual(domains(sections.available), ["example", "handmade"]);
  assert.deepEqual(domains(sections.haMarketplace), ["marketplace_thing"]);
});

test("sections follow the search", () => {
  const sections = integrationSections([...ALL, HA_MARKETPLACE_MANAGED], "lights");
  assert.deepEqual(domains(sections.installed), ["lights"]);
  assert.deepEqual(sections.available, []);
  assert.deepEqual(sections.haMarketplace, []);
});

test("blueprints with an update come first", () => {
  const sorted = sortBlueprints([
    blueprint({ key: "a", name: "Alpha" }),
    blueprint({ key: "z", name: "Zulu", update_available: true }),
  ]);
  assert.deepEqual(sorted.map((item) => item.key), ["z", "a"]);
  assert.deepEqual(sortBlueprints(undefined), []);
});
