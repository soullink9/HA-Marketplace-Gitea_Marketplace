// The Gitea Marketplace panel: <gitea-marketplace-panel>.
//
// A plain web component, no framework. Home Assistant gives it the `hass`
// object (for the WebSocket commands) and `narrow` (small screens). The
// views in views/ and components/ are pure functions from state to HTML;
// this element holds the state, runs the actions and redraws.

import * as api from "./lib/api.js";
import { styles } from "./lib/styles.js";
import { escapeHtml } from "./lib/html.js";
import { FILTER_ALL, blueprintsWithUpdates, integrationsWithUpdates } from "./lib/filter.js";
import { blueprintConfirmation, installConfirmation, takeOverConfirmation, uninstallConfirmation } from "./lib/confirm.js";
import { confirmDialog } from "./components/confirm-dialog.js";
import { integrationDetails } from "./components/integration-details.js";
import { repositoriesView } from "./views/repositories.js";
import { installedView } from "./views/installed.js";
import { updatesView } from "./views/updates.js";
import { settingsView } from "./views/settings.js";

const TABS = [
  ["repositories", "Repositories"],
  ["installed", "Installed"],
  ["updates", "Updates"],
  ["settings", "Settings"],
];

const RESTART_NOTE = "Restart Home Assistant to load the change (Settings > System > Repairs shows it too).";

// Gitea Marketplace's own icon (brand/icon.png, served by panel.py).
const APP_ICON_URL = "/gitea_marketplace_brand/icon.png";

// How many icons are requested from Home Assistant at the same time.
const ICON_REQUESTS = 4;

class GiteaMarketplacePanel extends HTMLElement {
  constructor() {
    super();
    this.state = {
      tab: "repositories",
      integrations: [],
      // Followed blueprints (see blueprints.py); empty when turned off.
      blueprints: [],
      instances: [],
      details: {},
      // Integration id -> icon data: URL, or null when it has none.
      icons: {},
      selected: null,
      search: "",
      filter: FILTER_ALL,
      confirm: null,
      busy: false,
      loaded: false,
      message: null,
    };
    this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = `
      <style>${styles}</style>
      <div class="top-bar">
        <span id="menu"></span>
        <img class="app-icon" src="${APP_ICON_URL}" alt="">
        <h1>Gitea Marketplace</h1>
      </div>
      <nav class="tabs"></nav>
      <main></main>
      <div id="dialog"></div>`;
    this.shadowRoot.addEventListener("click", (event) => this._onClick(event));
    this.shadowRoot.addEventListener("submit", (event) => this._onSubmit(event));
    this.shadowRoot.addEventListener("input", (event) => this._onInput(event));
    this.shadowRoot.addEventListener("change", (event) => this._onInput(event));
  }

  set hass(hass) {
    this._hass = hass;
    this._updateMenuButton();
    if (!this.state.loaded) {
      this.state.loaded = true;
      this._load();
    }
  }

  get hass() {
    return this._hass;
  }

  set narrow(narrow) {
    this._narrow = narrow;
    this._updateMenuButton();
  }

  // Home Assistant's own sidebar toggle, shown on narrow screens.
  _updateMenuButton() {
    const holder = this.shadowRoot.getElementById("menu");
    if (!holder) {
      return;
    }
    let button = holder.firstElementChild;
    if (!button) {
      button = document.createElement("ha-menu-button");
      holder.appendChild(button);
    }
    button.hass = this._hass;
    button.narrow = this._narrow;
  }

  // ------------------------------------------------------------------
  // Loading data
  // ------------------------------------------------------------------

  async _load() {
    await this._run(async () => {
      const [list, settings, blueprints] = await Promise.all([
        api.listIntegrations(this._hass),
        api.getSettings(this._hass),
        api.listBlueprints(this._hass),
      ]);
      this.state.blueprints = blueprints.blueprints;
      this.state.integrations = list.integrations;
      this.state.instances = settings.instances;
      this.state.details = {};
      if (this.state.tab === "updates") {
        this._loadUpdateDetails();
      }
    });
    this._loadIcons();
  }

  // Icons load in the background, a few at a time, and the panel redraws
  // once per batch of answers rather than once per icon.
  _loadIcons() {
    this._iconQueue = this.state.integrations
      .map((integration) => integration.id)
      .filter((id) => !(id in this.state.icons));
    for (const id of this._iconQueue) {
      this.state.icons[id] = null;
    }
    for (let worker = 0; worker < ICON_REQUESTS; worker += 1) {
      this._nextIcon();
    }
  }

  async _nextIcon() {
    const id = this._iconQueue && this._iconQueue.shift();
    if (!id) {
      return;
    }
    try {
      const result = await api.getIcon(this._hass, id);
      if (result.icon) {
        this.state.icons[id] = result.icon;
        this._renderSoon();
      }
    } catch (error) {
      // No icon: the letter tile stays.
    }
    this._nextIcon();
  }

  _renderSoon() {
    if (this._renderTimer) {
      return;
    }
    this._renderTimer = setTimeout(() => {
      this._renderTimer = null;
      // A busy action redraws by itself when it ends.
      if (!this.state.busy) {
        this._render();
      }
    }, 100);
  }

  async _loadDetails(integrationId) {
    const details = await api.getIntegration(this._hass, integrationId);
    this.state.details = { ...this.state.details, [integrationId]: details };
    return details;
  }

  // The Updates tab shows release notes, which come with the details.
  _loadUpdateDetails() {
    for (const integration of integrationsWithUpdates(this.state.integrations)) {
      if (!this.state.details[integration.id] && integration.reachable) {
        this._loadDetails(integration.id)
          .then(() => this._render())
          .catch(() => {});
      }
    }
  }

  /** Run an action with the panel marked busy, showing errors. */
  async _run(action, successMessage = null) {
    this.state.busy = true;
    this.state.message = null;
    this._render();
    try {
      await action();
      if (successMessage) {
        this.state.message = { kind: "info", text: successMessage };
      }
    } catch (error) {
      this.state.message = { kind: "error", text: (error && error.message) || String(error) };
    } finally {
      this.state.busy = false;
      this._render();
    }
  }

  _integration(integrationId) {
    return (
      this.state.integrations.find((item) => item.id === integrationId) ||
      this.state.details[integrationId]
    );
  }

  // ------------------------------------------------------------------
  // Actions
  // ------------------------------------------------------------------

  _askToInstall(integration, version, ref, development) {
    const confirmation = installConfirmation(integration, version, ref, development);
    this.state.confirm = {
      confirmation,
      run: () =>
        this._run(async () => {
          await api.install(this._hass, integration.id, ref, confirmation.overwrite, confirmation.takeOver);
          await this._reload(integration.id);
        }, `${integration.name} ${version} is installed. ${RESTART_NOTE}`),
    };
    this._render();
  }

  _askToUpdateBlueprint(blueprint) {
    this.state.confirm = {
      confirmation: blueprintConfirmation(blueprint),
      run: () =>
        this._run(async () => {
          const result = await api.updateBlueprint(this._hass, blueprint.key);
          this.state.blueprints = result.blueprints;
        }, `The blueprint ${blueprint.name} is updated to ${blueprint.available_version}.`),
    };
    this._render();
  }

  _askToTakeOver(integration) {
    const version = integration.available_version;
    const confirmation = takeOverConfirmation(integration, version);
    this.state.confirm = {
      confirmation,
      run: () =>
        this._run(async () => {
          await api.install(this._hass, integration.id, null, true, true);
          await this._reload(integration.id);
        }, `Gitea Marketplace now manages ${integration.name} (${version}). ${RESTART_NOTE}`),
    };
    this._render();
  }

  async _askToInstallRef(integrationId, ref) {
    const details = this.state.details[integrationId] || (await this._loadDetails(integrationId));
    const release = (details.releases || []).find((item) => item.tag === ref);
    const isTag = (details.tags || []).includes(ref);
    const version = release ? release.version : ref.replace(/^v(?=\d)/i, "");
    const development = !release && !isTag;
    this._askToInstall(details, version, ref, development);
  }

  async _askToUninstall(integration) {
    let configEntries = 0;
    if (integration.reachable) {
      const details = await this._loadDetails(integration.id);
      configEntries = details.config_entries;
    }
    this.state.confirm = {
      confirmation: uninstallConfirmation(integration, configEntries),
      run: () =>
        this._run(async () => {
          await api.uninstall(this._hass, integration.domain);
          this.state.selected = null;
          await this._reload();
        }, `${integration.name} is removed. ${RESTART_NOTE}`),
    };
    this._render();
  }

  async _reload(selectedId = null) {
    const list = await api.listIntegrations(this._hass);
    this.state.integrations = list.integrations;
    this.state.details = {};
    if (selectedId && this.state.selected === selectedId) {
      await this._loadDetails(selectedId);
    }
    // An install may have brought an icon onto the disk.
    if (selectedId) {
      delete this.state.icons[selectedId];
    }
    this._loadIcons();
  }

  async _onClick(event) {
    const target = event.target.closest("[data-action]");
    if (!target || target.tagName === "FORM" || this.state.busy) {
      return;
    }
    const { action, id, ref, domain, entry, owner, name, filter, key } = target.dataset;
    switch (action) {
      case "tab":
        this.state.tab = target.dataset.tab;
        this.state.selected = null;
        this.state.message = null;
        if (this.state.tab === "updates") {
          this._loadUpdateDetails();
        }
        this._render();
        break;
      case "details":
        await this._run(async () => {
          await this._loadDetails(id);
          this.state.selected = id;
        });
        break;
      case "filter":
        this.state.filter = filter;
        this._render();
        break;
      case "update-blueprint": {
        const blueprint = this.state.blueprints.find((item) => item.key === key);
        if (blueprint) {
          this._askToUpdateBlueprint(blueprint);
        }
        break;
      }
      case "take-control":
        this._askToTakeOver(this._integration(id));
        break;
      case "back":
        this.state.selected = null;
        this._render();
        break;
      case "install": {
        const integration = this._integration(id);
        this._askToInstall(
          integration,
          integration.available_version,
          integration.available_ref,
          integration.available_development,
        );
        break;
      }
      case "update": {
        const integration = this._integration(id);
        this._askToInstall(integration, integration.available_version, null, integration.development);
        break;
      }
      case "install-ref":
        await this._askToInstallRef(id, ref);
        break;
      case "uninstall":
        await this._askToUninstall({ ...this._integration(id), domain });
        break;
      case "refresh":
        await this._run(async () => {
          const list = await api.refresh(this._hass);
          this.state.integrations = list.integrations;
          this.state.blueprints = (await api.listBlueprints(this._hass)).blueprints;
          this.state.details = {};
          this.state.icons = {};
          if (this.state.tab === "updates") {
            this._loadUpdateDetails();
          }
        }, "Repository information is up to date.");
        this._loadIcons();
        break;
      case "remove-repository":
        await this._run(async () => {
          const settings = await api.removeRepository(this._hass, entry, owner, name);
          this.state.instances = settings.instances;
          await this._reload();
        }, `${owner}/${name} is removed from the list.`);
        break;
      case "confirm": {
        const pending = this.state.confirm;
        this.state.confirm = null;
        if (pending) {
          await pending.run();
        }
        break;
      }
      case "cancel":
        this.state.confirm = null;
        this._render();
        break;
      default:
        break;
    }
  }

  async _onSubmit(event) {
    const form = event.target;
    event.preventDefault();
    if (this.state.busy) {
      return;
    }
    const data = new FormData(form);
    const entry = form.dataset.entry;
    switch (form.dataset.action) {
      case "install-selected":
        await this._askToInstallRef(form.dataset.id, data.get("ref"));
        break;
      case "save-settings":
        await this._run(async () => {
          const settings = await api.updateSettings(this._hass, entry, {
            update_interval: Number.parseInt(data.get("update_interval"), 10),
            discovery: data.get("discovery") === "on",
            include_public_repositories: data.get("include_public_repositories") === "on",
            include_prereleases: data.get("include_prereleases") === "on",
          });
          this.state.instances = settings.instances;
          await this._reload();
        }, "Settings saved.");
        break;
      case "add-repository":
        await this._run(async () => {
          const settings = await api.addRepository(
            this._hass,
            entry,
            data.get("owner"),
            data.get("name"),
            data.get("ref"),
          );
          this.state.instances = settings.instances;
          await this._reload();
        }, `${data.get("owner")}/${data.get("name")} is added.`);
        break;
      default:
        break;
    }
  }

  _onInput(event) {
    const input = event.target.dataset && event.target.dataset.input;
    if (input === "search") {
      this.state.search = event.target.value;
      this._render();
    } else if (input === "filter") {
      this.state.filter = event.target.value;
      this._render();
    }
  }

  // ------------------------------------------------------------------
  // Drawing
  // ------------------------------------------------------------------

  _content() {
    if (this.state.selected && this.state.details[this.state.selected]) {
      return integrationDetails(
        this.state.details[this.state.selected],
        this.state.icons[this.state.selected],
      );
    }
    switch (this.state.tab) {
      case "installed":
        return installedView(this.state);
      case "updates":
        return updatesView(this.state);
      case "settings":
        return settingsView(this.state);
      default:
        return repositoriesView(this.state);
    }
  }

  _render() {
    const updates =
      integrationsWithUpdates(this.state.integrations).length +
      blueprintsWithUpdates(this.state.blueprints).length;
    this.shadowRoot.querySelector("nav.tabs").innerHTML = TABS.map(([tab, label]) => {
      const count = tab === "updates" && updates > 0 ? ` <span class="count">${updates}</span>` : "";
      const active = tab === this.state.tab ? " active" : "";
      return `<button type="button" class="tab${active}" data-action="tab" data-tab="${tab}">${escapeHtml(label)}${count}</button>`;
    }).join("");

    // Keep the cursor in the search field while typing.
    const focused = this.shadowRoot.activeElement;
    const focusedInput = focused && focused.dataset ? focused.dataset.input : null;
    const caret = focusedInput === "search" ? focused.selectionStart : null;

    const message = this.state.message
      ? `<div class="message ${escapeHtml(this.state.message.kind)}">${escapeHtml(this.state.message.text)}</div>`
      : "";
    const main = this.shadowRoot.querySelector("main");
    main.className = this.state.busy ? "busy" : "";
    main.innerHTML = `${message}${this._content()}`;
    this.shadowRoot.getElementById("dialog").innerHTML = confirmDialog(
      this.state.confirm && this.state.confirm.confirmation,
    );

    if (focusedInput) {
      const input = this.shadowRoot.querySelector(`[data-input="${focusedInput}"]`);
      if (input) {
        input.focus();
        if (caret !== null) {
          input.setSelectionRange(caret, caret);
        }
      }
    }
  }

  connectedCallback() {
    this._render();
  }
}

if (!customElements.get("gitea-marketplace-panel")) {
  customElements.define("gitea-marketplace-panel", GiteaMarketplacePanel);
}
