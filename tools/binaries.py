# binaries.py
from __future__ import annotations
from pathlib import Path

from ..core.permissions import Capability
from ..core.registry import Tool
from .base import sha256_file, shannon_entropy


def _hash(reg, ctx, target: Path, **_):
    return {"sha256": sha256_file(target), "size": target.stat().st_size}


def _entropy(reg, ctx, target: Path, **_):
    e = shannon_entropy(target)
    return {"entropy": round(e, 4), "packed_hint": e > 7.2}


def _filetype(reg, ctx, target: Path, **_):
    r = reg.invoke(reg.get("filetype"), ["file", "-b", str(target)], target.parent)
    return {"mime": r.stdout.strip(), "exit": r.exit_code}


def _strings(reg, ctx, target: Path, min_len: int = 6, **_):
    r = reg.invoke(reg.get("strings"), ["strings", "-a", "-n", str(min_len), str(target)], target.parent)
    return {"count": len(r.stdout.splitlines()), "strings": r.stdout.splitlines()[:400]}


def _binwalk(reg, ctx, target: Path, **_):
    r = reg.invoke(reg.get("binwalk"), ["binwalk", str(target)], target.parent)
    return {"output": r.stdout}


def _yara(reg, ctx, target: Path, **_):
    rules = Path(__file__).parent / "rules" / "generic.yar"
    r = reg.invoke(reg.get("yara"), ["yara", "-w", str(rules), str(target)], target.parent)
    hits = [ln for ln in r.stdout.splitlines() if ln.strip()]
    return {"matches": hits, "count": len(hits)}


def register(reg) -> None:
    reg.register(Tool("hash", Capability.FS_READ, None, _hash, "SHA-256 + size"))
    reg.register(Tool("entropy", Capability.FS_READ, None, _entropy, "Shannon entropy, packed heuristic"))
    reg.register(Tool("filetype", Capability.FS_READ, "file", _filetype, "libmagic identification"))
    reg.register(Tool("strings", Capability.PROC_SPAWN, "strings", _strings, "Printable string extraction"))
    reg.register(Tool("binwalk", Capability.PROC_SPAWN, "binwalk", _binwalk, "Embedded file signature scan"))
    reg.register(Tool("yara", Capability.PROC_SPAWN, "yara", _yara, "YARA rule scan"))