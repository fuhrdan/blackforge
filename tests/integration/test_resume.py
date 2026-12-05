from blackforge.core.scheduler import Scheduler
from blackforge.core.supervisor import Supervisor
from blackforge.core.registry import ToolRegistry
from blackforge.core.permissions import PermissionEngine
from blackforge.core.knowledge import KnowledgeBase
from blackforge.core.llm.none import NullProvider


async def test_running_steps_requeued(settings, store, elf):
    reg = ToolRegistry(settings)
    sup = Supervisor(settings, store, reg, PermissionEngine(store, [settings.workspace]),
                     NullProvider(), KnowledgeBase(store))
    pid = store.create_project("p", "auto")
    tid = store.create_task(pid, "t", "reverse")
    sid = store.add_step(tid, 0, "reverse", "hash", {"target": str(elf)}, [])
    store.finish_task(tid, "running")
    store.mark_step(sid, "running")
    sched = Scheduler(settings, store, sup)
    await sched.start()
    assert store.task_steps(tid)[0]["state"] == "queued"
    await sched.stop()