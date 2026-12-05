# supplychain.py
from __future__ import annotations
import json
import shutil
from pathlib import Path

from ..core.permissions import Capability
from ..core.registry import Tool


def _dep_audit(reg, ctx, target: Path, **_):
    base = target if target.is_dir() else target.parent
    if (base / "pyproject.toml").exists() or (base / "requirements.txt").exists():
        if not shutil.which("pip-audit"):
            return {"skipped": "pip-audit not installed"}
        r = reg.invoke(reg.get("dep_audit"),
                       ["pip-audit", "--format", "json", "--path", str(base)],
                       base, net=True)
        try:
            return {"vulns": json.loads(r.stdout or "{}").get("dependencies", [])}
        except json.JSONDecodeError:
            return {"raw": r.stdout[:4000], "stderr": r.stderr[:1000]}
    if (base / "Cargo.toml").exists() and shutil.which("cargo"):
        r = reg.invoke(reg.get("dep_audit"), ["cargo", "audit", "--json"], base, net=True)
        return {"raw": r.stdout[:8000]}
    return {"skipped": "no recognized manifest"}


def register(reg) -> None:
    reg.register(Tool("dep_audit", Capability.PROC_SPAWN, None, _dep_audit,
                      "pip-audit / cargo-audit supply-chain check", network=True, timeout=600))