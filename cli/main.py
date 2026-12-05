from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

import httpx

from ..config import get_settings


def _client() -> httpx.Client:
    s = get_settings()
    return httpx.Client(base_url=f"http://{s.host}:{s.port}",
                        headers={"Authorization": f"Bearer {s.api_token}"}, timeout=30)


def cmd_init(_: argparse.Namespace) -> int:
    s = get_settings()
    print(f"home:      {s.home}")
    print(f"token:     {s.api_token[:8]}…")
    print(f"workspace: {s.workspace}")
    return 0


def cmd_serve(_: argparse.Namespace) -> int:
    import uvicorn
    from ..logging_setup import configure
    s = get_settings()
    configure(logfile=str(s.logs / "blackforge.log"))
    uvicorn.run("blackforge.api.app:app", host=s.host, port=s.port, log_level="info")
    return 0


def cmd_project(args: argparse.Namespace) -> int:
    with _client() as c:
        r = c.post("/api/projects", json={"name": args.name, "kind": args.kind})
        r.raise_for_status()
        print(r.json()["id"])
    return 0


def cmd_task(args: argparse.Namespace) -> int:
    with _client() as c:
        r = c.post("/api/tasks", json={"project_id": args.project, "requirement": args.requirement,
                                       "target": str(Path(args.target).resolve()), "kind": args.kind})
        r.raise_for_status()
        print(r.json()["id"])
    return 0


def cmd_watch(args: argparse.Namespace) -> int:
    import time
    with _client() as c:
        while True:
            d = c.get(f"/api/tasks/{args.task_id}").json()
            for st in d["steps"]:
                print(f"{st['seq']:>2} {st['agent']:<10} {st['tool']:<16} {st['state']}")
            if d["task"]["state"] in ("done", "failed"):
                print(f"\ntask {d['task']['state']}")
                return 0 if d["task"]["state"] == "done" else 1
            time.sleep(2)


def cmd_knowledge(args: argparse.Namespace) -> int:
    with _client() as c:
        if args.query:
            for r in c.get("/api/knowledge", params={"q": args.query}).json():
                print(f"{r['score']:.4f}  {r['title']}")
        else:
            for r in c.get("/api/knowledge").json():
                print(f"{r['id']}  {r['title']}")
    return 0


def cmd_tools(_: argparse.Namespace) -> int:
    with _client() as c:
        for t in c.get("/api/system").json()["tools"]:
            print(f"{'OK ' if t['available'] else '-- '} {t['name']:<18} {t['capability']}")
    return 0


def cmd_sbom(_: argparse.Namespace) -> int:
    import importlib.metadata as md
    rows = sorted({f"{d.metadata['Name']}=={d.version}" for d in md.distributions()})
    out = Path(args.out)
    out.write_text("\n".join(rows), encoding="utf-8")
    print(f"{len(rows)} packages → {out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="blackforge", description="BLACKFORGE v0.1.0")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init").set_defaults(fn=cmd_init)
    sub.add_parser("serve").set_defaults(fn=cmd_serve)

    sp = sub.add_parser("project"); sp.add_argument("name"); sp.add_argument("--kind", default="auto")
    sp.set_defaults(fn=cmd_project)

    st = sub.add_parser("task"); st.add_argument("project"); st.add_argument("requirement")
    st.add_argument("target"); st.add_argument("--kind", default="auto"); st.set_defaults(fn=cmd_task)

    sw = sub.add_parser("watch"); sw.add_argument("task_id"); sw.set_defaults(fn=cmd_watch)

    sk = sub.add_parser("knowledge"); sk.add_argument("--query"); sk.set_defaults(fn=cmd_knowledge)
    sub.add_parser("tools").set_defaults(fn=cmd_tools)

    sb = sub.add_parser("sbom"); sb.add_argument("--out", default="sbom.txt"); sb.set_defaults(fn=cmd_sbom)

    args = p.parse_args(argv)
    try:
        return args.fn(args)
    except httpx.ConnectError:
        print("error: server not running (blackforge serve)", file=sys.stderr)
        return 2