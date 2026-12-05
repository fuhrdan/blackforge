import asyncio

import pytest
from fastapi.testclient import TestClient

from blackforge.api.app import create_app


@pytest.fixture
def client(settings, monkeypatch):
    monkeypatch.setenv("BF_HOME", str(settings.home))
    from blackforge.config import reset_settings
    reset_settings()
    with TestClient(create_app()) as c:
        from blackforge.config import get_settings
        c.headers.update({"Authorization": f"Bearer {get_settings().api_token}"})
        yield c


def test_full_reverse_task(client, elf):
    pid = client.post("/api/projects", json={"name": "t"}).json()["id"]
    tid = client.post("/api/tasks", json={"project_id": pid, "requirement": "reverse sample",
                                          "target": str(elf), "kind": "reverse"}).json()["id"]
    for _ in range(120):
        d = client.get(f"/api/tasks/{tid}").json()
        if d["task"]["state"] in ("done", "failed"):
            break
        import time; time.sleep(0.25)
    assert d["task"]["state"] == "done"
    assert all(s["state"] in ("done", "skipped") for s in d["steps"])
    assert client.get(f"/api/tasks/{tid}/report").status_code == 200


def test_auth_required(settings):
    with TestClient(create_app()) as c:
        assert c.get("/api/tasks").status_code == 401