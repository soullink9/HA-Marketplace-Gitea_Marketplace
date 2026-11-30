// Frontend tests: the Installed view.
// Run with: node --test tests/frontend/*.test.mjs

import { test } from "node:test";
import assert from "node:assert/strict";

import { installedView } from "../../custom_components/gitea_marketplace/frontend/views/installed.js";

import { state, count } from "./fixtures.mjs";

test("installed view shows only managed integrations", () => {
  const html = installedView(state());
  assert.equal(count(html, 'class="card"'), 2);
  assert.ok(!html.includes(">Example<"));
});
