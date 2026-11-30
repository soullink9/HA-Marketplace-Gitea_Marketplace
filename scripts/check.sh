#!/usr/bin/env bash
# Every check before a release: lint, tests, and building and checking the zip.
# The same steps the workflows run; see CONTRIBUTING.md.
set -euo pipefail

cd "$(dirname "$0")/.."
scripts/lint.sh
scripts/test.sh
python3 scripts/build_package.py
