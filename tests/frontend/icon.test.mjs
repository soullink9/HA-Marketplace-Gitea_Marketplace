// Frontend tests: Integration icons.
// Run with: node --test tests/frontend/*.test.mjs

import { test } from "node:test";
import assert from "node:assert/strict";

import { integrationIcon, isIconUrl } from "../../custom_components/gitea_marketplace/frontend/components/icon.js";
import { repositoriesView } from "../../custom_components/gitea_marketplace/frontend/views/repositories.js";
import { integrationDetails } from "../../custom_components/gitea_marketplace/frontend/components/integration-details.js";

import { state, details, integration } from "./fixtures.mjs";

// Icons

test("icons: PNG data URLs only, letter tile otherwise", () => {
  const png = "data:image/png;base64,iVBORw0KGgo=";
  assert.ok(isIconUrl(png));
  assert.ok(!isIconUrl("https://example.com/icon.png"));
  assert.ok(!isIconUrl('data:image/png;base64,x" onerror="alert(1)'));
  assert.ok(!isIconUrl("data:image/svg+xml;base64,PHN2Zz4="));

  assert.ok(integrationIcon(integration(), png).includes(`<img class="icon" src="${png}"`));
  const tile = integrationIcon(integration(), "javascript:alert(1)");
  assert.ok(tile.includes("placeholder"));
  assert.ok(tile.includes(">E<"));
  assert.ok(!tile.includes("javascript"));

  const html = repositoriesView(state({ integrations: [integration()], icons: { [integration().id]: png } }));
  assert.ok(html.includes(png));
  assert.ok(integrationDetails(details(), png).includes('class="icon large"'));
});

