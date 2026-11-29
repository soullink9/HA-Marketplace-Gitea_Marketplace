# Privacy and Security

## No telemetry

Gitea Marketplace sends no usage data, analytics, crash reports or anything else anywhere. It only talks to the Gitea servers you configure, and only to read repositories, releases, tags, files and archives. It never writes to Gitea.

The one exception is **Follow blueprint updates** (on by default): it reads the `source_url` of each saved blueprint, the link you imported it from, once per update interval. For a blueprint from GitHub, a gist or the community forum, that is a plain download from that site, the same request **Re-import blueprint** makes, with no token and nothing about your installation. Turn the option off to stop it.

Integration icons are fetched by Home Assistant from your Gitea server (or read from `custom_components`) and handed to the panel as image data, so the browser asks no outside icon service, such as Home Assistant's brands server, which would learn which integrations you look at.

The same holds for the repository's CI: the workflows set `DO_NOT_TRACK=1` and `PIP_DISABLE_PIP_VERSION_CHECK=1`, so pip doesn't check PyPI for a newer version of itself, and use no tools that report usage.

### Related settings outside Gitea Marketplace

These are not part of Gitea Marketplace, but they are in the picture and have automatic outside contact you may want off:

- **Home Assistant analytics** is opt-in. Check that it is off under **Settings → System → Analytics**.
- **Gitea's update checker** contacts `dl.gitea.com` to look for new Gitea versions. Turn it off in Gitea's `app.ini`:

  ```ini
  [cron.update_checker]
  ENABLED = false
  ```

## Credentials

- The access token is stored in the config entry, Home Assistant's storage for credentials (`.storage/core.config_entries`).
- It only travels in the `Authorization` header to the configured Gitea server, also for release downloads, which always go to the configured address. A blueprint's source is read with a token only when its link is on that same server; any other link is fetched without one.
- It is never written to logs, sensor attributes, diagnostics (where it is redacted) or responses to the panel.
- Use a token with only `read:repository` and `read:user`, best of a dedicated Gitea account that can only read the repositories you want to offer.

## Repository code is third-party code

An integration runs inside Home Assistant with full access to it. Gitea Marketplace treats every repository as untrusted, also on your own Gitea:

- HTTPS certificates are verified unless you turn that off for a server.
- Nothing is installed without an explicit confirmation, including newly discovered integrations; nothing is removed without one either.
- Updates are only offered for newer versions; there are no automatic downgrades.
- Archives are checked before anything is written: no absolute paths, no `..`, no links, at most 10,000 entries and 250 MB.
- `manifest.json` must be valid, its `domain` a valid Home Assistant domain matching its directory, and the integration a package.
- A directory in `custom_components` that Gitea Marketplace didn't install, or installed from another repository, is not replaced without confirmation.
- An integration the Home Assistant Marketplace manages is not installed over at all, unless you take control of it after a not-recommended warning. The Home Assistant Marketplace's own data (`.storage/marketplace.repositories`) is only read, never changed.
- Icons are shown only when they are PNG files of at most 512 KB, as data from Home Assistant, never as a link the repository chooses.
- Updates keep a backup and roll back when they fail.
- Downloaded code is never imported or run, and no shell commands are used. Home Assistant loads the code only after you restart it.
- Install records track which repository each integration came from.

Blueprints are YAML, not code, but an automation made from one can do anything an automation can. A blueprint update is never installed by itself: it is only offered, it must be valid and for the same domain (automation, script) as the saved one, and the old file is kept as a backup.
