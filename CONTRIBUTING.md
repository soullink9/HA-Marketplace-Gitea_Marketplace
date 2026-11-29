# Contributing

Gitea Marketplace lives on Gitea, which push-mirrors to the public copy on [GitHub](https://github.com/soullink9/HA-Marketplace-Gitea_Marketplace). Changes are made on Gitea.

## Conventions

- **Consistent naming.** One concept, one name, in code, settings, panel text and docs: *integration* (what is installed), *repository*, *release*, *Gitea instance* (one configured server), *install record*, *development version* (a branch install).
- **Documentation in the same commit.** When a function, class or piece of logic changes, update its comment, the docs that describe it and `CHANGELOG.md` in the same commit. Comments explain why.
- **Readability over cleverness.** No dense one-liners or clever shortcuts.
- **Conventional Commits** for every commit: `feat:`, `fix:`, `refactor:`, `docs:`, `test:`, `build:`, `ci:`, `chore:`, `perf:`, with an optional scope, e.g. `fix(installer): ...`.
- **No telemetry, ever.** See [Privacy and Security](docs/privacy-and-security.md).
- **Gitea first.** `.gitea/workflows/` uses no `uses:` actions and nothing from GitHub, so it works when GitHub is down. Its steps run in bash. Shared steps live in `scripts/` (plain shell, and Python with its standard library only) and are used by both the Gitea and the GitHub workflows.
- Public links in the README, docs and release notes point at GitHub.

See [Development](docs/development.md) for the layout and how to run the tests.

## Continuous integration

`.gitea/workflows/build.yml` runs on every push to `main` and every pull request, in a `python:3.14-trixie` container:

1. checks out the commit with plain `git`,
2. installs Node.js and the Python test requirements (`scripts/install-test-tools.sh`),
3. runs the Python and panel tests (`scripts/test.sh`),
4. checks the version (`scripts/version.py`) and builds `dist/gitea_marketplace.zip` (`scripts/package.py`),
5. on `main` only: releases a new version (`scripts/release.py` with `FORGE=gitea`, see below).

The runner needs a label for `ubuntu-latest` that runs jobs in containers (act_runner's default). Optional settings under the repository's **Settings → Actions**:

| Kind | Name | Value |
|------|------|-------|
| Secret | `RELEASE_TOKEN` | A Gitea access token with `write:repository`, if the job's own token may not create releases on your Gitea. |
| Variable | `GITEA_INTERNAL_URL` | How the runner reaches Gitea, e.g. `http://gitea:3000`, if not through its public URL. |

`.github/workflows/build.yml` does the same on the GitHub copy, through the same scripts: when the mirror pushes `main`, it tests, builds the zip and releases a new version on GitHub with the job's own `GITHUB_TOKEN` (the workflow asks for `contents: write`). Nothing needs setting up on GitHub, as long as Actions are enabled for the repository.

## Releasing

The version is written in one place: `"version"` in `custom_components/gitea_marketplace/manifest.json`.

1. On `main`, set the new version in `manifest.json` (`MAJOR.MINOR.PATCH`).
2. In `CHANGELOG.md`, rename `## [Unreleased]` to `## [X.Y.Z] - YYYY-MM-DD` and start a new empty `## [Unreleased]` above it.
3. Commit both as `chore(release): X.Y.Z`.
4. Tag that commit `vX.Y.Z` and push the branch and the tag:

   ```
   git tag -a vX.Y.Z -m "vX.Y.Z"
   git push origin main vX.Y.Z
   ```

The workflow on `main` then finds that release `vX.Y.Z` doesn't exist yet, creates it on the tag with the CHANGELOG section as its description, and attaches `gitea_marketplace.zip`. When the push mirror brings `main` to GitHub, the GitHub workflow does the same there, so the release appears on both. A release that exists is never changed again. Without the tag, the workflows create it on the pushed commit.

Gitea Marketplace (and the Marketplace) install the attachment because `hacs.json` sets `zip_release`.
