#!/usr/bin/env bash
set -euo pipefail
. .venv/bin/activate
ruff check blackforge tests
mypy blackforge --ignore-missing-imports
pytest -q
blackforge init
blackforge serve & sleep 3
blackforge tools
kill %1