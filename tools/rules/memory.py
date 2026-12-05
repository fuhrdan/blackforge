# memory.py
from __future__ import annotations
from pathlib import Path

from ..core.permissions import Capability
from ..core.registry import Tool


def _mem_scan(reg, ctx, target: Path, **_):
    if not __import__("shutil").which("vol"):
        return {"skipped": "volatility3 not installed (pip install volatility3)"}
    r = reg.invoke(reg.get("mem_scan"), ["vol", "-f", str(target), "banners.Banners"],
                   target.parent, timeout=900)
    return {"output": r.stdout[:8000]}


def register(reg) -> None:
    reg.register(Tool("mem_scan", Capability.PROC_SPAWN, "vol", _mem_scan,
                      "Volatility3 banner/kernel identification"))