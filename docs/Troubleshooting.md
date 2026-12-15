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
It must contain an integration (`custom_components/<domain>/manifest.json`, or `content_in_root` in `hacs.json`). Without discovery, or for a public repository of another account with **Include public repositories** off, add it by hand. Repositories are read on the update interval; **Check for updates** syncs now.

**An integration has no Install button.**
The Home Assistant Marketplace manages it: update it there. See [Usage](Usage.md#integrations-managed-by-the-home-assistant-marketplace).

**Install refuses the integration.**
The message says why: a release that needs a newer Home Assistant, an archive that isn't safe to unpack, or a `manifest.json` whose domain doesn't match its folder. Nothing was changed.

**I updated, but the old version still runs.**
Integrations load when Home Assistant starts. Restart: the **Restart required** repair under **Settings → System → Repairs** has a **Restart** button.

**A sensor I just enabled shows Unknown.**
Home Assistant fills in newly enabled entities when it reloads the integration, about 30 seconds later. That is normal.

## Known limitations

- **Integrations only.** Gitea Marketplace installs integrations (`custom_components/<domain>/`). Dashboard cards, themes, Python scripts, AppDaemon apps and templates from the Home Assistant Marketplace's other categories are not supported.
- **A restart after every install, update or removal.** Home Assistant loads integration code only when it starts; Gitea Marketplace never reloads an integration in place.
- **Gitea only.** Other forges (GitHub, GitLab, Forgejo) are not supported or tested; the Home Assistant Marketplace covers GitHub.
- **One copy of each integration.** `custom_components` holds one folder per domain, so the same integration can't be installed from two servers or repositories at once.
- **Blueprints need a link.** Only blueprints imported from a link (with a `source_url`) are checked for updates, and only automation and script blueprints that Home Assistant has loaded.
- **English only.** The integration, the panel and the docs are in English.
- **No downgrades from an update entity.** An update entity only ever offers a newer version; to go back, pick an older release in the panel.

## Known issues

- On Gitea servers that keep release attachments in object storage, attachment downloads are redirected there. Gitea Marketplace follows that one kind of redirect, without the token (see [Privacy](Privacy.md#security)).
