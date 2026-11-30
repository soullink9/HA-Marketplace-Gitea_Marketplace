// Frontend tests: Release information on the details page.
// Run with: node --test tests/frontend/*.test.mjs

import { test } from "node:test";
import assert from "node:assert/strict";

import { safeUrl } from "../../custom_components/gitea_marketplace/frontend/lib/html.js";
import { releaseList } from "../../custom_components/gitea_marketplace/frontend/components/release-list.js";

import { count, details } from "./fixtures.mjs";

// Release information

test("release list shows versions, dates, notes, links and badges", () => {
  const html = releaseList(details({ installed: true, installed_ref: "v1.3.0" }));
  assert.ok(html.includes("1.3.0"));
  assert.ok(html.includes("Fixed sensor availability\n- second line"));
  assert.ok(html.includes("Pre-release"));
  assert.ok(html.includes("Installed"));
  assert.ok(html.includes('href="https://gitea.example.com/owner/example/releases/tag/v1.3.0"'));
  assert.ok(html.includes("No release notes."));
  assert.equal(count(html, 'data-action="install-ref"'), 2);
});

test("release notes and names are escaped, unsafe links dropped", () => {
  const html = releaseList(
    details({
      releases: [
        {
          tag: "v9",
          version: "9",
          name: "<img src=x onerror=alert(1)>",
          body: "<script>alert(1)</script>",
          url: "javascript:alert(1)",
          prerelease: false,
        },
      ],
    }),
  );
  assert.ok(!html.includes("<script>"));
  assert.ok(!html.includes("<img"));
  assert.ok(!html.includes("javascript:"));
  assert.ok(html.includes("&lt;script&gt;"));
  assert.equal(safeUrl("https://gitea.example.com/x"), "https://gitea.example.com/x");
  assert.equal(safeUrl("javascript:alert(1)"), "");
});

test("a repository with no releases says so", () => {
  assert.ok(releaseList(details({ releases: [] })).includes("no releases"));
});

