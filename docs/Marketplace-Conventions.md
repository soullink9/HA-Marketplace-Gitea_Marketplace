# Home Assistant Marketplace conventions

Gitea Marketplace installs integrations that were written for the Home Assistant Marketplace without any change to them. This page records the conventions that the Home Assistant Marketplace uses, as found in the source of the community integration it grew out of (`hacs/integration`, November 2026, built for Home Assistant 2026.10.2 and later) and its publishing documentation, and how Gitea Marketplace follows each one. Since Home Assistant 2026.11 the Home Assistant Marketplace is part of Home Assistant Core (the `marketplace` integration) and keeps the same repository conventions, `hacs.json` included.

Home Assistant Core has no integration-provider API for the Home Assistant Marketplace, so Gitea Marketplace does not talk to it at all: it reads the same files from Gitea and installs the same way, side by side with it. The one link is that it reads the Home Assistant Marketplace's list of installed repositories (`.storage/marketplace.repositories`, never changed) to leave the integrations it manages to it (see [Usage](Usage.md#integrations-managed-by-the-home-assistant-marketplace)).

## Repository structure

An integration repository has its code in `custom_components/<domain>/`:

```
repository/
├── custom_components/
│   └── <domain>/
│       ├── __init__.py
│       ├── manifest.json
│       └── ...
├── hacs.json
└── README.md
```

| Convention | Home Assistant Marketplace | Gitea Marketplace |
|------------|-------------|-------------------|
| Integration directory | The first directory under `custom_components/`. Only one integration per repository. | Every directory under `custom_components/` with a valid `manifest.json` is its own integration, so repositories with several integrations work too. A repository with one integration behaves exactly as in the Home Assistant Marketplace. |
| `content_in_root` in `hacs.json` | The integration files are in the repository root instead. | Same. |
| `manifest.json` | Required. Keys `domain`, `name`, `version`, `documentation`, `issue_tracker`, `codeowners` are required for publishing; `domain`, `name` and `version` are what is actually read. | `domain` must match the directory name, `name` and `version` must be text. The other keys are shown when present, never required. |
| Domain | Taken from `manifest.json`. | Same, and it must be a valid Home Assistant domain (lowercase letters, digits and single underscores). |
| Brand images | Required for publishing: `brand/icon.png` (and optionally `icon@2x.png`, `logo.png`, `dark_` variants) in the integration directory, which Home Assistant shows for the integration. | Installed with the rest of the integration directory, so Home Assistant shows them the same way. The panel shows `brand/icon.png` for each integration, also before it is installed. |

### Dashboard cards and themes

A repository with a `hacs.json` and no integration can be a dashboard card or a theme instead. The Home Assistant Marketplace has you pick the category when you add a custom repository; Gitea Marketplace tells them apart by their files, a theme first:

```
card repository/                    theme repository/
├── <name>.js   (or dist/<name>.js,  ├── themes/
│    or attached to the release)    │   └── <theme>.yaml
├── hacs.json                       ├── hacs.json
└── README.md                       └── README.md
```

| Convention | Home Assistant Marketplace | Gitea Marketplace |
|------------|-------------|-------------------|
| Card module name | `hacs.json` `filename`, else the repository name (without `lovelace-`), as `.js`, `.umd.js` or `-bundle.js`. | Same. |
| Where the card is | A release attachment (the file, or a ZIP of the same name), else the root (all `.js` files there) or `dist/` (all of it). With `content_in_root`, only that file in the root. | Same. |
| Card target | `<config>/www/community/<repository>/`, served at `/local/community/…` and added as a dashboard resource. | `<config>/www/gitea_marketplace/<repository>/`, served at `/gitea_marketplace_files/…` (no restart needed for the first card) and added as a dashboard resource. YAML resources are never edited; the panel shows what to add. |
| Theme files | Every YAML file in `themes/` (with `content_in_root`, the root file `filename` names). | Same, and each must be valid YAML without tags and valid theme settings. |
| Theme target | `<config>/themes/<file name>/`, then the themes are reloaded. | Same. |
| Other categories (Python scripts, AppDaemon apps, templates) | Supported. | Not supported. |

Gitea Marketplace also shows a card's or theme's own icon, `icon.png` in the repository root or else `brand/icon.png` ([Icons](Usage.md#icons)). It is optional.

## hacs.json

`hacs.json` is optional for integrations and needed for cards and themes (without it, any repository with a JavaScript file named after it would look like a card). It lives in the repository root. Gitea Marketplace reads these keys and ignores any others:

| Key | Meaning | Gitea Marketplace |
|-----|---------|-------------------|
| `name` | Display name | Used as the repository name in the panel, and as the name of a card or theme. Each integration's own name comes from its `manifest.json`. |
| `filename` | A card's module or a theme's main file (with `zip_release`: the integration's ZIP) | Supported. |
| `content_in_root` | Integration files are in the root | Supported. |
| `zip_release` + `filename` | Releases carry a zip asset with the integration files | Supported. The asset is downloaded from the release instead of the source archive. |
| `hide_default_branch` | Don't offer the default branch | Supported. The default branch is not offered for installation. |
| `homeassistant` | Minimum Home Assistant version | Supported. Installation is refused on older versions. |
| `persistent_directory` | A directory inside the integration kept across updates | Supported. It is copied from the old installation into the new one. |
| `country`, `hacs`, `render_readme` | Home Assistant Marketplace store settings | Ignored; they don't affect installation. |

The README is shown on the details page at the version on offer, without the sections between `<!-- ha-marketplace:exclude-start -->` and `<!-- ha-marketplace:exclude-end -->`, as in the Home Assistant Marketplace. Images from outside the repository are links there (see [README](Usage.md#readme)).

## Versions and releases

| Convention | Home Assistant Marketplace | Gitea Marketplace |
|------------|-------------|-------------------|
| Available version | The newest release that is not a draft and not a pre-release. Tags without a release are not enough. | Same, using Gitea releases. When several releases exist, the highest version wins (semantic comparison). |
| Pre-releases | Offered when "show beta" is on for the repository. | Offered when "Include pre-releases" is on. Off by default. |
| No releases | The default branch is installed and tracked by commit. | Same. These are shown as development versions, `<branch>@<commit>`. |
| Specific versions | The last few releases and the default branch can be picked. | Any release, any tag and the default branch can be picked. |
| Tag names | Any tag name; the tag is the version. | Any tag name. A leading `v` is dropped from the version (`v1.2.0` and `1.2.0` are both version `1.2.0`); the tag itself is kept as the installed ref. |
| Version comparison | `AwesomeVersion`, the library Home Assistant uses. | Same. |

## Installation

| Step | Home Assistant Marketplace | Gitea Marketplace |
|------|-------------|-------------------|
| Download | The repository zip for the ref (tags first, then branches), or the release asset with `zip_release`. | The Gitea archive for the ref (`/repos/{owner}/{repo}/archive/{ref}.zip`), or the release asset with `zip_release`. |
| Target | `<config>/custom_components/<domain>/` | Same, using Home Assistant's configuration directory. |
| Existing files | Overwritten; a backup is kept while downloading and restored if it fails. | Extracted to a staging directory first and checked; the old directory is moved to a backup and the new one moved in, and the backup is put back if anything fails. A directory that Gitea Marketplace didn't install is never replaced without confirmation. |
| After install | A "restart required" repair issue. Integrations with a config flow have the custom component cache reloaded. | A "restart required" repair issue. Nothing is reloaded and no downloaded code is run before the restart. |
| Removal | Deletes the directory. | Deletes the directory of integrations it installed, after confirmation, and says which config entries are left behind. A card's dashboard resource goes with it; themes are reloaded. |
| Going back | Install an older version. | Install an older version, or **Roll back** to the copy kept at the last update, without a download. |
| Install record | Kept in the Home Assistant Marketplace's own storage. | Kept in Home Assistant storage (`.storage/gitea_marketplace.installed`), so it never depends on `manifest.json` alone. |

## Where Gitea Marketplace differs on purpose

- **Several integrations per repository.** The Home Assistant Marketplace manages only the first one. Gitea Marketplace manages each, since a private Gitea may hold several in one repository.
- **Repositories come from Gitea.** The Home Assistant Marketplace has a public store list plus custom repositories. Gitea Marketplace lists every repository the Gitea account can read, and the public repositories of every other account on the server unless **Include public repositories** is off, and shows those that contain an integration, plus repositories added by hand.
- **No reloading before a restart.** The Home Assistant Marketplace reloads the custom component cache for config-flow integrations. Gitea Marketplace always asks for a restart, so downloaded code is never touched before Home Assistant loads it itself.
- **No automatic downgrades.** An update is offered only when the available version is newer than the installed one.
