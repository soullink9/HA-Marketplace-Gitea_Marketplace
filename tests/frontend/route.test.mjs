// Frontend tests: the panel's place in the address bar, for Back and Forward.
// Run with: node --test tests/frontend/*.test.mjs

import { test } from "node:test";
import assert from "node:assert/strict";

import { queryFromView, viewFromQuery } from "../../custom_components/gitea_marketplace/frontend/lib/route.js";

test("views and queries round-trip", () => {
  const views = [
    { tab: "integrations", integration: null, blueprint: null },
    { tab: "integrations", integration: "git.home.lan/owner/repo#weather", blueprint: null },
    { tab: "blueprints", integration: null, blueprint: null },
    { tab: "blueprints", integration: null, blueprint: "automation/soullink9/motion light.yaml" },
  ];
  for (const view of views) {
    assert.deepEqual(viewFromQuery(queryFromView(view)), view);
  }
  assert.equal(queryFromView(views[0]), "");
  assert.equal(queryFromView(views[2]), "?tab=blueprints");
});

test("unknown or mismatched values fall back to a list", () => {
  assert.deepEqual(viewFromQuery("?tab=settings"), { tab: "integrations", integration: null, blueprint: null });
  assert.deepEqual(viewFromQuery("?tab=blueprints&integration=x"), { tab: "blueprints", integration: null, blueprint: null });
  assert.deepEqual(viewFromQuery(""), { tab: "integrations", integration: null, blueprint: null });
});
