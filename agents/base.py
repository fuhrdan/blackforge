from __future__ import annotations

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

from ..core.llm.base import LLMProvider
from ..core.registry import ToolRegistry
from ..db.store import Store


@dataclass
class AgentContext:
    store: Store
    registry: ToolRegistry
    llm: LLMProvider
    workspace: Path
    task_id: str
    step_id: str


class Agent(ABC):
    name = "base"
    role = "generic"
    tools: tuple[str, ...] = ()

    def __init__(self, ctx: AgentContext) -> None:
        self.ctx = ctx

    @abstractmethod
    async def execute(self, tool: str, args: dict) -> dict:
        """Run one step. Must return a JSON-serializable dict."""

    async def critique(self, payload: dict) -> dict:
        """Review another agent's output. Deterministic checks first, LLM second."""
        issues = []
        if not payload.get("output"):
            issues.append("empty output")
        if payload.get("exit_code") not in (0, None):
            issues.append(f"non-zero exit {payload['exit_code']}")
        if issues and await self.ctx.llm.available():
            prompt = (f"Review this security tool result for errors or gaps. "
                      f"Return JSON {{\"issues\": [..], \"severity\": \"low|med|high\"}}.\n\n"
                      f"{json.dumps(payload)[:4000]}")
            raw = await self.ctx.llm.complete("You are a meticulous reviewer.", prompt, json_mode=True)
            try:
                extra = json.loads(raw).get("issues", [])
                issues.extend(str(i) for i in extra)
            except (json.JSONDecodeError, AttributeError):
                pass
        return {"issues": issues, "clean": not issues}

    def log_finding(self, severity: str, title: str, detail: str,
                    confidence: float, evidence: list) -> str:
        fid = self.ctx.store.add_finding(self.ctx.task_id, self.ctx.step_id,
                                         severity, title, detail, confidence, evidence)
        self.ctx.store.emit("finding", {"id": fid, "severity": severity, "title": title},
                            task_id=self.ctx.task_id, step_id=self.ctx.step_id)
        return fid