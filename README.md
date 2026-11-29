# Gitea Marketplace

A Home Assistant integration that discovers, installs and updates custom integrations from your own Gitea server, public or private, the way the Home Assistant Marketplace (HACS) does it for GitHub.

Integrations that already work with the Marketplace work here unchanged: the same `custom_components/<domain>/` layout, `manifest.json`, `hacs.json`, tags and releases. Maintaining a private integration on Gitea feels like maintaining a public one on GitHub; only the source, the sign-in and self-hosting differ.

## Features

- Private and public repositories, signed in with a Gitea personal access token.
- Automatic discovery of the repositories the account can read and of every public repository on the server (an option), and repositories added by hand.
- Several integrations in one repository, each managed on its own.
- Latest stable release by default; pre-releases, specific tags and branches on request.
- Install, update and remove, with checks, a backup and rollback.
- Native Home Assistant update entities with release notes.
- A **Gitea Marketplace** panel in the sidebar to browse, search, install, update and remove integrations, read release notes and change settings.
- Several Gitea servers side by side.
- Runs entirely inside Home Assistant 2026.11 or later: no extra containers or services.
- No telemetry of any kind.

## Documentation

- [Installing Gitea Marketplace](docs/installation.md)
- [Configuration](docs/configuration.md)
- [Usage](docs/usage.md)
- [Marketplace conventions](docs/marketplace-conventions.md)
- [Privacy and Security](docs/privacy-and-security.md)
- [Development](docs/development.md) and [Contributing](CONTRIBUTING.md), including how to release
