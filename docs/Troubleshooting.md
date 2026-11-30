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
Integrations load when Home Assistant starts. Restart; the repair under **Settings → System → Repairs** offers it.

**A sensor I just enabled shows Unknown.**
Home Assistant fills in newly enabled entities when it reloads the integration, about 30 seconds later. That is normal.

## Known issues

- On Gitea servers that keep release attachments in object storage, attachment downloads are redirected there. Gitea Marketplace follows that one kind of redirect, without the token (see [Privacy](Privacy.md#security)).
