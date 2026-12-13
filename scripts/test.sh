#!/usr/bin/env bash
# Every test: strict typing (mypy), the Python tests with their coverage
# (Home Assistant's test framework) and the panel tests (Node's built-in test
# runner, no npm packages). The quality scale asks for strict typing and for
# more than 95 % test coverage; both fail the run when they slip.
set -euo pipefail

python="python3"
if [[ -x .venv/bin/python ]]; then
  python=".venv/bin/python"
fi
"$python" -m mypy
"$python" -m pytest --cov=custom_components/gitea_marketplace --cov-report=term-missing:skip-covered --cov-fail-under=95
node --test tests/frontend/*.test.mjs
