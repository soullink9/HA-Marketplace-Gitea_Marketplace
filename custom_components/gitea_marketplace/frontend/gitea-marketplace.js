// The Gitea Marketplace panel: <gitea-marketplace-panel>.
//
// A plain web component, no framework. Home Assistant gives it the `hass`
// object (for the WebSocket commands) and `narrow` (small screens). The
// views in views/ and components/ are pure functions from state to HTML;
// this element holds the state, runs the actions and redraws.

import * as api from "./lib/api.js";
import { styles } from "./lib/styles.js";
import { haMarketplacePath } from "./lib/route.js";
import { escapeHtml } from "./lib/html.js";
import { blueprintsWithUpdates, haMarketplaceUpdates, integrationsWithUpdates } from "./lib/filter.js";
import { RESTART_NOTE, blueprintConfirmation, changeNote, installConfirmation, newBlueprintConfirmation, rollbackConfirmation, takeOverConfirmation, uninstallConfirmation } from "./lib/confirm.js";
import { KIND_CARD, KIND_INTEGRATION, KIND_THEME, kindInfo, kindOf, kindOfTab, ofKind } from "./lib/kinds.js";
import { confirmDialog } from "./components/confirm-dialog.js";
import { integrationDetails } from "./components/integration-details.js";
import { iconForDetails } from "./components/icon.js";
import { checkLabel, integrationsView } from "./views/integrations.js";
import { availableDetails, blueprintDetails, blueprintsView } from "./views/blueprints.js";
import { queryFromView, viewFromQuery } from "./lib/route.js";

// Marks the history entries the panel adds (see _go), so its Back button
// can step back through them instead of leaving the panel.
const HISTORY_MARK = "giteaMarketplace";

// Settings are not here: they live in the integration's options
// (Settings > Devices & services > Gitea Marketplace > Configure).
const TABS = [
  ...[KIND_INTEGRATION, KIND_CARD, KIND_THEME].map((kind) => [kindInfo(kind).tab, kindInfo(kind).label]),
  ["blueprints", "Blueprints"],
];


// Gitea Marketplace's own icon (brand/icon.png, served by panel.py).
const APP_ICON_URL = "/gitea_marketplace_brand/icon.png";

// How many icons are requested from Home Assistant at the same time.
const ICON_REQUESTS = 4;

class GiteaMarketplacePanel extends HTMLElement {
  constructor() {
    super();
    this.state = {
      tab: "integrations",
      integrations: [],
      // Followed blueprints (see blueprints.py); empty when turned off.
      blueprints: [],
      // Blueprints in the repositories of the followed ones that are not saved here.
      availableBlueprints: [],
      blueprintsEnabled: true,
      details: {},
      // Integration id -> icon data: URL, or null when it has none.
      icons: {},
      // The integration id, or the blueprint key, whose details are shown.
      selected: null,
      selectedBlueprint: null,
      // Integration id -> the version picked in its Releases drop-down.
      pickedRefs: {},
      search: "",
      confirm: null,
      busy: false,
      // "Check for updates" is running: false, or its progress { done, total }.
      // Unlike busy, the panel stays usable.
      checking: false,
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
    this.shadowRoot.addEventListener("input", (event) => this._onInput(event));
    this.shadowRoot.addEventListener("change", (event) => this._onInput(event));
    this._onPopState = () => this._applyView(viewFromQuery(window.location.search));
  }

  set hass(hass) {
    this._hass = hass;
    this._updateMenuButton();
    if (!this.state.loaded) {
      this.state.loaded = true;
      // Open the view the address names (after a reload, or from a link).
      this._load().then(() => this._applyView(viewFromQuery(window.location.search)));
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
      const [list, blueprints] = await Promise.all([
        api.listIntegrations(this._hass),
        api.listBlueprints(this._hass),
      ]);
      this._setBlueprints(blueprints);
      this.state.integrations = list.integrations;
      this.state.details = {};
    });
    this._loadIcons();
  }

  // Icons load in the background, a few at a time, and the panel redraws
  // once per batch of answers rather than once per icon.
  _loadIcons(extra = []) {
    // Every row's icon, and those of the other sources of the details shown
    // (they are not rows of the list).
    // Cards and themes have no brand icon: their letter tile stays.
    const ids = [...ofKind(this.state.integrations, KIND_INTEGRATION).map((integration) => integration.id), ...extra];
    const added = [...new Set(ids)].filter((id) => !(id in this.state.icons));
    for (const id of added) {
      this.state.icons[id] = null;
    }
    // Added to what is still waiting, so nothing marked as loading is dropped.
    const idle = !this._iconQueue || this._iconQueue.length === 0;
    this._iconQueue = [...(this._iconQueue || []), ...added];
    if (!idle || added.length === 0) {
      return;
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

  // The answer of gitea_marketplace/blueprints: { enabled, blueprints, available }.
  _setBlueprints(result) {
    this.state.blueprints = result.blueprints;
    this.state.availableBlueprints = result.available || [];
    this.state.blueprintsEnabled = result.enabled !== false;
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

  /**
   * "Check for updates": reads every server and blueprint source again.
   *
   * This can take minutes with many repositories, so the panel is not
   * locked meanwhile; only the button shows that the check runs. Home
   * Assistant answers after a while even when the check is not done yet
   * (done: false); the panel then asks again about that check.
   */
  async _checkForUpdates() {
    if (this.state.checking) {
      return;
    }
    this.state.checking = { done: 0, total: 0 };
    this.state.message = null;
    this._render();
    try {
      let result = null;
      do {
        result = await api.refresh(this._hass, result !== null);
        this.state.checking = result.progress || this.state.checking;
        // Redraw only when the lists changed, so a drop-down or a scroll
        // position isn't reset every few seconds; else just the button.
        const blueprints = await api.listBlueprints(this._hass);
        const changed =
          JSON.stringify(result.integrations) !== JSON.stringify(this.state.integrations) ||
          JSON.stringify(blueprints) !== JSON.stringify(this._lastBlueprints);
        this._lastBlueprints = blueprints;
        if (changed) {
          this.state.integrations = result.integrations;
          this._setBlueprints(blueprints);
          this._renderSoon();
        } else {
          this._updateCheckButton();
        }
      } while (result.done === false && this.isConnected);
      // The details shown are read again; the rest load when opened.
      const selected = this.state.selected;
      this.state.details = selected && this.state.details[selected] ? { [selected]: this.state.details[selected] } : {};
      if (selected) {
        await this._loadDetails(selected);
      }
      this.state.icons = {};
      this.state.message = { kind: "info", text: "Repository information is up to date." };
    } catch (error) {
      this.state.message = { kind: "error", text: (error && error.message) || String(error) };
    } finally {
      this.state.checking = false;
      this._render();
    }
    const details = this.state.selected && this.state.details[this.state.selected];
    this._loadIcons(details ? [details.id, ...(details.sources || []).map((source) => source.id)] : []);
  }

  // Just the Check for updates button's label (see _checkForUpdates).
  _updateCheckButton() {
    const button = this.shadowRoot.querySelector('[data-action="refresh"]');
    if (button) {
      button.textContent = checkLabel(this.state.checking);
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

  _askToInstall(integration, version, ref, development, { open = false } = {}) {
    const confirmation = installConfirmation(integration, version, ref, development);
    this.state.confirm = {
      confirmation,
      run: () =>
        this._run(async () => {
          const result = await api.install(this._hass, integration.id, ref, confirmation.overwrite, confirmation.takeOver);
          await this._reload(integration.id);
          if (open) {
            // Installed from another source: its details are now the integration's.
            await this._go({ tab: this.state.tab, integration: integration.id }, { replace: true });
          }
          this._done(`${integration.name} ${version} is installed from ${integration.instance}. ${changeNote(result)}`);
        }),
    };
    this._render();
  }

  _askToUpdateBlueprint(blueprint) {
    this.state.confirm = {
      confirmation: blueprintConfirmation(blueprint),
      run: () =>
        this._run(async () => {
          this._setBlueprints(await api.updateBlueprint(this._hass, blueprint.key));
        }, `The blueprint ${blueprint.name} is updated to ${blueprint.available_version}.`),
    };
    this._render();
  }

  _askToInstallBlueprint(blueprint) {
    this.state.confirm = {
      confirmation: newBlueprintConfirmation(blueprint),
      run: () =>
        this._run(async () => {
          const result = await api.installBlueprint(this._hass, blueprint.source_url);
          this._setBlueprints(result);
          // Its details become the installed blueprint's; the list stays the list.
          if (this.state.selectedBlueprint === blueprint.source_url) {
            await this._go({ tab: "blueprints", blueprint: result.key }, { replace: true });
          }
        }, `The blueprint ${blueprint.name} is installed. Create an automation or script from it under Settings > Automations & scenes > Blueprints.`),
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

  _askToRollBack(item) {
    this.state.confirm = {
      confirmation: rollbackConfirmation(item),
      run: () =>
        this._run(async () => {
          const result = await api.rollback(this._hass, item.domain);
          await this._reload(item.id);
          this._done(`${item.name} is back on ${item.previous_version}. ${changeNote(result)}`);
        }),
    };
    this._render();
  }

  // The message after an action that ran: set inside the action, because
  // what it says depends on Home Assistant's answer.
  _done(text) {
    this.state.message = { kind: "info", text: text.trim() };
  }

  async _askToUninstall(integration) {
    let configEntries = 0;
    if (integration.reachable && kindOf(integration) === KIND_INTEGRATION) {
      const details = await this._loadDetails(integration.id);
      configEntries = details.config_entries;
    }
    this.state.confirm = {
      confirmation: uninstallConfirmation(integration, configEntries),
      run: () =>
        this._run(async () => {
          const result = await api.uninstall(this._hass, integration.domain);
          await this._reload();
          // Its details are gone: back to the list, in place of the details' history entry.
          await this._go({ tab: this.state.tab }, { replace: true });
          this._done(`${integration.name} is removed. ${result && result.restart_required === false ? "" : RESTART_NOTE}`);
        }),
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

  // ------------------------------------------------------------------
  // Navigation: every change of view is a browser history entry
  // ------------------------------------------------------------------

  _view() {
    return {
      tab: this.state.tab,
      integration: this.state.selected,
      blueprint: this.state.selectedBlueprint,
    };
  }

  /** Go to a view and add it to the browser history (or replace the current entry). */
  async _go(view, { replace = false } = {}) {
    const url = `${window.location.pathname}${queryFromView(view)}`;
    const state = { [HISTORY_MARK]: true };
    if (replace) {
      window.history.replaceState(state, "", url);
    } else if (`${window.location.pathname}${window.location.search}` !== url) {
      window.history.pushState(state, "", url);
    }
    await this._applyView(view);
  }

  /**
   * Open a page of the Home Assistant Marketplace (an integration's, where
   * its update is installed) inside Home Assistant, the way its own links
   * do: change the address, then tell Home Assistant it changed.
   */
  _openHaMarketplace(url) {
    window.history.pushState(null, "", haMarketplacePath(url));
    window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
  }

  /** Show a view: on a tab change, Back or Forward, or after a reload. */
  async _applyView(view) {
    if (this.state.tab !== view.tab) {
      this.state.message = null;
    }
    this.state.tab = view.tab;
    this.state.selectedBlueprint = view.blueprint;
    if (view.integration && !this.state.details[view.integration]) {
      await this._run(async () => {
        await this._loadDetails(view.integration);
      });
    }
    // An integration that can't be loaded (gone, or the load failed) shows the list.
    this.state.selected = view.integration && this.state.details[view.integration] ? view.integration : null;
    if (this.state.selected) {
      const details = this.state.details[this.state.selected];
      this._loadIcons([details.id, ...(details.sources || []).map((source) => source.id)]);
    }
    this._render();
  }

  /** The details' Back button: the browser's Back when the panel added the entry. */
  _back() {
    if (window.history.state && window.history.state[HISTORY_MARK]) {
      window.history.back();
    } else {
      this._go({ tab: this.state.tab }, { replace: true });
    }
  }

  async _onClick(event) {
    const target = event.target.closest("[data-action]");
    if (!target || target.tagName === "FORM" || this.state.busy) {
      return;
    }
    const { action, id, ref, domain, key } = target.dataset;
    switch (action) {
      case "tab":
        await this._go({ tab: target.dataset.tab });
        break;
      case "details":
        await this._go({ tab: this.state.tab, integration: id });
        break;
      case "blueprint-details":
        await this._go({ tab: this.state.tab, blueprint: key });
        break;
      case "install-blueprint": {
        const blueprint = this.state.availableBlueprints.find((item) => item.source_url === key);
        if (blueprint) {
          this._askToInstallBlueprint(blueprint);
        }
        break;
      }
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
      case "open-ha-marketplace":
        this._openHaMarketplace(target.dataset.url);
        break;
      case "back":
        this._back();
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
      case "view-source":
        // Another repository of the same integration: its details in place of these.
        await this._go({ tab: this.state.tab, integration: id }, { replace: true });
        break;
      case "install-source": {
        // One of several repositories the integration is in (see sourcesCard).
        const source = this.state.details[id] || (await this._loadDetails(id));
        this._askToInstall(source, source.available_version, source.available_ref, source.available_development, {
          open: true,
        });
        break;
      }
      case "install-ref":
        await this._askToInstallRef(id, ref);
        break;
      case "uninstall":
        await this._askToUninstall({ ...this._integration(id), domain });
        break;
      case "rollback":
        this._askToRollBack(this._integration(id));
        break;
      case "refresh":
        await this._checkForUpdates();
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

  _onInput(event) {
    const input = event.target.dataset && event.target.dataset.input;
    if (input === "search") {
      this.state.search = event.target.value;
      this._render();
    } else if (input === "release" && event.type === "change") {
      // Show another version in the Releases section.
      this.state.pickedRefs[event.target.dataset.id] = event.target.value;
      this._render();
    }
  }

  // ------------------------------------------------------------------
  // Drawing
  // ------------------------------------------------------------------

  _content() {
    if (this.state.selected && this.state.details[this.state.selected]) {
      const details = this.state.details[this.state.selected];
      return integrationDetails(details, iconForDetails(this.state.icons, details), this.state.pickedRefs[details.id]);
    }
    const blueprint = this.state.selectedBlueprint
      && this.state.blueprints.find((item) => item.key === this.state.selectedBlueprint);
    if (blueprint) {
      return blueprintDetails(blueprint);
    }
    const available = this.state.selectedBlueprint
      && this.state.availableBlueprints.find((item) => item.source_url === this.state.selectedBlueprint);
    if (available) {
      return availableDetails(available);
    }
    return this.state.tab === "blueprints" ? blueprintsView(this.state) : integrationsView(this.state);
  }

  // The updates each tab counts.
  _updates() {
    const updates = { blueprints: blueprintsWithUpdates(this.state.blueprints).length };
    for (const [tab] of TABS) {
      const kind = kindOfTab(tab);
      if (kind) {
        // Updates the Home Assistant Marketplace offers count too: every
        // update in one place, even those installed there.
        const items = ofKind(this.state.integrations, kind);
        updates[tab] = integrationsWithUpdates(items).length + haMarketplaceUpdates(items).length;
      }
    }
    return updates;
  }

  _render() {
    // Each tab counts its own updates.
    const updates = this._updates();
    this.shadowRoot.querySelector("nav.tabs").innerHTML = TABS.map(([tab, label]) => {
      const count = updates[tab] > 0 ? ` <span class="count" title="Updates">${updates[tab]}</span>` : "";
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
    window.addEventListener("popstate", this._onPopState);
    this._render();
  }

  disconnectedCallback() {
    window.removeEventListener("popstate", this._onPopState);
  }
}

if (!customElements.get("gitea-marketplace-panel")) {
  customElements.define("gitea-marketplace-panel", GiteaMarketplacePanel);
}
