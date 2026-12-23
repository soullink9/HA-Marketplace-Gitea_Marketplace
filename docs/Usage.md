# Usage

## The Gitea Marketplace panel

**Gitea Marketplace** in the sidebar (administrators only) shows the integrations, dashboard cards and themes of every configured Gitea server and GitHub account together, and your blueprints, in four tabs. Each tab's count is its number of updates.

- **Integrations**: one compact row per integration, with its icon, its name, what manages it and a **Details** button, in three sections:
  1. **Installed**: installed by Gitea Marketplace, with the server it came from ("Gitea Marketplace · git.home.lan"). Those with an update come first, with an **Update** button and the version on offer.
  2. **Available**: everything else: not installed, or installed by hand (outside any marketplace).
  3. **Managed by the Home Assistant Marketplace**: left to it (see below).
- **Dashboard cards** and **Themes**: the same rows and details for cards and themes, in the sections **Installed** and **Available** (see [Dashboard cards](#dashboard-cards) and [Themes](#themes)).
- **Blueprints**: every saved blueprint Gitea Marketplace follows (see [Blueprint updates](#blueprint-updates)), in a section per kind (automation, script, template), those with an update first. Each row says where the blueprint comes from, as in "Script blueprint · soullink9 · Gitea" or "Automation blueprint · Home Assistant Core · GitHub", with **Update** and **Details** (the file, the source, the saved and the new version, the source link and what's new). Under **Not installed** come the blueprints in your repositories that you haven't installed, also by kind, with **Install** (see [Blueprints that are not installed yet](#blueprints-that-are-not-installed-yet)).
- **Details** of an integration, card or theme (click anywhere on its row): description, versions, server, the Home Assistant version it needs, downloads, links to its documentation and repository, **Install**, **Update**, **Roll back to …** (after an update, see [Backups and rollback](#backups-and-rollback)) and **Remove**, and under **Releases** one version at a time: the release on offer (the newest, or the newest stable one when pre-releases are off) with its notes. The **Version** drop-down shows any other release, tag or the default branch instead, each with **Install this version**. Release notes are shown formatted, as on Gitea and GitHub (see **Release notes** below). **README** below it unfolds the repository's README (see [README](#readme)). **Technical details**, folded away at the end, has the rest: the domain or files, the tag it was installed from, the version before the last update and the download counts.

**Download counts.** **Downloads** under **Technical details** shows two numbers, read from Gitea or GitHub: the downloads of the release on offer and the total across all its releases. The release shown under **Releases** has its own count, and each repository under **Sources** its total. Gitea and GitHub only count downloads of release attachments (such as the `.zip` of a `zip_release` integration), not of the source archives, so an integration whose releases have no attachments shows "Not counted". Gitea Marketplace counts nothing itself and sends nothing anywhere: the numbers are what the server already reports with each release.

**Release notes.** Release notes and blueprint descriptions are Markdown, shown the way Gitea and GitHub show them: headings, lists (task lists too), bold and italic, code, quotes, tables and links, and a single line break stays a line break. They are written by the repository's author, so the panel shows any HTML in them as text, makes links only to http and https addresses, and turns images into links instead of loading them (your browser fetches nothing from the notes on its own).

**While something changes.** An item being installed, updated, rolled back or removed says so in its row and details ("Updating…"). One change runs at a time; the rest of the panel stays usable. How it ended shows under the tabs and stays in view while you scroll, until you dismiss it (messages that ask nothing of you go by themselves after ten seconds). After a change to an integration the message has a **Restart** button: it asks first, Home Assistant checks its configuration and restarts, and the panel reads its lists again once Home Assistant is running.

**On a phone** the Dashboard cards tab is called **Cards**, the version on offer has its own line, and an arrow takes the place of the Details button.

Search filters every tab (blueprints also by where they come from), and **Check for updates** syncs every server and blueprint at once. While it runs, the button reads **Checking for updates… 12 of 40** (repositories and blueprint files read so far; the total can still grow while servers are listed) and the rest of the panel stays usable. With many repositories this can take a few minutes, and it carries on if you leave the panel. Servers, repositories and blueprint files are read a few at a time, and anything a server says is unchanged since the last check is not read again. If a server or GitHub rate-limits during this check, that source is skipped at once instead of waited for, and its last known state stays until the next check (the scheduled check still waits and retries). The same goes for a server that doesn't answer: it gets 10 seconds, and after two requests in a row without an answer the rest of it is skipped. The address bar follows the panel (`?tab=cards`, `?tab=themes`, `?tab=blueprints`, `?integration=…`, `&blueprint=…`), so the browser's Back and Forward buttons move between tabs and details inside the panel, and a reload or a bookmark opens the same view. There is no Settings tab: settings are under **Settings → Devices & services → Gitea Marketplace → Configure** (see [Settings](Settings.md)).

Every install, update, roll back and removal asks for confirmation first, and says what will be replaced, when a version is older than the installed one, or when it is a development version. **Esc** or a click outside the dialog cancels.

### Icons

Each integration shows its brand icon, `brand/icon.png` in the integration directory (the file Home Assistant shows for it too). It is read from `custom_components/<domain>/brand/` when the integration is there, otherwise from the repository (on Gitea or GitHub) at the version on offer, once per version. Home Assistant passes it to the panel, so your browser never contacts Gitea, GitHub or any icon service. Without one, a coloured letter tile is shown. Only PNG files up to 512 KB are shown.

A dashboard card or a theme brings its icon in its repository: `icon.png` in the root, else `brand/icon.png`. Make it square, ideally 256 × 256 px. It is read at the version on offer, also for an installed card or theme, and shows in the panel and as its update's picture in **Settings → Updates**. Without one, the panel keeps the letter tile and the update shows Gitea Marketplace's icon.

### README

**README** on the details page unfolds the README of the repository, at the version on offer (the default branch when there is no release). With several **Sources**, it is the README of the one shown. It is read when you unfold it, through the Gitea or GitHub API with your token, so private repositories work too. The README is looked for in the root, then in `.github/` and `docs/`, as `README.md`, `README.markdown`, `README` or `README.txt` in any letter case, and may be up to 512 KB.

It looks much as on Gitea and GitHub: Markdown, the HTML that READMEs often use (centred logos, `<details>`, tables), relative links (they open the file on Gitea or GitHub) and links to its own headings. Scripts, styles, frames and videos are left out, and so is anything between `<!-- ha-marketplace:exclude-start -->` and `<!-- ha-marketplace:exclude-end -->`, as in the Home Assistant Marketplace.

**Images** that are files of the repository are fetched by Home Assistant and shown: PNG, JPEG, GIF, WebP and SVG up to 5 MB each, the first 100 of a README. An image from anywhere else, such as a badge or a screenshot uploaded to a GitHub issue, stays a link, so opening a README contacts no other site. To make a screenshot show, keep it in the repository and link it by its path (`![Panel](docs/images/panel.png)`). Images kept in Git LFS stay links too.

## Integrations managed by the Home Assistant Marketplace

When the Home Assistant Marketplace (**Settings → Marketplace**, part of Home Assistant since 2026.11) manages an integration that a Gitea repository also offers, the panel lists it under **Managed by the Home Assistant Marketplace** and offers no Install, Update or version choice: update it in the Home Assistant Marketplace, so the two don't overwrite each other's files.

Gitea Marketplace knows this from the Home Assistant Marketplace's own list of repositories, `<config>/.storage/marketplace.repositories`, which it only reads. An integration counts as managed by the Home Assistant Marketplace when that list has it as an installed integration, `custom_components/<domain>/` exists, and Gitea Marketplace has no install record for it. The list is read again whenever it changes, so an install or removal there shows the next time the panel loads its list. Until Home Assistant has started once after updating to 2026.11 and taken over the older `.storage/hacs.repositories`, that file is read instead.

### Updates waiting in the Home Assistant Marketplace

There are two ways one of these integrations can have an update: the Home Assistant Marketplace offers it, or one of the integration's repositories already has a newer release than the Home Assistant Marketplace knows of.

When the Home Assistant Marketplace has an update for one of these integrations, Gitea Marketplace flags it, so every update shows in one place:

- its row says **Home Assistant Marketplace · 1.7.0 available**, moves to the top of its section, and has an **Open to update** button that opens its page in the Home Assistant Marketplace, where you install the update,
- the tab counts it with the other updates,
- its details say which version is waiting and offer two ways to get it: **Open in the Home Assistant Marketplace** (recommended), or **Take control in Gitea Marketplace…** to install the version a Gitea or GitHub repository offers here instead (see below).

Whether there is an update comes from the Home Assistant Marketplace itself: the state of its update entity for that integration, the one **Settings → Updates** shows. Without that entity (the Home Assistant Marketplace not loaded, or the entity disabled), the newest version its `.storage/marketplace.repositories` remembers is compared with the installed one. Gitea Marketplace contacts nobody for this part, and never installs the update itself unless you take control. Gitea Marketplace's own update entities and Updates sensor don't count these updates: the Home Assistant Marketplace's own update entity already does.

#### Newer in one of its repositories

The Home Assistant Marketplace only checks the GitHub repository it installed the integration from. Gitea Marketplace compares every repository it finds the integration in, on each Gitea server and GitHub account you added, so a release that is on your Gitea but has not been pushed to GitHub yet shows too:

- its row names the newest version and where it is, such as **1.8.0 on git.home.lan** (after the version the Home Assistant Marketplace offers, when that is an older one), and it moves up and counts for the tab like any update,
- when there is nothing to install in the Home Assistant Marketplace yet, the row has a **See update** button that opens the details. They say which repository has the version. Release it on the GitHub repository to update as usual, or use **Take control in Gitea Marketplace…** to install it right away (see below),
- when it is the GitHub repository the Home Assistant Marketplace follows that is ahead, the Home Assistant Marketplace has not noticed the release yet, and the row has the **Open to update** button.

Only releases count, not commits on a branch, and pre-releases only when **Include pre-releases** is on for that server. An integration installed from its default branch is compared by the version in its `manifest.json`. A version you skipped in the Home Assistant Marketplace is not flagged again for being in another repository too. The repositories are read by the regular check (and **Check for updates**), so this makes no extra requests.

To move an integration to Gitea for good, open its details and use the small **Take control in Gitea Marketplace…** link. This is not recommended: the Home Assistant Marketplace keeps listing it as installed and may offer its own updates, which would overwrite it again. After confirming, Gitea Marketplace replaces the directory with the version on offer (keeping a backup) and manages it from then on; remove it from the Home Assistant Marketplace yourself (there, not by deleting the files) if you go ahead.

## What is offered

Gitea Marketplace reads the repositories of each configured Gitea server and GitHub account and offers every integration in them, following the [Home Assistant Marketplace conventions](Marketplace-Conventions.md):

- every `custom_components/<domain>/` with a valid `manifest.json` is one integration, so one repository can hold several,
- with `content_in_root` in `hacs.json`, the repository root is the integration,
- the version offered is the newest release that is not a draft (and not a pre-release, unless pre-releases are included),
- without releases, the default branch is offered as a development version, shown as `<branch>@<commit>`, unless `hide_default_branch` is set.

Tags may be named `1.2.0` or `v1.2.0`; both are version `1.2.0`.

**The same integration in several repositories.** An integration (one `custom_components/<domain>`) found in more than one repository, such as a Gitea repository and its push mirror on GitHub when both are set up here, is one row, not two. Its details have a **Sources** section listing each repository with its version:

- Not installed yet: pick one with **Install from here**. Updates then come from that repository only.
- Installed: the one it came from is marked **Installed from here**, and the row says which server ("Gitea Marketplace · git.home.lan"). **Switch to this source** installs the other repository's version in its place, after the usual confirmation (with a backup), and updates come from there afterwards.

Click a source to see its own details below it: its versions, releases and their notes (a changelog can differ between the two), and download counts. The source shown is marked **Shown below**, and when it has no icon of its own, the other source's is shown; the browser's Back still returns to the list.

When nothing is installed, the row shows the repository with the newest version, and a Gitea server before GitHub when the versions are the same.

Nothing is installed automatically, including newly discovered integrations.

## Installing

Installing downloads the archive of the chosen release, tag or branch (or the release's zip attachment with `zip_release`), checks it and copies the integration to `<config>/custom_components/<domain>/`:

- archives with paths outside the integration, links, or more than 250 MB of content are refused,
- `manifest.json` must be valid and its `domain` must match the directory,
- the integration must be a package (have `__init__.py`),
- the `homeassistant` minimum version from `hacs.json` must be met.

A directory in `custom_components` that Gitea Marketplace didn't install, or that was installed from another repository, is never replaced without confirmation. Once confirmed, Gitea Marketplace manages it from then on.

Downloaded code is never run during installation. Home Assistant loads it after a restart: a **Restart required** repair under **Settings → System → Repairs** says so, and its **Restart** button (the panel's message after the install has one too) restarts Home Assistant after one confirmation, as the Home Assistant Marketplace's own repair does.

## Dashboard cards

A repository is offered as a dashboard card (the Home Assistant Marketplace's "Dashboard" category) when it has a `hacs.json` and no integration, and its JavaScript module is found where the Home Assistant Marketplace looks for it:

- attached to the release on offer, as `<name>.js` or as `<name>.zip` (a ZIP holding `<name>.js` with the files it loads, at its top or in one folder),
- else in the repository root (every `.js` file there is installed) or in `dist/` (everything in it is installed).

`<name>` is `hacs.json`'s `filename`, or else the repository name, also without a `lovelace-` prefix and as `.umd.js` or `-bundle.js`. With `content_in_root`, only that file in the root is used.

Installing copies the files to `<config>/www/gitea_marketplace/<repository name>/` and adds the module as a **dashboard resource** (**Settings → Dashboards → Resources**), as `/gitea_marketplace_files/<repository name>/<module>?v=<version>`. Home Assistant serves that address itself, so a new card works without a restart: reload an open dashboard and add the card. An update changes the version in the resource so browsers load the new file, and removing the card removes its resource too.

When your resources are kept in YAML (`lovelace: resource_mode: yaml`), Gitea Marketplace never edits them: the card's details show the lines to add under `lovelace: resources:`. They also say when the resource was deleted by hand, with the address to add again.

Cards installed by the Home Assistant Marketplace live in `www/community/` and are left alone; the same card can be in both places, so remove one of them.

A card runs in the browser of everyone who opens a dashboard with it, so the install confirmation reminds you to install only cards you trust.

## Themes

A repository is offered as a theme when it has a `hacs.json` and YAML files in `themes/` (with `content_in_root`, only the root file `hacs.json` names in `filename`). It is named after its main file: `hacs.json`'s `filename`, else the first YAML file in `themes/`.

Installing copies the theme's files to `<config>/themes/<file name>/`, the folder the Home Assistant Marketplace uses, and reloads the themes, so no restart is needed: pick it under your profile or on a dashboard. Every file is checked first the way Home Assistant reads it: valid YAML, no tags such as `!include` or `!secret`, and valid theme settings. A file that fails is refused before anything changes, because a broken theme would stop Home Assistant from loading `configuration.yaml` at the next start.

Home Assistant reads that folder only when `configuration.yaml` includes it:

```yaml
frontend:
  themes: !include_dir_merge_named themes
```

If it doesn't, the theme's details say so, with these lines. Add them once and restart Home Assistant.

## Updates

Each integration installed by Gitea Marketplace gets an update entity, `update.<domain>`, under **Settings → Updates** like any other update (`update.card_<folder>` for a card, `update.theme_<folder>` for a theme):

- installed and latest version,
- release notes and a link to the release on Gitea or GitHub,
- an Install button with progress, and a **Back up** switch that first makes a full Home Assistant backup (see [Backups and rollback](#backups-and-rollback)).

An update is offered only when the available version is newer than the installed one, so nothing is ever downgraded automatically. Development (branch) installs are offered an update for every new commit on their branch.

After an update of an integration, restart Home Assistant to load the new code (the **Restart required** repair has a button for it). The integration is not reloaded in place. Cards and themes need no restart.

To check for updates now, use the update entity's **Check for updates** (the `homeassistant.update_entity` action).

## Blueprint updates

Every blueprint Home Assistant imported from a link keeps that link as its `source_url`. Gitea Marketplace checks the source of each of them on the update interval (and once after Home Assistant starts), and gives each an update entity, `update.blueprint_<file name>`, under **Settings → Updates**:

- the saved and the source version,
- the source's description as release notes (where authors usually say what changed), and the source link,
- an Install button, which saves the new copy over the old one, keeps the `source_url` and reloads the automations and scripts that use it, exactly like **Re-import blueprint**. No restart is needed.

Blueprints made by hand, without a `source_url`, are left alone. **Follow blueprint updates** in the settings turns all of this off.

**Versions.** Home Assistant has no version field for blueprints, so Gitea Marketplace reads the one authors put in the name or at the top of the description:

- at the end of the name: `Adaptive Lights · v0.15.0`, `Motion Light 1.2`, `Motion Light (v2.0.1)`,
- or on the first line of the description: `**Version 0.15.0**`, `Version: 1.2`.

A version needs at least one dot. When both copies have a version, only a newer one is offered, so nothing is downgraded. When either has none, any change to the source's content is offered, with a short content fingerprint (such as `3f9a1c2`) in place of the version. Formatting, comments and the `source_url` don't count as changes, because Home Assistant rewrites the file when it saves a blueprint.

**Where the source comes from.**

- A link to a file on a Gitea server set up in Gitea Marketplace (`https://gitea.example.com/owner/repository/src/branch/main/blueprint.yaml`, or `/raw/`, with `branch`, `tag` or `commit`) is read through that server's API with its token, so blueprints in private repositories can be followed too, which **Re-import blueprint** can't do.
- With a GitHub account set up in Gitea Marketplace, a GitHub file link (`https://github.com/owner/repository/blob/main/blueprint.yaml`, `/raw/`, or `https://raw.githubusercontent.com/…`) is read through GitHub's API with that account's token, so private GitHub repositories work the same way.
- Any other link is fetched the way **Re-import blueprint** fetches it: GitHub files, gists, the Home Assistant community forum, or any link to a `.yaml` file. These need Home Assistant to reach that site.

A link to a branch (`/blob/main/…`) follows that branch. A link to a tag (`/blob/v2026.11.29/…`) stays on that tag; to move to a newer tag, import from the new link.

**When an update is not offered.** The update entity's `problem` attribute says why the source can't be used right now, for example when the source can't be reached (the last known source version is kept), isn't a blueprint, is now for another domain, or needs a newer Home Assistant than the one running.

**Before installing.** A new version can add settings or change how existing ones work. Read what changed first: automations that use the blueprint are reloaded with their current settings, and one that lacks a newly required setting stops loading until you fill it in, as after a re-import.

## Blueprints that are not installed yet

Gitea Marketplace also looks for blueprints in your repositories, and lists those not saved yet under **Not installed** on the panel's Blueprints tab, by kind (automations; scripts and templates once Home Assistant has them set up). Nothing needs to be installed from a repository first. **Install** asks first, then saves the blueprint as `blueprints/<kind>/<owner>/<file name>`, exactly as an import from its link would (the link becomes its `source_url`), so it is followed for updates from then on. No restart is needed: create an automation or script from it under **Settings → Automations & scenes → Blueprints**. A file that is already there is never replaced.

**Which repositories.**

- Every repository of the Gitea servers and GitHub accounts set up here: the same ones integrations are looked for in, so [**Discover repositories** and **Include public repositories**](Settings.md#settings) decide here too, and a repository [added by hand](Settings.md#add-a-repository) counts. They are read at their default branch, with your token, so private repositories work.
- The repositories of the blueprints you follow, at the followed branch or tag, also when they are public GitHub repositories of someone else. Without a GitHub account set up here, those are listed through GitHub's API without a token (GitHub allows 60 such requests an hour; each folder searched is one, and a changed file another). Blueprints from gists, the community forum or other links have no repository to look in.

**Where in a repository.** The YAML files at the top, and the `blueprints` folder with two folders below it (`blueprints/`, `blueprints/<folder>/` and `blueprints/<folder>/<folder>/`). In a repository with "blueprint" in its name every top folder is searched that way, and so is the top folder of a file you follow. In a public repository of someone else, only the top folder of the followed file is searched, or only the top for a file that is there. Files and folders whose name starts with a dot are skipped. At most 100 folders and 200 YAML files per repository are read, each file at most 256 KB, and only valid blueprints are offered.

**The same blueprint twice.** A repository you mirror from Gitea to GitHub is offered once: the newest version, or the one on Gitea when both are the same. A blueprint you have installed is not offered again from its mirror. Two blueprints count as the same when their content is the same, or when they are the same file in a repository with the same owner and name.

A repository without blueprints costs one or two requests, and is only read again when it changes; a file is read again only when it changes. **Follow blueprint updates** turns all of this off too.

## Blueprint icons

A blueprint can bring its own icon, shown in the panel's Blueprints tab and as its update's picture in **Settings → Updates**. Put a PNG next to the blueprint file at its source, named either:

1. after the blueprint file: `motion_light.png` beside `motion_light.yaml`, or
2. `icon.png` in the same folder, which suits one blueprint per folder.

They are tried in that order. For example, in a repository laid out like [HA-Marketplace-Blueprints](https://github.com/soullink9/HA-Marketplace-Blueprints):

```text
blueprints/
  motion_light/
    motion_light.yaml
    icon.png            (or motion_light.png)
```

Make it square, ideally 256 × 256 px; only PNG files of at most 512 KB are used. The icon is read at the same branch or tag as the blueprint, on every check, and the same way as the blueprint: through a Gitea server's or GitHub account's API with its token when one is set up here (so private repositories work), or straight from GitHub for a public GitHub link. Links to anything else (gists, the community forum, a plain `.yaml` link) get no icon. A blueprint without an icon shows a "B" tile in the panel and the generic blueprint picture under **Settings → Updates**. The icon reaches your browser through Home Assistant, never from the source directly.

## Backups and rollback

Each update goes through a staging directory in `<config>/.gitea_marketplace/`. The old version is moved to `<config>/.gitea_marketplace/backups/` and the new one moved into place. If that fails, the old version is put back. The newest backup of each integration, card and theme is kept; removing one also moves it there.

**Roll back.** After an update, the details show **Roll back to <version>** with the version that was installed before. It puts that copy back (after a confirmation), with no download, and keeps the newer version as the backup in its place, so the same button then reads **Roll back to <newer version>** and goes forward again. An integration needs a restart afterwards, as after any update; a card's dashboard resource and a theme follow straight away. The update entity offers the newer version again. Only a version Gitea Marketplace installed from the same repository can be rolled back to: after taking over a folder installed by hand or from another repository there is no version to name, and the button doesn't show. It also doesn't show once the backup is gone (deleted by hand, or replaced by the backup of a removal).

**A full backup first.** The update dialog under **Settings → Updates** has a **Back up** switch for Gitea Marketplace's update entities too. With it on, Home Assistant makes a full backup with the settings of your automatic backups (**Settings → System → Backups**), and the update only starts once the backup is done. Without the Backup integration the update stops with a message instead of going ahead without a backup.

Before a blueprint update, the saved file is copied to `<config>/.gitea_marketplace/backups/blueprints/<domain>/<path>`; if saving the new copy fails, it is put back. The copy from the last update of each blueprint is kept.

## Removing

Only integrations, cards and themes installed by Gitea Marketplace can be removed by it. Removing deletes `<config>/custom_components/<domain>/` (keeping a backup) and the install record. The integration's config entries stay until you delete them under **Settings → Devices & services**; a restart unloads the code. Removing a card deletes `www/gitea_marketplace/<folder>/` and its dashboard resource (dashboards that still use it show an error in its place); removing a theme deletes `themes/<folder>/` and reloads the themes. Neither needs a restart.

## How data is updated

Gitea Marketplace asks Gitea and GitHub; neither ever contacts Home Assistant.

- **Repositories and releases** of each Gitea server and GitHub account are read once when the integration starts and then on the server's **Update interval** (24 hours by default, 1 to 168 hours; see [Settings](Settings.md#settings)). Each sync lists the repositories, then reads the releases and integration folders of each, four at a time (its tags or a branch only when the releases don't settle which version is on offer; the tags are also read when you open an integration's details); a repository whose integration folders were already read at the same version is not read again.
- **Right away** after you install, update or remove an integration, save the options (which reloads that entry), and when you choose **Check for updates** on an update entity or in the panel.
- **Blueprint sources** are fetched once after Home Assistant has started, then on the update interval of the entry that follows them.
- **The status sensors and update entities** change after every sync and right after an install, update or removal.

If a Gitea server or GitHub can't be reached, its entities become unavailable until the next successful sync, and Home Assistant logs it once (and once more when it is back). One repository that can't be read keeps its last known state and doesn't stop the others.

## Status sensors and update entities

[Entities](Entities.md) lists every entity Gitea Marketplace creates.

## Install records

What was installed, from where and at which version is kept in `<config>/.storage/gitea_marketplace.installed`:

```json
{
  "domain": "example_integration",
  "repository": "owner/repository",
  "repository_id": "gitea.example.com/owner/repository",
  "instance": "gitea.example.com",
  "installed_version": "1.2.0",
  "installed_ref": "v1.2.0",
  "ref_type": "release",
  "installed_at": "2026-11-27T00:00:00Z",
  "installed_commit": null,
  "source": "gitea_marketplace",
  "kind": "integration",
  "filename": null,
  "themes": null,
  "previous_version": "1.1.0",
  "previous_ref": "v1.1.0",
  "previous_ref_type": "release",
  "previous_commit": null,
  "backup": "example_integration-20261220T203000000000"
}
```

This record, not `manifest.json`, decides whether Gitea Marketplace manages an integration. Cards and themes have records too: their `domain` is `card:<folder>` or `theme:<folder>`, `kind` says which, `filename` is a card's module and `themes` the names in a theme's files. The `previous_` keys and `backup` name the version before the last update and its copy in `.gitea_marketplace/backups/`, for **Roll back**; records from older versions simply have none.
