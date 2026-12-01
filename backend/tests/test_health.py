from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app
from app.workers.dispatcher import TASKS, LocalThreadDispatcher, task


def test_live() -> None:
    with TestClient(app) as client:
        res = client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_ready_reports_components_without_leaking_paths() -> None:
    with TestClient(app) as client:
        res = client.get("/api/v1/health/ready")
    assert res.status_code == 200
    body = res.json()
    names = {c["name"] for c in body["checks"]}
    assert {"database", "storage", "job_queue", "ffmpeg", "ffprobe"} <= names
    assert body["status"] in {"ok", "degraded"}
    assert body["paid_generation_enabled"] is False
    # Não pode expor caminhos locais do servidor.
    assert ":\\" not in res.text and "/Users/" not in res.text


def test_unknown_route_uses_standard_error_shape() -> None:
    with TestClient(app) as client:
        res = client.get("/api/v1/nao-existe")
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "not_found"


def test_local_dispatcher_runs_registered_task() -> None:
    import threading

    done = threading.Event()

    @task("test.ping")
    def _ping(value: int) -> None:
        assert value == 42
        done.set()

    try:
        LocalThreadDispatcher(max_workers=1).enqueue("test.ping", 42)
        assert done.wait(timeout=5)
    finally:
        TASKS.pop("test.ping", None)
