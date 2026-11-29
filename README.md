# Gitea Marketplace

A Home Assistant integration that discovers, installs and updates custom integrations from your own Gitea server, public or private, the way the Home Assistant Marketplace does it for GitHub.

Integrations that already work with the Home Assistant Marketplace work here unchanged: the same `custom_components/<domain>/` layout, `manifest.json`, `hacs.json`, tags and releases. Maintaining a private integration on Gitea feels like maintaining a public one on GitHub; only the source, the sign-in and self-hosting differ.

## Features

- Private and public repositories, signed in with a Gitea personal access token.
- Automatic discovery of the repositories the account can read and of every public repository on the server (an option), and repositories added by hand.
- Several integrations in one repository, each managed on its own.
- Latest stable release by default; pre-releases, specific tags and branches on request.
- Install, update and remove, with checks, a backup and rollback.
- Native Home Assistant update entities with release notes.
- Updates for your blueprints too: every blueprint imported from a link is checked against its source, and a newer version is offered under **Settings → Updates**, from GitHub, a gist, the community forum or (also private) Gitea.
- A **Gitea Marketplace** panel in the sidebar to browse, search, install, update and remove integrations, with their icons, read release notes and change settings.
- Integrations the Home Assistant Marketplace already manages are recognised and left to it, with a discreet, not-recommended way to take control.
- Several Gitea servers side by side.
- Runs entirely inside Home Assistant 2026.11 or later: no extra containers or services.
- No telemetry of any kind.

## Documentation

- [Installing Gitea Marketplace](docs/installation.md)
- [Configuration](docs/configuration.md)
- [Usage](docs/usage.md)
- [Home Assistant Marketplace conventions](docs/marketplace-conventions.md)
- [Privacy and Security](docs/privacy-and-security.md)
- [Development](docs/development.md) and [Contributing](CONTRIBUTING.md), including how to release

## Credits

Gitea Marketplace builds on the work of these projects, and thanks the people behind them:

- [Home Assistant](https://github.com/home-assistant/core) (Apache License 2.0): the platform this integration runs in, and the helpers, update entities and frontend it uses.
- The Home Assistant Marketplace (part of Home Assistant, Apache License 2.0) and the community integration it grew out of, [`hacs/integration`](https://github.com/hacs/integration) (MIT License), by Joakim Sørensen ([@ludeeus](https://github.com/ludeeus)) and its contributors: the repository layout, `hacs.json` keys and release conventions that Gitea Marketplace follows, so integrations made for the Home Assistant Marketplace work here unchanged. Gitea Marketplace contains none of their code; [Home Assistant Marketplace conventions](docs/marketplace-conventions.md) records what it follows. It is not affiliated with or endorsed by either.
- [Gitea](https://github.com/go-gitea/gitea) (MIT License): the server and REST API that repositories, releases and archives come from.
- [AwesomeVersion](https://github.com/ludeeus/awesomeversion) (MIT License), by Joakim Sørensen: version parsing and comparison, the same library Home Assistant uses.
- [aiohttp](https://github.com/aio-libs/aiohttp) and [yarl](https://github.com/aio-libs/yarl) (Apache License 2.0), by aio-libs: HTTP requests to Gitea.
- [voluptuous](https://github.com/alecthomas/voluptuous) (BSD 3-Clause License): validation of settings and panel commands.
- [pytest-homeassistant-custom-component](https://github.com/MatthewFlamm/pytest-homeassistant-custom-component) (MIT License), by Matthew Flamm: the test framework, and [pytest](https://github.com/pytest-dev/pytest) (MIT License) under it.
- [Node.js](https://github.com/nodejs/node) (MIT License): its built-in test runner tests the panel.

All of these are used as published, through Home Assistant or the test requirements; none are copied into this repository. The brand icon was drawn for this project (`docs/assets/icon.svg`).

## License

Gitea Marketplace is released under the [MIT License](LICENSE).
