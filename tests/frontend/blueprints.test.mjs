// Frontend tests: the Blueprints tab and a blueprint's details.
// Run with: node --test tests/frontend/*.test.mjs

import { test } from "node:test";
import assert from "node:assert/strict";

import { availableDetails, blueprintDetails, blueprintGroups, blueprintKind, blueprintsView, sourceText } from "../../custom_components/gitea_marketplace/frontend/views/blueprints.js";
import { newBlueprintConfirmation } from "../../custom_components/gitea_marketplace/frontend/lib/confirm.js";

import { availableBlueprint, blueprint, count, state, textOf } from "./fixtures.mjs";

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
  assert.ok(textOf(html).includes("Automation blueprint · soullink9 · GitHub · 2.0.0 available"));
  assert.ok(html.includes("Automation blueprint · soullink9 · GitHub<"));
  assert.ok(!html.includes("Gitea Marketplace"));
});

test("a source that can't be read is flagged", () => {
  const html = blueprintsView(state({ blueprints: [blueprint({ problem: "The source answered HTTP 404" })] }));
  assert.ok(html.includes("Source unavailable"));
  assert.ok(html.includes('title="The source answered HTTP 404"'));
});

test("empty, turned off and no match", () => {
  assert.ok(blueprintsView(state({ blueprints: [] })).includes("No blueprints yet"));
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

test("a section per kind: automation, script, template, then any other", () => {
  const items = [
    blueprint({ key: "t", name: "Tidy", domain: "template" }),
    blueprint({ key: "s", name: "Sleep", domain: "script" }),
    blueprint({ key: "x", name: "Extra", domain: "other" }),
    blueprint({ key: "a2", name: "Zulu" }),
    blueprint({ key: "a1", name: "Alpha", update_available: true }),
  ];
  assert.deepEqual(
    blueprintGroups(items).map(([domain, group]) => [domain, group.map((item) => item.key)]),
    [["automation", ["a1", "a2"]], ["script", ["s"]], ["template", ["t"]], ["other", ["x"]]],
  );
  const html = blueprintsView(state({ blueprints: items }));
  const order = ["Automation blueprints", "Script blueprints", "Template blueprints", "other blueprints"].map((title) =>
    html.indexOf(`>${title} <`),
  );
  assert.ok(order.every((index, i) => index > 0 && (i === 0 || index > order[i - 1])));
  assert.equal(blueprintKind({ domain: "template" }), "Template blueprint");
});

test("where a blueprint comes from, and searching by it", () => {
  assert.equal(sourceText(blueprint({ source_owner: "Home Assistant Core" })), "Home Assistant Core · GitHub");
  assert.equal(sourceText(blueprint({ source_owner: null, source_site: "Home Assistant Community" })), "Home Assistant Community");
  const html = blueprintsView(
    state({ blueprints: [blueprint(), blueprint({ key: "g", name: "Garage", source_owner: "soul", source_site: "Gitea" })], search: "gitea" }),
  );
  assert.ok(html.includes("Garage"));
  assert.ok(!html.includes("Motion Light"));
  assert.ok(blueprintDetails(blueprint()).includes("Automation blueprint · soullink9 · GitHub"));
});

test("blueprints not installed yet come after the installed ones, by kind, with Install", () => {
  const html = blueprintsView(
    state({
      blueprints: [blueprint()],
      availableBlueprints: [
        availableBlueprint({ domain: "script", name: "Say Hi", source_url: "https://x/hi.yaml" }),
        availableBlueprint(),
      ],
    }),
  );
  const installed = html.indexOf(">Installed<");
  const notInstalled = html.indexOf(">Not installed<");
  assert.ok(installed !== -1 && installed < notInstalled);
  assert.ok(html.indexOf("Motion Light") < notInstalled);
  assert.ok(html.indexOf("Door Alert") > notInstalled);
  assert.ok(html.indexOf("Automation blueprints", notInstalled) < html.indexOf("Script blueprints", notInstalled));
  assert.equal(count(html, 'data-action="install-blueprint"'), 2);
  assert.ok(html.includes('data-key="https://x/hi.yaml"'));
  assert.ok(html.includes("Script blueprint · soullink9 · GitHub<"));
});

test("without blueprints to offer there are no Installed / Not installed headings", () => {
  const html = blueprintsView(state({ blueprints: [blueprint()], availableBlueprints: [] }));
  assert.ok(!html.includes("Not installed"));
  assert.ok(!html.includes(">Installed<"));
});

test("blueprints to install show without any installed one", () => {
  const some = state({ blueprints: [], availableBlueprints: [availableBlueprint()] });
  const html = blueprintsView(some);
  assert.ok(html.includes(">Not installed<") && html.includes("Door Alert"));
  assert.ok(!html.includes(">Installed<"));
  assert.ok(blueprintsView({ ...some, search: "nothing" }).includes("No blueprints match the search."));
  assert.ok(blueprintsView(state({ blueprints: [], availableBlueprints: [] })).includes("No blueprints yet."));
});

test("the search also filters blueprints not installed", () => {
  const html = blueprintsView(
    state({ blueprints: [blueprint()], availableBlueprints: [availableBlueprint()], search: "door" }),
  );
  assert.ok(!html.includes(">Installed<"));
  assert.ok(html.includes("Door Alert"));
  assert.ok(!html.includes("Motion Light"));
});

test("details of a blueprint not installed show where it is saved, and Install", () => {
  const html = availableDetails(availableBlueprint());
  assert.ok(html.includes("blueprints/automation/soullink9/door.yaml"));
  assert.ok(html.includes("soullink9/blueprints: <code>blueprints/door/door.yaml</code>"));
  assert.ok(html.includes("Not installed"));
  assert.ok(html.includes("Tells you when a &lt;door&gt; opens."));
  assert.ok(html.includes('data-action="install-blueprint"'));
  assert.ok(!availableDetails(availableBlueprint({ description: "" })).includes(">About<"));
});

test("installing a blueprint is confirmed first", () => {
  const question = newBlueprintConfirmation(availableBlueprint());
  assert.equal(question.title, "Install the blueprint Door Alert?");
  assert.ok(question.lines.join(" ").includes("blueprints/automation/soullink9/door.yaml"));
  assert.equal(question.confirmLabel, "Install");
});
