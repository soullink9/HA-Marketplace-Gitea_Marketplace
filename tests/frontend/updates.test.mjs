// Frontend tests: the Updates view: integration and blueprint updates.
// Run with: node --test tests/frontend/*.test.mjs

import { test } from "node:test";
import assert from "node:assert/strict";

import { blueprintConfirmation } from "../../custom_components/gitea_marketplace/frontend/lib/confirm.js";
import { blueprintRow, updatesView } from "../../custom_components/gitea_marketplace/frontend/views/updates.js";

import { state, count, INSTALLED, UP_TO_DATE, details } from "./fixtures.mjs";

test("updates view lists updates with notes, link and an Update button", () => {
  const html = updatesView(
    state({
      details: {
        [INSTALLED.id]: details({
          id: INSTALLED.id,
          releases: [
            {
              tag: "v1.1.0",
              version: "1.1.0",
              name: "v1.1.0",
              body: "Fixed sensor availability",
              url: "https://gitea.example.com/owner/weather/releases/tag/v1.1.0",
              prerelease: false,
            },
          ],
        }),
      },
    }),
  );
  assert.equal(count(html, "update-card"), 1);
  assert.ok(html.includes('<span class="from">1.0.0</span> → <strong>1.1.0</strong>'));
  assert.ok(html.includes("Fixed sensor availability"));
  assert.ok(html.includes('href="https://gitea.example.com/owner/weather/releases/tag/v1.1.0"'));
  assert.ok(html.includes('data-action="update"'));
});

test("updates view without updates", () => {
  assert.ok(updatesView(state({ integrations: [UP_TO_DATE] })).includes("Everything is up to date"));
});

// Blueprint updates

const BLUEPRINT = {
  key: "automation/soullink9/lights.yaml",
  name: "Adaptive Lights",
  domain: "automation",
  path: "soullink9/lights.yaml",
  source_url: "https://github.com/soullink9/blueprints/blob/main/lights.yaml",
  installed_version: "0.15.0",
  available_version: "0.16.0",
  update_available: true,
  notes: "**Version 0.16.0** <b>new</b>",
  problem: null,
};

test("updates view lists blueprint updates with notes, source and Update", () => {
  const html = updatesView(state({ integrations: [UP_TO_DATE], blueprints: [BLUEPRINT, { ...BLUEPRINT, key: "x", update_available: false }] }));
  assert.equal(count(html, 'data-action="update-blueprint"'), 1);
  assert.ok(html.includes("Blueprints"));
  assert.ok(html.includes('<span class="from">0.15.0</span> → <strong>0.16.0</strong>'));
  assert.ok(html.includes("&lt;b&gt;new&lt;/b&gt;"));
  assert.ok(html.includes('href="https://github.com/soullink9/blueprints/blob/main/lights.yaml"'));
  assert.ok(!html.includes("Everything is up to date"));

  const both = updatesView(state({ blueprints: [BLUEPRINT] }));
  assert.ok(both.includes("Integrations"));
  assert.ok(both.includes("update-card"));
  assert.ok(updatesView(state({ integrations: [UP_TO_DATE], blueprints: [] })).includes("Everything is up to date"));
});

test("blueprint update confirmation says no restart is needed", () => {
  const confirmation = blueprintConfirmation(BLUEPRINT);
  assert.equal(confirmation.title, "Update the blueprint Adaptive Lights?");
  assert.ok(confirmation.lines.join(" ").includes("No restart"));
  assert.ok(blueprintRow({ ...BLUEPRINT, notes: "" }).includes("No description."));
});
