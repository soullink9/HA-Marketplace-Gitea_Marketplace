#!/usr/bin/env bash
# ruff lint and format check, with the pinned ruff from requirements-ci.txt.
set -euo pipefail

ruff="ruff"
if [[ -x .venv/bin/ruff ]]; then
  ruff=".venv/bin/ruff"
fi
"$ruff" --version
"$ruff" check
"$ruff" format --check
