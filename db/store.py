from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

MIGRATIONS = Path(__file__).parent / "migrations"


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def uid(prefix: str = "") -> str:
    return f"{prefix}{uuid.uuid4().hex[:16]}"


class Store:
    """All SQL lives here. Single choke point for DB access and migration."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._migrate()

    def _connect(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("PRAGMA busy_timeout=30000")
        return c

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        c = self._connect()
        try:
            c.execute("BEGIN IMMEDIATE")
            yield c
            c.execute("COMMIT")
        except Exception:
            c.execute("ROLLBACK")
            raise
        finally:
            c.close()

    def _migrate(self) -> None:
        with self.tx() as c:
            c.execute("CREATE TABLE IF NOT EXISTS schema_version (v INTEGER NOT NULL)")
            row = c.execute("SELECT v FROM schema_version").fetchone()
            cur = row["v"] if row else 0
        for f in sorted(MIGRATIONS.glob("*.sql")):
            v = int(f.name.split("_")[0])
            if v <= cur:
                continue
            sql = f.read_text()
            with self.tx() as c:
                c.executescript(sql)
                c.execute("DELETE FROM schema_version")
                c.execute("INSERT INTO schema_version VALUES (?)", (v,))

    # ---- projects / tasks / steps -------------------------------------
    def create_project(self, name: str, kind: str, requirement: str = "") -> str:
        pid = uid("prj_")
        with self.tx() as c:
            c.execute(
                "INSERT INTO projects(id,name,kind,requirement,created_at) VALUES(?,?,?,?,?)",
                (pid, name, kind, requirement, now()),
            )
        return pid

    def create_task(self, project_id: str, title: str, route: str) -> str:
        tid = uid("tsk_")
        with self.tx() as c:
            c.execute(
                "INSERT INTO tasks(id,project_id,title,route,created_at) VALUES(?,?,?,?,?)",
                (tid, project_id, title, route, now()),
            )
        return tid

    def add_step(self, task_id: str, seq: int, agent: str, tool: str,
                 args: dict, deps: list[str]) -> str:
        sid = uid("stp_")
        with self.tx() as c:
            c.execute(
                "INSERT INTO steps(id,task_id,seq,agent,tool,args,deps) VALUES(?,?,?,?,?,?,?)",
                (sid, task_id, seq, agent, tool, json.dumps(args), json.dumps(deps)),
            )
        return sid

    def claimable_steps(self, limit: int = 20) -> list[sqlite3.Row]:
        with self.tx() as c:
            return c.execute(
                """SELECT s.* FROM steps s JOIN tasks t ON t.id=s.task_id
                   WHERE s.state='queued' AND t.state='running'
                     AND NOT EXISTS (
                       SELECT 1 FROM steps d, json_each(s.deps) j
                       WHERE d.id=j.value AND d.state NOT IN ('done','skipped'))
                   ORDER BY s.seq LIMIT ?""",
                (limit,),
            ).fetchall()

    def mark_step(self, step_id: str, state: str, **fields: Any) -> None:
        sets = ", ".join(f"{k}=?" for k in fields) or ""
        with self.tx() as c:
            if sets:
                c.execute(f"UPDATE steps SET state=?, {sets} WHERE id=?", (state, *fields.values(), step_id))
            else:
                c.execute("UPDATE steps SET state=? WHERE id=?", (state, step_id))

    def reset_running_steps(self) -> int:
        with self.tx() as c:
            cur = c.execute("UPDATE steps SET state='queued' WHERE state='running'")
            c.execute("UPDATE tasks SET state='running' WHERE state='running'")
            return cur.rowcount

    def task_steps(self, task_id: str) -> list[sqlite3.Row]:
        with self.tx() as c:
            return c.execute("SELECT * FROM steps WHERE task_id=? ORDER BY seq", (task_id,)).fetchall()

    def task_state(self, task_id: str) -> str | None:
        with self.tx() as c:
            r = c.execute("SELECT state FROM tasks WHERE id=?", (task_id,)).fetchone()
            return r["state"] if r else None

    def finish_task(self, task_id: str, state: str) -> None:
        with self.tx() as c:
            c.execute("UPDATE tasks SET state=?, finished_at=? WHERE id=?", (state, now(), task_id))

    # ---- artifacts / findings -----------------------------------------
    def add_artifact(self, task_id: str, step_id: str | None, sha256: str,
                     path: str, mime: str, size: int, provenance: str) -> str:
        aid = uid("art_")
        with self.tx() as c:
            c.execute(
                """INSERT INTO artifacts(id,step_id,task_id,sha256,path,mime,size,provenance,created_at)
                   VALUES(?,?,?,?,?,?,?,?,?)""",
                (aid, step_id, task_id, sha256, path, mime, size, provenance, now()),
            )
        return aid

    def add_finding(self, task_id: str, step_id: str | None, severity: str,
                    title: str, detail: str, confidence: float, evidence: list) -> str:
        fid = uid("fnd_")
        with self.tx() as c:
            c.execute(
                """INSERT INTO findings(id,task_id,step_id,severity,title,detail,confidence,evidence,created_at)
                   VALUES(?,?,?,?,?,?,?,?,?)""",
                (fid, task_id, step_id, severity, title, detail, confidence,
                 json.dumps(evidence), now()),
            )
        return fid

    # ---- knowledge -----------------------------------------------------
    def add_knowledge(self, kind: str, title: str, body: str, source: str,
                      embedding: bytes | None, approved: int = 0) -> str:
        kid = uid("knw_")
        with self.tx() as c:
            c.execute(
                """INSERT INTO knowledge(id,kind,title,body,source,approved,embedding,created_at)
                   VALUES(?,?,?,?,?,?,?,?)""",
                (kid, kind, title, body, source, approved, embedding, now()),
            )
        return kid

    def fts_search(self, query: str, limit: int = 20) -> list[sqlite3.Row]:
        with self.tx() as c:
            return c.execute(
                """SELECT k.*, bm25(knowledge_fts) AS rank FROM knowledge_fts
                   JOIN knowledge k ON k.rowid=knowledge_fts.rowid
                   WHERE knowledge_fts MATCH ? ORDER BY rank LIMIT ?""",
                (query, limit),
            ).fetchall()

    def all_embeddings(self) -> list[sqlite3.Row]:
        with self.tx() as c:
            return c.execute("SELECT id, title, body, embedding FROM knowledge WHERE embedding IS NOT NULL").fetchall()

    def delete_knowledge(self, kid: str) -> None:
        with self.tx() as c:
            c.execute("DELETE FROM knowledge WHERE id=?", (kid,))

    def add_edge(self, src: str, dst: str, rel: str) -> None:
        with self.tx() as c:
            c.execute("INSERT OR IGNORE INTO edges VALUES(?,?,?,?)", (src, dst, rel, now()))

    # ---- events --------------------------------------------------------
    def emit(self, topic: str, payload: dict, task_id: str | None = None,
             step_id: str | None = None) -> None:
        with self.tx() as c:
            c.execute(
                "INSERT INTO events(ts,topic,task_id,step_id,payload) VALUES(?,?,?,?,?)",
                (now(), topic, task_id, step_id, json.dumps(payload)),
            )