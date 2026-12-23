# Settings

All settings live here, on the integration: the panel has no settings of its own.

**Settings → Devices & services → Add integration → Gitea Marketplace** first asks where integrations and blueprints come from: **A Gitea server** or **GitHub**. Add one entry per Gitea server or account, and one per GitHub account; all of them are managed together.

## Connecting a Gitea server

**A Gitea server** asks for:

| Field | What it is |
|---|---|
| Gitea URL | Base URL of the Gitea server, for example `https://gitea.example.com` or `https://example.com/gitea`. A trailing `/api/v1` is removed. It must be the final address: one that redirects (such as `http://` to `https://`) is refused. |
| Username | The Gitea account the access token belongs to. It must match the token's account. |
| Access token | A Gitea personal access token (see below). |
| Update interval | How often repositories and releases are checked, in hours (1 to 168, default 24). |
| Verify the SSL certificate | On by default. Turn it off only for a server with a self-signed certificate you trust. |

The token is checked against the server before anything is saved. It is kept in the config entry, Home Assistant's storage for credentials, and is never written to logs, sensors, diagnostics or the panel.

### The access token

Create the token in Gitea under **Settings → Applications → Generate new token** with these scopes:

- `read:repository`, to list repositories and read releases, tags and files,
- `read:user`, to check which account the token belongs to.

Nothing else is needed: Gitea Marketplace never writes to Gitea. Best is a dedicated Gitea account that can only read the repositories you want to offer in Home Assistant.

When Gitea rejects the token later (it was revoked or expired), Home Assistant asks for a new one under **Settings → Devices & services**.

### Changing the address or token

**Settings → Devices & services → Gitea Marketplace →** (the entry's menu) **→ Reconfigure** changes the address, the token and the certificate check. The address must still lead to the same server (same host, port and path), for example when it moved from `http://` to `https://`: installed integrations are tied to the server they came from. For a different server, add a new entry.

### Several Gitea servers

Add the integration once per Gitea server (or per account). Each has its own URL, token, discovery, schedule and repository settings, and all their integrations are managed together. Repositories are identified by server and name, for example `gitea.example.com/owner/repository`, so the same name on two servers never mixes up.

## Connecting GitHub

**GitHub** asks for an access token and the update interval. The token is checked with GitHub before anything is saved, and the entry is named after the account it belongs to (`<account> @ github.com`). Integrations and blueprints in that account's private repositories then work exactly like those on a Gitea server: the same discovery, install, update entities and backups.

### The GitHub token

Create it on GitHub under **Settings → Developer settings → Personal access tokens**:

- **Fine-grained token** (recommended): choose the repositories to offer (or all), and give **Contents: Read-only** (Metadata: Read-only comes with it). Nothing else.
- **Classic token:** the `repo` scope for private repositories, or no scope at all for public ones only.

Gitea Marketplace never writes to GitHub. The token is stored in the config entry like a Gitea token, and is never shown again. When GitHub rejects it later (it was revoked or expired), Home Assistant asks for a new one; **Reconfigure** changes it at any time.

### What is different on GitHub

- **Discovery** lists the repositories the token can read. There is no **Include public repositories** switch, because GitHub can't list every public repository; add a public repository of another account by hand.
- Integrations that the Home Assistant Marketplace already manages are still left to it, as on Gitea.
- GitHub limits a token to 5,000 requests an hour. A daily sync of a few dozen repositories uses a small part of that; when the limit is used up, the sync says so and the next one catches up.

## Settings

**Settings → Devices & services → Gitea Marketplace → Configure** (on each Gitea server or GitHub entry) has three parts. Saving reloads that entry, which syncs it at once.

### Settings

| Option | Default | What it does |
|---|---|---|
| Update interval | 24 hours | How often repositories and releases are checked. |
| Discover repositories | On | List every repository the account owns, collaborates on or reaches through an organisation team, when it contains an integration. Off: only repositories added by hand, and those of installed integrations. |
| Include public repositories | On | Gitea only. With discovery on, also list the public repositories of every account on this Gitea server, when they contain an integration. Tick it off to see only the account's own repositories. On a large server this means more requests per sync; repositories without an integration are only read again when they change. Blueprints are looked for in the same repositories. |
| Include pre-releases | Off | Offer pre-releases when they are newer than the latest stable release. |
| Follow blueprint updates | On | Check the saved blueprints that have a source link for a newer version and offer it as an update (see [Blueprint updates](Usage.md#blueprint-updates)). Blueprints are shared by all entries, so with several the first one set up with this on checks them, on its update interval. A blueprint linked to a Gitea server or GitHub account set up here is read with its token, so private repositories work. Also offers the blueprints in your repositories that are not installed yet (see [Blueprints that are not installed yet](Usage.md#blueprints-that-are-not-installed-yet)). |

### Add a repository

Adds a repository by owner and name, for example a private repository discovery doesn't list, or a public one of another account while **Include public repositories** is off. The server (Gitea or GitHub) is asked first whether the account can read it, so this needs it to be reachable.

The optional branch or tag decides what is offered:

- empty: the latest release, or the default branch when there are no releases,
- a branch: that branch, as a development version that updates with every new commit,
- a tag: that tag, without updates.

### Remove a repository

Removes repositories added by hand. Integrations already installed from them stay installed and keep their update entities.

## Choosing values

- **Update interval:** a day suits most setups; releases rarely need to show up within the hour. A shorter interval means more requests to Gitea, one set per repository on every sync. **Check for updates** on any update entity syncs at once.
- **Discovery** with **Include public repositories** shows everything installable on the server. On a large shared server, tick **Include public repositories** off and add the few public repositories you want by hand.
- **Pre-releases:** leave them off unless you test integrations before they are released.
