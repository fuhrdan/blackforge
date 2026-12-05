# base.py
from __future__ import annotations
import hashlib
import json
import math
from pathlib import Path

from ..core.permissions import Capability
from ..core.registry import Tool


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def shannon_entropy(path: Path) -> float:
    counts = [0] * 256
    total = 0
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            for b in chunk:
                counts[b] += 1
                total += 1
    if not total:
        return 0.0
    return -sum((c / total) * math.log2(c / total) for c in counts if c)


def register_builtins(reg) -> None:
    from . import binaries, documents, filesystem, memory, network, supplychain  # noqa: F401
    for mod in (binaries, documents, filesystem, memory, network, supplychain):
        mod.register(reg)