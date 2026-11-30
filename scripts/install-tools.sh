#!/usr/bin/env bash
# Installs the tools the checks need into .venv (and Node.js if missing):
#   scripts/install-tools.sh lint    ruff only (requirements-ci.txt, pinned by hash)
#   scripts/install-tools.sh test    the test requirements and Node.js
#   scripts/install-tools.sh         both
# Used by the Gitea and GitHub workflows alike, and works on a developer's
# machine with Python 3.14.
set -euo pipefail

what="${1:-all}"
python="${PYTHON:-python3}"

if [[ ! -x .venv/bin/python ]]; then
  "$python" -m venv .venv
fi
.venv/bin/python --version

if [[ "$what" == "lint" || "$what" == "all" ]]; then
  .venv/bin/python -m pip install --quiet --require-hashes --only-binary=:all: -r requirements-ci.txt
fi

if [[ "$what" == "test" || "$what" == "all" ]]; then
  .venv/bin/python -m pip install --quiet -r requirements_test.txt
  # The panel tests use Node's built-in runner. GitHub's runners have Node;
  # the Debian-based Gitea job installs it from Debian's packages.
  if ! command -v node >/dev/null 2>&1; then
    apt-get update -qq
    apt-get install -y -qq --no-install-recommends nodejs >/dev/null
  fi
  node --version
fi
