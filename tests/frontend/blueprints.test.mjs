// Frontend tests: the Blueprints tab and a blueprint's details.
// Run with: node --test tests/frontend/*.test.mjs

import { test } from "node:test";
import assert from "node:assert/strict";

import { blueprintDetails, blueprintKind, blueprintsView } from "../../custom_components/gitea_marketplace/frontend/views/blueprints.js";

import { blueprint, count, state } from "./fixtures.mjs";

test("followed blueprints are listed, those with an update first", () => {
  const html = blueprintsView(
    state({
      blueprints: [
        blueprint({ key: "a", name: "Alpha" }),
        blueprint({ key: "b", name: "Bravo", update_available: true, available_version: "2.0.0" }),
      ],
    }),
  );
  assert.equal(count(html, 'class="row"'), 2);
  assert.ok(html.indexOf("Bravo") < html.indexOf("Alpha"));
  assert.equal(count(html, 'data-action="update-blueprint"'), 1);
  assert.equal(count(html, 'data-action="blueprint-details"'), 2);
  assert.ok(html.includes("Gitea Marketplace · 2.0.0 available"));
  assert.ok(html.includes("Gitea Marketplace · Automation blueprint"));
});

test("a source that can't be read is flagged", () => {
  const html = blueprintsView(state({ blueprints: [blueprint({ problem: "The source answered HTTP 404" })] }));
  assert.ok(html.includes("Source unavailable"));
  assert.ok(html.includes('title="The source answered HTTP 404"'));
});

test("empty, turned off and no match", () => {
  assert.ok(blueprintsView(state({ blueprints: [] })).includes("No followed blueprints yet"));
  assert.ok(blueprintsView(state({ blueprintsEnabled: false })).includes("Follow blueprint updates"));
  assert.ok(blueprintsView(state({ blueprints: [blueprint()], search: "zzz" })).includes("No blueprints match"));
});

test("details show the file, versions, source and what's new", () => {
  const html = blueprintDetails(
    blueprint({ update_available: true, available_version: "1.1.0", notes: "Faster <b>lights</b>" }),
  );
  assert.ok(html.includes("blueprints/automation/soullink9/motion_light.yaml"));
  assert.ok(html.includes("1.1.0"));
  assert.ok(html.includes('href="https://github.com/soullink9/blueprints/blob/main/motion_light.yaml"'));
  assert.ok(html.includes("Faster &lt;b&gt;lights&lt;/b&gt;"));
  assert.ok(html.includes('data-action="update-blueprint"'));
  const current = blueprintDetails(blueprint({ problem: "Gone" }));
  assert.ok(!current.includes('data-action="update-blueprint"'));
  assert.ok(current.includes("Gone"));
  assert.equal(blueprintKind({ domain: "script" }), "Script blueprint");
  assert.equal(blueprintKind({ domain: "other" }), "other blueprint");
});

test("a blueprint's own icon replaces the letter tile, and only as a PNG data URL", () => {
  const png = "data:image/png;base64,iVBORw0KGgo=";
  const html = blueprintsView(state({ blueprints: [blueprint({ icon: png })] }));
  assert.ok(html.includes(`<img class="icon small" src="${png}"`));
  assert.ok(blueprintDetails(blueprint({ icon: png })).includes('class="icon large"'));
  const unsafe = blueprintsView(state({ blueprints: [blueprint({ icon: "https://example.com/x.png" })] }));
  assert.ok(!unsafe.includes("example.com"));
  assert.ok(unsafe.includes("blueprint-icon"));
});
