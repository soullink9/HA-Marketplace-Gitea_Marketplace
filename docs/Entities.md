# Entities

Gitea Marketplace creates two kinds of entities: two status sensors per Gitea server, and an update entity for every integration, dashboard card and theme it installed and every blueprint imported from a link. Their names come from the integration's translations; you can rename any of them in Home Assistant.

## Status sensors

Each Gitea server is a device, **Gitea Marketplace <server>** (manufacturer Gitea, a service rather than hardware), with two sensors. For a server at `https://gitea.example.com` they are:

| Entity | Example ID | State | Attributes |
|---|---|---|---|
| Integrations | `sensor.gitea_marketplace_gitea_example_com_integrations` | How many integrations the server offers (cards and themes are not counted) | `domains`: their domains |
| Updates | `sensor.gitea_marketplace_gitea_example_com_updates` | How many integrations, cards and themes installed from this server have an update | `domains`: their domains, and `card:<folder>` or `theme:<folder>` for cards and themes |

Both are plain counts (no unit) and keep long-term statistics. They update after every sync and right after an install, update or removal. They carry domains only, never addresses, accounts or tokens.

## Update entities for integrations

Every integration installed by Gitea Marketplace gets `update.<domain>`, for example `update.example_integration`, named after the integration. It shows:

- the installed and the latest version (the latest is the installed one when nothing newer is offered, so nothing is ever downgraded),
- a release summary, the full release notes and a link to the release on Gitea,
- an **Install** button with progress, and a **Back up** switch that makes a full Home Assistant backup first ([Backups and rollback](Usage.md#backups-and-rollback)).

In **Settings → Updates** it shows the integration's own icon (its `brand/icon.png`), or a plain puzzle piece when the integration has none.

Attributes: `repository` (owner/name), `installed_ref` (the release, tag or branch installed), `development` (true for a branch install) and `kind` (`integration`, `card` or `theme`). The entity goes away when the integration is removed in Gitea Marketplace. After an update, restart Home Assistant; a repair says so.

## Update entities for cards and themes

A dashboard card gets `update.card_<folder>` and a theme `update.theme_<folder>`, for example `update.card_button_card` and `update.theme_ios_dark`, named after the card or theme, with everything an integration's has. In **Settings → Updates** they show the icon from their repository (`icon.png` or `brand/icon.png`, see [Icons](Usage.md#icons)), or Gitea Marketplace's icon without one. They need no restart after an update: a card's dashboard resource gets the new version, and themes are reloaded.

## Update entities for blueprints

Every saved blueprint that has a `source_url` gets `update.blueprint_<file name>`, for example `update.blueprint_motion_light`, named "<blueprint name> blueprint". It shows the saved and the source version, the source's description as release notes, a link to the source, and the **Back up** switch. In **Settings → Updates** it shows the blueprint's own icon when its source has one ([Blueprint icons](Usage.md#blueprint-icons)), otherwise a blueprint picture. Attributes: `blueprint_path`, `source_url`, and `problem` when the source can't be used (for example it needs a newer Home Assistant). **Install** saves the new version over the old one and reloads the automations and scripts that use it; no restart is needed. [Usage](Usage.md#blueprint-updates) explains how versions are read.

These entities exist only while **Follow blueprint updates** is on ([Settings](Settings.md#settings)).

## Entity IDs

Entity IDs follow Home Assistant's rules; renaming one in Home Assistant keeps its history. The unique IDs behind them never change, so an update of Gitea Marketplace never creates duplicates.
