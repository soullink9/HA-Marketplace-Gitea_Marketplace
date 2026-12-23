# Privacy

Gitea Marketplace needs no account anywhere, sends no usage data and has no tracking. It talks only to the Gitea servers and GitHub accounts you configure, and only reads from them; it never writes to Gitea or GitHub. The one other request is optional: checking the source of your saved blueprints (and listing the other blueprints in the same public GitHub repository).

## What is sent where

| Sent to | What is sent | Why | How often |
|---|---|---|---|
| Your Gitea server (the address you entered) | Your access token, in the `Authorization` header; requests for repositories, releases, tags, files and archives | Listing what can be installed, checking for updates, downloading an integration you chose to install, reading its icon, and its README with the images in it; finding blueprints in the same repositories, while **Follow blueprint updates** is on | On the update interval (default once a day), when you press **Check for updates**, and when you install or open an integration, or unfold its README, in the panel |
| GitHub's API, `api.github.com` (only if you add a GitHub account) | Your GitHub access token, in the `Authorization` header; requests for repositories, releases, tags, files and archives | The same as for a Gitea server, for that account's repositories | The same as for a Gitea server |
| GitHub's download hosts (`codeload.github.com`, and the storage release attachments live on), only with a GitHub account | The download request GitHub redirects to, **without** your token (GitHub signs the link itself) | Downloading the archive or attachment of an integration you install or update | When you install or update an integration from GitHub |
| Object storage your Gitea server redirects release attachments to (only if Gitea is set up that way) | The download request, **without** your token | Downloading a release attachment (`zip_release` integrations) | When you install or update such an integration |
| The `source_url` of each saved blueprint (GitHub, a gist, the community forum, any link you imported from) | A plain download of that link, with no token and nothing about your installation, the same request **Re-import blueprint** makes. A link on a Gitea server or GitHub account you set up goes through its API with that token instead, so private repositories work | Checking for a newer version of the blueprint, and reading its icon (a PNG next to the blueprint file at the same place, see [Blueprint icons](Usage.md#blueprint-icons)) | On the update interval and once after Home Assistant starts, while **Follow blueprint updates** is on |
| GitHub's API, `api.github.com`, for a blueprint followed from a **public** GitHub link (no GitHub account needed) | A request without any token for the list of files in the blueprint's folder, and for the blueprint files in it that changed | Offering the other blueprints of that repository under **Not installed** (see [Blueprints that are not installed yet](Usage.md#blueprints-that-are-not-installed-yet)) | With the blueprint checks above |

To ask less of each server, answers that say how to check for changes (an `ETag` or `Last-Modified` header) are kept in Home Assistant's memory, at most 16 MB per server or account, and the next request for the same thing sends `If-None-Match` / `If-Modified-Since` instead of reading it again. They are never written to disk and are gone after a restart. Downloads are never kept.

Release notes and blueprint descriptions can hold images; the panel shows them as links and never loads them, so opening an integration's details asks no image host anything.

A README is read only when you unfold it. Images in it that are files of the same repository are fetched by Home Assistant, from the Gitea server or GitHub the repository is on, and handed to the panel as image data. All others (badges, images on other sites) stay links. So unfolding a README contacts nobody but that server, and your browser contacts only your Home Assistant.

The icons of integrations, cards and themes are fetched by Home Assistant from your Gitea server or GitHub (or, for an installed integration, read from `custom_components`) and handed to the panel as image data, so your browser asks no outside icon service, such as Home Assistant's brands server, which would learn which integrations you look at. The icons of the update entities in **Settings → Updates** come from your Home Assistant too: the installed integration's own `brand/icon.png`, the icon Home Assistant read from the card's or theme's repository, or a picture that ships with Gitea Marketplace, through a signed link that works only while Home Assistant runs. Nothing is asked of Home Assistant's brands server for them.

**Dashboard cards** are served by your Home Assistant at `/gitea_marketplace_files/` (the files in `<config>/www/gitea_marketplace/`), without a login, the same way `/local/` serves `www/`: dashboards load their resources before anyone signs in. Put nothing private in that folder. Installing a card adds it to your dashboard resources, and removing it takes it out again; no other dashboard setting is touched, and resources kept in YAML are never edited.

**Full backups before an update** (the **Back up** switch in the update dialog) are made by Home Assistant with the settings of your automatic backups, so they go wherever those go, which can include Home Assistant Cloud or another backup location you set up. Gitea Marketplace only asks for the backup; it sends it nowhere itself. The copy kept for **Roll back** never leaves `<config>/.gitea_marketplace/backups/`.

The download counts in the panel are the numbers Gitea and GitHub already include in each release (the `download_count` of its attachments). Gitea Marketplace only shows them; it keeps no count of its own and reports nothing. As with any download, installing a release attachment is counted by that server.

## Telemetry

There is none, in the integration or in the repository's workflows and tools. Every workflow sets `GH_TELEMETRY=false` and `DO_NOT_TRACK=1`, and a test (`tests/test_release.py`) fails if a workflow lacks either. What was checked:

| Source | Status |
|---|---|
| GitHub CLI (`gh`), used by the GitHub release workflow | Telemetry on by default; off via `GH_TELEMETRY` and `DO_NOT_TRACK` |
| `actions/checkout` on pull requests to a public repository | Sends a "stale merge" report that can't be turned off; workflows that run on pull requests fetch with plain `git` instead |
| hassfest, the Home Assistant Marketplace check (HACS action), `actions/setup-python`, ruff | Checked clean |
| pip | Its version check is off (`PIP_DISABLE_PIP_VERSION_CHECK`). Installing from PyPI sends pip's User-Agent (OS, Python version), which feeds PyPI's public download statistics; that is PyPI's server log and can't be switched off |

### Related settings outside Gitea Marketplace

These are not part of Gitea Marketplace, but they are in the picture and have automatic outside contact you may want off:

- **Home Assistant analytics** is opt-in. Check that it is off under **Settings → System → Analytics**.
- **Gitea's update checker** contacts `dl.gitea.com` to look for new Gitea versions. Turn it off in Gitea's `app.ini`:

  ```ini
  [cron.update_checker]
  ENABLED = false
  ```

## Security

### Your access tokens

The same rules hold for a Gitea token and a GitHub token:

- It is stored in the config entry, Home Assistant's storage for credentials (`.storage/core.config_entries`), and nowhere else.
- It travels only in the `Authorization` header to the configured Gitea server, or to `api.github.com`. Gitea release downloads always go to the configured address too, and a blueprint's source is read with the token only when its link is on that same server or GitHub account.
- GitHub serves archives and release attachments from other hosts through a redirect. The token is dropped on that redirect (Home Assistant's HTTP client never sends it to another host); GitHub's signed link takes its place.
- It never appears in logs, sensor attributes, the panel or diagnostics. Diagnostics also leave out the server's address and the account name.
- Use a token that can only read: on Gitea `read:repository` and `read:user`, best of a dedicated account that can only read the repositories you want to offer; on GitHub a fine-grained token with **Contents: Read-only** for just the repositories to offer. Neither can change anything.

### Connections

- HTTPS certificates are verified unless you turn **Verify the SSL certificate** off for a server. Turn it off only for a server with a self-signed certificate you trust: anyone between Home Assistant and that server could then read your token.
- API requests never follow redirects: an address that redirects (for example `http://` to `https://`) fails with "cannot connect", so the token can't be sent somewhere you didn't enter. Enter the final address.
- Release attachment downloads do follow redirects, because Gitea can serve attachments from object storage. The token is dropped when the redirect leads to another host.
- Every request has a timeout, and downloads have size limits.

### Repository code is third-party code

An integration runs inside Home Assistant with full access to it, and a dashboard card runs in the browser of everyone who opens a dashboard with it. Gitea Marketplace treats every repository as untrusted, also on your own Gitea:

- Nothing is installed without an explicit confirmation, including newly discovered integrations; nothing is removed without one either.
- Updates are only offered for newer versions; there are no automatic downgrades.
- Archives are checked before anything is written: no absolute paths, no `..`, no links, at most 10,000 entries and 250 MB.
- `manifest.json` must be valid, its `domain` a valid Home Assistant domain matching its directory, and the integration a package.
- A card or theme is installed only into its own folder (`www/gitea_marketplace/<folder>`, `themes/<folder>`), whose name may hold only letters, digits, `.`, `_` and `-`.
- A theme's files must be valid YAML without tags (no `!include`, `!secret` or `!env_var`, which could hand a file of your configuration to every user) and valid theme settings, so a broken theme can't stop Home Assistant from starting.
- A directory in `custom_components` that Gitea Marketplace didn't install, or installed from another repository, is not replaced without confirmation.
- An integration the Home Assistant Marketplace manages is not installed over at all, unless you take control of it after a not-recommended warning. The Home Assistant Marketplace's own data (`.storage/marketplace.repositories`) and the state of its update entities, which tell the panel which of these integrations have an update there, are only read, never changed.
- Icons are shown only when they are PNG files of at most 512 KB, as data from Home Assistant, never as a link the repository chooses.
- A README is third-party text: every character is escaped, only a short list of HTML tags is written anew without the author's scripts, styles or handlers, and links lead only to http and https addresses. Its images are shown only when they are image files of that same repository (at most 5 MB), as data from Home Assistant.
- Updates keep a backup and roll back when they fail.
- Downloaded code is never imported or run, and no shell commands are used. Home Assistant loads the code only after you restart it.
- Install records track which repository each integration came from.

Blueprints are YAML, not code, but an automation made from one can do anything an automation can. A blueprint update is never installed by itself: it is only offered, it must be valid and for the same domain (automation, script) as the saved one, and the old file is kept as a backup.

### Reporting a vulnerability

Report it privately through GitHub's **Report a vulnerability** button, as [SECURITY.md](../SECURITY.md) describes, never in a public issue.
