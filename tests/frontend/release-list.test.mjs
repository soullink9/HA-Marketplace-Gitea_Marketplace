// Frontend tests: the Releases section of the details page.
// Run with: node --test tests/frontend/*.test.mjs

import { test } from "node:test";
import assert from "node:assert/strict";

import { safeUrl } from "../../custom_components/gitea_marketplace/frontend/lib/html.js";
import {
  defaultRef,
  installableRefs,
  releaseList,
} from "../../custom_components/gitea_marketplace/frontend/components/release-list.js";

import { count, details } from "./fixtures.mjs";

test("the drop-down offers every release, other tags and the default branch", () => {
  const refs = installableRefs(details());
  assert.deepEqual(
    refs.map((item) => item.ref),
    ["v1.3.0", "v1.4.0b1", "v1.0.0", "main"],
  );
  assert.ok(refs[3].label.includes("development"));
  assert.deepEqual(
    installableRefs(details({ default_branch: null })).map((item) => item.ref),
    ["v1.3.0", "v1.4.0b1", "v1.0.0"],
  );
  const html = releaseList(details());
  assert.ok(html.includes('data-input="release"'));
  assert.equal(count(html, "<option "), 4);
  assert.ok(html.includes('<optgroup label="Other tags">'));
  assert.ok(html.includes("2 releases"));
});

test("only one release is shown: the one on offer, with its notes", () => {
  const html = releaseList(details({ installed: true, installed_ref: "v1.3.0" }));
  assert.equal(count(html, 'class="release card"'), 1);
  assert.ok(html.includes('<option value="v1.3.0" selected>1.3.0 · latest, installed</option>'));
  assert.ok(html.includes("<p>Fixed sensor availability</p><ul><li>second line</li></ul>"));
  assert.ok(html.includes("Installed"));
  assert.ok(!html.includes("Pre-release"));
  assert.ok(html.includes('href="https://gitea.example.com/owner/example/releases/tag/v1.3.0"'));
  assert.equal(count(html, 'data-action="install-ref"'), 1);
  assert.ok(html.includes('data-ref="v1.3.0"'));
});

test("the release shown by default: on offer, else the newest", () => {
  assert.equal(defaultRef(details()), "v1.3.0");
  assert.equal(defaultRef(details({ available_ref: "v1.4.0b1" })), "v1.4.0b1");
  assert.equal(defaultRef(details({ available_ref: "main" })), "v1.3.0");
  assert.equal(defaultRef(details({ releases: [], tags: [] })), "main");
  assert.equal(defaultRef(details({ releases: [], tags: [], default_branch: null })), null);
});

test("a picked version is shown instead, a stale pick falls back", () => {
  const beta = releaseList(details(), "v1.4.0b1");
  assert.ok(beta.includes("Pre-release"));
  assert.ok(beta.includes("No release notes."));
  assert.ok(beta.includes('data-ref="v1.4.0b1"'));
  assert.ok(beta.includes('<option value="v1.4.0b1" selected>'));
  const tag = releaseList(details(), "v1.0.0");
  assert.ok(tag.includes("no release notes"));
  assert.ok(tag.includes('data-ref="v1.0.0"'));
  const branch = releaseList(details(), "main");
  assert.ok(branch.includes("default branch, not a release"));
  assert.ok(releaseList(details(), "v0.0.1").includes('data-ref="v1.3.0"'));
});

test("release notes and names are escaped, unsafe links dropped", () => {
  const html = releaseList(
    details({
      releases: [
        {
          tag: "v9",
          version: "9",
          name: "<img src=x onerror=alert(1)>",
          body: "<script>alert(1)</script> [x](javascript:alert(1))",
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

test("a repository with nothing to install says so", () => {
  const none = details({ releases: [], tags: [], default_branch: null });
  assert.ok(releaseList(none).includes("no releases"));
  const branchOnly = releaseList(details({ releases: [], tags: [] }));
  assert.ok(branchOnly.includes("no releases yet"));
  assert.ok(branchOnly.includes('data-ref="main"'));
});

test("the Home Assistant Marketplace's integrations: notes, no install buttons", () => {
  const html = releaseList(details({ ha_marketplace_managed: true }));
  assert.ok(html.includes('data-input="release"'));
  assert.ok(!html.includes('data-action="install-ref"'));
});
