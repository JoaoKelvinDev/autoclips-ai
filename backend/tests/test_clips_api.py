from __future__ import annotations

import json
import shutil
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.main import app
from app.models.clips import Clip
from app.models.projects import MediaAsset, ProcessingJob, Project
from app.models.transcripts import Transcript
from app.providers.transcription.base import Segment, TranscriptResult, Word
from app.services import clips as clips_service
from app.services import transcription

PODCAST = json.loads(
    (Path(__file__).parent / "fixtures" / "podcast_pt_whisper.json").read_text(encoding="utf-8")
)
needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg não instalado")


@pytest.fixture(autouse=True)
def _clean(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(transcription, "unload_model", lambda: None)
    monkeypatch.setattr(clips_service, "rescorer_factory", lambda intent: None)
    with SessionLocal() as db:
        for model in (Clip, Transcript, MediaAsset, ProcessingJob, Project):
            db.execute(delete(model))
        db.commit()
    yield


@pytest.fixture(autouse=True)
def renders(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, object]]:
    """Registra o render automático (pós-seleção) sem gerar vídeo de verdade nestes testes."""
    calls: list[tuple[str, object]] = []
    monkeypatch.setattr(
        clips_service.rendering, "request_render", lambda db, pid, ids, ov: calls.append((pid, ids))
    )
    return calls


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


def _wait(client: TestClient, job_id: str) -> dict:
    deadline = time.time() + 20
    while time.time() < deadline:
        job = client.get(f"/api/v1/jobs/{job_id}").json()
        if job["status"] in ("completed", "failed", "cancelled"):
            return job
        time.sleep(0.05)
    raise AssertionError("job não terminou")


def _project(sample_video: Path | None = None, *, with_transcript: bool = False) -> str:
    """Projeto 'pronto' de 100 s; com ``sample_video`` o arquivo real fica no storage."""
    with SessionLocal() as db:
        p = Project(
            title="Podcast",
            source_type="upload",
            status="ready",
            rights_confirmed=True,
            settings_json=clips_service.validate_settings(
                {"clip_count": 3, "min_seconds": 12, "ideal_seconds": 25, "max_seconds": 45}
            ),
        )
        db.add(p)
        db.flush()
        folder = get_settings().storage_path / "projects" / p.id
        folder.mkdir(parents=True, exist_ok=True)
        if sample_video is not None:
            shutil.copy(sample_video, folder / "original.mp4")
        db.add(
            MediaAsset(
                project_id=p.id,
                asset_type="original",
                storage_key=f"projects/{p.id}/original.mp4",
                mime_type="video/mp4",
                size_bytes=1,
                duration_seconds=100.0,
                metadata_json={"has_audio": True},
            )
        )
        if with_transcript:
            db.add(
                Transcript(
                    project_id=p.id,
                    language="pt",
                    full_text="x",
                    segments_json=PODCAST,
                    word_count=197,
                    provider="faster_whisper",
                    model_name="small",
                    params_json={},
                )
            )
            p.status = "transcribed"
        db.commit()
        return p.id


class PodcastProvider:
    name = "fake"

    def transcribe(self, audio_path, *, language, on_progress, is_cancelled):  # noqa: ANN001, ANN201
        segs = [
            Segment(
                i,
                s["start"],
                s["end"],
                s["text"],
                [Word(w["start"], w["end"], w["word"], w["probability"]) for w in s["words"]],
            )
            for i, s in enumerate(PODCAST)
        ]
        return TranscriptResult("pt", 0.99, segs, 95.0, "small", {"device": "cpu"})


@needs_ffmpeg
def test_process_transcribes_then_selects(
    client: TestClient, sample_video: Path, monkeypatch: pytest.MonkeyPatch, renders: list
) -> None:
    monkeypatch.setattr(transcription, "provider_factory", lambda: PodcastProvider())
    pid = _project(sample_video)
    job = client.post(f"/api/v1/projects/{pid}/process", json={"language": "pt"}).json()
    done = _wait(client, job["id"])
    assert done["status"] == "completed"

    project = client.get(f"/api/v1/projects/{pid}").json()
    assert project["status"] == "clips_ready" and project["clip_count"] == 3
    assert renders == [(pid, None)]  # já pediu os vídeos legendados de todos os cortes

    data = client.get(f"/api/v1/projects/{pid}/clips").json()
    assert [c["rank"] for c in data["items"]] == [1, 2, 3]
    top = data["items"][0]
    assert top["suggested_title"].startswith("Você sabia")
    assert top["provider"] == "heuristic" and top["render_status"] == "pending"
    assert set(top["signals"]) >= {"hook", "standalone", "completeness", "specificity", "reaction", "fluency"}
    assert abs(sum(top["weights"].values()) - 1) < 0.01
    assert top["words"][0]["start"] >= 0
    assert data["provider"] == "heuristic" and data["settings"]["clip_count"] == 3
    assert client.get(f"/api/v1/clips/{top['id']}").json()["id"] == top["id"]


def test_select_again_with_other_settings(client: TestClient) -> None:
    pid = _project(with_transcript=True)
    bad = client.post(f"/api/v1/projects/{pid}/select", json={"min_seconds": 50, "ideal_seconds": 30})
    assert bad.status_code == 422

    job = client.post(
        f"/api/v1/projects/{pid}/select", json={"intent": "storytelling", "clip_count": 2}
    ).json()
    assert _wait(client, job["id"])["status"] == "completed"
    data = client.get(f"/api/v1/projects/{pid}/clips").json()
    assert len(data["items"]) == 2 and data["items"][0]["intent"] == "storytelling"
    assert data["items"][0]["transcript_text"].startswith("Deixa eu te contar")

    chrono = client.post(
        f"/api/v1/projects/{pid}/select", json={"order": "chronological", "clip_count": 3}
    ).json()
    _wait(client, chrono["id"])
    items = client.get(f"/api/v1/projects/{pid}/clips").json()["items"]
    assert [c["start_seconds"] for c in items] == sorted(c["start_seconds"] for c in items)
    assert len(items) == 3  # refazer substitui, não acumula

    assert client.delete(f"/api/v1/projects/{pid}").status_code == 204
    with SessionLocal() as db:
        assert db.query(Clip).count() == 0


def test_select_requires_transcript(client: TestClient) -> None:
    pid = _project()
    res = client.post(f"/api/v1/projects/{pid}/select", json={})
    assert res.status_code == 409 and res.json()["error"]["code"] == "no_transcript"
    assert client.get("/api/v1/clips/nao-existe").status_code == 404


def test_cortes_de_30_a_45_segundos_por_padrao(client: TestClient) -> None:
    from app.services.projects import default_settings  # noqa: PLC0415

    for settings in ({}, default_settings()):
        cfg = clips_service._settings(Project(settings_json=settings))  # noqa: SLF001
        assert (cfg["min_seconds"], cfg["ideal_seconds"], cfg["max_seconds"]) == (30, 38, 45)
        assert cfg["auto_render"] is True
    pid = _project(with_transcript=True)
    bad = client.post(f"/api/v1/projects/{pid}/select", json={"max_seconds": 60})
    assert bad.status_code == 422


def test_projeto_antigo_passa_para_30_45() -> None:
    p = Project(settings_json={"min_seconds": 20, "ideal_seconds": 40, "max_seconds": 60})
    cfg = clips_service._settings(p)  # noqa: SLF001
    assert (cfg["min_seconds"], cfg["ideal_seconds"], cfg["max_seconds"]) == (30, 38, 45)
    p = Project(settings_json={"min_seconds": 25, "ideal_seconds": 50, "max_seconds": 90})
    cfg = clips_service._settings(p)  # noqa: SLF001
    assert cfg["max_seconds"] == 45 and cfg["ideal_seconds"] <= 45


def test_render_automatico_pode_ser_desligado(client: TestClient, renders: list) -> None:
    pid = _project(with_transcript=True)
    job = client.post(f"/api/v1/projects/{pid}/select", json={"clip_count": 2}).json()
    _wait(client, job["id"])
    assert renders == [(pid, None)]
    job = client.post(f"/api/v1/projects/{pid}/select", json={"clip_count": 2, "auto_render": False}).json()
    _wait(client, job["id"])
    assert renders == [(pid, None)]  # não pediu de novo
