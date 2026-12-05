#!/usr/bin/env bash
set -euo pipefail
[ "$(id -u)" -eq 0 ] || echo "note: not root, system deps will be skipped"
command -v python3 >/dev/null || { echo "python3.11+ required"; exit 1; }
python3 - <<'PY'
import sys; assert sys.version_info >= (3,11), "Python 3.11+ required"
PY
python3 -m venv .venv && . .venv/bin/activate
pip install --upgrade pip wheel
pip install -e ".[dev]"
command -v bwrap >/dev/null || echo "WARN: bubblewrap missing -> apt install bubblewrap"
for b in file binwalk yara tshark exiftool; do
  command -v "$b" >/dev/null || echo "OPTIONAL missing: $b"
done
blackforge init
echo "installed. run: blackforge serve"