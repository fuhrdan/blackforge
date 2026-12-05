from __future__ import annotations

import asyncio
import contextlib
import json
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from ..config import get_settings
from ..core import llm
from ..core.knowledge import KnowledgeBase
from ..core.permissions import PermissionEngine
from ..core.registry import ToolRegistry
from ..core.scheduler import Scheduler
from ..core.supervisor import Supervisor
from ..db.store import Store
from ..plugins import loader
from ..tools.base import register_builtins
from .auth import require_token


class TaskIn(BaseModel):
    project_id: str
    requirement: str = Field(min_length=1, max_length=4000)
    target: str
    kind: str = "auto"


class ApprovalIn(BaseModel):
    approved: bool


class KnowledgeIn(BaseModel):
    kind: str = "note"
    title: str = Field(min_length=1, max_length=200)
    body: str = ""
    approved: bool = False


class ProjectIn(BaseModel):
    name: str
    kind: str = "auto"
    requirement: str = ""


def create_app() -> FastAPI:
    s = get_settings()
    store = Store(s.db_path)
    registry = ToolRegistry(s)
    register_builtins(registry)
    loaded = loader.load_all(store, registry, s.plugin_dir)
    kb = KnowledgeBase(store)
    perms = PermissionEngine(store, [s.workspace, s.samples])
    state: dict = {"sched": None, "sup": None, "llm": None}

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        provider = await llm.resolve(s)
        sup = Supervisor(s, store, registry, perms, provider, kb)
        sched = Scheduler(s, store, sup)
        state.update(sup=sup, sched=sched, llm=provider)
        await sched.start()
        yield
        await sched.stop()

    app = FastAPI(title="BLACKFORGE", version="0.1.0", lifespan=lifespan)
    app.mount("/static", StaticFiles(directory=Path(__file__).parent.parent / "web"), name="static")

    @app.get("/")
    async def index() -> FileResponse:
        return FileResponse(Path(__file__).parent.parent / "web" / "index.html")

    @app.get("/api/health", dependencies=[Depends(require_token)])
    async def health() -> dict:
        return {"ok": True, "plugins": loaded, "sandbox": registry.sandbox.name,
                "llm": state["llm"].name if state["llm"] else "pending"}

    @app.get("/api/system", dependencies=[Depends(require_token)])
    async def system() -> dict:
        return {"sandbox": registry.sandbox.name, "llm": state["llm"].name if state["llm"] else "pending",
                "concurrency": s.max_concurrency, "tools": registry.catalog()}

    @app.post("/api/projects", dependencies=[Depends(require_token)])
    async def new_project(body: ProjectIn) -> dict:
        return {"id": store.create_project(body.name, body.kind, body.requirement)}

    @app.get("/api/projects", dependencies=[Depends(require_token)])
    async def list_projects() -> list[dict]:
        with store.tx() as c:
            return [dict(r) for r in c.execute("SELECT * FROM projects ORDER BY created_at DESC")]

    @app.post("/api/tasks", dependencies=[Depends(require_token)])
    async def new_task(body: TaskIn) -> dict:
        target = Path(body.target).resolve()
        if not target.exists():
            raise HTTPException(400, f"target does not exist: {target}")
        tid = await state["sup"].create_task(body.project_id, body.requirement, str(target), body.kind)
        return {"id": tid}

    @app.get("/api/tasks", dependencies=[Depends(require_token)])
    async def list_tasks() -> list[dict]:
        with store.tx() as c:
            return [dict(r) for r in c.execute("SELECT * FROM tasks ORDER BY created_at DESC LIMIT 200")]

    @app.get("/api/tasks/{task_id}", dependencies=[Depends(require_token)])
    async def get_task(task_id: str) -> dict:
        with store.tx() as c:
            task = c.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
            if not task:
                raise HTTPException(404, "no such task")
            steps = [dict(r) for r in c.execute(
                "SELECT * FROM steps WHERE task_id=? ORDER BY seq", (task_id,))]
            findings = [dict(r) for r in c.execute(
                "SELECT * FROM findings WHERE task_id=?", (task_id,))]
        return {"task": dict(task), "steps": steps, "findings": findings}

    @app.get("/api/tasks/{task_id}/report", dependencies=[Depends(require_token)])
    async def report(task_id: str) -> PlainTextResponse:
        p = s.workspace / f"report_{task_id}.md"
        if not p.exists():
            raise HTTPException(404, "report not generated")
        return PlainTextResponse(p.read_text())

    @app.get("/api/findings", dependencies=[Depends(require_token)])
    async def findings() -> list[dict]:
        with store.tx() as c:
            return [dict(r) for r in c.execute(
                "SELECT * FROM findings ORDER BY created_at DESC LIMIT 300")]

    @app.get("/api/approvals", dependencies=[Depends(require_token)])
    async def approvals() -> list[dict]:
        with store.tx() as c:
            return [dict(r) for r in c.execute(
                "SELECT * FROM approvals WHERE state='pending' ORDER BY created_at")]

    @app.post("/api/approvals/{aid}", dependencies=[Depends(require_token)])
    async def decide(aid: str, body: ApprovalIn) -> dict:
        return {"decided": perms.decide(aid, body.approved)}

    @app.get("/api/knowledge", dependencies=[Depends(require_token)])
    async def search_knowledge(q: str = "") -> list[dict]:
        return kb.search(q) if q else kb.export()[:200]

    @app.post("/api/knowledge", dependencies=[Depends(require_token)])
    async def add_knowledge(body: KnowledgeIn) -> dict:
        return {"id": kb.add(body.kind, body.title, body.body, "operator", body.approved)}

    @app.delete("/api/knowledge/{kid}", dependencies=[Depends(require_token)])
    async def del_knowledge(kid: str) -> dict:
        store.delete_knowledge(kid)
        return {"deleted": kid}

    @app.post("/api/samples", dependencies=[Depends(require_token)])
    async def upload(file: UploadFile) -> dict:
        dest = s.samples / (file.filename or "sample.bin")
        dest.write_bytes(await file.read())
        return {"path": str(dest), "bytes": dest.stat().st_size}

    @app.get("/api/plugins", dependencies=[Depends(require_token)])
    async def plugins() -> list[dict]:
        with store.tx() as c:
            return [dict(r) for r in c.execute("SELECT * FROM plugins")]

    @app.websocket("/ws")
    async def ws(sock: WebSocket, token: str = "") -> None:
        if token != s.api_token:
            await sock.close(code=4401)
            return
        await sock.accept()
        seen = 0
        try:
            while True:
                with store.tx() as c:
                    rows = c.execute("SELECT * FROM events WHERE id>? ORDER BY id LIMIT 50", (seen,)).fetchall()
                for r in rows:
                    seen = r["id"]
                    await sock.send_text(json.dumps({"topic": r["topic"], "task_id": r["task_id"],
                                                     "payload": json.loads(r["payload"]), "ts": r["ts"]}))
                await asyncio.sleep(0.7)
        except WebSocketDisconnect:
            return

    return app


app = create_app()