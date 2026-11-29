# Changelog

All notable changes to Gitea Marketplace are written down here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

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

[Unreleased]: https://github.com/soullink9/HA-Marketplace-Gitea_Marketplace/compare/v0.4.0...HEAD
[0.4.0]: https://github.com/soullink9/HA-Marketplace-Gitea_Marketplace/compare/v0.3.1...v0.4.0
[0.3.1]: https://github.com/soullink9/HA-Marketplace-Gitea_Marketplace/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/soullink9/HA-Marketplace-Gitea_Marketplace/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/soullink9/HA-Marketplace-Gitea_Marketplace/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/soullink9/HA-Marketplace-Gitea_Marketplace/releases/tag/v0.1.0
