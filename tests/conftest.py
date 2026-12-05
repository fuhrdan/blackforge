import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from blackforge.config import Settings  # noqa: E402
from blackforge.db.store import Store  # noqa: E402


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    s = Settings(home=tmp_path / "bf", sandbox="bare", max_concurrency=1)
    s.ensure()
    return s


@pytest.fixture
def store(settings: Settings) -> Store:
    return Store(settings.db_path)


@pytest.fixture
def elf(tmp_path: Path) -> Path:
    p = tmp_path / "sample.bin"
    p.write_bytes(b"\x7fELF\x02\x01\x01" + os.urandom(64) + b"UPX0UPX1VirtualAllocEx")
    return p