# Troubleshooting

## Debug logging

Turn on **Enable debug logging** on **Settings → Devices & services → Gitea Marketplace**, reproduce the problem, then turn it off again: Home Assistant offers the log as a download. Or add this to `configuration.yaml` and restart:

```yaml
logger:
  logs:
    custom_components.gitea_marketplace: debug
```

The log never contains your access token. Before posting it in an issue, check it for your Gitea address and repository names if those are private.

**Download diagnostics** on the same page gives a file with the settings and what each repository offers, without the token, the server's address or the account.

## Common questions

**Setup says "Could not reach the Gitea server", but the address opens in the browser.**
The address probably redirects, for example from `http://` to `https://` or to a path with a trailing part. Gitea Marketplace never follows a redirect, so the token can't end up somewhere else: enter the address the browser ends up on. An entry set up earlier with such an address can be changed with **Reconfigure**.

**"The access token belongs to a different account."**
The username must be the account the token was created for. Use that account's login name.

**A repository doesn't show up.**
It must contain an integration (`custom_components/<domain>/manifest.json`, or `content_in_root` in `hacs.json`), or have a `hacs.json` and be a dashboard card or a theme as [Usage](Usage.md#dashboard-cards) describes. Without discovery, or for a public repository of another account with **Include public repositories** off, add it by hand. Repositories are read on the update interval; **Check for updates** syncs now.

**An integration has no Install button.**
The Home Assistant Marketplace manages it: update it there. See [Usage](Usage.md#integrations-managed-by-the-home-assistant-marketplace).

**Install refuses the integration.**
The message says why: a release that needs a newer Home Assistant, an archive that isn't safe to unpack, or a `manifest.json` whose domain doesn't match its folder. Nothing was changed.

**I updated, but the old version still runs.**
Integrations load when Home Assistant starts. Restart: the **Restart required** repair under **Settings → System → Repairs** has a **Restart** button.

**I installed a card, but the dashboard says "Custom element doesn't exist".**
Reload the dashboard (the browser loads resources once). If it still fails, open the card's details in the panel: they say when the card isn't a dashboard resource, for example because your resources are kept in YAML, and what to add.

**I installed a theme, but it isn't in the list.**
`configuration.yaml` must include the themes folder (`frontend:` → `themes: !include_dir_merge_named themes`); the theme's details show the lines. Add them and restart once.

**The update failed with "The Backup integration is not set up".**
The **Back up** switch in the update dialog was on, but Home Assistant has no Backup integration to make the backup. Nothing was changed. Update with the switch off (the previous version is still kept for **Roll back**), or set up backups under **Settings → System → Backups**.

**A sensor I just enabled shows Unknown.**
Home Assistant fills in newly enabled entities when it reloads the integration, about 30 seconds later. That is normal.

## Known limitations

- **Integrations, dashboard cards and themes.** Python scripts, AppDaemon apps and templates from the Home Assistant Marketplace's other categories are not supported.
- **A restart after every install, update or removal of an integration.** Home Assistant loads integration code only when it starts; Gitea Marketplace never reloads an integration in place. Cards and themes need no restart.
- **Gitea and GitHub only.** Other forges (GitLab, Forgejo, Codeberg) are not supported or tested.
- **Cards need a dashboard resource.** With resources kept in YAML, Gitea Marketplace doesn't add them; the card's details show what to add.
- **One roll back.** Only the version before the last update is kept, so **Roll back** goes one step back (and forward again), not further. To go back further, pick an older release in the panel.
- **One copy of each integration.** `custom_components` holds one folder per domain, so the same integration can't be installed from two servers or repositories at once.
- **Blueprints need a link.** Only blueprints imported from a link (with a `source_url`) are checked for updates, and only automation and script blueprints that Home Assistant has loaded.
- **English only.** The integration, the panel and the docs are in English.
- **No downgrades from an update entity.** An update entity only ever offers a newer version; to go back, use **Roll back** or pick an older release in the panel.

## Known issues

- On Gitea servers that keep release attachments in object storage, attachment downloads are redirected there. Gitea Marketplace follows that one kind of redirect, without the token (see [Privacy](Privacy.md#security)).
