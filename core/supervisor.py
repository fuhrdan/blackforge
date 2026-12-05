from __future__ import annotations

import json
import logging
from pathlib import Path

from ..agents.base import Agent, AgentContext
from ..agents.developer import DeveloperAgent
from ..agents.docs import DocsAgent
from ..agents.forensics import ForensicsAgent
from ..agents.auditor import AuditorAgent
from ..agents.infra import InfraAgent
from ..agents.reverse import ReverseAgent
from ..agents.deps import DepsAgent
from ..agents.testgen import TestGenAgent
from ..agents.reviewer import ReviewerAgent
from ..config import Settings
from ..db.store import Store, now
from .knowledge import KnowledgeBase
from .llm.base import LLMProvider
from .permissions import Capability, Decision, PermissionEngine
from .planner import decompose
from .registry import ToolRegistry

log = logging.getLogger(__name__)

AGENTS: dict[str, type[Agent]] = {
    a.name: a for a in (ReverseAgent, ForensicsAgent, AuditorAgent, InfraAgent,
                        DepsAgent, DeveloperAgent, TestGenAgent, DocsAgent, ReviewerAgent)
}


class Supervisor:
    def __init__(self, settings: Settings, store: Store, registry: ToolRegistry,
                 perms: PermissionEngine, llm: LLMProvider, kb: KnowledgeBase) -> None:
        self.s, self.store, self.registry = settings, store, registry
        self.perms, self.llm, self.kb = perms, llm, kb
        self._sem = None

    async def create_task(self, project_id: str, requirement: str,
                          target: str, kind: str = "auto") -> str:
        route, specs = decompose(requirement, kind, target)
        tid = self.store.create_task(project_id, requirement[:200], route)
        ids: list[str] = []
        for seq, spec in enumerate(specs):
            deps = [ids[i] for i in spec.deps if i < len(ids)]
            ids.append(self.store.add_step(tid, seq, spec.agent, spec.tool, spec.args, deps))
        self.store.finish_task(tid, "running")
        self.store.emit("task.created", {"route": route, "steps": len(specs)}, task_id=tid)
        self.kb.add("procedure", f"Route {route} for: {requirement[:80]}",
                    json.dumps([s.tool for s in specs]), f"task:{tid}")
        return tid

    async def run_step(self, row) -> None:
        sid, tid = row["id"], row["task_id"]
        self.store.mark_step(sid, "running", started_at=now())
        self.store.emit("step.started", {"tool": row["tool"], "agent": row["agent"]},
                        task_id=tid, step_id=sid)
        args = json.loads(row["args"])
        cap = Capability.FS_READ
        tool = self.registry.get(row["tool"])
        if tool:
            cap = tool.capability
        verdict = await self.perms.request(cap, args.get("target", ""), task_id=tid, step_id=sid)
        if verdict.decision is not Decision.ALLOW:
            self.store.mark_step(sid, "skipped", error=verdict.reason, finished_at=now())
            self.store.emit("step.skipped", {"reason": verdict.reason}, task_id=tid, step_id=sid)
            return
        ctx = AgentContext(self.store, self.registry, self.llm,
                           self.s.workspace, tid, sid)
        agent = AGENTS[row["agent"]](ctx)
        try:
            result = await agent.execute(row["tool"], args)
        except Exception as e:  # noqa: BLE001 — a step must never kill the worker
            log.exception("step failed", extra={"step_id": sid})
            self.store.mark_step(sid, "failed", error=str(e)[:2000], finished_at=now())
            self.store.emit("step.failed", {"error": str(e)[:400]}, task_id=tid, step_id=sid)
            return
        payload = json.dumps(result)[: self.s.max_output_bytes]
        self.store.mark_step(sid, "done", output=payload, exit_code=0, finished_at=now())
        self.store.emit("step.done", {"tool": row["tool"]}, task_id=tid, step_id=sid)
        if self.llm.name != "none":
            critique = await agent.critique({"output": payload, "exit_code": 0})
            if not critique["clean"]:
                self.store.emit("step.critique", critique, task_id=tid, step_id=sid)

    async def evaluate_task(self, task_id: str) -> str:
        rows = self.store.task_steps(task_id)
        states = {r["state"] for r in rows}
        if states & {"queued", "running"}:
            return "running"
        if "failed" in states:
            return "failed"
        return "done"