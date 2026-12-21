# Contributing to GMP

Gitea Marketplace lives on Gitea, which push-mirrors to the public copy on
[GitHub](https://github.com/soullink9/HA-Marketplace-Gitea_Marketplace). Changes are made on Gitea; GitHub follows.

## Checking a change

With Python 3.14 (what Home Assistant 2026.12 runs on) and Node.js 20 or newer:

```sh
python -m pip install --require-hashes --only-binary=:all: -r requirements-ci.txt
python -m pip install -r requirements_test.txt
# Again within Home Assistant's own versions (see scripts/install-tools.sh)
python -m pip install -r requirements_test.txt -c "$(python -c 'import pathlib, homeassistant; print(pathlib.Path(homeassistant.__file__).parent / "package_constraints.txt")')"
ruff check && ruff format --check
mypy
pytest --cov=custom_components/gitea_marketplace --cov-fail-under=95
node --test tests/frontend/*.test.mjs
python3 scripts/build_package.py
```

`scripts/install-tools.sh` then `scripts/check.sh` do the same in a `.venv`, exactly as the workflows do. hassfest and
the Home Assistant Marketplace check run only on GitHub, after a push.

## Standards for every change

- **Readable over clever.** A newcomer should follow it on first read; a few plain lines with a named variable beat a
  dense one-liner.
- **Comment the why.** Every function and class has a docstring (ruff checks it); comments explain non-obvious reasons,
  not what each line does.
- **One name per concept**, in code, settings, panel text and docs: *integration* (what is installed), *repository*,
  *release*, *Gitea instance* (one configured server), *install record*, *development version* (a branch install).
  `snake_case` in Python, `camelCase` in JavaScript.
- **Docs in step.** The README, `docs/`, docstrings, comments and `CHANGELOG.md` change in the same commit as the code
  they describe.
- **Tests green**, existing behaviour kept. Every bug fix adds the situation that caused it as a test.
- **Platinum stays Platinum.** Code is fully typed (`mypy --strict` passes), coverage stays above 95 %, and a change
  that touches a quality scale rule updates `custom_components/gitea_marketplace/quality_scale.yaml` (see
  [Development](docs/Development.md#quality-scale)).
- **No new dependencies** (integration requirements, CI tools, actions) without the maintainer's approval. The
  integration has `"requirements": []`.
- **No telemetry, ever**, in the integration, the workflows or their tools (see [Privacy](docs/Privacy.md#telemetry)).
- **Validate everything from outside:** wrong types and sizes count as missing, one bad repository never fails a sync,
  downloads are capped, requests have timeouts and API requests never follow redirects.
- **No shell, no subprocess, no running downloaded code** in the integration.
- **Security trade-offs are written down** in [Development](docs/Development.md#security-trade-offs).

### Test layout

Python tests use `pytest-homeassistant-custom-component` (a real Home Assistant in the test process) and never touch
the network; the panel's modules are tested with Node's built-in runner and no npm packages. [tests/README.md](tests/README.md)
lists what each file checks.

### The Marketplace

`hacs.json` names the integration and the minimum Home Assistant version, `2026.12.0`. It doesn't set `zip_release`:
the Home Assistant Marketplace installs `custom_components/gitea_marketplace/` straight from the tag. When the code
needs a newer Home Assistant, raise the minimum in `hacs.json`, the README's and [Installation](docs/Installation.md)'s
**Needs** lines and here; `tests/test_release.py` fails if they differ.

### Only the latest Home Assistant

Gitea Marketplace supports only the current Home Assistant release (2026.12). No compatibility code for older
releases; new Home Assistant behaviour is opted in to straight away.

## Commits

[Conventional Commits](https://www.conventionalcommits.org/), imperative, lower case after the type: `feat`, `fix`,
`ci`, `docs`, `refactor`, `test`, `chore`. A breaking change adds `!` (`feat!: ...`) and a `BREAKING CHANGE:`
paragraph. A release commit ends its subject with `, release <version>`:

```
fix: keep update entities when Gitea is briefly unreachable, release 2026.12.3

A failed sync no longer marks every update entity unavailable:
- the last known release is kept until the next successful sync
- a warning is logged once, and an info line when Gitea answers again
```

```
docs: explain the access token scopes in Settings
```

The only trailer used is `Co-authored-by:` for a human contributor whose work is applied.

## Releasing

Gitea is the main copy. A release goes Gitea → push mirror → GitHub:

1. Make the change with its docs and tests.
2. Set `version` in `custom_components/gitea_marketplace/manifest.json`, the only version number. Versions are
   dates: `YYYY.M.D` without leading zeros (`2026.12.3`), in US Eastern time; a second release on the same day adds a
   fourth number from 2 (`2026.12.3.2`). Never `-R2` or other suffixes: Home Assistant would sort them as
   pre-releases.
3. Add `## <version>` at the top of `CHANGELOG.md`: user-facing bullets first, developer-only changes under
   `### Repository`, and move any `## Unreleased` bullets into it.
4. Run every check (above). All must pass.
5. Commit on `main` (`..., release <version>`) and tag it: `git tag -a v<version> -m "GMP <version>"`.
6. Push `main` and the tag to Gitea together: `git push origin main v<version>`.

Gitea's `release.yml` checks tag = manifest = changelog, runs every check and publishes the release with
`gitea_marketplace.zip`. The push mirror (with "sync when commits are pushed" on, and tags mirrored) brings the tag to
GitHub, where `release.yml` publishes the same release. The Home Assistant Marketplace then offers the update.

**Doc-only changes are not released.** A change that touches only the README, `docs/`, CONTRIBUTING.md or the other
root `.md` files is a plain `docs:` commit on `main`, without a version or tag; a bullet under `## Unreleased` →
`### Repository` only when readers should notice it. Anything else is a code change and gets a release.

**Pinning.** GitHub actions are pinned by full commit SHA (tag in a comment), the Gitea job image by digest, and ruff by
version and wheel hashes in `requirements-ci.txt`. To update a pin, replace every occurrence and ship it as a release.

**No telemetry.** Every workflow sets `GH_TELEMETRY=false` and `DO_NOT_TRACK=1`; `tests/test_release.py` checks it.

**Keep every tag on Gitea.** Never delete or move a pushed tag: the mirror deletes it on GitHub too and the release
there turns into a draft. Fix forward with a new release. Never tag or release on GitHub directly.

**A release doesn't appear on GitHub?** Check that the mirror has synced (Gitea: **Settings → Repository → Mirror
settings → Synchronize now**), then run GitHub's **Release** workflow by hand: it publishes every version tag that has
no release yet, oldest first. A failed Gitea release can be repeated with **Run workflow** and the version.

**GitHub repository settings** (the mirror doesn't copy them): description and topics (`home-assistant`, `hacs`,
`homeassistant-integration`, `home-assistant-custom`, `gitea`), Issues on, private vulnerability reporting on, Actions
with read-only workflow permissions, Dependabot updates off, Wiki and Projects off. Pull requests on GitHub can't be
merged there; good ones are applied on Gitea in a release that credits the contributor.

## Reporting bugs

[Open an issue on GitHub](https://github.com/soullink9/HA-Marketplace-Gitea_Marketplace/issues/new/choose) with the
Home Assistant and Gitea Marketplace versions, the steps that cause the problem and the log with debug logging on
([Troubleshooting](docs/Troubleshooting.md)). Report vulnerabilities privately, as [SECURITY.md](SECURITY.md) says.

Everyone taking part follows the [Code of Conduct](CODE_OF_CONDUCT.md).
