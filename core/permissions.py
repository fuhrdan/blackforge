from __future__ import annotations

import asyncio
import fnmatch
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from ..db.store import Store, now, uid


class Capability(StrEnum):
    FS_READ = "fs.read"
    FS_WRITE = "fs.write"
    PROC_SPAWN = "proc.spawn"
    NET_EGRESS = "net.egress"
    LLM_CALL = "llm.call"
    DOCKER = "docker.run"


class Decision(StrEnum):
    ALLOW = "allow"
    DENY = "deny"
    ASK = "ask"


DEFAULT_POLICY: dict[Capability, str] = {
    Capability.FS_READ: "allow",
    Capability.FS_WRITE: "allow",
    Capability.PROC_SPAWN: "allow",
    Capability.LLM_CALL: "allow",
    Capability.NET_EGRESS: "ask",
    Capability.DOCKER: "allow",
}


@dataclass
class Verdict:
    decision: Decision
    reason: str
    approval_id: str | None = None


class PermissionEngine:
    """Deny-by-default outside the allowlisted roots; network requires approval."""

    def __init__(self, store: Store, roots: list[Path], policy: dict | None = None) -> None:
        self.store = store
        self.roots = [r.resolve() for r in roots]
        self.policy = {**DEFAULT_POLICY, **(policy or {})}
        self._waiters: dict[str, asyncio.Future] = {}

    def _in_roots(self, target: str) -> bool:
        try:
            p = Path(target).resolve()
        except OSError:
            return False
        return any(p == r or r in p.parents for r in self.roots)

    def evaluate(self, cap: Capability, target: str) -> Decision:
        if cap in (Capability.FS_READ, Capability.FS_WRITE):
            if not self._in_roots(target):
                return Decision.DENY
            if cap is Capability.FS_WRITE and not self._in_roots(str(Path(target).parent)):
                return Decision.DENY
        return Decision(self.policy.get(cap, "ask"))

    async def request(self, cap: Capability, target: str, *,
                      task_id: str | None = None, step_id: str | None = None) -> Verdict:
        d = self.evaluate(cap, target)
        if d is Decision.ALLOW:
            return Verdict(Decision.ALLOW, "policy")
        if d is Decision.DENY:
            return Verdict(Decision.DENY, f"{target} outside workspace roots")
        aid = uid("apr_")
        self.store.tx.__self__  # noqa: B018
        with self.store.tx() as c:
            c.execute(
                """INSERT INTO approvals(id,task_id,step_id,capability,target,created_at)
                   VALUES(?,?,?,?,?,?)""",
                (aid, task_id, step_id, cap.value, target, now()),
            )
        fut: asyncio.Future = asyncio.get_running_loop().create_future()
        self._waiters[aid] = fut
        try:
            ok = await asyncio.wait_for(fut, timeout=600)
        except asyncio.TimeoutError:
            ok = False
        finally:
            self._waiters.pop(aid, None)
        return Verdict(Decision.ALLOW if ok else Decision.DENY,
                       "operator approved" if ok else "operator denied/timeout", aid)

    def decide(self, approval_id: str, approved: bool) -> bool:
        with self.store.tx() as c:
            c.execute("UPDATE approvals SET state=?, decided_at=? WHERE id=? AND state='pending'",
                      ("approved" if approved else "denied", now(), approval_id))
        fut = self._waiters.get(approval_id)
        if fut and not fut.done():
            fut.set_result(approved)
            return True
        return False