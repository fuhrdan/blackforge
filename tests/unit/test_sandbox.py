import sys
from pathlib import Path

from blackforge.core.sandbox import BareSandbox, Limits, SandboxError
import pytest


def test_captures_stdout(settings, tmp_path):
    r = BareSandbox(settings).run([sys.executable, "-c", "print('hi')"], tmp_path)
    assert r.exit_code == 0 and "hi" in r.stdout and r.backend == "bare"


def test_timeout(settings, tmp_path):
    r = BareSandbox(settings).run([sys.executable, "-c", "import time;time.sleep(5)"],
                                  tmp_path, timeout=1)
    assert r.timed_out and r.exit_code == 124


def test_truncation(settings, tmp_path):
    settings.max_output_bytes = 10
    r = BareSandbox(settings).run([sys.executable, "-c", "print('x'*500)"], tmp_path)
    assert r.truncated and "truncated" in r.stdout


def test_missing_binary(settings, tmp_path):
    with pytest.raises(SandboxError):
        BareSandbox(settings).run(["definitely-not-a-binary-xyz"], tmp_path)