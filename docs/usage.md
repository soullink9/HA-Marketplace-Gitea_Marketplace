# Usage

## The Gitea Marketplace panel

**Gitea Marketplace** in the sidebar (administrators only) shows the integrations of every configured Gitea server together:

- **Repositories**: every integration found, with its name, domain, repository, description, installed and available version and latest release date. Search by any of these, and filter by All, Not installed, Installed or Updates.
- **Installed**: the integrations Gitea Marketplace manages, with Details, Update and Remove, and **Check for updates**.
- **Updates**: the integrations with a newer version, with the current and available version, the release notes, a link to the release on Gitea and an Update button.
- **Details** (from any card): description, repository, current version, every release with its notes, other tags and the default branch, and **Install a specific version**.
- **Settings**: per Gitea server, the update interval, discovery, public repositories and pre-releases, repositories added by hand (add and remove), and **Refresh repository information**.

Every install, update and removal asks for confirmation first, and says what will be replaced, when a version is older than the installed one, or when it is a development version.

## What is offered

Gitea Marketplace reads the repositories of each configured Gitea server and offers every integration in them, following the [Marketplace conventions](marketplace-conventions.md):

- every `custom_components/<domain>/` with a valid `manifest.json` is one integration, so one repository can hold several,
- with `content_in_root` in `hacs.json`, the repository root is the integration,
- the version offered is the newest release that is not a draft (and not a pre-release, unless pre-releases are included),
- without releases, the default branch is offered as a development version, shown as `<branch>@<commit>`, unless `hide_default_branch` is set.

Tags may be named `1.2.0` or `v1.2.0`; both are version `1.2.0`.

Nothing is installed automatically, including newly discovered integrations.

## Installing

Installing downloads the archive of the chosen release, tag or branch (or the release's zip attachment with `zip_release`), checks it and copies the integration to `<config>/custom_components/<domain>/`:

- archives with paths outside the integration, links, or more than 250 MB of content are refused,
- `manifest.json` must be valid and its `domain` must match the directory,
- the integration must be a package (have `__init__.py`),
- the `homeassistant` minimum version from `hacs.json` must be met.

A directory in `custom_components` that Gitea Marketplace didn't install, or that was installed from another repository, is never replaced without confirmation. Once confirmed, Gitea Marketplace manages it from then on.

Downloaded code is never run during installation. Home Assistant loads it after a restart, and a repair issue under **Settings → System → Repairs** says when a restart is needed.

## Updates

Each integration installed by Gitea Marketplace gets an update entity, `update.<domain>`, under **Settings → Updates** like any other update:

- installed and latest version,
- release notes and a link to the Gitea release,
- an Install button with progress.

An update is offered only when the available version is newer than the installed one, so nothing is ever downgraded automatically. Development (branch) installs are offered an update for every new commit on their branch.

After an update, restart Home Assistant to load the new code. The integration is not reloaded in place.

To check for updates now, use the update entity's **Check for updates** (the `homeassistant.update_entity` action).

## Backups and rollback

Each update goes through a staging directory in `<config>/.gitea_marketplace/`. The old version is moved to `<config>/.gitea_marketplace/backups/` and the new one moved into place. If that fails, the old version is put back. The newest backup of each integration is kept; removing an integration also moves it there.

## Removing

Only integrations installed by Gitea Marketplace can be removed by it. Removing deletes `<config>/custom_components/<domain>/` (keeping a backup) and the install record. The integration's config entries stay until you delete them under **Settings → Devices & services**; a restart unloads the code.

## Status sensors

Each Gitea server has two sensors:

- **Integrations**: how many integrations it offers,
- **Updates**: how many installed integrations from it have an update.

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
  "source": "gitea_marketplace"
}
```

This record, not `manifest.json`, decides whether Gitea Marketplace manages an integration.
