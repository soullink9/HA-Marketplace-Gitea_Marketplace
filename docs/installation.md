# Installing Gitea Marketplace

Gitea Marketplace is a custom integration. It runs entirely inside Home Assistant and needs no extra containers or services. It needs Home Assistant 2026.11 or newer; older versions are not supported.

## From a release

1. Download `gitea_marketplace.zip` from the [latest release](https://github.com/soullink9/HA-Marketplace-Gitea_Marketplace/releases/latest).
2. Unpack it into `<config>/custom_components/gitea_marketplace/`, so that `manifest.json` ends up at `<config>/custom_components/gitea_marketplace/manifest.json`.
3. Restart Home Assistant.
4. Go to **Settings → Devices & services → Add integration** and pick **Gitea Marketplace** (see [Configuration](configuration.md)).

## With the Marketplace (HACS)

The repository follows the Marketplace layout, so it can also be added as a custom repository of type *Integration* in the Marketplace, using its GitHub address.

## Updating Gitea Marketplace itself

Gitea Marketplace can manage itself once its repository is on your Gitea: it then shows up like any other integration, with an update entity. Because it was installed by hand at first, the first install from Gitea asks to confirm replacing the existing directory.
