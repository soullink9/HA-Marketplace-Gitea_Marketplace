# Privacy and Security

## No telemetry

Gitea Marketplace sends no usage data, analytics, crash reports or anything else anywhere. It only talks to the Gitea servers you configure, and only to read repositories, releases, tags, files and archives. It never writes to Gitea.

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
- It only travels in the `Authorization` header to the configured Gitea server, also for release downloads, which always go to the configured address.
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
- Updates keep a backup and roll back when they fail.
- Downloaded code is never imported or run, and no shell commands are used. Home Assistant loads the code only after you restart it.
- Install records track which repository each integration came from.
