# Tests

Python tests run Home Assistant itself in the test process (`pytest-homeassistant-custom-component`) with an in-memory
Gitea in place of the API client; none of them reach the network. Panel tests run with Node's built-in test runner,
without a browser or npm packages. See [CONTRIBUTING.md](../CONTRIBUTING.md#checking-a-change) for how to run them.

| File | What it checks |
|---|---|
| `conftest.py` | Fixtures: custom integrations enabled, an empty config folder per test, the fake Gitea, a config entry |
| `fake_gitea.py` | The in-memory Gitea: repositories, releases, tags, branches, files and archives, and failures on demand |
| `test_init.py` | Setup and unload, a server that can't be reached (retry), a rejected token during setup or a sync (reauthentication), one unreadable repository, entry versions |
| `test_config_flow.py` | Setup of a Gitea server or GitHub, reauthentication, reconfigure and the Configure form, with every error and duplicate entries |
| `test_api.py` | The Gitea client against mocked HTTP: sign-in, paging, errors, retries, redirects, download limits |
| `test_github.py` | The GitHub client against mocked HTTP: headers, paging, raw files, archives, attachments, rate limits, file links |
| `test_repository.py` | Finding integrations in a repository, `hacs.json`, versions on offer, malformed metadata |
| `test_installer.py` | Install, update, removal, unsafe archives, backups and rollback |
| `test_update.py` | Update entities for integrations: versions, release notes, installing, removal |
| `test_blueprints.py` | Blueprint versions, fetching sources (and every way they fail), icons next to the blueprint, update entities, renames and re-saving |
| `test_blueprint_discovery.py` | More blueprints in the repositories of followed ones: finding them on Gitea and public GitHub, the per-file cache, the limits, and installing one |
| `test_sources.py` | One integration in several repositories (a Gitea repository and its GitHub mirror): one row, picking and switching the source; download counts |
| `test_ha_marketplace.py` | Recognising integrations the Home Assistant Marketplace manages, its updates for them, and newer versions in any of their repositories |
| `test_icons.py` | Icons of integrations, cards and themes for the panel, from disk or the repository, with size limits; card and theme update pictures |
| `test_readme.py` | The README on the details page: which file, which version, its images, and that nothing outside the repository is read |
| `test_websocket.py` | The panel's WebSocket commands, confirmations, that no token is ever sent and that there are no settings commands |
| `test_repairs.py` | The Restart button of the "Restart required" repair |
| `test_diagnostics.py` | Diagnostics leave out the token, the server's address and the account |
| `test_translations.py` | No URLs in translations, every field explained, entity names and icons, every message key |
| `test_brand.py` | The brand icons' sizes |
| `test_quality_scale.py` | `quality_scale.yaml` lists every quality scale rule up to Platinum, each done or exempt with a reason |
| `test_release.py` | Release scripts (tag rules, notes, the zip, planning GitHub releases, publishing against a fake Gitea), version and minimum Home Assistant agreement, and the workflows' rules: no telemetry, bash, no actions on Gitea, pinned actions |
| `frontend/*.test.mjs` | One file per panel module: the Integrations and Blueprints tabs, sections and search, the address bar route for Back and Forward, details, confirmations, release list, READMEs (links, images, safe HTML), icons, loading and running changes, focus in dialogs |
| `frontend/fixtures.mjs` | Integration and blueprint data and helpers shared by the panel tests |
