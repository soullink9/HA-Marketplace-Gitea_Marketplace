# Development

How Gitea Marketplace is built, tested and released. [CONTRIBUTING.md](../CONTRIBUTING.md) has the standards and the release steps.

## File structure

```text
custom_components/gitea_marketplace/
  __init__.py        setup, unload and migration of each config entry (a Gitea server or a GitHub account)
  manifest.json      integration metadata; its "version" is the only version number
  LICENSE            the MIT licence, shipped with the integration
  config_flow.py     connecting a Gitea server or GitHub, reauthentication, reconfigure, the Configure form (all settings)
  const.py           constants, option keys and defaults
  api.py             Gitea REST API client: the only place that talks to Gitea
  github.py          the same client for GitHub's REST API, changing only what differs
  models.py          repository, integration (also a card or theme), release and install record data
  version.py         tag names, version comparison, latest release
  repository.py      reading a repository: integrations, cards, themes, manifest.json, hacs.json, releases
  check.py           progress, rate limits and silent servers of a check started from the panel
  coordinator.py     scheduled sync, one DataUpdateCoordinator per Gitea server
  manager.py         state shared by all servers: install records, installer, lookups
  ha_marketplace.py  reads which integrations the Home Assistant Marketplace manages
  icons.py           integration, card and theme icons for the panel (from disk or the repository) and the update entities' pictures
  readme.py          the README on the details page and the images in it
  storage.py         install records in Home Assistant storage
  installer.py       install, update, removal, backup and rollback of integrations, cards and themes
  dashboard.py       serving cards, their dashboard resources, reloading themes
  blueprints.py      blueprints: versions, fetching sources, re-saving, finding new ones
  entity.py          base entity: install-record updates, the server's device, entity ID renames
  update.py          update entities (integrations, cards, themes and blueprints)
  sensor.py          status sensors
  diagnostics.py     diagnostics, with token, address and account redacted
  repairs.py         the Restart button of the "Restart required" repair
  websocket.py       WebSocket commands for the panel (administrators only)
  panel.py           serves frontend/ and brand/, and registers the sidebar panel
  translations/en.json  all text: forms, entity names, exceptions, repairs (English only)
  icons.json         entity icons by translation key
  brand/             icon.png (256 px) and icon@2x.png (512 px)
  images/            blueprint.png and integration.png (256 px), pictures of the update entities
  frontend/          the panel: plain JavaScript modules, no framework, no build
    gitea-marketplace.js   the <gitea-marketplace-panel> element: state, actions
    lib/                   WebSocket calls, HTML escaping, Markdown, READMEs, filters, kinds, confirmations, styles, focus and scrolling, the route in the address bar
    views/                 the Integrations, Dashboard cards and Themes tabs (one view) and the Blueprints tab
    components/            list rows, icon, status, details, release list, README, confirm dialog
tests/               pytest with Home Assistant's test framework; tests/frontend/ for the panel
scripts/             checks and release steps shared by every workflow
.gitea/workflows/    test.yml and release.yml on Gitea (the main copy)
.github/workflows/   ci.yml, validate.yml and release.yml on the GitHub mirror
docs/                these pages; docs/images/*.svg are the sources of the icon, logo and pictures
```

## How an update works

1. Each Gitea server's coordinator syncs on the update interval. It lists the repositories (discovery, public repositories, ones added by hand, and those of installed integrations), reads each one with at most four at a time, and keeps those that contain an integration. A repository that can't be read keeps its last known state; a rejected token starts reauthentication.
2. For each repository, `repository.py` finds the integrations and the version on offer: the newest release (pre-releases only when allowed), else the default branch as a development version. Tags and branches are read only when the releases don't settle it; `async_load_tags` in the coordinator reads the tags when the details or an install need them.
3. The update entities and sensors compare the offer with the install records. An update is offered only when it is newer than what is installed.
4. Installing downloads the archive (or the release attachment with `zip_release`), checks it, unpacks it into `.gitea_marketplace/staging/`, swaps it into `custom_components/` with an atomic rename, keeps the old copy in `.gitea_marketplace/backups/`, writes the install record (with the version it replaced, for a roll back) and raises a repair asking for a restart. On any failure the old copy is put back. Cards and themes take the same steps into `www/gitea_marketplace/` and `themes/`; then `dashboard.py` sets the card's dashboard resource or reloads the themes instead of asking for a restart.
5. Rolling back (`Installer.async_rollback`) swaps the kept backup with the installed folder and swaps the record's installed and `previous_` fields, so it can be undone the same way.

Blueprints follow the same idea in `blueprints.py`, with one coordinator for all servers. After checking the followed ones it searches for blueprints that are not installed (`async_discover`), in the repositories each server's coordinator listed (`async_listed_repositories`, which waits for a list that is being read) and in those of the followed blueprints. `without_copies` drops what is installed and all but one copy of a mirrored blueprint.

## Data shapes

- **Repository id:** `<server>/<owner>/<name>`, lower case, for example `gitea.example.com/owner/repository`; the server part is host, port and path of the Gitea address.
- **Integration id:** `<repository id>#<domain>`. Cards and themes have the key `card:<folder>` or `theme:<folder>` where an integration has its domain (`models.item_key`), so ids, install records and update entities work the same for all three; `kind` tells them apart.
- **Install record** (in `.storage/gitea_marketplace.installed`): domain, repository, repository id, server, installed version, ref and kind (release, tag, branch), commit and time; see [Usage](Usage.md#install-records).
- **Config entry:** `data` holds url, username, token and verify_ssl; `options` holds update_interval, discovery, include_public_repositories, include_prereleases, track_blueprints and repositories (owner, name, ref). Format version 1.1; any change bumps it and adds a step to `async_migrate_entry`.

## Entity naming and IDs

The sensors use `has_entity_name` with names from `translations/en.json` and icons from `icons.json`; their unique ids are `<entry id>_integrations` and `<entry id>_updates`. Update entities also use `has_entity_name`: an integration's is named after that integration (a proper name from its manifest), a blueprint's through the translation key `blueprint` ("<name> blueprint"); neither has a device, so the name is shown as it is. Their unique ids are `gitea_marketplace_<domain>` and `gitea_marketplace_blueprint_<blueprint path>`, and get the entity ids `update.<domain>` and `update.blueprint_<file name>` (`update.card_<folder>` and `update.theme_<folder>` for cards and themes, whose unique ids use their key). Unique ids never change. Every entity defines Home Assistant 2026.11's `async_entity_id_changed` (in `entity.py`), so renaming an entity ID moves it in place.

## Data sources

Only the Gitea REST API (`/api/v1`) of each configured server, through `api.py`, plus each blueprint's `source_url` through Home Assistant's own blueprint importer. [Privacy](Privacy.md) lists every request.

## Security trade-offs

- **Private addresses are allowed.** Gitea usually runs on the local network, so requests to private IP addresses are not blocked.
- **Attachment downloads follow redirects.** API requests never do, but Gitea can serve release attachments from object storage through a redirect. aiohttp drops the `Authorization` header when a redirect changes the origin, so the token stays with Gitea.
- **One install at a time.** The update platform sets `PARALLEL_UPDATES = 1` rather than 0: installs swap folders in `custom_components` and write the shared install records, so they must not overlap. The sensors use 0.
- **Discovery can be large.** With **Include public repositories** on, a big server means many requests per sync; they run four at a time and repositories without an integration are only read again when they change.

## Quality scale

Gitea Marketplace meets every rule of Home Assistant's [integration quality scale](https://www.home-assistant.io/docs/quality_scale/) up to **Platinum**. `custom_components/gitea_marketplace/quality_scale.yaml` lists all 54 rules (Bronze, Silver, Gold, Platinum) as `done` or `exempt`, with a reason for each exemption, in the format Home Assistant core uses; `tests/test_quality_scale.py` checks that the list is complete, because hassfest checks the file only for core integrations. Home Assistant shows quality badges only for core integrations, so `manifest.json` has no `quality_scale` key.

How the rules that need tooling are kept:

- **strict-typing:** `mypy --strict` with Home Assistant core's extra checks (`[tool.mypy]` in `pyproject.toml`); `scripts/test.sh` runs it. `implicit_reexport` is on because Home Assistant's modules re-export names without `__all__`.
- **test-coverage:** `scripts/test.sh` fails below 95 % line coverage of the integration; `config_flow.py` is fully covered.
- **exception-translations / entity-translations:** every error raised to the user and every fixed entity name comes from `translations/en.json`; `tests/test_translations.py` checks the keys.

Rules marked exempt, and why:

- **action-setup, docs-actions, docs-conditions, docs-triggers:** no service actions, conditions or triggers of its own; the panel uses WebSocket commands and updates go through `update.install`.
- **discovery, discovery-update-info:** Gitea servers and GitHub don't announce themselves, and need a token anyway.
- **docs-supported-devices, dynamic-devices, stale-devices:** a service integration; its only device is the Gitea server or GitHub account of each config entry, which comes and goes with the entry.
- **entity-category, entity-disabled-by-default:** the two sensors per server are the main entities, and there are no noisy ones.
- **entity-device-class:** no device class fits a count of integrations, and update entities update software, not firmware.

Translations other than English are not part of the scale; the project is English only.

## Testing

With Python 3.14 (what Home Assistant 2026.12 runs on):

```sh
scripts/install-tools.sh      # .venv with ruff (pinned by hash) and the test requirements; Node.js if missing
scripts/check.sh              # ruff, mypy, pytest with coverage, node --test, and building and checking the zip
```

Without the scripts: `python -m pip install --require-hashes --only-binary=:all: -r requirements-ci.txt`, `python -m pip install -r requirements_test.txt` and again with `-c <site-packages>/homeassistant/package_constraints.txt`, `ruff check && ruff format --check`, `mypy`, `pytest --cov=custom_components/gitea_marketplace --cov-fail-under=95`, `node --test tests/frontend/*.test.mjs`, `python3 scripts/build_package.py`.

`requirements_test.txt` pins `pytest-homeassistant-custom-component`, which brings the matching Home Assistant release. Its newest release is built on Home Assistant 2026.10.4 and none exists for 2026.11 or 2026.12 yet, so the tests run on 2026.10.4 while the integration targets 2026.12; move the pin forward as soon as one is out. The framework doesn't pin every package Home Assistant's test fixtures patch, so `scripts/install-tools.sh` installs a second time within Home Assistant's own `package_constraints.txt` (a newer habluetooth broke every test otherwise). A vulnerability scan of the test environment (for example `pip-audit`) reports old Pillow and orjson from Home Assistant 2026.10.4; they only run in the tests, never in the integration, and go away with the next pin.

Tests set the integration up the way Home Assistant does and replace the Gitea client with an in-memory Gitea (`tests/fake_gitea.py`); `tests/test_api.py` and `tests/test_github.py` test the Gitea and GitHub clients themselves against mocked HTTP responses. Nothing reaches the network. The panel's views are pure functions from state to HTML, tested with Node's built-in runner and no packages. [tests/README.md](../tests/README.md) lists what each file checks.

### Test and release files

| File | What it does |
|---|---|
| `scripts/install-tools.sh` | Creates `.venv` with ruff and/or the test requirements; installs Node.js from Debian when missing |
| `scripts/lint.sh` | `ruff check` and `ruff format --check` |
| `scripts/test.sh` | mypy (strict), pytest with at least 95 % coverage, and the panel tests |
| `scripts/check.sh` | All of the above, then `build_package.py` |
| `scripts/project.py` | What the release scripts share: paths, the tag pattern, version sorting, the changelog section |
| `scripts/build_package.py` | Builds `dist/gitea_marketplace.zip`, byte for byte the same for the same code, then checks it |
| `scripts/check_package.py` | Checks the zip: one `gitea_marketplace/` folder, exactly the integration's files, manifest version, licence, icon sizes |
| `scripts/release_notes.py` | Checks tag = manifest = CHANGELOG and writes the release notes and title |
| `scripts/publish_gitea_release.py` | Creates or updates the Gitea release and replaces its zip |
| `scripts/plan_github_releases.py` | Lists the tags that still need a GitHub release, oldest first |
| `.gitea/workflows/test.yml` | Every push and pull request on Gitea: `check.sh` |
| `.gitea/workflows/release.yml` | A pushed version tag on Gitea: checks, notes, Gitea release |
| `.github/workflows/ci.yml` | GitHub: ruff, hassfest, tests and zip; weekly too |
| `.github/workflows/validate.yml` | GitHub: the Home Assistant Marketplace check; daily too |
| `.github/workflows/release.yml` | GitHub: publishes every version tag that has no GitHub release yet |

## The panel

The panel is served from `custom_components/gitea_marketplace/frontend/` as it is: no build step, no framework, no packages. It uses Home Assistant's theme variables for its colours, and talks to Home Assistant only through the WebSocket commands in `websocket.py`. Every file of it is served under `/gitea_marketplace_static/<version>/`, so after an update every module (not only the entry module) has a new URL: a browser never mixes cached files of two versions, and the files may be cached as long as the browser likes.

All text that comes from a repository (names, descriptions, release notes) is escaped before it is shown, and only http and https links are made clickable. Release notes and blueprint descriptions are Markdown, rendered by `lib/markdown.js` (written for the panel, no packages): it escapes every character first, so raw HTML shows as text, HTML comments are dropped, links are made only through `safeUrl`, and images become links rather than being loaded.

A README goes through the same renderer with a `Readme` object (`lib/readme.js`), which makes its links, images and heading ids and turns on the rules for files: a line break is a space, reference links, underlined headings, indented code, alerts and HTML. The HTML is never passed on: `lib/readme-html.js` writes each tag on its list anew with the few attributes it knows, leaves out tags such as `<iframe>`, and shows anything else as text. Each image starts as a link with `data-image`; `components/readme.js` asks `gitea_marketplace/readme/image` for it. `readme.py` answers only for files of that repository (a path from its root, or a full link to it on its own server), refuses `..`, and recognises images by their content. The README has its own element that the panel moves along when it redraws, so its images don't load again.

## The icon and logo

`docs/images/icon.svg` is the source. After changing it, export transparent PNGs of 256 and 512 pixels to `custom_components/gitea_marketplace/brand/icon.png` and `icon@2x.png`, and a 512-pixel PNG to `docs/images/logo.png` (for example with `rsvg-convert -w 512 -h 512`). `check_package.py` and `tests/test_brand.py` check the sizes.

`docs/images/blueprint.svg` and `integration.svg` are the sources of the update entities' pictures. Export each as a transparent 256-pixel PNG to `custom_components/gitea_marketplace/images/blueprint.png` and `integration.png`; `tests/test_brand.py` checks the sizes.

## Pictures in Settings → Updates

Home Assistant shows an update entity with its `entity_picture`, by default the brand icon of the integration that owns the entity, which would be Gitea Marketplace's for every update. So `update.py` sets the picture to a path of `PictureView` in `icons.py`: `/api/gitea_marketplace/picture/integration/<domain>.png?v=<installed version>` serves the installed integration's `brand/icon.png` (else `images/integration.png`), `/api/gitea_marketplace/picture/card/<folder>.png` (or `theme/`) `?v=<version on offer>` the icon in the card's or theme's repository (else `brand/icon.png` of Gitea Marketplace, with `no-store`), and `/api/gitea_marketplace/picture/blueprint.png` the blueprint picture. Only what Gitea Marketplace installed gets a picture. The view needs authentication; because a browser loads entity pictures without the token, the paths are signed (`async_sign_path`, the Home Assistant content user) for 30 days and signed again once a day. Never point a picture at `/api/brands/…`: Home Assistant falls back to its brands server there, which this project avoids ([Privacy](Privacy.md)).

## Translations

All text is in `translations/en.json`, the only translation file. Translation strings never contain URLs (hassfest refuses them); example addresses come in through placeholders. `tests/test_translations.py` checks this.
