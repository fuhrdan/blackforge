from __future__ import annotations

import hashlib
import math
import re
import struct

DIM = 256
TOKEN = re.compile(r"[a-z0-9_\.\-/]{2,}")


def embed(text: str) -> bytes:
    """Deterministic hashed bag-of-words. No model required, stable across runs."""
    vec = [0.0] * DIM
    for tok in TOKEN.findall(text.lower()):
        h = int.from_bytes(hashlib.blake2b(tok.encode(), digest_size=8).digest(), "big")
        vec[h % DIM] += 1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return struct.pack(f"<{DIM}f", *[v / norm for v in vec])


def unpack(blob: bytes) -> list[float]:
    return list(struct.unpack(f"<{DIM}f", blob))


def cosine(a: bytes, b: bytes) -> float:
    va, vb = unpack(a), unpack(b)
    return sum(x * y for x, y in zip(va, vb))