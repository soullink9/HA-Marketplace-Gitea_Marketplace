// The Gitea Marketplace panel: <gitea-marketplace-panel>.
//
// A plain web component, no framework. Home Assistant gives it the `hass`
// object (for the WebSocket commands) and `narrow` (small screens). The
// views in views/ and components/ are pure functions from state to HTML;
// this element holds the state, runs the actions and redraws.

import * as api from "./lib/api.js";
import { styles } from "./lib/styles.js";
import { haMarketplacePath } from "./lib/route.js";
import { actionButton, escapeHtml } from "./lib/html.js";
import { focusSelector, scrollerOf, wrapFocus } from "./lib/dom.js";
import { blueprintsWithUpdates, haMarketplaceUpdates, integrationsWithUpdates } from "./lib/filter.js";
import { RESTART_NOTE, blueprintConfirmation, changeNote, installConfirmation, newBlueprintConfirmation, restartConfirmation, rollbackConfirmation, takeOverConfirmation, uninstallConfirmation } from "./lib/confirm.js";
import { KIND_CARD, KIND_INTEGRATION, KIND_THEME, kindInfo, kindOf, kindOfTab, ofKind } from "./lib/kinds.js";
import { confirmDialog } from "./components/confirm-dialog.js";
import { integrationDetails } from "./components/integration-details.js";
import { iconForDetails } from "./components/icon.js";
import { ReadmeText } from "./components/readme.js";
import { checkLabel, integrationsView } from "./views/integrations.js";
import { availableDetails, blueprintDetails, blueprintsView } from "./views/blueprints.js";
import { queryFromView, viewFromQuery } from "./lib/route.js";

// Marks the history entries the panel adds (see _go), so its Back button
// can step back through them instead of leaving the panel.
const HISTORY_MARK = "giteaMarketplace";

// Settings are not here: they live in the integration's options
// (Settings > Devices & services > Gitea Marketplace > Configure).
const TABS = [
  ...[KIND_INTEGRATION, KIND_CARD, KIND_THEME].map((kind) => [kindInfo(kind).tab, kindInfo(kind).label, kindInfo(kind).shortLabel]),
  ["blueprints", "Blueprints"],
];

// Buttons that change something (or start a check): off while a change
// runs. Everything else, such as opening details, stays usable.
const CHANGE_ACTIONS = [
  "install", "update", "install-source", "install-ref", "take-control", "rollback", "uninstall",
  "install-blueprint", "update-blueprint", "refresh", "restart",
];

// How long a message without a Restart button stays.
const MESSAGE_MILLISECONDS = 10000;

// What Home Assistant's connection rejects with when it goes away
// (ERR_CONNECTION_LOST), as it does during a restart.
const CONNECTION_LOST = 3;

// Gitea Marketplace's own icon (brand/icon.png, served by panel.py).
const APP_ICON_URL = "/gitea_marketplace_brand/icon.png";

// How many icons are requested from Home Assistant at the same time.
const ICON_REQUESTS = 4;

// Whether an install, roll back or removal needs a restart, as _done() takes it.
const needsRestart = (result) => ({ restart: !(result && result.restart_required === false) });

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
      // A details page is being opened: the list is dimmed until it is there.
      busy: false,
      // The change running now: { key, label }, key being the integration's
      // id or the blueprint's key. Only its row shows it; the rest stays usable.
      working: null,
      // The lists are read for the first time, or that failed.
      loading: true,
      loadFailed: false,
      // The technical details of a details page are unfolded.
      factsOpen: false,
      // The integration id whose README is unfolded.
      readmeOpen: null,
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
      <div class="sticky">
        <nav class="tabs"></nav>
        <div id="message" aria-live="polite"></div>
      </div>
      <main></main>
      <div id="dialog"></div>`;
    this.shadowRoot.addEventListener("click", (event) => this._onClick(event));
    this.shadowRoot.addEventListener("input", (event) => this._onInput(event));
    this.shadowRoot.addEventListener("change", (event) => this._onInput(event));
    // Whether a <details> is unfolded; its toggle event doesn't bubble.
    this.shadowRoot.addEventListener("toggle", (event) => {
      const { open, dataset } = event.target;
      if (dataset && "facts" in dataset) {
        this.state.factsOpen = open;
      } else if (dataset && "readme" in dataset) {
        this.state.readmeOpen = open ? dataset.readme : null;
        this._placeReadme();
      }
    }, true);
    this.shadowRoot.addEventListener("keydown", (event) => this._onKeyDown(event));
    // A click outside the dialog closes it, but not the end of a text
    // selection that started inside it.
    this.shadowRoot.addEventListener("pointerdown", (event) => {
      this._pressedBackdrop = event.target.classList.contains("dialog-backdrop");
    });
    // Address -> scroll position, for going back to a list.
    this._scrollPositions = new Map();
    this._onPopState = async () => {
      await this._applyView(viewFromQuery(window.location.search));
      // Back on a page seen before: where it was left.
      scrollerOf(this).scrollTop = this._scrollPositions.get(queryFromView(this._view())) || 0;
    };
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
    this.state.loading = true;
    this.state.loadFailed = false;
    this._render();
    try {
      const [list, blueprints] = await Promise.all([
        api.listIntegrations(this._hass),
        api.listBlueprints(this._hass),
      ]);
      this._setBlueprints(blueprints);
      this.state.integrations = list.integrations;
      this.state.details = {};
    } catch (error) {
      this.state.loadFailed = true;
      this._showError(error);
    } finally {
      this.state.loading = false;
      this._render();
    }
    this._loadIcons();
  }

  // Icons load in the background, a few at a time, and the panel redraws
  // once per batch of answers rather than once per icon.
  _loadIcons(extra = []) {
    // Every row's icon, and those of the other sources of the details shown
    // (they are not rows of the list).
    const ids = [...this.state.integrations.map((integration) => integration.id), ...extra];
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

  /** Read something with the list dimmed until it is there, showing errors. */
  async _run(action) {
    this.state.busy = true;
    this._clearMessage();
    this._render();
    try {
      await action();
    } catch (error) {
      this._showError(error);
    } finally {
      this.state.busy = false;
      this._render();
    }
  }

  /**
   * Run a change to one item, one at a time: its row or details show label
   * ("Updating…") meanwhile, and the rest of the panel stays usable.
   */
  async _work(key, label, action) {
    if (this.state.working) {
      return;
    }
    this.state.working = { key, label };
    this.state.message = null;
    this._render();
    try {
      await action();
    } catch (error) {
      this._showError(error);
    } finally {
      this.state.working = null;
      this._render();
    }
  }

  // ------------------------------------------------------------------
  // Messages: one at a time, under the tabs, in view while scrolling
  // ------------------------------------------------------------------

  /** Show how something ended; restart adds a Restart button. */
  _done(text, { restart = false } = {}) {
    const message = { kind: "info", text: text.trim(), restart };
    this.state.message = message;
    if (!restart) {
      setTimeout(() => {
        if (this.state.message === message) {
          this.state.message = null;
          this._renderMessage();
        }
      }, MESSAGE_MILLISECONDS);
    }
  }

  _showError(error) {
    this.state.message = { kind: "error", text: (error && error.message) || String(error) };
  }

  // Moving around the panel clears a message, except one that still asks
  // for a restart.
  _clearMessage() {
    if (this.state.message && !this.state.message.restart) {
      this.state.message = null;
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
      this._done("Repository information is up to date.");
    } catch (error) {
      this._showError(error);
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
    const openedFrom = this.state.selected;
    this.state.confirm = {
      confirmation,
      run: () =>
        this._work(integration.id, integration.installed ? "Updating…" : "Installing…", async () => {
          const result = await api.install(this._hass, integration.id, ref, confirmation.overwrite, confirmation.takeOver);
          await this._reload(integration.id);
          if (open && this.state.selected === openedFrom) {
            // Installed from another source: its details are now the integration's.
            await this._go({ tab: this.state.tab, integration: integration.id }, { replace: true });
          }
          this._done(`${integration.name} ${version} is installed from ${integration.instance}. ${changeNote(result)}`, needsRestart(result));
        }),
    };
    this._render();
  }

  _askToUpdateBlueprint(blueprint) {
    this.state.confirm = {
      confirmation: blueprintConfirmation(blueprint),
      run: () =>
        this._work(blueprint.key, "Updating…", async () => {
          this._setBlueprints(await api.updateBlueprint(this._hass, blueprint.key));
          this._done(`The blueprint ${blueprint.name} is updated to ${blueprint.available_version}.`);
        }),
    };
    this._render();
  }

  _askToInstallBlueprint(blueprint) {
    this.state.confirm = {
      confirmation: newBlueprintConfirmation(blueprint),
      run: () =>
        this._work(blueprint.source_url, "Installing…", async () => {
          const result = await api.installBlueprint(this._hass, blueprint.source_url);
          this._setBlueprints(result);
          // Its details become the installed blueprint's; the list stays the list.
          if (this.state.selectedBlueprint === blueprint.source_url) {
            await this._go({ tab: "blueprints", blueprint: result.key }, { replace: true });
          }
          this._done(`The blueprint ${blueprint.name} is installed. Create an automation or script from it under Settings > Automations & scenes > Blueprints.`);
        }),
    };
    this._render();
  }

  _askToTakeOver(integration) {
    const version = integration.available_version;
    const confirmation = takeOverConfirmation(integration, version);
    this.state.confirm = {
      confirmation,
      run: () =>
        this._work(integration.id, "Installing…", async () => {
          await api.install(this._hass, integration.id, null, true, true);
          await this._reload(integration.id);
          this._done(`Gitea Marketplace now manages ${integration.name} (${version}). ${RESTART_NOTE}`, { restart: true });
        }),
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
        this._work(item.id, "Rolling back…", async () => {
          const result = await api.rollback(this._hass, item.domain);
          await this._reload(item.id);
          this._done(`${item.name} is back on ${item.previous_version}. ${changeNote(result)}`, needsRestart(result));
        }),
    };
    this._render();
  }

  _askToRestart() {
    this.state.confirm = { confirmation: restartConfirmation(), run: () => this._restart() };
    this._render();
  }

  // Home Assistant answers before its integrations are set up: wait until
  // it says it is running (or five minutes, then try anyway).
  async _homeAssistantRunning() {
    for (let attempt = 0; attempt < 150 && this.isConnected; attempt += 1) {
      try {
        const config = await this._hass.callWS({ type: "get_config" });
        if (config.state === "RUNNING") {
          return;
        }
      } catch (error) {
        // Not answering yet.
      }
      await new Promise((resolve) => setTimeout(resolve, 2000));
    }
  }

  /** Restart Home Assistant, and read the lists again once it is back. */
  async _restart() {
    const connection = this._hass.connection;
    const back = async () => {
      connection.removeEventListener("ready", back);
      await this._homeAssistantRunning();
      this.state.message = null;
      await this._load();
      await this._applyView(viewFromQuery(window.location.search));
    };
    connection.addEventListener("ready", back);
    this.state.message = { kind: "info", text: "Home Assistant is restarting…" };
    this._render();
    try {
      await this._hass.callService("homeassistant", "restart");
    } catch (error) {
      // The connection going away is the restart; anything else (an
      // invalid configuration, say) means that there is none.
      if (error !== CONNECTION_LOST && !(error && error.code === CONNECTION_LOST)) {
        connection.removeEventListener("ready", back);
        this._showError(error);
        this._render();
      }
    }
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
        this._work(integration.id, "Removing…", async () => {
          const result = await api.uninstall(this._hass, integration.domain);
          // Its details are gone: back to the list, in place of the details' history entry.
          if (this.state.selected === integration.id) {
            await this._go({ tab: this.state.tab }, { replace: true });
          }
          await this._reload();
          const restart = needsRestart(result);
          this._done(`${integration.name} is removed. ${restart.restart ? RESTART_NOTE : ""}`, restart);
        }),
    };
    this._render();
  }

  // The lists again after a change to changedId, and the details shown now
  // (the person may have opened others meanwhile).
  async _reload(changedId = null) {
    const list = await api.listIntegrations(this._hass);
    this.state.integrations = list.integrations;
    const selected = this.state.selected;
    this.state.details = selected && this.state.details[selected] ? { [selected]: this.state.details[selected] } : {};
    if (selected) {
      await this._loadDetails(selected);
    }
    // An install may have brought an icon onto the disk.
    if (changedId) {
      delete this.state.icons[changedId];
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
    if (!replace) {
      // A page that was just opened starts at its top.
      scrollerOf(this).scrollTop = 0;
    }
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
    this._scrollPositions.set(queryFromView(this._view()), scrollerOf(this).scrollTop);
    if (this.state.tab !== view.tab) {
      this._clearMessage();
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

  _onKeyDown(event) {
    if (!this.state.confirm) {
      return;
    }
    if (event.key === "Escape") {
      event.stopPropagation();
      this._closeDialog();
    } else if (event.key === "Tab") {
      wrapFocus(event, this.shadowRoot.querySelector(".dialog"), this.shadowRoot.activeElement);
    }
  }

  _closeDialog() {
    this.state.confirm = null;
    this._render();
  }

  async _onClick(event) {
    if (event.target.classList.contains("dialog-backdrop")) {
      if (this._pressedBackdrop) {
        this._closeDialog();
      }
      return;
    }
    let target = event.target.closest("[data-action]");
    if (!target) {
      // Anywhere on a row opens its details, as its Details button does
      // (which is not there while the row shows a running change).
      const row = event.target.closest(".row[data-open]");
      target = row && row.querySelector(`[data-action="${row.dataset.open}"]`);
    }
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
        // It can be another source than the one shown (the one with the
        // newest version), whose details aren't loaded yet.
        this._askToTakeOver(this.state.details[id] || (await this._loadDetails(id)));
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
      case "readme-anchor": {
        // A link to one of the README's own headings.
        event.preventDefault();
        const heading = this.shadowRoot.getElementById(target.dataset.anchor);
        if (heading) {
          heading.scrollIntoView({ behavior: "smooth", block: "start" });
        }
        break;
      }
      case "reload-readme":
        await this._readme.load();
        break;
      case "reload":
        await this._load();
        await this._applyView(viewFromQuery(window.location.search));
        break;
      case "restart":
        this._askToRestart();
        break;
      case "dismiss":
        this.state.message = null;
        this._renderMessage();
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
        this._closeDialog();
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
    const { working, factsOpen } = this.state;
    if (this.state.selected && this.state.details[this.state.selected]) {
      const details = this.state.details[this.state.selected];
      return integrationDetails(details, iconForDetails(this.state.icons, details), this.state.pickedRefs[details.id], {
        working,
        factsOpen,
        readmeOpen: this.state.readmeOpen === details.id,
      });
    }
    const blueprint = this.state.selectedBlueprint
      && this.state.blueprints.find((item) => item.key === this.state.selectedBlueprint);
    if (blueprint) {
      return blueprintDetails(blueprint, { working, factsOpen });
    }
    const available = this.state.selectedBlueprint
      && this.state.availableBlueprints.find((item) => item.source_url === this.state.selectedBlueprint);
    if (available) {
      return availableDetails(available, { working, factsOpen });
    }
    return this.state.tab === "blueprints" ? blueprintsView(this.state) : integrationsView(this.state);
  }

  // The updates each tab counts.
  _updates() {
    const updates = { blueprints: blueprintsWithUpdates(this.state.blueprints).length };
    for (const [tab] of TABS) {
      const kind = kindOfTab(tab);
      if (kind) {
        // Updates of what the Home Assistant Marketplace manages count
        // too: every update in one place, even those installed there.
        const items = ofKind(this.state.integrations, kind);
        updates[tab] = integrationsWithUpdates(items).length + haMarketplaceUpdates(items).length;
      }
    }
    return updates;
  }

  _render() {
    // Redrawing replaces the elements: keep the keyboard focus (and the
    // cursor in the search field) where it was.
    const focused = this.shadowRoot.activeElement;
    const inDialog = Boolean(focused && focused.closest("#dialog"));
    const focusedElement = inDialog ? null : focusSelector(focused);
    const caret = focused && focused.type === "search" ? focused.selectionStart : null;

    // Each tab counts its own updates.
    const updates = this._updates();
    this.shadowRoot.querySelector("nav.tabs").innerHTML = TABS.map(([tab, label, shortLabel]) => {
      const count = updates[tab] > 0 ? ` <span class="count" title="Updates">${updates[tab]}</span>` : "";
      const active = tab === this.state.tab ? " active" : "";
      const name = shortLabel
        ? `<span class="wide">${escapeHtml(label)}</span><span class="short">${escapeHtml(shortLabel)}</span>`
        : escapeHtml(label);
      return `<button type="button" class="tab${active}" data-action="tab" data-tab="${tab}">${name}${count}</button>`;
    }).join("");

    this._renderMessage();
    const main = this.shadowRoot.querySelector("main");
    main.className = this.state.busy ? "busy" : "";
    main.innerHTML = this._content();
    this._placeReadme();
    if (this.state.working) {
      for (const action of CHANGE_ACTIONS) {
        for (const button of this.shadowRoot.querySelectorAll(`[data-action="${action}"]`)) {
          button.disabled = true;
        }
      }
    }
    this._focus(focusedElement, caret);
    this._renderDialog(focusedElement);
  }

  /**
   * Put the README in its section when that is unfolded, reading it the
   * first time (and again once another version is on offer). The last one
   * shown is kept, so a redraw or going back doesn't read it again.
   */
  _placeReadme() {
    const section = this.shadowRoot.querySelector("[data-readme]");
    if (!section || this.state.readmeOpen !== section.dataset.readme) {
      return;
    }
    const { readme: id, version } = section.dataset;
    const isNew = !this._readme || !this._readme.isOf(id, version);
    if (isNew) {
      this._readme = new ReadmeText(() => this._hass, id, version);
    }
    section.querySelector(".readme-body").replaceChildren(this._readme.element);
    if (isNew) {
      this._readme.load();
    }
  }

  _focus(selector, caret = null) {
    const element = selector && this.shadowRoot.querySelector(selector);
    if (!element) {
      return;
    }
    element.focus({ preventScroll: true });
    if (caret !== null) {
      element.setSelectionRange(caret, caret);
    }
  }

  _renderMessage() {
    const { message } = this.state;
    this.shadowRoot.getElementById("message").innerHTML = message
      ? `<div class="message ${escapeHtml(message.kind)}">
          <span class="message-text">${escapeHtml(message.text)}</span>
          ${message.restart ? actionButton("restart", "Restart", {}, "primary") : ""}
          <button type="button" class="dismiss" data-action="dismiss" aria-label="Dismiss">×</button>
        </div>`
      : "";
  }

  // Drawn only when it opens or closes, so a redraw of the panel behind it
  // doesn't take the focus out of it. Opening moves the focus into the
  // dialog (not onto a button, so a held Enter confirms nothing); closing
  // gives it back to the button that opened it.
  _renderDialog(focusedElement) {
    const { confirm } = this.state;
    if (confirm === this._shownConfirm) {
      return;
    }
    if (confirm && !this._shownConfirm) {
      this._openedBy = focusedElement;
    }
    this._shownConfirm = confirm;
    this.shadowRoot.getElementById("dialog").innerHTML = confirmDialog(confirm && confirm.confirmation);
    if (confirm) {
      this.shadowRoot.querySelector(".dialog").focus();
    } else {
      this._focus(this._openedBy);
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
