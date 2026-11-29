// Frontend tests: listing, search and filters, install, update and removal
// controls, confirmations, and release information. Run with: node --test
//
// The views are pure functions from state to HTML, so they are tested
// without a browser.

import { test } from "node:test";
import assert from "node:assert/strict";

import {
  FILTER_HA_MARKETPLACE,
  FILTER_INSTALLED,
  FILTER_NOT_INSTALLED,
  FILTER_UPDATES,
  filterIntegrations,
} from "../../custom_components/gitea_marketplace/frontend/lib/filter.js";
import { escapeHtml, safeUrl } from "../../custom_components/gitea_marketplace/frontend/lib/html.js";
import {
  blueprintConfirmation,
  installConfirmation,
  takeOverConfirmation,
  uninstallConfirmation,
} from "../../custom_components/gitea_marketplace/frontend/lib/confirm.js";
import {
  integrationIcon,
  isIconUrl,
} from "../../custom_components/gitea_marketplace/frontend/components/icon.js";
import { repositoriesView } from "../../custom_components/gitea_marketplace/frontend/views/repositories.js";
import { installedView } from "../../custom_components/gitea_marketplace/frontend/views/installed.js";
import { blueprintRow, updatesView } from "../../custom_components/gitea_marketplace/frontend/views/updates.js";
import { settingsView } from "../../custom_components/gitea_marketplace/frontend/views/settings.js";
import {
  integrationDetails,
  installableRefs,
} from "../../custom_components/gitea_marketplace/frontend/components/integration-details.js";
import { releaseList } from "../../custom_components/gitea_marketplace/frontend/components/release-list.js";
import { confirmDialog } from "../../custom_components/gitea_marketplace/frontend/components/confirm-dialog.js";

import { HA_MARKETPLACE_MANAGED, INSTALLED, UP_TO_DATE, details, integration } from "./fixtures.mjs";

const ALL = [integration(), INSTALLED, UP_TO_DATE];

function state(overrides = {}) {
  return {
    integrations: ALL,
    instances: [],
    details: {},
    search: "",
    filter: "all",
    ...overrides,
  };
}

function count(html, text) {
  return html.split(text).length - 1;
}

// ---------------------------------------------------------------------
// Repository listing
// ---------------------------------------------------------------------

test("repositories view lists every integration with its details", () => {
  const html = repositoriesView(state());
  for (const item of ALL) {
    assert.ok(html.includes(escapeHtml(item.name)), item.name);
    assert.ok(html.includes(item.domain), item.domain);
    assert.ok(html.includes(item.repository), item.repository);
  }
  assert.ok(html.includes("Not installed, 1.3.0 available"));
  assert.ok(html.includes("Installed 1.0.0, 1.1.0 available"));
  assert.equal(count(html, 'class="card"'), 3);
});

test("an empty list explains what to do", () => {
  assert.ok(repositoriesView(state({ integrations: [] })).includes("No integrations found yet"));
});

// ---------------------------------------------------------------------
// Search and filtering
// ---------------------------------------------------------------------

test("search matches name, domain, repository and description, every word", () => {
  assert.deepEqual(filterIntegrations(ALL, "weather").map((i) => i.domain), ["weather_station"]);
  assert.deepEqual(filterIntegrations(ALL, "team/lights").map((i) => i.domain), ["lights"]);
  assert.deepEqual(filterIntegrations(ALL, "LOCAL weather").map((i) => i.domain), ["weather_station"]);
  assert.deepEqual(filterIntegrations(ALL, "local lights"), []);
  assert.equal(filterIntegrations(ALL, "   ").length, 3);
});

test("status filters", () => {
  assert.deepEqual(filterIntegrations(ALL, "", FILTER_INSTALLED).map((i) => i.domain), ["weather_station", "lights"]);
  assert.deepEqual(filterIntegrations(ALL, "", FILTER_NOT_INSTALLED).map((i) => i.domain), ["example"]);
  assert.deepEqual(filterIntegrations(ALL, "", FILTER_UPDATES).map((i) => i.domain), ["weather_station"]);
});

test("the view shows only matching integrations", () => {
  const html = repositoriesView(state({ search: "lights" }));
  assert.equal(count(html, 'class="card"'), 1);
  assert.ok(repositoriesView(state({ search: "nothing-matches" })).includes("No integrations match"));
});

// ---------------------------------------------------------------------
// Installation and update controls
// ---------------------------------------------------------------------

test("not installed: Install, no Update or Remove", () => {
  const html = repositoriesView(state({ integrations: [integration()] }));
  assert.ok(html.includes('data-action="install"'));
  assert.ok(!html.includes('data-action="update"'));
  assert.ok(!html.includes('data-action="uninstall"'));
});

test("installed with an update: Update and Remove, no Install", () => {
  const html = repositoriesView(state({ integrations: [INSTALLED] }));
  assert.ok(html.includes('data-action="update"'));
  assert.ok(html.includes('data-action="uninstall"'));
  assert.ok(!html.includes('data-action="install"'));
});

test("installed and up to date: no Update", () => {
  const html = installedView(state({ integrations: [UP_TO_DATE] }));
  assert.ok(!html.includes('data-action="update"'));
  assert.ok(html.includes('data-action="refresh"'));
});

test("nothing installable: no Install button", () => {
  const html = repositoriesView(
    state({ integrations: [integration({ available_version: null, available_ref: null })] }),
  );
  assert.ok(!html.includes('data-action="install"'));
  assert.ok(html.includes("Nothing to install"));
});

test("installed view shows only managed integrations", () => {
  const html = installedView(state());
  assert.equal(count(html, 'class="card"'), 2);
  assert.ok(!html.includes(">Example<"));
});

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

test("details offer every release, other tags and the default branch", () => {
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
  const html = integrationDetails(details());
  assert.ok(html.includes('data-action="install-selected"'));
  assert.ok(html.includes('data-action="install"'));
  assert.ok(!html.includes('data-action="details"'));
});

// ---------------------------------------------------------------------
// Confirmations
// ---------------------------------------------------------------------

test("install confirmation warns about trust and needs a restart", () => {
  const confirmation = installConfirmation(integration(), "1.3.0", "v1.3.0");
  assert.equal(confirmation.title, "Install Example?");
  assert.equal(confirmation.confirmLabel, "Install");
  assert.equal(confirmation.overwrite, false);
  assert.ok(confirmation.lines.join(" ").includes("restarted"));
  assert.ok(confirmation.warnings.some((warning) => warning.includes("trust")));
});

test("install confirmation over an unmanaged directory asks to replace it", () => {
  const confirmation = installConfirmation(integration({ existing_unmanaged: true }), "1.3.0", "v1.3.0");
  assert.equal(confirmation.overwrite, true);
  assert.ok(confirmation.warnings[0].includes("already exists"));

  const other = installConfirmation(
    integration({ existing_unmanaged: true, managed_from: "someone/else" }),
    "1.3.0",
    "v1.3.0",
  );
  assert.ok(other.warnings[0].includes("someone/else"));
});

test("install confirmation warns about downgrades and development versions", () => {
  const downgrade = installConfirmation(INSTALLED, "0.9.0", "v0.9.0");
  assert.equal(downgrade.title, "Update Weather Station?");
  assert.ok(downgrade.warnings.some((warning) => warning.includes("older")));

  const branch = installConfirmation(integration(), "main", "main", true);
  assert.ok(branch.warnings.some((warning) => warning.includes("development")));
});

test("uninstall confirmation warns that configuration entries remain", () => {
  const one = uninstallConfirmation(INSTALLED, 1);
  assert.equal(one.title, "Remove Weather Station?");
  assert.equal(one.confirmLabel, "Remove");
  assert.ok(one.warnings[0].includes("1 configuration entry"));
  assert.ok(uninstallConfirmation(INSTALLED, 2).warnings[0].includes("2 configuration entries"));
  assert.ok(uninstallConfirmation(INSTALLED, 0).warnings[0].includes("stay"));
});

test("the dialog shows the question with Cancel and Confirm", () => {
  const html = confirmDialog(uninstallConfirmation(INSTALLED, 1));
  assert.ok(html.includes('role="dialog"'));
  assert.ok(html.includes('data-action="cancel"'));
  assert.ok(html.includes('data-action="confirm"'));
  assert.ok(html.includes("Remove Weather Station?"));
  assert.equal(confirmDialog(null), "");
});

// ---------------------------------------------------------------------
// Release information
// ---------------------------------------------------------------------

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

// ---------------------------------------------------------------------
// Settings
// ---------------------------------------------------------------------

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

// ---------------------------------------------------------------------
// Integrations managed by the Home Assistant Marketplace
// ---------------------------------------------------------------------

test("an integration the Home Assistant Marketplace manages has a badge and no install or update", () => {
  const html = repositoriesView(state({ integrations: [HA_MARKETPLACE_MANAGED] }));
  assert.ok(html.includes('class="badge ha-marketplace"'));
  assert.ok(html.includes("Managed by the Home Assistant Marketplace (0.9.0)"));
  assert.ok(html.includes("Update it in the Home Assistant Marketplace"));
  assert.ok(html.includes('data-action="details"'));
  assert.ok(!html.includes('data-action="install"'));
  assert.ok(!html.includes('data-action="update"'));
  assert.ok(!html.includes('data-action="uninstall"'));
  assert.ok(!html.includes("Not managed"));
});

test("Home Assistant Marketplace filter, and its integrations are not 'not installed'", () => {
  const all = [...ALL, HA_MARKETPLACE_MANAGED];
  assert.deepEqual(filterIntegrations(all, "", FILTER_HA_MARKETPLACE).map((i) => i.domain), ["marketplace_thing"]);
  assert.ok(!filterIntegrations(all, "", FILTER_NOT_INSTALLED).some((i) => i.ha_marketplace_managed));
  assert.ok(repositoriesView(state({ integrations: all })).includes("managed by the Home Assistant Marketplace"));
});

test("details of a Home Assistant Marketplace integration: notice, discreet take control, no version picker", () => {
  const html = integrationDetails(details({ ...HA_MARKETPLACE_MANAGED }));
  assert.ok(html.includes("ha-marketplace-notice"));
  assert.ok(html.includes("someone/marketplace_thing"));
  assert.ok(html.includes('class="link subtle" data-action="take-control"'));
  assert.ok(!html.includes('data-action="install-selected"'));
  assert.ok(!html.includes('data-action="install-ref"'));
  assert.ok(!html.includes('data-action="install"'));
  // Nothing to install: nothing to take control with either.
  const none = integrationDetails(details({ ...HA_MARKETPLACE_MANAGED, available_version: null }));
  assert.ok(!none.includes("take-control"));
  assert.ok(!integrationDetails(details()).includes("take-control"));
});

test("taking control warns that it is not recommended", () => {
  const confirmation = takeOverConfirmation(HA_MARKETPLACE_MANAGED, "1.3.0");
  assert.equal(confirmation.takeOver, true);
  assert.equal(confirmation.overwrite, true);
  assert.equal(confirmation.danger, true);
  assert.ok(confirmation.warnings[0].startsWith("Not recommended"));
  assert.ok(confirmation.lines[0].includes("someone/marketplace_thing"));
  const html = confirmDialog(confirmation);
  assert.ok(html.includes('class="danger filled"'));
  assert.equal(installConfirmation(integration(), "1.3.0", "v1.3.0").takeOver, false);
});

// ---------------------------------------------------------------------
// Icons
// ---------------------------------------------------------------------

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

// ---------------------------------------------------------------------
// Blueprint updates
// ---------------------------------------------------------------------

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
