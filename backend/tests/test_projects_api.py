from __future__ import annotations

import shutil
import subprocess
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.ratelimit import create_limiter, upload_limiter, validate_limiter
from app.main import app
from app.media import adapters as media_adapters
from app.media.adapters import DownloadContext, SourceInspection
from app.media.errors import CancelledError
from app.models.projects import MediaAsset, ProcessingJob, Project
from app.models.trends import TrendingVideo, TrendSource
from app.services import projects as service

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg não instalado")


@pytest.fixture(scope="session")
def sample_video(tmp_path_factory: pytest.TempPathFactory) -> Path:
    if shutil.which("ffmpeg") is None:
        pytest.skip("FFmpeg não instalado")
    out = tmp_path_factory.mktemp("media") / "amostra.mp4"
    subprocess.run(  # noqa: S603
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=320x240:rate=25",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=16000",
            "-t",
            "2",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            str(out),
        ],
        check=True,
        timeout=60,
    )
    return out


@pytest.fixture(autouse=True)
def _clean() -> Iterator[None]:
    for limiter in (create_limiter, upload_limiter, validate_limiter):
        limiter.reset()
    with SessionLocal() as db:
        for model in (MediaAsset, ProcessingJob, Project):
            db.execute(delete(model))
        db.commit()
    yield


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


def _wait_job(client: TestClient, job_id: str) -> dict:
    deadline = time.time() + 20
    while time.time() < deadline:
        job = client.get(f"/api/v1/jobs/{job_id}").json()
        if job["status"] in ("completed", "failed", "cancelled"):
            return job
        time.sleep(0.05)
    raise AssertionError("job não terminou")


def _upload(client: TestClient, project_id: str, data: bytes, filename: str = "video.mp4", **params):  # noqa: ANN003, ANN202
    return client.put(
        f"/api/v1/projects/{project_id}/upload",
        params={"filename": filename, **params},
        content=data,
        headers={"Content-Type": "application/octet-stream"},
    )


@needs_ffmpeg
def test_upload_flow_end_to_end(client: TestClient, sample_video: Path) -> None:
    caps = client.get("/api/v1/sources/capabilities").json()
    assert caps["upload"] is True and caps["platform_links"] is False

    res = client.post("/api/v1/projects", json={"source_type": "upload", "title": "Vídeo enviado"})
    project = res.json()
    assert res.status_code == 201 and project["status"] == "awaiting_confirmation"

    # Sem confirmar direitos, o upload é recusado.
    denied = _upload(client, project["id"], sample_video.read_bytes())
    assert denied.status_code == 422 and denied.json()["error"]["code"] == "rights_required"

    res = _upload(
        client, project["id"], sample_video.read_bytes(), filename="Minha Live.mp4", rights_confirmed="true"
    )
    assert res.status_code == 202
    job = _wait_job(client, res.json()["id"])
    assert job["status"] == "completed", job

    detail = client.get(f"/api/v1/projects/{project['id']}").json()
    assert detail["status"] == "ready" and detail["rights_confirmed"] is True
    assert detail["title"] == "Minha Live" and detail["source_filename"] == "Minha Live.mp4"
    media = detail["media"]
    assert (media["width"], media["height"]) == (320, 240)
    assert 1.5 < media["duration_seconds"] < 2.5 and media["has_audio"] is True
    assert len(media["checksum_sha256"]) == 64
    assert ":\\" not in str(detail) and "storage" not in str(detail)  # sem caminhos locais

    thumb = client.get(f"/api/v1/projects/{project['id']}/thumbnail")
    assert thumb.status_code == 200 and thumb.content[:2] == b"\xff\xd8"
    partial = client.get(f"/api/v1/projects/{project['id']}/source", headers={"Range": "bytes=0-99"})
    assert partial.status_code == 206 and len(partial.content) == 100

    # Não aceita segundo vídeo no mesmo projeto.
    assert _upload(client, project["id"], sample_video.read_bytes()).status_code == 409

    listing = client.get("/api/v1/projects").json()
    assert listing["total"] == 1 and listing["items"][0]["has_thumbnail"] is True

    assert client.delete(f"/api/v1/projects/{project['id']}").status_code == 204
    assert client.get(f"/api/v1/projects/{project['id']}").status_code == 404
    assert not (get_settings().storage_path / "projects" / project["id"]).exists()


def test_upload_rejects_wrong_format_and_disguised_file(client: TestClient) -> None:
    pid = client.post("/api/v1/projects", json={"source_type": "upload", "rights_confirmed": True}).json()[
        "id"
    ]
    bad_ext = _upload(client, pid, b"\x00\x00\x00\x18ftypisom", filename="video.exe")
    assert bad_ext.status_code == 415 and bad_ext.json()["error"]["code"] == "unsupported_format"
    disguised = _upload(client, pid, b"MZ\x90\x00 isto e um executavel" * 10, filename="video.mp4")
    assert disguised.status_code == 415 and disguised.json()["error"]["code"] == "not_a_video"
    empty = _upload(client, pid, b"", filename="video.mp4")
    assert empty.status_code == 422
    assert not list((get_settings().storage_path / "projects" / pid).glob("*"))


def test_upload_size_limit(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "max_upload_size_mb", 1)
    pid = client.post("/api/v1/projects", json={"source_type": "upload", "rights_confirmed": True}).json()[
        "id"
    ]
    res = _upload(client, pid, b"\x00\x00\x00\x18ftypisom" + b"0" * (2 * 1024 * 1024))
    assert res.status_code == 413 and res.json()["error"]["code"] == "too_large"


@needs_ffmpeg
def test_corrupted_video_fails_with_clear_message(client: TestClient) -> None:
    pid = client.post("/api/v1/projects", json={"source_type": "upload", "rights_confirmed": True}).json()[
        "id"
    ]
    res = _upload(client, pid, b"\x00\x00\x00\x18ftypisom" + b"lixo" * 5000)
    job = _wait_job(client, res.json()["id"])
    assert job["status"] == "failed" and job["error_code"] == "invalid_media"
    assert client.get(f"/api/v1/projects/{pid}").json()["status"] == "failed"


@needs_ffmpeg
def test_duration_limit(client: TestClient, sample_video: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.media import probe

    monkeypatch.setattr(get_settings(), "max_source_duration_minutes", 1)
    real = probe.ffprobe

    def long_video(path: Path):  # noqa: ANN202
        info = real(path)
        info.duration_seconds = 3600
        return info

    monkeypatch.setattr(service, "ffprobe", long_video)
    pid = client.post("/api/v1/projects", json={"source_type": "upload", "rights_confirmed": True}).json()[
        "id"
    ]
    job = _wait_job(client, _upload(client, pid, sample_video.read_bytes()).json()["id"])
    assert job["error_code"] == "too_long"


def test_youtube_link_blocked_when_disabled(client: TestClient) -> None:
    res = client.post(
        "/api/v1/projects",
        json={
            "source_type": "url",
            "source_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "rights_confirmed": True,
        },
    )
    assert res.status_code == 409 and res.json()["error"]["code"] == "link_download_disabled"
    check = client.post(
        "/api/v1/sources/validate", json={"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"}
    ).json()
    assert check["supported"] is False and check["error_code"] == "link_download_disabled"
    internal = client.post(
        "/api/v1/projects", json={"source_type": "url", "source_url": "http://127.0.0.1/a.mp4"}
    )
    assert internal.status_code == 422 and internal.json()["error"]["code"] == "blocked_destination"
    other = client.post("/api/v1/sources/validate", json={"url": "https://example.com/pagina"}).json()
    assert other["error_code"] in ("unsupported_source", "dns_error")


class FakeAdapter:
    name = "direct"

    def __init__(self, source: Path | None, block: threading.Event | None = None) -> None:
        self.source = source
        self.block = block

    def can_handle(self, url: str) -> bool:
        return True

    def inspect(self, url: str) -> SourceInspection:
        return SourceInspection(self.name, True, title="remoto.mp4", size_bytes=123)

    def download(self, url: str, dest_dir: Path, ctx: DownloadContext) -> Path:
        if self.block is not None:
            while not ctx.is_cancelled():
                time.sleep(0.02)
            raise CancelledError
        ctx.on_progress(100.0)
        out = dest_dir / "original.mp4"
        shutil.copy(self.source, out)  # type: ignore[arg-type]
        return out


@needs_ffmpeg
def test_direct_url_project(client: TestClient, sample_video: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(media_adapters, "adapters_factory", lambda: [FakeAdapter(sample_video)])
    monkeypatch.setattr(service, "validate_public_url", lambda u: u)
    res = client.post(
        "/api/v1/projects",
        json={"source_type": "url", "source_url": "https://cdn.example.com/v.mp4", "rights_confirmed": True},
    )
    assert res.status_code == 201
    job = res.json()["latest_job"]
    assert _wait_job(client, job["id"])["status"] == "completed"
    detail = client.get(f"/api/v1/projects/{res.json()['id']}").json()
    assert detail["status"] == "ready" and detail["source_adapter"] == "direct"


def test_cancel_download_and_delete_rules(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(media_adapters, "adapters_factory", lambda: [FakeAdapter(None, threading.Event())])
    monkeypatch.setattr(service, "validate_public_url", lambda u: u)
    res = client.post(
        "/api/v1/projects",
        json={"source_type": "url", "source_url": "https://cdn.example.com/v.mp4", "rights_confirmed": True},
    ).json()
    job_id = res["latest_job"]["id"]
    blocked = client.delete(f"/api/v1/projects/{res['id']}")
    assert blocked.status_code == 409 and blocked.json()["error"]["code"] == "job_active"
    assert client.post(f"/api/v1/jobs/{job_id}/cancel").status_code == 200
    job = _wait_job(client, job_id)
    assert job["status"] == "cancelled"
    assert client.get(f"/api/v1/projects/{res['id']}").json()["status"] == "cancelled"
    assert client.post(f"/api/v1/jobs/{job_id}/cancel").status_code == 409
    assert client.delete(f"/api/v1/projects/{res['id']}").status_code == 204


@needs_ffmpeg
def test_radar_create_project_requires_confirmation(
    client: TestClient, sample_video: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with SessionLocal() as db:
        db.execute(delete(TrendingVideo))
        src = db.query(TrendSource).filter_by(platform="youtube").one_or_none()
        if src is None:
            src = TrendSource(platform="youtube", provider_name="t", status="active", configuration_json={})
            db.add(src)
            db.flush()
        video = TrendingVideo(
            source_id=src.id,
            platform_video_id="dQw4w9WgXcQ",
            canonical_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            title="Vídeo do Radar",
            available_metrics_json={},
        )
        db.add(video)
        db.commit()
        video_id = video.id

    res = client.post(f"/api/v1/trends/videos/{video_id}/create-project")
    assert res.status_code == 201
    project = res.json()
    assert project["status"] == "awaiting_confirmation" and project["origin"] == "radar"
    assert project["latest_job"] is None  # nada foi baixado
    again = client.post(f"/api/v1/trends/videos/{video_id}/create-project").json()
    assert again["id"] == project["id"]  # idempotente

    no_rights = client.post(f"/api/v1/projects/{project['id']}/ingest", json={"rights_confirmed": False})
    assert no_rights.status_code == 422
    disabled = client.post(f"/api/v1/projects/{project['id']}/ingest", json={"rights_confirmed": True})
    assert disabled.status_code == 409 and disabled.json()["error"]["code"] == "link_download_disabled"

    # Alternativa: enviar o arquivo no mesmo projeto.
    up = _upload(client, project["id"], sample_video.read_bytes(), rights_confirmed="true")
    assert up.status_code == 202
    assert _wait_job(client, up.json()["id"])["status"] == "completed"
    done = client.get(f"/api/v1/projects/{project['id']}").json()
    assert done["status"] == "ready" and done["source_type"] == "upload"
    assert done["source_url"] == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"  # origem preservada


def test_recover_interrupted_jobs(client: TestClient) -> None:
    with SessionLocal() as db:
        p = Project(title="x", source_type="upload", status="ingesting", settings_json={})
        db.add(p)
        db.flush()
        db.add(ProcessingJob(project_id=p.id, job_type="ingest", status="downloading"))
        db.commit()
        pid = p.id
    assert service.recover_interrupted_jobs() == 1
    detail = client.get(f"/api/v1/projects/{pid}").json()
    assert detail["status"] == "failed" and detail["latest_job"]["error_code"] == "interrupted"


def test_rate_limit_on_validate(client: TestClient) -> None:
    for _ in range(20):
        client.post("/api/v1/sources/validate", json={"url": "http://127.0.0.1/a.mp4"})
    res = client.post("/api/v1/sources/validate", json={"url": "http://127.0.0.1/a.mp4"})
    assert res.status_code == 429 and res.json()["error"]["code"] == "rate_limited"
