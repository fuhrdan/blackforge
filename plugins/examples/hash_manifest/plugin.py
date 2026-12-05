from __future__ import annotations
import hashlib
from pathlib import Path


def manifest(registry, ctx, target: Path, **_):
    rows = []
    files = [target] if target.is_file() else sorted(target.rglob("*"))
    for f in files[:5000]:
        if f.is_file():
            rows.append(f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f}")
    return {"count": len(rows), "manifest": rows}