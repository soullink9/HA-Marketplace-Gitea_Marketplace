#!/usr/bin/env bash
# Every test: the Python tests (Home Assistant's test framework) and the panel
# tests (Node's built-in test runner, no npm packages).
set -euo pipefail

python="python3"
if [[ -x .venv/bin/python ]]; then
  python=".venv/bin/python"
fi
"$python" -m pytest
node --test tests/frontend/*.test.mjs
