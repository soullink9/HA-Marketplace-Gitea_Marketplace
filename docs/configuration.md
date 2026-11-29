# Configuration

## Connecting a Gitea server

**Settings → Devices & services → Add integration → Gitea Marketplace** asks for:

| Field | Description |
|-------|-------------|
| Gitea URL | Base URL of the Gitea server, for example `https://gitea.example.com` or `https://example.com/gitea`. A trailing `/api/v1` is removed. |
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

### Several Gitea servers

Add the integration once per Gitea server (or per account). Each has its own URL, token, discovery, schedule and repository settings, and all their integrations are managed together. Repositories are identified by server and name, for example `gitea.example.com/owner/repository`, so the same name on two servers never mixes up.

## Settings

**Settings → Devices & services → Gitea Marketplace → Configure** has three parts.

### Settings

| Option | Default | Description |
|--------|---------|-------------|
| Update interval | 24 hours | How often repositories and releases are checked. |
| Discover repositories | On | List every repository the account owns, collaborates on or reaches through an organisation team, when it contains an integration. Off: only repositories added by hand, and those of installed integrations. |
| Include public repositories | On | With discovery on, also list the public repositories of every account on this Gitea server, when they contain an integration. Tick it off to see only the account's own repositories. On a large server this means more requests per sync; repositories without an integration are only read again when they change. |
| Include pre-releases | Off | Offer pre-releases when they are newer than the latest stable release. |
| Follow blueprint updates | On | Check the saved blueprints that have a source link for a newer version and offer it as an update (see [Blueprint updates](usage.md#blueprint-updates)). Blueprints are shared by all Gitea servers, so with several servers the first one set up with this on checks them, on its update interval. |

### Add a repository

Adds a repository by owner and name, for example a private repository discovery doesn't list, or a public one of another account while **Include public repositories** is off. Gitea is asked first whether the account can read it, so this needs the server to be reachable.

The optional branch or tag decides what is offered:

- empty: the latest release, or the default branch when there are no releases,
- a branch: that branch, as a development version that updates with every new commit,
- a tag: that tag, without updates.

### Remove a repository

Removes repositories added by hand. Integrations already installed from them stay installed and keep their update entities.
