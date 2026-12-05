# filesystem.py
from __future__ import annotations
import os
from pathlib import Path

from ..core.permissions import Capability
from ..core.registry import Tool


def _timeline(reg, ctx, target: Path, **_):
    base = target if target.is_dir() else target.parent
    rows = []
    for root, dirs, files in os.walk(base):
        for f in files[:2000]:
            p = Path(root) / f
            try:
                st = p.stat()
            except OSError:
                continue
            rows.append({"path": str(p), "mtime": st.st_mtime, "size": st.st_size})
    rows.sort(key=lambda r: r["mtime"])
    return {"count": len(rows), "rows": rows[:500]}


def _exif(reg, ctx, target: Path, **_):
    if not __import__("shutil").which("exiftool"):
        return {"skipped": "exiftool not installed"}
    r = reg.invoke(reg.get("exif"), ["exiftool", "-j", "-G", str(target)], target.parent)
    return {"output": r.stdout}


def _source_scan(reg, ctx, target: Path, **_):
    pats = {
        "eval(": "medium", "subprocess": "low", "pickle.loads": "high",
        "os.system": "medium", "verify=False": "medium", "SELECT * FROM": "low",
        "md5": "low", "assert ": "low",
    }
    hits = []
    files = [target] if target.is_file() else list(target.rglob("*.py"))[:400]
    for f in files:
        try:
            text = f.read_text(errors="ignore")
        except OSError:
            continue
        for pat, sev in pats.items():
            if pat in text:
                hits.append({"file": str(f), "pattern": pat, "severity": sev})
    return {"hits": hits, "count": len(hits)}


def register(reg) -> None:
    reg.register(Tool("timeline", Capability.FS_READ, None, _timeline, "mtime-ordered file timeline"))
    reg.register(Tool("exif", Capability.PROC_SPAWN, "exiftool", _exif, "Metadata extraction"))
    reg.register(Tool("source_scan", Capability.FS_READ, None, _source_scan, "Heuristic source pattern scan"))