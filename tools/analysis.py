# blackforge/tools/analysis.py
from __future__ import annotations
from pathlib import Path

from ..core.permissions import Capability
from ..core.registry import Tool


def _review_findings(reg, ctx, target: Path, **args):
    task_id = ctx.task_id
    rows = ctx.store.tx  # noqa
    with ctx.store.tx() as c:
        findings = [dict(r) for r in c.execute(
            "SELECT severity,title,detail,confidence FROM findings WHERE task_id=?", (task_id,))]
    sev = {"low": 0, "medium": 0, "high": 0, "critical": 0}
    for f in findings:
        sev[f["severity"]] = sev.get(f["severity"], 0) + 1
    return {"finding_count": len(findings), "by_severity": sev,
            "top": findings[:10]}


def _write_report(reg, ctx, target: Path, **args):
    with ctx.store.tx() as c:
        findings = [dict(r) for r in c.execute(
            "SELECT severity,title,detail,confidence FROM findings WHERE task_id=?", (ctx.task_id,))]
        steps = [dict(r) for r in c.execute(
            "SELECT seq,agent,tool,state,exit_code FROM steps WHERE task_id=? ORDER BY seq",
            (ctx.task_id,))]
    lines = [f"# Analysis report — task {ctx.task_id}", "",
             f"Target: `{target}`", "", "## Execution trace", ""]
    lines += [f"{s['seq']}. {s['agent']}/{s['tool']} → {s['state']} (exit {s['exit_code']})" for s in steps]
    lines += ["", f"## Findings ({len(findings)})", ""]
    for f in findings:
        lines.append(f"- **{f['severity'].upper()}** {f['title']} (conf {f['confidence']})")
        if f["detail"]:
            lines.append(f"  - `{f['detail'][:300]}`")
    out = Path(ctx.workspace) / f"report_{ctx.task_id}.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    return {"report": str(out), "bytes": out.stat().st_size, "findings": len(findings)}


def _critique(reg, ctx, target: Path, **args):
    with ctx.store.tx() as c:
        steps = [dict(r) for r in c.execute(
            "SELECT seq,agent,tool,state,exit_code,error FROM steps WHERE task_id=? ORDER BY seq",
            (ctx.task_id,))]
    issues = [f"step {s['seq']} {s['tool']} failed: {s['error']}" for s in steps
              if s["state"] == "failed"]
    return {"issues": issues, "clean": not issues}


def register(reg) -> None:
    reg.register(Tool("review_findings", Capability.FS_READ, None, _review_findings, "Aggregate findings"))
    reg.register(Tool("write_report", Capability.FS_WRITE, None, _write_report, "Markdown report"))
    reg.register(Tool("critique", Capability.FS_READ, None, _critique, "Peer-review step results"))