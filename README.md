# Disclosure

> This project was primarily created for personal use and for my family. While I may provide updates, they are not
> guaranteed. However, if you've stumbled upon this and find it interesting, feel free to download and use it. I
> had a great time building this and hope you enjoy it.
>
> Note: Built with the assistance of Claude.ai. I'm putting it here now so you don't have to hunt for it below.

<p align="center">
  <img src="docs/images/logo.png" alt="soullink9 logo" width="200">
</p>

# Gitea Marketplace (GMP)

Gitea Marketplace discovers, installs and updates custom integrations, dashboard cards and themes from your own Gitea server, and from private GitHub repositories, the way the Home Assistant Marketplace does it for public GitHub repositories. It is for people who keep their own (or their family's) integrations, cards and themes on a self-hosted Gitea and want them in Home Assistant with real update entities, without publishing them on GitHub.

[![Open your Home Assistant instance and open this repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=soullink9&repository=HA-Marketplace-Gitea_Marketplace&category=integration)

[![Open your Home Assistant instance and start setting up GMP.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=gitea_marketplace)

- **Works with Home Assistant Marketplace repositories as they are:** the same `custom_components/<domain>/` layout, `manifest.json`, `hacs.json`, tags and releases, so a private integration on Gitea is maintained like a public one on GitHub.
- **Private and public repositories,** on Gitea or GitHub, read with a personal access token that only needs read access.
- **Automatic discovery** of the repositories the account can read, and optionally every public repository on the server, plus repositories you add by hand.
- **Dashboard cards and themes too:** a card is installed and added as a dashboard resource for you, a theme is checked and loaded, and neither needs a restart ([how a card or theme repository is laid out](docs/Usage.md#dashboard-cards)).
- **Several integrations in one repository**, and several Gitea servers and GitHub accounts side by side.
- **Latest stable release by default;** pre-releases, a specific tag or a branch when you ask for it.
- **Safe installs and updates:** every change is confirmed first, archives are checked, and each update keeps a backup and rolls back if it fails.
- **One-click roll back:** after an update, **Roll back to <version>** puts the previous version back from the copy kept at the update, and the update dialog's **Back up** switch makes a full Home Assistant backup first.
- **Native update entities** with release notes under **Settings → Updates**.
- **Card and theme icons:** a dashboard card or theme shows its own icon when its repository has an `icon.png` or `brand/icon.png` ([Icons](docs/Usage.md#icons)).
- **Blueprint icons:** a blueprint shows its own icon when a PNG sits next to its file, as `<blueprint>.png` or `icon.png` ([how to set up a blueprint repository](docs/Usage.md#blueprint-icons)).
- **Updates for your blueprints too:** every blueprint imported from a link is checked against its source (GitHub, also private, a gist, the community forum or a private Gitea) and a newer version is offered as an update.
- **Blueprints ready to install:** the blueprints in your Gitea and GitHub repositories that you haven't installed yet are listed under **Not installed**, and install in one step.
- **A Gitea Marketplace panel** in the sidebar with a clean list of your integrations (installed, available, and those the Home Assistant Marketplace manages), dashboard cards, themes and blueprints (installed or not), to search, install, update, roll back and remove them. The details show the release notes and the repository's README.
- **One-click restart:** the "Restart required" repair after an install or update of an integration has a Restart button.
- **Plays well with the Home Assistant Marketplace:** integrations it manages are recognised and left to it, and when it has an update for one, the panel flags it with a button that opens the integration's page there (or lets you take control). Every Gitea server and GitHub account you added is checked for them too, so a release that is on your Gitea but not on GitHub yet shows as well.
- Setup and settings are done entirely in the UI, with no YAML or extra packages.

Each Gitea server or GitHub account you add appears as a device with two status sensors; every integration, card and theme installed through Gitea Marketplace gets its own update entity. An integration runs inside Home Assistant with full access to it, and a card in the browser of everyone who opens a dashboard, so only install from repositories you trust, also on your own Gitea.

## What it looks like

![The Integrations tab: installed integrations with an Update button, available ones, and those the Home Assistant Marketplace manages](docs/images/panel-light.png)

The details of an integration, in a dark theme, and the list on a phone:

<p>
  <img src="docs/images/panel-dark.png" alt="The details of an integration in a dark theme: versions, links, Update, Roll back and Remove, and the release notes" width="68%">
  <img src="docs/images/panel-phone.png" alt="The Integrations tab on a phone" width="28%">
</p>

## Use cases

- **Your own integrations, private:** keep the integrations you write for your home on your own Gitea and install and update them like any from the Home Assistant Marketplace, without publishing them.
- **Your own cards and themes:** keep the dashboard cards and themes you make on your Gitea and roll them out to every Home Assistant at home, with updates.
- **A family or a club:** share integrations among a few Home Assistant installations through one Gitea server, each with its own read-only token.
- **Testing before a release:** follow a development branch, or offer pre-releases, on a test Home Assistant while everyone else stays on stable releases.
- **A mirror of public repositories:** mirror the GitHub repositories you rely on to your Gitea and install from there, for example on a network without internet access.
- **Blueprint updates:** be told when a blueprint you imported from GitHub, a gist, the community forum or your Gitea has a new version, and update it in one step.

## Install

**Needs:** Home Assistant 2026.12 or newer.

1. **Download.** Install from the Marketplace (**Settings → Marketplace**, as a custom repository; the first button above does this), or copy `custom_components/gitea_marketplace` into `/config/custom_components/` and restart.
2. **Add the integration.** Settings → Devices & services → Add integration → **Gitea Marketplace**.
3. **Configure.** Pick a Gitea server (address, account and an access token with `read:repository` and `read:user`) or GitHub (a read-only access token); then choose discovery, the update interval and pre-releases under **Configure**, where every setting lives. [Settings](docs/Settings.md) explains each option.

## Documentation

The other pages here cover everything else:

| Page | What's in it |
|---|---|
| [Installation](docs/Installation.md) | What you need, installing from the Marketplace or by hand, adding the integration, updating, removing |
| [Settings](docs/Settings.md) | Connecting a Gitea server or GitHub, the access tokens, every option on the Configure form |
| [Usage](docs/Usage.md) | The panel, what is offered, installing, updates, blueprint updates, backups, removing |
| [Entities](docs/Entities.md) | The status sensors and update entities, with their IDs and attributes |
| [Dashboards and Automations](docs/Dashboards-and-Automations.md) | A card for pending updates and an automation that tells you about them |
| [Troubleshooting](docs/Troubleshooting.md) | Debug logging, diagnostics, common questions, known issues |
| [Privacy](docs/Privacy.md) | Every request it makes, telemetry (none), and security |
| [Home Assistant Marketplace conventions](docs/Marketplace-Conventions.md) | The repository conventions Gitea Marketplace follows |
| [Development](docs/Development.md) | How it is built and tested, the file structure and the release files |

## Privacy and Security

No accounts, API keys from outside services or tracking. Gitea Marketplace talks only to the Gitea servers and GitHub accounts you add, sending your access token and requests for repositories, releases and files (blueprints among them); it never writes to them. Installed cards are served by Home Assistant without a login, like `/local/`, and a full backup before an update goes wherever your automatic backups go. With **Follow blueprint updates** on, it also downloads the link each saved blueprint was imported from, without a token, and lists the other files of a public GitHub repository it came from. Tokens are stored only in the config entry and never appear in logs, the panel or diagnostics; GitHub downloads that redirect to another host never carry the token. There is no telemetry, and the repository's workflows turn off the GitHub CLI's opt-out telemetry; see [Privacy](docs/Privacy.md) and [SECURITY.md](SECURITY.md).

## Contributing

Bug reports and pull requests are welcome: [open an issue](https://github.com/soullink9/HA-Marketplace-Gitea_Marketplace/issues/new/choose). [Development](docs/Development.md) explains how it is built and tested, and [CONTRIBUTING.md](CONTRIBUTING.md) how changes are made.

## Credits

- [Gitea](https://about.gitea.com) (MIT License): the server and REST API that repositories, releases and archives come from.
- [GitHub REST API](https://docs.github.com/en/rest): the second source, for private GitHub repositories.
- The Home Assistant Marketplace (part of Home Assistant, Apache License 2.0) and [`hacs/integration`](https://github.com/hacs/integration) (MIT License), which it grew out of: the repository layout, `hacs.json` keys and release conventions Gitea Marketplace follows, so integrations made for it work here unchanged. Gitea Marketplace contains none of their code.

Gitea Marketplace is not affiliated with or endorsed by Gitea, GitHub, Home Assistant, the Open Home Foundation or the Home Assistant Marketplace. The icon and the pictures of the update entities are original artwork made for this project. Everything else was written for this project, with help from Claude, Anthropic's AI model.

## License

[MIT License](custom_components/gitea_marketplace/LICENSE). You may use, copy, change and share this integration freely, as long as you keep the copyright notice.
