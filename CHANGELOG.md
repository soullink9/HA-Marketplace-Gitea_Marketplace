# Changelog

Every release of Gitea Marketplace, newest first. Versions are release dates (`2026.11.29`, and `2026.11.29.2` for a second release that day); releases before 2026.11.29 used `0.x.y` numbers.

## 2026.12.23

- **The Blueprints tab shows every blueprint in your repositories that isn't installed.** Until now **Not installed** only listed the neighbours of a blueprint you had already installed; a repository you had nothing from was never looked at. Now every repository of your Gitea servers and GitHub accounts is searched, private ones too, and each blueprint found has an **Install** button. A repository mirrored from Gitea to GitHub shows its blueprints once, and not at all once they are installed. See [Blueprints that are not installed yet](docs/Usage.md#blueprints-that-are-not-installed-yet).
- A Gitea server or GitHub account you add shows its blueprints right away instead of after the next check, and they go when you remove it.
- **Fixed:** with two accounts on the same server, a blueprint in a private repository was read with the first account's token, even when only the second one can read it.

### Repository

- `blueprints.py`: `async_discover` searches `SearchedRepository` objects, from the coordinators' `async_listed_repositories` and from the followed links; `without_copies` merges mirrors by content or by owner, repository and path. Repositories without blueprints are remembered with their `updated_at`/`pushed_at` and not listed again until that changes.
- `coordinator.py`: `_async_update_data` is split into listing (`_async_repositories_to_scan`) and scanning (`_async_scan_repositories`), and keeps the list in `listed_repositories`.
- New limit: at most 100 folders per repository are searched for blueprints. Files and folders starting with a dot are skipped.

## 2026.12.21.7

- **The top of the details page is no longer squished.** On a tablet, an unfolded phone or a narrow window, Update, Roll back and Remove took more than half the width and pressed the description into a narrow column. The text now keeps a readable width, and buttons that don't fit next to it go below it. The details of blueprints change the same way.

### Repository

- `lib/styles.js`: `.hero .title` has a preferred width instead of taking what the buttons leave, which also replaces the phone rule for `.hero .actions`.

## 2026.12.21.6

- **The details page shows the repository's README.** Unfold **README** below the releases to read what an integration, card or theme does and how to set it up, before installing it. It is read only when you open it, at the version on offer, so the details open as fast as before. Screenshots and logos stored in the repository show in place, also from a private repository: Home Assistant fetches them, not your browser. Images from other sites, such as badges, are links, so opening a README tells no other site about you. See [README](docs/Usage.md#readme).
- **Fixed:** an image inside a link in release notes (a badge, usually) showed as raw Markdown. It now shows its description, as a link.

### Repository

- New `readme.py` and the WebSocket commands `gitea_marketplace/readme` and `gitea_marketplace/readme/image`; `GiteaClient.files_url` (and GitHub's) gives the web address relative links are completed with. Images are recognised by their content (PNG, JPEG, GIF, WebP, SVG; at most 5 MB) and only read from the item's own repository.
- Panel: `lib/readme.js` (links, images, heading ids), `lib/readme-html.js` (the HTML allowed in a README) and `components/readme.js`. `lib/markdown.js` takes a `readme` object for the rules that differ from release notes. The search for the end of a link or emphasis stops after 2,000 characters.

## 2026.12.21.5

- **Check for updates no longer waits long for a server that doesn't answer.** Pressing the button used to give a silent server three tries of 30 seconds, about a minute and a half before the check could end. It now gets 10 seconds, and after two requests in a row without an answer the rest of that server is skipped. Its integrations keep their last known state, and the other servers are not affected. The scheduled check is as patient as before.
- **Checks ask your servers for much less.** The tags and the default branch of a repository are only read when its releases don't already say which version is on offer, so most repositories take one request per check instead of three. The tags for the **Version** drop-down are read when you open the details.
- **Fixed:** when a server stopped halfway through an answer, that server's whole check failed. Now only the repository being read is skipped.

### Repository

- `check.py`: `ManualCheck.unanswered` with `is_silent`, `got_answer` and `got_no_answer` (`UNANSWERED_LIMIT`). `GiteaClient._request` uses `SILENT_SERVER_SECONDS` as the connect and read timeout in a manual check and doesn't repeat a timed-out request; `_get_validated` turns a broken-off body into `GiteaConnectionError`. `blueprints.py`: `fetch_timeout`.
- `RepositoryScanner._choose_ref` reads tags and branches itself, when needed. `Repository.tags` is `None` until `GiteaMarketplaceCoordinator.async_load_tags` reads them (details, installing a chosen ref); diagnostics show `null` then. The unused `Repository.default_branch_commit` is gone.

## 2026.12.21.4

- **Integrations the Home Assistant Marketplace manages are checked in every repository they are in.** The Home Assistant Marketplace only checks GitHub. The panel now also compares the releases on each Gitea server and GitHub account you added, and says where the newest one is: **1.8.0 on git.home.lan**. So a release that has not been pushed to GitHub yet shows, moves to the top of its section and counts for the tab. When the Home Assistant Marketplace has nothing to install yet, the row has a **See update** button instead of **Open to update**, and the details explain why and offer to take control, which installs that version. See [Newer in one of its repositories](docs/Usage.md#newer-in-one-of-its-repositories).

### Repository

- WebSocket rows and details carry `ha_marketplace_newer_source` (`id`, `instance`, `repository`, `version`, `same_repository`, or null), worked out across the merged sources by `_ha_marketplace_newer_source`; `_sources` became `_across_sources`.
- `ha_marketplace.py`: new `is_newer_than_ha_marketplace()`; `HaMarketplaceEntry` gained `from_branch` and `manifest_version` (read from disk when the installed version can't be compared). `version.py`: `is_version`. `const.py`: `GITHUB_INSTANCE`.
- Panel: `haMarketplaceUpdate` moved to `lib/filter.js` and covers both kinds of update; new `updatesInHaMarketplace` (`integration-list.js`). `take-control` loads the details of the source it installs from.

## 2026.12.21.3

- **Dashboard cards and themes show their own icon.** Put an `icon.png` in the root of a card's or theme's repository, or a `brand/icon.png`, and it shows in the panel and as the update's picture in **Settings → Updates**, the way integrations and blueprints already do. Cards and themes that are already installed get it too, without an update. Without an icon nothing changes. See [Icons](docs/Usage.md#icons).

### Repository

- `icons.py`: `IconCache.async_icon(location)` covers every kind; `async_repository_png` reads the places in `repository_icon_paths` and keeps the result per version (it was per ref, so a branch install never saw a new icon until a restart). `PictureView` also serves `/api/gitea_marketplace/picture/card/<folder>.png` and `/theme/<folder>.png`, only for installed ones, with Gitea Marketplace's own icon as the fallback.
- The update entities of cards and themes always have an `entity_picture`, with the version on offer in its path.
- The panel asks for the icons of cards and themes too.

## 2026.12.21.2

- **An update shows where it happens.** Installing, updating, rolling back or removing no longer dims the whole panel: the item itself says **Updating…**, and you can keep looking around meanwhile. The result shows under the tabs and stays in view when you scroll, with a **Restart** button when Home Assistant needs one (it asks first, and the lists are read again once Home Assistant is back).
- **The panel fits a phone.** All four tabs are visible with their counts, the version on offer has its own line instead of being cut off, and an arrow takes the place of the Details button.
- **Details start with what matters:** the versions, the server, the Home Assistant version it needs, downloads, and links to the documentation and the repository. The domain, file paths and the rest are under **Technical details** at the end. Blueprints too.
- **Click anywhere on a row** to open its details. They open at the top of the page, and Back returns to where you were in the list.
- **Grey rows while loading** instead of "No integrations found yet". When the lists can't be read, the panel says so and offers **Try again**.
- **Dialogs work with the keyboard:** Esc or a click outside closes them, and Tab stays inside.
- The README shows what the panel looks like. See [Usage](docs/Usage.md#the-gitea-marketplace-panel).

### Repository

- Panel state: `working` (`{ key, label }`, set by `_work`, one change at a time; `CHANGE_ACTIONS` are disabled meanwhile), `loading`, `loadFailed`, `factsOpen`. `busy` (`_run`) is only for opening details now. `_done` takes `{ restart }`; `_restart` calls `homeassistant.restart` and loads again once `get_config` says `RUNNING`.
- New `lib/dom.js` (`focusSelector`, `wrapFocus`, `scrollerOf`): a redraw keeps the keyboard focus. `html.js`: `workingLabel`, `factsCard`. `integration-list.js`: `rowLabel`, `loadingRows`, `isWorkingOn`; rows carry `data-open`. `kinds.js`: `shortLabel`.
- New `tests/frontend/polish.test.mjs`. Screenshots in `docs/images/panel-*.png`, made with sample data.

## 2026.12.21

- **Updates waiting in the Home Assistant Marketplace show in the panel.** When the Home Assistant Marketplace has an update for an integration it manages, its row says which version is available, moves to the top of **Managed by the Home Assistant Marketplace**, and has an **Open to update** button that opens the integration's page in the Home Assistant Marketplace. The tab counts it with the other updates. Its details say which version is waiting and offer **Open in the Home Assistant Marketplace** or **Take control in Gitea Marketplace…** to install the version on offer here instead. The update is read from the Home Assistant Marketplace's own update entity (what Settings → Updates shows), or from its `.storage/marketplace.repositories` without one; nothing is fetched for it. See [Updates waiting in the Home Assistant Marketplace](docs/Usage.md#updates-waiting-in-the-home-assistant-marketplace).

### Repository

- `ha_marketplace.py`: `HaMarketplaceEntry` gained `repository_id`, `latest_version` (`last_version`, or `last_commit` for a branch install) and `url` (`/marketplace/repository/<id>`); new `ha_marketplace_update()` reads the update entity (platform `marketplace`, unique id = repository id) through the entity registry, and falls back to the storage file when it has no `on`/`off` state.
- WebSocket rows carry `ha_marketplace_update_available`, `ha_marketplace_latest_version` and `ha_marketplace_url`.
- Panel: `haMarketplaceUpdate`, `haMarketplaceButton` (`integration-list.js`), `haMarketplaceUpdates` (`lib/filter.js`, counted in the tab), `haMarketplacePath` (`lib/route.js`: only `/marketplace` pages are opened, through `location-changed` like Home Assistant's own links). New `tests/frontend/ha-marketplace-updates.test.mjs`; more cases in `tests/test_ha_marketplace.py`.

## 2026.12.20.2

- **The 2026.12.20 release is built now.** Its tests failed in the workflows before anything was released, because a new version of a Bluetooth library that Home Assistant's test framework uses (habluetooth 10) broke every test. The integration itself was not affected. This release is 2026.12.20 as it was, with the test setup fixed; install this one.

### Repository

- `scripts/install-tools.sh` installs `requirements_test.txt` a second time within the installed Home Assistant's `package_constraints.txt`, so test dependencies stay at the versions Home Assistant was released with. CONTRIBUTING.md and docs/Development.md say the same for running the tests by hand.

## 2026.12.20

- **Dashboard cards.** A repository with a `hacs.json` and a card's JavaScript module (in its root, in `dist/`, or attached to the release as the file or a ZIP) is offered under a new **Dashboard cards** tab. Installing it copies the card to `www/gitea_marketplace/<repository>/`, which Home Assistant serves at `/gitea_marketplace_files/`, and adds it as a dashboard resource, so it works without a restart: reload the dashboard and add the card. Updates change the version in the resource so browsers load the new file, and removing the card removes the resource. With resources kept in YAML, the card's details show the lines to add instead. See [Dashboard cards](docs/Usage.md#dashboard-cards).
- **Themes.** A repository with a `hacs.json` and YAML files in `themes/` is offered under a new **Themes** tab. Installing it checks every file the way Home Assistant reads it (valid YAML, no `!include` or `!secret`, valid theme settings), copies it to `themes/<name>/` and reloads the themes, no restart needed. When `configuration.yaml` doesn't include the themes folder, the theme's details say so, with the lines to add. See [Themes](docs/Usage.md#themes).
- **Roll back.** After an update, the details of an integration, card or theme have **Roll back to <version>**: it puts the version from before the update back from the copy kept then, without a download, and keeps the newer one in its place so you can go forward again the same way. See [Backups and rollback](docs/Usage.md#backups-and-rollback).
- **Full backup before an update.** The update dialog's **Back up** switch now works for Gitea Marketplace's update entities, blueprints included: Home Assistant makes a full backup with your automatic backup settings first, and the update starts once it is done. Without the Backup integration the update stops with a message rather than going ahead without one. See [Privacy](docs/Privacy.md) for where such a backup goes.
- **Corrected:** Troubleshooting still said only Gitea was supported; GitHub has been a source since 2026.12.14.

### Repository

- Cards and themes are an `Integration` with `kind` (`card`, `theme`) and the key `card:<folder>` / `theme:<folder>` in place of a domain (`models.item_key`, `split_item_key`), so install records, ids, update entities and the panel are shared. `RepositoryScanner._find_theme` / `_find_card` (only with a `hacs.json`, only without an integration); `Release.assets` holds attachment names.
- `installer.py`: `_async_stage_card` (attachment, ZIP attachment or source archive), `_extract_theme` (yaml.safe_load plus the frontend's `CONFIG_SCHEMA`), `async_rollback`, `NothingToRollBackError`; `_swap_in` returns the backup. `InstallRecord` gained `kind`, `filename`, `themes` and `previous_version` / `previous_ref` / `previous_ref_type` / `previous_commit` / `backup` (older records load unchanged).
- New `dashboard.py`: serves `www/gitea_marketplace` at `/gitea_marketplace_files`, sets and removes the dashboard resource (storage mode only), reloads themes and checks they loaded.
- Update entities: `UpdateEntityFeature.BACKUP` (`GiteaMarketplace.async_create_backup` calls `backup.create_automatic`), `update.card_<folder>` / `update.theme_<folder>`, attribute `kind`. The Integrations sensor counts integrations only; the Updates sensor counts all three.
- WebSocket: rows carry `kind`, `folder`, `restart_required`, `previous_version`, and `resource_url` / `resource_listed` or `themes` / `themes_loaded`; new `gitea_marketplace/rollback`; install and uninstall answer `restart_required` by kind.
- Panel: new `lib/kinds.js`; **Dashboard cards** and **Themes** tabs (`?tab=cards`, `?tab=themes`) share the Integrations view; **Roll back to …** on the details; setup notices for cards and themes; confirmations and messages by kind. New `tests/test_cards_themes.py`, `tests/test_cards_themes_panel.py`, `tests/frontend/kinds.test.mjs`.

## 2026.12.19.3

- **Check for updates is quicker.** The blueprint folders of the repositories you follow are now read a few files at a time instead of one after another, and each blueprint's source and icon are fetched together.
- **Unchanged answers cost almost nothing.** Answers a server marks with an `ETag` or `Last-Modified` are kept in memory, and the next check asks "changed since?". An unchanged answer is then a 304 with no body, which on GitHub also leaves your rate limit alone (with a token). Kept only in memory, at most 16 MB per server; see [Privacy](docs/Privacy.md).
- **Progress on the button.** While a check runs, the button shows how far it got, for example **Checking for updates… 12 of 40**. The panel asks every few seconds and only redraws when something changed, so an open drop-down or your scroll position is not reset.
- **No waiting out rate limits from the panel.** When a server or GitHub rate-limits during a check you started, that source is skipped at once (it used to wait up to a minute per request, three times), and its last known state stays. The scheduled check still waits and retries.

### Repository

- New `check.py`: `ManualCheck` (progress, rate-limited clients) in the context variable `CURRENT_CHECK`, set by `GiteaMarketplace._async_check_for_updates`; `add_work` / `work_done` in the coordinator scans, blueprint fetches and discovery. `gitea_marketplace/refresh` answers `progress: {done, total}` and waits 3 s (was 15).
- `GiteaClient._get_validated`: conditional GETs with an in-memory LRU (`VALIDATED_CACHE_MAX_BYTES` 16 MB, answers up to 1 MB); `_get_json`, `_get_paged` and `get_file` (Gitea and GitHub) use it. `_request` takes `conditions` and fails fast on a rate limit during a manual check.
- `BlueprintCoordinator.async_discover` searches repositories and reads files in parallel (`PARALLEL_FETCHES`). Panel: `checkLabel`, `_updateCheckButton`. New tests in `test_api.py`, `test_github.py`, `test_websocket.py`, `frontend/integrations.test.mjs`.

## 2026.12.19.2

- **Check for updates no longer locks the panel.** Pressing **Check for updates** dimmed the whole panel and blocked every click until every server, repository and blueprint had been read again, which can take minutes. It looked hung, although the check was working in the background. Now only the button changes, to **Checking for updates…**, while the rest of the panel stays usable, and the lists fill in as results arrive. The servers and the blueprints are read at the same time, so the check is also quicker, and it finishes even if you leave the panel. See [Usage](docs/Usage.md#the-gitea-marketplace-panel).

### Repository

- WebSocket `gitea_marketplace/refresh` waits at most `CHECK_FOR_UPDATES_WAIT_SECONDS` (15) and answers `done: false` while the check still runs; `follow_up: true` asks about that check without starting another. The check is a background task in `GiteaMarketplace.async_check_for_updates` (one at a time; pressing again joins it). Panel: `_checkForUpdates` with `state.checking` instead of the busy lock; `actionButton` takes `disabled`. New tests in `test_websocket.py` and `frontend/integrations.test.mjs`.

## 2026.12.19

- **One release at a time.** An integration's details no longer list every release. **Releases** shows the release on offer (the newest, or the newest stable one when pre-releases are off) with its notes, and a **Version** drop-down shows any other release, tag or the default branch instead, with **Install this version**. The separate **Install a specific version** picker is gone: the drop-down does both. See [Usage](docs/Usage.md#the-gitea-marketplace-panel).
- **Release notes are formatted.** Release notes and blueprint descriptions are rendered as Markdown, as on Gitea and GitHub (headings, lists, task lists, bold, italic, code, quotes, tables, links, and line breaks kept), instead of raw text. Raw HTML is still shown as text, only http and https links are made, and images become links rather than being loaded. See [Release notes](docs/Usage.md#the-gitea-marketplace-panel) and [Privacy](docs/Privacy.md).

### Repository

- Panel: new `lib/markdown.js` (`renderMarkdown`, no packages); `components/release-list.js` renders the picked version (`releaseList(details, pickedRef)`, `defaultRef`, `installableRefs` moved here); the panel keeps `pickedRefs` per integration and redraws on the `release` drop-down; the `install-selected` form and its submit handler are removed; Markdown styles in `lib/styles.js`. New `frontend/markdown.test.mjs`, updated release-list, details and download tests.

## 2026.12.14.9

- **The icon stays when you switch sources.** Showing another source of a merged integration (GitHub instead of Gitea, say) lost the icon: the panel had only loaded icons for the rows of the list. It now loads the icon of the source shown, and when that repository has none, shows the icon of another source of the same integration.

### Repository

- Panel: `iconForDetails` in `components/icon.js`; `_loadIcons` takes extra ids (the details' sources) and adds them to the queue still waiting instead of replacing it. New test in `frontend/integrations.test.mjs`.

## 2026.12.14.8

- **See each source of a merged integration.** Clicking a repository under **Sources** now shows that repository's details below it (status, versions, releases and their notes, download counts), so a changelog that differs between your Gitea and its GitHub mirror can be read. The one shown is marked **Shown below**. A source viewed while another one is installed says "Installed from another source" (it said "Not managed").

### Repository

- Panel: source rows in `sourcesCard` are buttons (`view-source` action, which replaces the details' history entry); `statusText` and `badges` in `components/status.js` handle `managed_from`. New tests in `frontend/integrations.test.mjs`.

## 2026.12.14.7

- **Download counts.** An integration's details show **Downloads**: the downloads of the release on offer and the total across all releases, as Gitea or GitHub count them. Each release shows its own count, and each repository under **Sources** its total. Only release attachments are counted by the servers (not source archives), so releases without attachments show "Not counted". The numbers come with the release list Gitea Marketplace already reads; nothing new is sent anywhere. See [Download counts](docs/Usage.md#the-gitea-marketplace-panel).

### Repository

- `repository.py`: `release_downloads` (sum of the attachments' `download_count`) fills the new `Release.downloads`; `download_totals` gives the latest and total. The `integrations` and `integration` WebSocket results carry `downloads_latest` and `downloads_total` (also per source). Panel: `downloadsText` in `lib/html.js`, `downloadsFact` in `components/integration-details.js`, counts in the release list. Tests in `test_sources.py` and `frontend/integrations.test.mjs`.

## 2026.12.14.6

- **No more duplicate integrations with Gitea and GitHub both set up.** An integration found in two repositories (for example a Gitea repository and its push mirror on GitHub) is now one row instead of two. Its details have a **Sources** section: before installing, pick the repository with **Install from here**; once installed, it shows which one it came from (the row says the server too, as in "Gitea Marketplace · git.home.lan") and offers **Switch to this source** for the other. See [The same integration in several repositories](docs/Usage.md#what-is-offered).

### Repository

- `websocket.py`: `_merge_sources` folds the rows of one domain into one, with a `sources` list (also in the `integration` details); `_primary` picks the row shown (the installed source, else the newest version, else Gitea before GitHub). Panel: `sourcesCard` in `components/integration-details.js`, the `install-source` action, `managedBy` names the server. New tests in `test_sources.py` and `frontend/integrations.test.mjs`.

## 2026.12.14.5

- **Install more blueprints from the repositories you already follow.** The Blueprints tab now has **Installed** and **Not installed**, each by kind. Under **Not installed** are the other blueprints found next to every followed one (in its top folder and two folders below, at the same branch or tag), on a Gitea server or GitHub account set up here, private repositories included, or in a public GitHub repository. **Install** asks first, then saves the blueprint as an import from its link would, and it is followed for updates from then on; no restart is needed. Its **Details** show what it is, where it comes from and where it will be saved. See [More blueprints from the same repositories](docs/Usage.md#more-blueprints-from-the-same-repositories).
- Public GitHub repositories are listed through GitHub's API without a token (60 requests an hour); see [Privacy](docs/Privacy.md).

### Repository

- `blueprints.py`: `BlueprintCoordinator.async_discover` (with `AvailableBlueprint`, `RepositoryFile`, a per-file cache by blob sha, at most 200 files of 256 KB each) runs after each check; `async_install_new` saves one. `GitHubClient` works without a token. New WebSocket command `gitea_marketplace/blueprint/install`; `gitea_marketplace/blueprints` also sends `available`.
- Panel: `availableRow`, `availableDetails` in `views/blueprints.js`, `newBlueprintConfirmation` in `lib/confirm.js`, `installBlueprint` in `lib/api.js`. New tests in `test_blueprint_discovery.py` and `frontend/blueprints.test.mjs`; the fake Gitea lists files with their path and sha, as Gitea does.

## 2026.12.14.4

- **Blueprint icons load whole.** Icons read from a public GitHub link could show only their top part: the download stopped after the first piece that arrived. They are now read to the end.
- **Where a blueprint comes from.** Each blueprint row says its kind, owner and site, as in "Script blueprint · soullink9 · Gitea" or "Automation blueprint · Home Assistant Core · GitHub", instead of "Gitea Marketplace". The details page shows it too, and search finds blueprints by it.
- **Blueprints by kind.** The Blueprints tab has a section each for automation, script and template blueprints, those with an update first.
- **The Back button works in the panel.** Tabs and details pages are now browser history entries, so Back returns to the list instead of leaving the panel, Forward works too, and a reload or bookmark opens the same view. The details' own **← Back** does the same.

### Repository

- `blueprints.py`: `read_at_most` reads a response chunk by chunk (it used `content.read(n)`, which returns only what has arrived so far); `describe_source` and `BlueprintCoordinator.source_of` name a source's owner and site; the `blueprints` WebSocket command sends `source_owner` and `source_site`.
- Panel: new `lib/route.js` (the view in the address bar's query) and `_go`/`_applyView` in `gitea-marketplace.js`; `views/blueprints.js` groups by kind. New tests in `test_blueprints.py`, `frontend/blueprints.test.mjs` and `frontend/route.test.mjs`.

## 2026.12.14.3

- **Blueprint icons.** A blueprint shows its own icon in the panel's Blueprints tab and in **Settings → Updates** when a PNG sits next to its file at the source: `<blueprint file name>.png` (as `motion_light.png` beside `motion_light.yaml`) or `icon.png` in the same folder. It is read like the blueprint itself, with the token of a Gitea server or GitHub account set up here (private repositories work) or from a public GitHub link. PNG only, at most 512 KB; without one the generic picture stays. [Blueprint icons](docs/Usage.md#blueprint-icons) shows the repository layout.

### Repository

- `blueprints.py` reads the icon with each check (`blueprint_icon_paths`, `async_fetch_icon`) and keeps it on `TrackedBlueprint.icon`; the `blueprints` WebSocket command sends it as a data: URL; `PictureView` serves it for the update entity at `/api/gitea_marketplace/picture/blueprint.png?blueprint=<key>&v=<icon hash>`. New tests in `test_blueprints.py` and `frontend/blueprints.test.mjs`.

## 2026.12.14.2

- **The panel loads after an update.** After updating to 2026.12.14 the panel could stay blank, with "The requested module '../lib/filter.js' does not provide an export named 'integrationSections'" in the log: the browser loaded the new panel but kept its cached copies of the other panel files from the old version. Every panel file is now served under a path with the version in it, so an update always loads all of them fresh. If the panel is blank on 2026.12.14, update to this release (or reload the page once with the browser's cache cleared).

### Repository

- `panel.py` serves `frontend/` at `/gitea_marketplace_static/<version>/` (with cache headers, which are now safe) instead of a fixed path with `?v=<version>` on the entry module only; `tests/test_websocket.py` checks it.

## 2026.12.14

Gitea Marketplace now needs **Home Assistant 2026.12** or newer, works with **private GitHub repositories**, and has a cleaner panel.

- **GitHub as a source.** Add the integration again and pick **GitHub** to connect a GitHub account with a read-only access token. Integrations in its repositories, private ones too, are discovered, installed and updated exactly like those on a Gitea server, and blueprints linked to its repositories are checked and updated with its token. [Settings](docs/Settings.md#connecting-github) explains the token; [Privacy](docs/Privacy.md) lists the new requests. Setup now starts by asking **A Gitea server** or **GitHub**.
- **A cleaner panel.** The Integrations tab is a compact list (icon, name, what manages it, **Details**) in three sections: **Installed** (those with an update first, with their **Update** button), **Available**, and **Managed by the Home Assistant Marketplace** at the bottom. Description, versions, releases, Install and Remove are on the details page.
- **A Blueprints tab** lists every blueprint Gitea Marketplace follows, those with an update first, with **Update** and **Details** (file, versions, source and what's new).
- **No more Updates and Settings tabs.** Updates are at the top of each tab, and each tab counts its own. Settings live only under **Settings → Devices & services → Gitea Marketplace → Configure**, where they already were; saving there reloads the entry and syncs it at once.
- **Restart from the repair.** The "Restart required" repair after an install, update or removal now has a **Restart** button, as the Home Assistant Marketplace's own repair does, instead of only Ignore.

### Repository

- Minimum Home Assistant 2026.11.0 → 2026.12.0 (`hacs.json`, README, Installation, CONTRIBUTING); Home Assistant 2026.12.2 is current. Checked and already current: `actions/setup-python` v7.1.0, `home-assistant/actions/hassfest` 2026.11.0 (its newest tag), `hacs/action` at `1ebf01c`, ruff 0.17.7 and mypy 2.4.1. `pytest-homeassistant-custom-component` stays at 0.13.375 (Home Assistant 2026.10.4), still its newest release. The Gitea jobs' `python:3.14-trixie` image moves to its new digest (still Python 3.14.11, rebuilt on 2026-12-08 with newer Debian trixie packages).
- New `github.py` (`GitHubClient`, a `GiteaClient` that changes only what differs: headers, paging, raw files, archives and attachments through a redirect, rate limits, file links) and `repairs.py` (the restart fix flow); `manifest.json` now depends on `repairs`. New config entry key `forge` (`gitea` or `github`); entries without it are Gitea servers, so no migration is needed.
- Removed the panel's settings WebSocket commands (`settings`, `settings/update`, `repository/add`, `repository/remove`) and the coordinator's `async_apply_options`, which only they used.
- Panel: new `views/integrations.js`, `views/blueprints.js` and `components/integration-list.js`; `components/repository-card.js` is now `components/status.js`; the Repositories, Installed, Updates and Settings views are gone. Tests: new `test_github.py`, `test_repairs.py`, `frontend/integrations.test.mjs` and `frontend/blueprints.test.mjs`; config flow tests for GitHub.

## 2026.12.13

Gitea Marketplace now meets every rule of Home Assistant's integration quality scale up to **Platinum**: Bronze, Silver, Gold and Platinum. How it installs and updates integrations doesn't change.

- **Blueprint update entities follow a renamed blueprint.** When a new version of a blueprint has a new name, its update entity takes the new name ("<name> blueprint", now from the translations).
- **A clearer error when Gitea sends something unexpected.** If the server answers a request for an account, repository, branch or release with something that isn't a JSON object (for example a proxy's error page), the sync fails with "Gitea sent no JSON object" instead of an internal error.
- The docs have new sections: [use cases](README.md#use-cases), [how data is updated](docs/Usage.md#how-data-is-updated) and [known limitations](docs/Troubleshooting.md#known-limitations).

### Repository

- New `custom_components/gitea_marketplace/quality_scale.yaml`: all 54 quality scale rules, each `done` or `exempt` with a reason, in Home Assistant core's format; `tests/test_quality_scale.py` checks it. Exempt, because they don't apply: action-setup, docs-actions, docs-conditions and docs-triggers (no service actions, conditions or triggers of its own), discovery and discovery-update-info (Gitea doesn't announce itself), docs-supported-devices, dynamic-devices and stale-devices (a service with one device per entry), entity-category, entity-disabled-by-default and entity-device-class. [Development](docs/Development.md#quality-scale) explains each.
- **Strict typing:** the code passes `mypy --strict` with Home Assistant core's extra checks (`[tool.mypy]` in `pyproject.toml`). New test requirement `mypy` 2.4.1 in `requirements_test.txt`.
- **Test coverage 93 % → 97 %**, and `scripts/test.sh` now runs mypy and fails below 95 %; `config_flow.py`, `coordinator.py`, `websocket.py` and `version.py` are fully covered. New tests for the Gitea client's error answers, metadata edge cases, reauthentication during a sync, panel commands for unknown servers and failed installs, long release notes and broken blueprint sources.
- Update entities use `has_entity_name`, as the quality scale asks; entity IDs and names stay the same.
- `pytest-homeassistant-custom-component` stays at 0.13.375 (Home Assistant 2026.10.4), still its newest release.

## 2026.12.12

Security maintenance: every tool and image the checks use is on its newest version. Nothing changes in how Gitea Marketplace works, and it still installs no Python packages of its own, so there is nothing to update besides Home Assistant itself.

### Repository

- ruff 0.17.6 → 0.17.7 (`requirements-ci.txt`, with the hashes of the new wheels).
- The Gitea jobs' `python:3.14-trixie` image moves to a new digest: Python 3.14.10 → 3.14.11, which fixes more than a dozen CVEs in Python (cookie handling, archive extraction, IMAP, XML parsing through a newer libexpat), and newer Debian trixie packages, including the Node.js the panel tests install.
- Checked and already current: `actions/checkout` v7.0.1, `actions/setup-python` v7.1.0, `home-assistant/actions/hassfest` 2026.11.0 and `hacs/action` at `1ebf01c`.
- `pytest-homeassistant-custom-component` stays at 0.13.375 (Home Assistant 2026.10.4), its newest release. `pip-audit` reports Pillow 12.3.0 and orjson 3.11.9 from that Home Assistant in the test environment only; `SECURITY.md` and `docs/Development.md` now say how dependencies are handled.

## 2026.11.30

- **Updates show the right icon.** In **Settings → Updates**, an update of an integration installed by Gitea Marketplace showed Gitea Marketplace's icon. It now shows that integration's own icon (its `brand/icon.png`), or a plain puzzle piece when it has none; a blueprint update shows a blueprint picture. The icons come from your Home Assistant, never from Home Assistant's brands server.

### Repository

- `icons.py` serves the update entities' pictures (`PictureView`, behind Home Assistant's authentication, with signed links); new `images/blueprint.png` and `images/integration.png` with their sources in `docs/images/`; new tests in `test_update.py`, `test_blueprints.py` and `test_brand.py`.

## 2026.11.29

Gitea Marketplace now follows the same rules as the maintainer's other Home Assistant integrations. Versions are dates from now on; Home Assistant and the Marketplace see `2026.11.29` as newer than `0.5.1`, so the update is offered as usual.

- **Your Gitea address must be the final one.** Gitea Marketplace no longer follows redirects when it talks to Gitea's API, so your token can never be sent to an address you didn't enter. If your entry uses an address that redirects (for example `http://` that Gitea sends on to `https://`), it stops connecting with "Could not reach the Gitea server": choose **Reconfigure** on the entry under **Settings → Devices & services** and enter the address it redirects to. Release downloads that Gitea serves from object storage still work.
- **Reconfigure** on each Gitea server's entry changes its address, access token and certificate check without removing and adding it again.
- **Diagnostics leave out your Gitea address and account name** as well as the token.
- Renaming an entity ID of Gitea Marketplace now keeps the entity in place, as Home Assistant 2026.11 allows.
- Error messages (a rejected token, a failed sync or update) come from the translations and show the server they are about.
- The status sensors have their own icons.

### Repository

- The release zip `gitea_marketplace.zip` now holds the `gitea_marketplace/` folder, ready to unpack into `custom_components/`, and is built byte for byte the same from the same code. `hacs.json` no longer sets `zip_release`: the Home Assistant Marketplace installs from the tagged source.
- Releases are cut by pushing a `v<date>` tag: Gitea's `release.yml` checks tag, manifest and changelog agree, runs every check and publishes the release; GitHub's `release.yml` publishes every tag that has no GitHub release yet. New scripts: `release_notes.py`, `build_package.py`, `check_package.py`, `publish_gitea_release.py`, `plan_github_releases.py`.
- Five workflows: `test.yml` and `release.yml` on Gitea (no actions, Python 3.14 image pinned by digest); `ci.yml` (ruff, hassfest, tests), `validate.yml` (the Home Assistant Marketplace check) and `release.yml` on GitHub, with actions pinned by commit and plain `git` instead of `actions/checkout` where pull requests run. Every workflow turns off `gh` telemetry and sets `DO_NOT_TRACK`, and a test checks it.
- ruff (pinned by hash in `requirements-ci.txt`) lints and formats the code; every function has a docstring.
- The integration uses `probatio` instead of `voluptuous`, drops `from __future__ import annotations`, has a base entity (`entity.py`), `icons.json`, translated exceptions, config entry versions with `async_migrate_entry`, and a `LICENSE` of its own.
- New tests: `test_init.py`, `test_translations.py`, `test_release.py`, reconfigure and redirects; the panel tests are split per module and `frontend/package.json` is gone.
- Documentation reorganised into `docs/Installation.md`, `Settings.md`, `Usage.md`, `Entities.md`, `Dashboards-and-Automations.md`, `Troubleshooting.md`, `Privacy.md`, `Marketplace-Conventions.md` and `Development.md`; new `CODE_OF_CONDUCT.md`, `SECURITY.md`, issue templates and `tests/README.md`. The licence names soullink9.

## [0.5.1] - 2026-11-29

### Fixed

- Integrations installed by the Home Assistant Marketplace are now recognised on Home Assistant 2026.11. Since 2026.11 the Home Assistant Marketplace is part of Home Assistant and keeps its list in `.storage/marketplace.repositories`; 0.5.0 only read the file of the community integration it replaced, which Home Assistant takes over and removes on its first start. That older file is now only read until then.

### Changed

- The Home Assistant Marketplace is called by that name everywhere: the panel's badge, status, notice, filter and take-control warning, the error message, the documentation, and the code (`ha_marketplace.py`). The panel's WebSocket fields and error are renamed to match (`ha_marketplace_managed`, `ha_marketplace_repository`, `ha_marketplace_version`, `take_over_from_ha_marketplace`, error `ha_marketplace_managed`).

## [0.5.0] - 2026-11-29

### Added

- Integrations that the Home Assistant Marketplace (HACS) manages are recognised, from HACS's own list in `.storage/hacs.repositories` (read only, never changed). The panel shows a **Marketplace** badge, offers no Install, Update or version choice for them and says to update them in Marketplace; installing one through the WebSocket API is refused with `hacs_managed`. A small **Take control in Gitea Marketplace…** link in the details asks first, with a not-recommended warning, and then replaces the integration and manages it from then on.
- Each integration's brand icon (`brand/icon.png` in the integration) on its card, update card and details, read from `custom_components` when it is installed, otherwise from the repository on Gitea at the version on offer. Icons go to the panel through the new `gitea_marketplace/icon` command as PNG data, so the browser never contacts Gitea or an icon service; integrations without one get a coloured letter tile.
- Gitea Marketplace's own icon in the panel's top bar.
- Blueprint updates in the panel's **Updates** view as well, with the new description, a link to the source and an Update button that asks first and does what the blueprint's update entity does; **Check for updates** checks the blueprints too. New WebSocket commands `gitea_marketplace/blueprints` and `gitea_marketplace/blueprint/update`. The update count on the tab includes them.
- Counts at the top of **Repositories** (integrations, installed, updates, managed by Marketplace) that also set the filter, and a **Managed by Marketplace** filter.

### Changed

- The panel's pages are restyled: cards with icons, badges and a footer for status and buttons, a details page with a header, a facts card and release cards, a sticky tab bar with an update count, softer badges and notices, clearer empty states, a red confirm button for risky actions, and a layout for narrow screens. It still uses only Home Assistant's theme colours, light or dark.
- **Not installed** no longer lists integrations that Marketplace manages.

## [0.4.0] - 2026-11-29

### Added

- Updates for blueprints. Every saved blueprint with a `source_url` gets an update entity, `update.blueprint_<file name>`, under **Settings → Updates**. Its source is checked on the update interval and once after Home Assistant starts; a newer version is offered with the source's description as release notes, and Install saves it over the old copy and reloads the automations and scripts using it, like **Re-import blueprint**. The version is read from the end of the blueprint's name (`· v0.15.0`) or the first line of its description (`**Version 0.15.0**`); without one, any change to the content counts. Only newer versions are offered, sources that need a newer Home Assistant or changed domain are not, and the old file is backed up and put back if saving fails.
- Blueprint sources on a configured Gitea server are read through its API with its token, so blueprints in private Gitea repositories can be followed; other links (GitHub, gists, the community forum, plain `.yaml` links) are fetched as Home Assistant fetches them.
- The option **Follow blueprint updates** (on by default, in the options flow) turns blueprint checks off. Privacy and Security explains the requests it makes.

## [0.3.1] - 2026-11-29

### Added

- A Credits section in the README, naming the projects Gitea Marketplace builds on and follows (Home Assistant, HACS, Gitea, AwesomeVersion, aiohttp, yarl, voluptuous and the test tools) with their licenses.
- The MIT License (`LICENSE`), and a License section in the README.

### Fixed

- Removing a repository added by hand (and adding one, or saving settings) in the panel no longer leaves the panel greyed out and unclickable. These commands waited for all of Home Assistant to be idle and then reloaded the instance with a full rescan; they now save the options and run one sync of that instance, keeping its repository caches, before answering. The options flow reloads the entry when it saves instead of using an update listener.

## [0.3.0] - 2026-11-29

### Added

- Discovery now also lists the public repositories of every account on the Gitea server that contain an integration, not only the account's own. The new option **Include public repositories** (on by default, in the options flow and the panel's Settings) turns this off.

## [0.2.0] - 2026-11-29

### Added

- Brand icon (`brand/icon.png` and `icon@2x.png`), shown by Home Assistant for Gitea Marketplace; its source is `docs/assets/icon.svg`.

### Changed

- Releases are now also published on GitHub: the GitHub workflow tests, builds `gitea_marketplace.zip` and creates release `v<version>` when the mirror pushes `main`, using the same `scripts/release.py` as Gitea (now with `FORGE=gitea` or `FORGE=github`). Before, it only ran the tests, so pushes to GitHub made no release.
- Home Assistant 2026.11 or later is required (`homeassistant` in `hacs.json`); older versions are no longer supported.

## [0.1.0] - 2026-11-29

### Added

- The `gitea_marketplace` integration: connect a Gitea server with a personal access token (URL, username, token, update interval, SSL verification), with reauthentication when the token is rejected and an options flow for the update interval, discovery, pre-releases and repositories added by hand. A repository is only added once Gitea confirms the account can read it, so none can be added while the server is unreachable.
- Gitea REST API client with paging, rate limit and network retry handling, for any Gitea base URL. The token only travels in the Authorization header.
- Repository discovery: integrations in `custom_components/<domain>/` (several per repository) or the root with `content_in_root`, `hacs.json` support, releases, pre-releases, tags, ref preferences and development versions from the default branch.
- Installer: downloads the source archive or the `zip_release` attachment, refuses unsafe archives, checks `manifest.json`, the domain, the package and the minimum Home Assistant version, and swaps directories atomically with a backup and rollback. Existing directories are only replaced after confirmation. Downloaded code is never run.
- Install records in Home Assistant storage, and a repair issue asking for a restart after every change.
- Update entities `update.<domain>` with release notes, release links and progress; no automatic downgrades.
- Status sensors per Gitea server (integrations offered, updates available) and diagnostics without credentials.
- The **Gitea Marketplace** sidebar panel (administrators only): Repositories with search and filters, Installed, Updates with release notes and links, integration details with the release history and specific versions, and Settings for each Gitea server. Every install, update and removal is confirmed first. Plain JavaScript modules, no framework or build step.
- WebSocket commands for the panel; installs and removals are refused without explicit confirmation, and responses never contain the access token.
- Documentation: installation, configuration, usage, development, and Privacy and Security (no telemetry, credentials, how repository code is treated).
- Gitea workflow without `uses:` actions that tests every push and pull request and releases new versions with the `gitea_marketplace.zip` attachment; a GitHub workflow runs the same tests through the shared `scripts/`. Releasing is described in `CONTRIBUTING.md`.
- Documentation of the Marketplace (HACS) repository, metadata, version and installation conventions that Gitea Marketplace follows (`docs/marketplace-conventions.md`).

[0.4.0]: https://github.com/soullink9/HA-Marketplace-Gitea_Marketplace/compare/v0.3.1...v0.4.0
[0.3.1]: https://github.com/soullink9/HA-Marketplace-Gitea_Marketplace/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/soullink9/HA-Marketplace-Gitea_Marketplace/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/soullink9/HA-Marketplace-Gitea_Marketplace/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/soullink9/HA-Marketplace-Gitea_Marketplace/releases/tag/v0.1.0
