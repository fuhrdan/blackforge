import zipfile
from pathlib import Path

from blackforge.core.registry import ToolRegistry
from blackforge.tools.base import register_builtins


def test_detects_vba_project(settings, tmp_path):
    p = tmp_path / "doc.docx"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("word/vbaProject.bin", b"\x00" * 100)
    reg = ToolRegistry(settings); register_builtins(reg)
    out = reg.get("doc_analyze").handler(reg, None, p)
    assert any(f["marker"] == "vbaProject.bin" for f in out["findings"])