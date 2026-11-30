// Frontend tests: the Settings view.
// Run with: node --test tests/frontend/*.test.mjs

import { test } from "node:test";
import assert from "node:assert/strict";

import { settingsView } from "../../custom_components/gitea_marketplace/frontend/views/settings.js";

import { state } from "./fixtures.mjs";

// Settings

test("settings show each instance, its options and manual repositories", () => {
  const html = settingsView(
    state({
      instances: [
        {
          entry_id: "abc",
          title: "homeassistant @ gitea.example.com",
          instance: "gitea.example.com",
          url: "https://gitea.example.com",
          username: "homeassistant",
          update_interval: 24,
          discovery: true,
          include_public_repositories: true,
          include_prereleases: false,
          repositories: [{ owner: "team", name: "thing", ref: "develop" }],
          last_update_success: true,
        },
      ],
    }),
  );
  assert.ok(html.includes('data-action="save-settings"'));
  assert.ok(html.includes('name="discovery" checked'));
  assert.ok(html.includes('name="include_public_repositories" checked'));
  assert.ok(!html.includes('name="include_prereleases" checked'));
  assert.ok(html.includes("team/thing"));
  assert.ok(html.includes('data-action="remove-repository"'));
  assert.ok(html.includes('data-action="add-repository"'));
  assert.ok(html.includes('data-action="refresh"'));
  assert.ok(!html.toLowerCase().includes("token"));
});

