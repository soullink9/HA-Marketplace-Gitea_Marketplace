# Dashboards and Automations

Everything here uses Home Assistant's built-in cards and automations; nothing extra to install.

## A card with what needs updating

Home Assistant's own **Settings → Updates** already lists every update from Gitea Marketplace. For a dashboard, an **Entities** card that only shows updates that are available:

```yaml
type: entity-filter
entities:
  - entity: update.example_integration
  - entity: update.blueprint_motion_light
state_filter:
  - "on"
card:
  type: entities
  title: Updates from Gitea
show_empty: false
```

A **Tile** card on `sensor.gitea_marketplace_<server>_updates` shows the number of updates per server (integrations, cards and themes).

## Notify me when an update is available

```yaml
alias: Gitea Marketplace update available
triggers:
  - trigger: numeric_state
    entity_id: sensor.gitea_marketplace_gitea_example_com_updates
    above: 0
actions:
  - action: persistent_notification.create
    data:
      title: Integration updates
      message: >-
        Updates from Gitea: {{ state_attr('sensor.gitea_marketplace_gitea_example_com_updates', 'domains') | join(', ') }}
```

Change the sensor to yours (see [Entities](Entities.md)). Installing an update is better left to you: Gitea Marketplace never installs anything on its own, and an update needs a restart.

## Blueprints

Gitea Marketplace ships no blueprints of its own. It follows the blueprints you import (see [Usage](Usage.md#blueprint-updates)).
