#!/usr/bin/env bash
# Installs what the tests need into the CI job container (python:3.14-trixie):
#   - Node.js from Debian, for the panel tests (node --test),
#   - a virtual environment in .venv with requirements_test.txt.
# Used by the Gitea and GitHub workflows alike.
set -euo pipefail

if ! command -v node >/dev/null 2>&1; then
  apt-get update -qq
  apt-get install -y -qq --no-install-recommends nodejs >/dev/null
fi
node --version

python3 -m venv .venv
.venv/bin/pip install --quiet --requirement requirements_test.txt
.venv/bin/python --version
