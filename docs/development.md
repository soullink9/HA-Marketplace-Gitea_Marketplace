# Development

## Layout

```
custom_components/gitea_marketplace/
  __init__.py        set-up and unloading of each Gitea instance
  manifest.json      integration metadata; its "version" is the version
  config_flow.py     connecting a Gitea server, reauthentication, options
  const.py           constants and configuration keys
  api.py             Gitea REST API client
  models.py          repository, integration, release and install record data
  version.py         tag names, version comparison, latest release
  repository.py      repository discovery and metadata (manifest.json, hacs.json)
  coordinator.py     scheduled synchronisation, one per Gitea instance
  manager.py         shared state across instances: records, installer, lookups
  hacs.py            reads which integrations the Home Assistant Marketplace (HACS) manages
  icons.py           integration brand icons for the panel, from disk or Gitea
  storage.py         install records in Home Assistant storage
  installer.py       install, update, removal, backup and rollback
  blueprints.py      blueprint updates: versions, fetching sources, re-saving
  update.py          update entities (integrations and blueprints)
  sensor.py          status sensors
  diagnostics.py     diagnostics without credentials
  websocket.py       WebSocket commands for the panel (administrators only)
  panel.py           serves frontend/ and brand/, and registers the sidebar panel
  frontend/          the panel: plain JavaScript modules, no framework, no build
    gitea-marketplace.js   the <gitea-marketplace-panel> element: state, actions
    lib/                   WebSocket calls, HTML escaping, filters, confirmations, styles
    views/                 Repositories, Installed, Updates, Settings
    components/            integration card, icon, details, release list, confirm dialog
  strings.json       translations source; translations/en.json is a copy
  brand/             icon.png (256 px) and icon@2x.png (512 px), shown by Home Assistant
tests/               pytest tests with Home Assistant's test framework
tests/frontend/      panel tests for Node's built-in test runner
scripts/             shared CI steps (shell, and Python with the standard library only)
.gitea/workflows/    tests and releases on Gitea
.github/workflows/   tests and releases on the GitHub copy
docs/                documentation; docs/assets/icon.svg is the icon's source
```

The Gitea API is reached only through `api.py`; discovery, the installer and the entities never make HTTP requests themselves. The one other outside request is a blueprint's `source_url` that isn't on a configured Gitea server, which `blueprints.py` fetches with Home Assistant's own blueprint importer; tests mock those responses with `aioclient_mock`. Tests replace the client with an in-memory Gitea (`tests/fake_gitea.py`); `tests/test_api.py` tests the client itself against mocked HTTP responses.

## Tests

`scripts/install-test-tools.sh` and `scripts/test.sh` do what CI does. By hand, with Python 3.14 (what Home Assistant 2026.11 needs):

```
python -m venv .venv
. .venv/bin/activate
pip install -r requirements_test.txt
python -m pytest
```

`requirements_test.txt` pins `pytest-homeassistant-custom-component`, which brings the matching Home Assistant release. Gitea Marketplace supports Home Assistant 2026.11 and later (`homeassistant` in `hacs.json`), but the newest release of that test framework is built on Home Assistant 2026.10.4 and doesn't run with 2026.11 yet. Until a release for 2026.11 is out, the tests run on 2026.10.4; move the pin forward as soon as one is.

The panel's views are pure functions from state to HTML, so they are tested without a browser, with Node 20 or newer and no packages:

```
node --test tests/frontend/*.test.mjs
```

`frontend/package.json` only marks the files as ES modules for Node; nothing is installed from npm.

## The panel

The panel is served from `custom_components/gitea_marketplace/frontend/` as it is: no build step, no framework, no packages. It uses Home Assistant's theme variables for its colours, and talks to Home Assistant only through the WebSocket commands in `websocket.py`.

All text that comes from a repository (names, descriptions, release notes) is escaped before it is shown, and only http and https links are made clickable. Release notes are shown as plain text.

## CI and releases

See [Contributing](../CONTRIBUTING.md#continuous-integration).

## The icon

`docs/assets/icon.svg` is the source of the brand icon. After changing it, render it as transparent PNGs of 256 and 512 pixels into `custom_components/gitea_marketplace/brand/icon.png` and `icon@2x.png`, for example with `rsvg-convert -w 256 -h 256` and `-w 512 -h 512`. Home Assistant shows these for the integration (Settings > Devices & services, the update entities). `tests/test_brand.py` checks that both exist with the right size.

## Translations

`strings.json` is the source. Copy it to `translations/en.json` after changing it; the tests use the copy.
