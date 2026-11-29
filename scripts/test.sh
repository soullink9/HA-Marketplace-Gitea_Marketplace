#!/usr/bin/env bash
# Runs every test: the Python tests (Home Assistant's test framework) and the
# panel tests (Node's built-in test runner). Expects scripts/install-test-tools.sh
# to have run, or a .venv with requirements_test.txt.
set -euo pipefail

python="python3"
if [ -x .venv/bin/python ]; then
  python=".venv/bin/python"
fi

"$python" -m pytest
node --test tests/frontend/*.test.mjs
