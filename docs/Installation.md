# Installation

**Needs:** Home Assistant 2026.12 or newer, and a Gitea server Home Assistant can reach over HTTP or HTTPS, or a GitHub account. Gitea Marketplace runs entirely inside Home Assistant: no extra containers, services or packages.

## From the Home Assistant Marketplace

1. Open **Settings → Marketplace**, choose **Custom repositories**, and add `https://github.com/soullink9/HA-Marketplace-Gitea_Marketplace` as an *Integration*. The **Open in the Marketplace** button in the [README](../README.md) does this for you.
2. Install **Gitea Marketplace**. The first install of an integration that is set up in the UI needs no restart.

The Home Assistant Marketplace then manages Gitea Marketplace, and Gitea Marketplace leaves it to it.

## By hand

1. Download `gitea_marketplace.zip` from the [latest release](https://github.com/soullink9/HA-Marketplace-Gitea_Marketplace/releases/latest).
2. Unpack it into `/config/custom_components/`. It holds one folder, `gitea_marketplace`, so `manifest.json` ends up at `/config/custom_components/gitea_marketplace/manifest.json`.
3. Restart Home Assistant.

## Adding the integration

Go to **Settings → Devices & services → Add integration** and pick **Gitea Marketplace**. It asks whether to connect a Gitea server or GitHub, then for the address, account and an access token (GitHub: only the token); [Settings](Settings.md) explains each field and the token's scopes. Add it once per Gitea server or account, and once per GitHub account.

If the address you enter redirects somewhere else (for example `http://` to `https://`), setup fails with "Could not reach the Gitea server": enter the address it redirects to. To change the address, token or certificate check later, use **Reconfigure** on the integration's menu under **Settings → Devices & services**.

## Updating

An update shows up under **Settings → Updates** (from the Home Assistant Marketplace, or from Gitea Marketplace itself once its repository is on your Gitea). Updates need a restart: the **Restart required** repair under **Settings → System → Repairs** has a button for it.

Gitea Marketplace can also manage itself once its repository is on your Gitea: it then shows up like any other integration, with an update entity. Because it was installed another way first, the first install from Gitea asks to confirm replacing the existing folder.

## Removing

1. Under **Settings → Devices & services → Gitea Marketplace**, delete each Gitea server's and GitHub account's entry. Integrations, cards and themes it installed stay installed; remove them first in the panel if you want them gone (a card's dashboard resource goes with it then).
2. Remove Gitea Marketplace in the Home Assistant Marketplace, or delete `/config/custom_components/gitea_marketplace/` by hand, and restart.
3. Optionally delete `/config/.gitea_marketplace/` (backups) and `/config/.storage/gitea_marketplace.installed` (install records).
