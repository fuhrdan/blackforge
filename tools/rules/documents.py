# documents.py  — pure Python, no external deps, safe (no rendering)
from __future__ import annotations
import re
import zipfile
from pathlib import Path

from ..core.permissions import Capability
from ..core.registry import Tool
from .base import sha256_file, shannon_entropy

PDF_MARKERS = {
    "/JavaScript": "medium", "/JS": "medium", "/OpenAction": "medium",
    "/Launch": "high", "/EmbeddedFile": "medium", "/AA": "low",
    "/XFA": "low", "/AcroForm": "low",
}
OOXML_SUSPICIOUS = ("vbaProject.bin", "activeX", "embeddings/", "externalLink")


def _doc_analyze(reg, ctx, target: Path, **_):
    findings = []
    data = target.read_bytes()[: 8 << 20]
    if data[:5] == b"%PDF-":
        for marker, sev in PDF_MARKERS.items():
            n = data.count(marker.encode())
            if n:
                findings.append({"marker": marker, "count": n, "severity": sev})
        if re.search(rb"/Filter\s*/FlateDecode", data) and b"/ObjStm" in data:
            findings.append({"marker": "object_streams", "count": 1, "severity": "low"})
        if data.count(b"%%EOF") > 1:
            findings.append({"marker": "multiple_eof_incremental_update", "count": data.count(b"%%EOF"),
                             "severity": "medium"})
    elif data[:2] == b"PK" and zipfile.is_zipfile(target):
        with zipfile.ZipFile(target) as z:
            names = z.namelist()
            for token in OOXML_SUSPICIOUS:
                hits = [n for n in names if token.lower() in n.lower()]
                if hits:
                    findings.append({"marker": token, "count": len(hits), "severity": "high"})
            ratio = sum(i.file_size for i in z.infolist()) / max(1, target.stat().st_size)
            if ratio > 50:
                findings.append({"marker": "zip_bomb_ratio", "count": int(ratio), "severity": "medium"})
            findings.append({"marker": "entries", "count": len(names), "severity": "info"})
    else:
        findings.append({"marker": "unknown_format", "count": 0, "severity": "info"})
    return {"sha256": sha256_file(target), "entropy": round(shannon_entropy(target), 3),
            "findings": findings}


def register(reg) -> None:
    reg.register(Tool("doc_analyze", Capability.FS_READ, None, _doc_analyze,
                      "PDF/OOXML structural analysis (no rendering)"))