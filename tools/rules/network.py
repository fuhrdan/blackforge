# network.py
from __future__ import annotations
from pathlib import Path

from ..core.permissions import Capability
from ..core.registry import Tool


def _pcap_summary(reg, ctx, target: Path, **_):
    if not __import__("shutil").which("tshark"):
        return {"skipped": "tshark not installed"}
    r = reg.invoke(reg.get("pcap_summary"),
                   ["tshark", "-r", str(target), "-q", "-z", "io,phs",
                    "-z", "conv,tcp"], target.parent)
    return {"output": r.stdout}


def register(reg) -> None:
    reg.register(Tool("pcap_summary", Capability.PROC_SPAWN, "tshark", _pcap_summary,
                      "Protocol hierarchy + TCP conversations"))