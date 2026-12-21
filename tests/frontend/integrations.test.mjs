// Frontend tests: the Integrations tab: compact rows in three sections.
// Run with: node --test tests/frontend/*.test.mjs

import { test } from "node:test";
import assert from "node:assert/strict";

import { managedBy } from "../../custom_components/gitea_marketplace/frontend/components/integration-list.js";
import { integrationDetails } from "../../custom_components/gitea_marketplace/frontend/components/integration-details.js";
import { checkLabel, integrationsView } from "../../custom_components/gitea_marketplace/frontend/views/integrations.js";

import { ALL, HA_MARKETPLACE_MANAGED, INSTALLED, UP_TO_DATE, count, integration, state, textOf } from "./fixtures.mjs";

test("rows show the name, what manages it and a Details button, nothing more", () => {
  const html = integrationsView(state({ integrations: [...ALL, HA_MARKETPLACE_MANAGED] }));
  assert.equal(count(html, 'class="row"'), 4);
  assert.equal(count(html, 'data-action="details"'), 4);
  for (const item of [...ALL, HA_MARKETPLACE_MANAGED]) {
    assert.ok(html.includes(item.name), item.name);
  }
  // Descriptions, repositories and Install or Remove buttons are on the details page only.
  assert.ok(!html.includes("Local weather"));
  assert.ok(!html.includes(">owner/weather"));
  assert.ok(!html.includes('data-action="install"'));
  assert.ok(!html.includes('data-action="uninstall"'));
});

test("sections are in order: Installed, Available, Home Assistant Marketplace", () => {
  const html = integrationsView(state({ integrations: [HA_MARKETPLACE_MANAGED, ...ALL] }));
  const installed = html.indexOf(">Installed <");
  const available = html.indexOf(">Available <");
  const marketplace = html.indexOf(">Managed by the Home Assistant Marketplace <");
  assert.ok(installed >= 0 && installed < available && available < marketplace);
  // Within Installed, the integration with an update is first.
  assert.ok(html.indexOf(INSTALLED.name) < html.indexOf(UP_TO_DATE.name));
});

test("only an installed integration with an update has an Update button", () => {
  const html = integrationsView(state({ integrations: [INSTALLED, UP_TO_DATE, integration()] }));
  assert.equal(count(html, 'data-action="update"'), 1);
  assert.ok(textOf(html).includes("Gitea Marketplace · gitea.example.com · 1.1.0 available"));
  assert.ok(integrationsView(state({ integrations: [HA_MARKETPLACE_MANAGED] })).includes("Home Assistant Marketplace"));
});

test("empty sections are left out, and an empty list explains what to do", () => {
  const html = integrationsView(state({ integrations: [integration()] }));
  assert.ok(!html.includes(">Installed <"));
  assert.ok(integrationsView(state({ integrations: [] })).includes("No integrations found yet"));
  assert.ok(integrationsView(state({ search: "nothing-matches" })).includes("No integrations match"));
  assert.ok(integrationsView(state()).includes('data-action="refresh"'));
});

test("what manages an integration", () => {
  assert.equal(managedBy(INSTALLED), "Gitea Marketplace · gitea.example.com");
  assert.equal(managedBy(HA_MARKETPLACE_MANAGED), "Home Assistant Marketplace");
  assert.equal(managedBy(integration({ existing_unmanaged: true })), "Installed by hand");
  assert.equal(managedBy(integration()), "Not installed");
  assert.equal(managedBy(integration({ sources: [{}, {}] })), "Not installed · 2 sources");
});

const GITEA = {
  id: "git.home.lan/soul/example#example",
  instance: "git.home.lan",
  repository: "soul/example",
  repository_url: "https://git.home.lan/soul/example",
  installed: false,
  available_version: "1.2.0",
  available_ref: "v1.2.0",
  available_development: false,
  reachable: true,
};
const GITHUB = { ...GITEA, id: "github.com/soul/example#example", instance: "github.com", repository_url: "https://github.com/soul/example" };

test("an integration in two repositories is installed by picking one", () => {
  const html = integrationDetails(integration({ ...GITEA, sources: [GITEA, GITHUB], releases: [] }));
  assert.ok(html.includes(">Sources<"));
  assert.equal(count(html, 'data-action="install-source"'), 2);
  assert.ok(html.includes('data-id="github.com/soul/example#example"'));
  assert.ok(html.includes("Install from here"));
  // No plain Install in the header: the source is picked below.
  assert.equal(count(html, 'data-action="install"'), 0);
});

test("once installed, the source is shown and the other one can be switched to", () => {
  const installed = { ...GITEA, installed: true };
  const html = integrationDetails(
    integration({ ...installed, installed_version: "1.2.0", sources: [installed, GITHUB], releases: [] }),
  );
  assert.ok(html.includes("Installed from here"));
  assert.equal(count(html, 'data-action="install-source"'), 1);
  assert.ok(html.includes("Switch to this source"));
});

test("one repository: no Sources section", () => {
  const html = integrationDetails(integration({ ...GITEA, sources: [GITEA], releases: [] }));
  assert.ok(!html.includes(">Sources<"));
  assert.equal(count(html, 'data-action="install"'), 1);
});

test("download counts: this release and all releases, per release, per source", () => {
  const releases = [
    { tag: "v1.3.0", version: "1.3.0", name: "v1.3.0", body: "", downloads: 40 },
    { tag: "v1.2.0", version: "1.2.0", name: "v1.2.0", body: "", downloads: 1 },
    { tag: "v1.1.0", version: "1.1.0", name: "v1.1.0", body: "", downloads: null },
  ];
  const html = integrationDetails(integration({ releases, downloads_latest: 40, downloads_total: 1234 }));
  assert.ok(html.includes("40 downloads of this release · 1,234 downloads across all releases"));
  // Only the release shown has its count; another is shown when picked.
  assert.ok(html.includes('<span class="downloads">40 downloads</span>'));
  assert.equal(count(html, 'class="downloads"'), 1);
  const older = integrationDetails(integration({ releases, downloads_latest: 40, downloads_total: 1234 }), null, "v1.2.0");
  assert.ok(older.includes('<span class="downloads">1 download</span>'));

  const none = integrationDetails(integration({ releases, downloads_latest: null, downloads_total: null }));
  assert.ok(none.includes("Not counted"));
  assert.ok(!integrationDetails(integration({ releases: [] })).includes(">Downloads<"));

  const sources = integrationDetails(
    integration({ ...GITEA, sources: [{ ...GITEA, downloads_total: 7 }, GITHUB], releases: [] }),
  );
  assert.ok(sources.includes("· 7 downloads in all"));
});

test("each source can be shown below, and the one shown is marked", () => {
  const html = integrationDetails(integration({ ...GITHUB, sources: [GITEA, GITHUB], releases: [] }));
  assert.equal(count(html, 'data-action="view-source"'), 2);
  assert.equal(count(html, "Shown below</span>"), 1);
  assert.equal(count(html, 'aria-pressed="true"'), 1);
  assert.ok(html.includes('class="row source selected" data-source="github.com/soul/example#example"'));
  assert.ok(html.includes('class="row source" data-source="git.home.lan/soul/example#example"'));
});

test("a source shown while another one is installed says so", () => {
  const html = integrationDetails(
    integration({ ...GITHUB, existing_unmanaged: true, managed_from: "soul/example", sources: [GITEA, GITHUB], releases: [] }),
  );
  assert.ok(html.includes("Installed from another source"));
  assert.ok(html.includes("Installed from soul/example; 1.2.0 here"));
  assert.ok(!html.includes("Not managed"));
});

test("a source without its own icon shows the other source's", async () => {
  const { iconForDetails } = await import("../../custom_components/gitea_marketplace/frontend/components/icon.js");
  const png = "data:image/png;base64,AAAA";
  const details = { ...GITHUB, sources: [GITEA, GITHUB] };
  assert.equal(iconForDetails({ [GITEA.id]: png, [GITHUB.id]: null }, details), png);
  assert.equal(iconForDetails({ [GITHUB.id]: "data:image/png;base64,BBBB", [GITEA.id]: png }, details), "data:image/png;base64,BBBB");
  assert.equal(iconForDetails({}, details), null);
  assert.equal(iconForDetails({}, { id: "x" }), null);
});

test("Check for updates shows that it runs and leaves the rest usable", () => {
  const idle = integrationsView(state({ integrations: ALL }));
  assert.ok(idle.includes(">Check for updates<"));
  assert.ok(!idle.includes(" disabled"));

  const checking = integrationsView(state({ integrations: ALL, checking: true }));
  assert.ok(checking.includes('data-action="refresh" class="secondary" disabled>Checking for updates…<'));
  // Only that button waits: rows and their Details buttons stay as they are.
  assert.equal(count(checking, 'data-action="details"'), ALL.length);
  assert.equal(count(checking, " disabled"), 1);
});

test("the check shows how far it got once the total is known", () => {
  assert.equal(checkLabel(false), "Check for updates");
  assert.equal(checkLabel({ done: 0, total: 0 }), "Checking for updates…");
  assert.equal(checkLabel({ done: 12, total: 40 }), "Checking for updates… 12 of 40");
  // The total can grow while servers are listed; never "41 of 40".
  assert.equal(checkLabel({ done: 41, total: 40 }), "Checking for updates… 40 of 40");
  const html = integrationsView(state({ integrations: ALL, checking: { done: 3, total: 9 } }));
  assert.ok(html.includes("disabled>Checking for updates… 3 of 9<"));
});
