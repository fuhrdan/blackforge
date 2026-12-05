# developer.py, auditor.py, forensics.py, infra.py, reverse.py, deps.py, testgen.py, docs.py
from __future__ import annotations

import json
from pathlib import Path

from ..core.sandbox import SandboxError
from .base import Agent, AgentContext


class ToolAgent(Agent):
    """Shared executor: resolves the tool, honours sandbox, persists artifacts."""

    tools = ()

    async def execute(self, tool: str, args: dict) -> dict:
        spec = self.ctx.registry.get(tool)
        if spec is None:
            return {"error": f"unknown tool {tool}"}
        target = Path(args["target"]).resolve()
        try:
            spec.available
            result = spec.handler(self.ctx.registry, self.ctx, target, **args)
        except SandboxError as e:
            return {"error": str(e), "skipped": True}
        except FileNotFoundError as e:
            return {"error": f"missing target: {e}"}
        if isinstance(result, dict) and "sha256" in result:
            self.ctx.store.add_artifact(self.ctx.task_id, self.ctx.step_id,
                                        result["sha256"], str(target), "",
                                        target.stat().st_size, f"{self.name}:{tool}")
        self._heuristics(tool, result)
        return result

    def _heuristics(self, tool: str, result: dict) -> None:
        if tool == "entropy" and result.get("packed_hint"):
            self.log_finding("medium", "High entropy — likely packed or encrypted",
                             f"entropy={result['entropy']}", 0.6, [str(result)])
        if tool == "yara" and result.get("count"):
            self.log_finding("high", "YARA rules matched",
                             json.dumps(result["matches"][:10]), 0.75, result["matches"][:10])
        if tool == "doc_analyze":
            for f in result.get("findings", []):
                if f["severity"] in ("medium", "high"):
                    self.log_finding(f["severity"], f"Document marker: {f['marker']}",
                                     json.dumps(f), 0.55, [json.dumps(f)])
        if tool == "source_scan":
            for h in result.get("hits", []):
                if h["severity"] == "high":
                    self.log_finding("medium", f"Source pattern: {h['pattern']}",
                                     h["file"], 0.5, [h["file"]])


class ReverseAgent(ToolAgent):
    name, role = "reverse", "reverse_engineering"
    tools = ("hash", "entropy", "filetype", "strings", "binwalk", "yara")


class ForensicsAgent(ToolAgent):
    name, role = "forensics", "digital_forensics"
    tools = ("hash", "filetype", "exif", "timeline", "pcap_summary", "doc_analyze")


class AuditorAgent(ToolAgent):
    name, role = "auditor", "source_audit"
    tools = ("source_scan", "filetype", "review_findings")


class InfraAgent(ToolAgent):
    name, role = "infra", "infrastructure_diagnostics"
    tools = ("filetype", "pcap_summary")


class DepsAgent(ToolAgent):
    name, role = "deps", "dependency_analysis"
    tools = ("dep_audit",)


class DeveloperAgent(ToolAgent):
    name, role = "developer", "software_development"
    tools = ("filetype", "source_scan")


class TestGenAgent(ToolAgent):
    name, role = "testgen", "automated_testing"
    tools = ("filetype",)


class DocsAgent(ToolAgent):
    name, role = "docs", "technical_documentation"
    tools = ("write_report",)


class ReviewerAgent(ToolAgent):
    name, role = "reviewer", "peer_review"
    tools = ("critique",)