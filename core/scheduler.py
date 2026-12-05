from __future__ import annotations

import asyncio
import logging

from ..config import Settings
from ..db.store import Store
from .supervisor import Supervisor

log = logging.getLogger(__name__)


class Scheduler:
    """Fixed worker pool. Every step is claimed from the DB, so restart is safe."""

    def __init__(self, settings: Settings, store: Store, sup: Supervisor) -> None:
        self.s, self.store, self.sup = settings, store, sup
        self._stop = asyncio.Event()
        self._workers: list[asyncio.Task] = []

    async def _worker(self) -> None:
        while not self._stop.is_set():
            rows = self.store.claimable_steps(limit=1)
            if not rows:
                await asyncio.sleep(0.5)
                continue
            row = rows[0]
            self.store.mark_step(row["id"], "running")
            await self.sup.run_step(row)
            state = await self.sup.evaluate_task(row["task_id"])
            if state != "running":
                self.store.finish_task(row["task_id"], state)
                self.store.emit("task.finished", {"state": state}, task_id=row["task_id"])

    async def start(self) -> None:
        requeued = self.store.reset_running_steps()
        if requeued:
            log.info("requeued %d interrupted steps", requeued)
        self._workers = [asyncio.create_task(self._worker())
                         for _ in range(self.s.max_concurrency)]

    async def stop(self) -> None:
        self._stop.set()
        for w in self._workers:
            w.cancel()
        await asyncio.gather(*self._workers, return_exceptions=True)