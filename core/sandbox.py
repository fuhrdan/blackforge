from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from ..config import Settings
from ..logging_setup import logging

log = logging.getLogger(__name__)

SAFE_PATH = "/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"


@dataclass
class Limits:
    cpu_seconds: int = 300
    memory_mb: int = 2048
    pids: int = 256
    fsize_mb: int = 256


@dataclass
class ExecResult:
    argv: list[str]
    exit_code: int
    stdout: str
    stderr: str
    duration_ms: int
    timed_out: bool = False
    truncated: bool = False
    backend: str = "bare"
    meta: dict = field(default_factory=dict)


class SandboxError(RuntimeError):
    pass


def _truncate(data: bytes, cap: int) -> tuple[str, bool]:
    if len(data) > cap:
        return data[:cap].decode("utf-8", "replace") + "\n…[truncated]", True
    return data.decode("utf-8", "replace"), False


class BaseSandbox:
    name = "base"

    def __init__(self, settings: Settings) -> None:
        self.s = settings

    def available(self) -> bool:
        return True

    def build(self, argv: list[str], workdir: Path, net: bool) -> list[str]:
        return argv

    def run(self, argv: list[str], workdir: Path, *, net: bool = False,
            timeout: int | None = None, limits: Limits | None = None) -> ExecResult:
        timeout = timeout or self.s.step_timeout
        limits = limits or Limits()
        workdir = workdir.resolve()
        if not workdir.is_dir():
            raise SandboxError(f"workdir missing: {workdir}")
        full = self.build(argv, workdir, net)
        t0 = time.monotonic()
        timed_out = False
        try:
            proc = subprocess.run(
                full, cwd=workdir, capture_output=True, timeout=timeout,
                env={"PATH": SAFE_PATH, "HOME": str(workdir), "LC_ALL": "C"},
                preexec_fn=self._preexec(limits) if os.name != "nt" else None,
            )
            out, ot = _truncate(proc.stdout, self.s.max_output_bytes)
            err, et = _truncate(proc.stderr, self.s.max_output_bytes)
            return ExecResult(argv, proc.returncode, out, err,
                              int((time.monotonic() - t0) * 1000),
                              truncated=ot or et, backend=self.name)
        except subprocess.TimeoutExpired as e:
            timed_out = True
            out, _ = _truncate(e.stdout or b"", self.s.max_output_bytes)
            err, _ = _truncate(e.stderr or b"", self.s.max_output_bytes)
            return ExecResult(argv, 124, out, err, int((time.monotonic() - t0) * 1000),
                              timed_out=True, backend=self.name)
        except FileNotFoundError as e:
            raise SandboxError(f"binary not found: {argv[0]}") from e

    @staticmethod
    def _preexec(limits: Limits):
        def apply() -> None:
            import resource as r
            r.setrlimit(r.RLIMIT_CPU, (limits.cpu_seconds, limits.cpu_seconds))
            r.setrlimit(r.RLIMIT_AS, (limits.memory_mb << 20,) * 2)
            r.setrlimit(r.RLIMIT_NPROC, (limits.pids, limits.pids))
            r.setrlimit(r.RLIMIT_FSIZE, (limits.fsize_mb << 20,) * 2)
            r.setrlimit(r.RLIMIT_CORE, (0, 0))
            os.setsid()
        return apply


class BareSandbox(BaseSandbox):
    """Fallback: rlimits + process group only. No filesystem or network isolation."""
    name = "bare"


class BwrapSandbox(BaseSandbox):
    name = "bwrap"

    def available(self) -> bool:
        return bool(shutil.which("bwrap"))

    def build(self, argv: list[str], workdir: Path, net: bool) -> list[str]:
        out = ["bwrap", "--die-with-parent", "--new-session", "--unshare-pid",
               "--unshare-ipc", "--unshare-uts", "--proc", "/proc", "--dev", "/dev",
               "--tmpfs", "/tmp"]
        for d in ("/usr", "/bin", "/sbin", "/lib", "/lib64", "/etc"):
            if Path(d).exists():
                out += ["--ro-bind", d, d]
        out += ["--bind", str(workdir), str(workdir), "--chdir", str(workdir)]
        if not net:
            out += ["--unshare-net"]
        return out + ["--"] + argv


class DockerSandbox(BaseSandbox):
    """Container isolation. Workdir must live under the workspace root."""
    name = "docker"
    image = "blackforge-sandbox:0.1.0"

    def available(self) -> bool:
        if not shutil.which("docker"):
            return False
        try:
            return subprocess.run(["docker", "info"], capture_output=True, timeout=10).returncode == 0
        except Exception:
            return False

    def build(self, argv: list[str], workdir: Path, net: bool) -> list[str]:
        root = self.s.workspace.resolve()
        try:
            rel = workdir.relative_to(root)
        except ValueError as e:
            raise SandboxError(f"workdir outside workspace: {workdir}") from e
        return ["docker", "run", "--rm", "-i", "--read-only",
                "--network", "bridge" if net else "none",
                "--cpus", "2", "--memory", "2g", "--pids-limit", "256",
                "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                "--tmpfs", "/tmp:rw,size=256m",
                "-v", f"{root}:/work:rw", "-w", f"/work/{rel}",
                self.image, *argv]


class JobObjectSandbox(BaseSandbox):
    """Windows Job Object containment. EXPERIMENTAL: no FS/network isolation."""
    name = "job"

    def available(self) -> bool:
        return os.name == "nt"

    def run(self, argv, workdir, *, net=False, timeout=None, limits=None) -> ExecResult:
        import ctypes
        import ctypes.wintypes as w
        limits = limits or Limits()
        timeout = timeout or self.s.step_timeout
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)

        class Basic(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64),
                        ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", w.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", w.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", w.DWORD),
                        ("SchedulingClass", w.DWORD)]

        class Io(ctypes.Structure):
            _fields_ = [(n, ctypes.c_uint64) for n in
                        ("ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                         "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

        class Ext(ctypes.Structure):
            _fields_ = [("BasicLimitInformation", Basic), ("IoInfo", Io),
                        ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t),
                        ("PeakProcessMemoryUsed", ctypes.c_size_t),
                        ("PeakJobMemoryUsed", ctypes.c_size_t)]

        JOB_OBJECT_LIMIT_PROCESS_MEMORY = 0x100
        JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
        job = k32.CreateJobObjectW(None, None)
        info = Ext()
        info.BasicLimitInformation.LimitFlags = (
            JOB_OBJECT_LIMIT_PROCESS_MEMORY | JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE)
        info.ProcessMemoryLimit = limits.memory_mb << 20
        info.BasicLimitInformation.ActiveProcessLimit = limits.pids
        k32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))

        t0 = time.monotonic()
        p = subprocess.Popen(argv, cwd=workdir, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE,
                             creationflags=subprocess.CREATE_NO_WINDOW)
        k32.AssignProcessToJobObject(job, int(p._handle))  # noqa: SLF001
        timed_out = False
        try:
            so, se = p.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            p.kill()
            so, se = p.communicate()
        out, ot = _truncate(so or b"", self.s.max_output_bytes)
        err, et = _truncate(se or b"", self.s.max_output_bytes)
        return ExecResult(argv, p.returncode or (124 if timed_out else 0), out, err,
                          int((time.monotonic() - t0) * 1000),
                          timed_out=timed_out, truncated=ot or et, backend=self.name)


def build_sandbox(settings: Settings) -> BaseSandbox:
    order = {
        "bwrap": [BwrapSandbox],
        "docker": [DockerSandbox],
        "job": [JobObjectSandbox],
        "bare": [BareSandbox],
        "auto": [BwrapSandbox, DockerSandbox, JobObjectSandbox, BareSandbox],
    }[settings.sandbox]
    for cls in order:
        inst = cls(settings)
        if inst.available():
            log.info("sandbox selected: %s", inst.name)
            return inst
    log.warning("no sandbox backend available, using bare")
    return BareSandbox(settings)


def terminate_group(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True)
    else:
        try:
            os.killpg(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass