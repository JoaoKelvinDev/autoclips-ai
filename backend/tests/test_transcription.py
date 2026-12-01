from __future__ import annotations

import shutil
import subprocess
import threading
import time
import wave
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.core.database import SessionLocal
from app.core.ratelimit import create_limiter, upload_limiter
from app.main import app
from app.media.audio import extract_audio
from app.media.errors import SourceError
from app.models.projects import MediaAsset, ProcessingJob, Project
from app.models.transcripts import Transcript
from app.providers.transcription import faster_whisper as fw
from app.providers.transcription.base import (
    Segment,
    TranscriptionCancelled,
    TranscriptionError,
    TranscriptResult,
    Word,
)
from app.services import captions, transcription

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg não instalado")

SEGMENTS = [
    {"id": 0, "start": 0.0, "end": 2.5, "text": "Olá, pessoal!", "words": []},
    {"id": 1, "start": 3.0, "end": 3661.25, "text": "Senha forte.", "words": []},
    {"id": 2, "start": 4.0, "end": 5.0, "text": "  ", "words": []},
]


def test_caption_formats() -> None:
    srt = captions.to_srt(SEGMENTS)
    assert srt.startswith("1\n00:00:00,000 --> 00:00:02,500\nOlá, pessoal!\n")
    assert "2\n00:00:03,000 --> 01:01:01,250\nSenha forte." in srt
    assert "3\n" not in srt  # segmento vazio é ignorado
    vtt = captions.to_vtt(SEGMENTS)
    assert vtt.startswith("WEBVTT\n\n00:00:00.000 --> 00:00:02.500\nOlá, pessoal!")
    assert captions.to_txt(SEGMENTS) == "Olá, pessoal!\nSenha forte.\n"


def _write_wav(path: Path, *, rate: int = 16000, channels: int = 1, samples: int = 1600) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x40" * samples * channels)


def test_load_wav_16k_mono(tmp_path: Path) -> None:
    ok = tmp_path / "ok.wav"
    _write_wav(ok)
    audio = fw.load_wav_16k_mono(ok)
    assert audio.dtype.name == "float32" and len(audio) == 1600 and abs(audio[0] - 0.5) < 1e-6
    bad = tmp_path / "bad.wav"
    _write_wav(bad, rate=44100)
    with pytest.raises(TranscriptionError):
        fw.load_wav_16k_mono(bad)


@needs_ffmpeg
def test_extract_audio_and_no_audio(tmp_path: Path, sample_video: Path) -> None:
    out = extract_audio(sample_video, tmp_path / "audio.wav")
    with wave.open(str(out), "rb") as w:
        assert (w.getnchannels(), w.getframerate(), w.getsampwidth()) == (1, 16000, 2)
        assert 1.5 < w.getnframes() / 16000 < 2.5
    mute = tmp_path / "mudo.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=160x120:rate=10",
            "-t",
            "1",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(mute),
        ],
        check=True,
        timeout=60,
    )
    with pytest.raises(SourceError) as exc:
        extract_audio(mute, tmp_path / "x.wav")
    assert exc.value.code == "no_audio"


# --------------------------------------------------------------- fallback GPU → CPU
class _FakeModel:
    def __init__(self, fail: bool) -> None:
        self.fail = fail

    def transcribe(self, audio, **params):  # noqa: ANN001, ANN003, ANN201
        assert params["word_timestamps"] and params["vad_filter"] and not params["condition_on_previous_text"]
        info = SimpleNamespace(language="pt", language_probability=0.98, duration=10.0)

        def gen():  # noqa: ANN202
            if self.fail:
                raise RuntimeError("Library cublas64_12.dll is not found")
            w = SimpleNamespace(start=0.1, end=0.5, word=" Olá", probability=0.91)
            yield SimpleNamespace(
                start=0.0, end=5.0, text=" Olá mundo", words=[w], avg_logprob=-0.2, no_speech_prob=0.01
            )
            yield SimpleNamespace(
                start=5.0, end=10.0, text=" fim", words=[], avg_logprob=None, no_speech_prob=None
            )

        return gen(), info


def test_gpu_failure_falls_back_to_cpu(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    wav = tmp_path / "a.wav"
    _write_wav(wav)
    calls: list[str] = []

    def fake_get_model():  # noqa: ANN202
        device = "cpu" if fw._cuda_broken else "cuda"
        calls.append(device)
        return _FakeModel(fail=device == "cuda"), device, "int8"

    monkeypatch.setattr(fw, "_cuda_broken", False)
    monkeypatch.setattr(fw, "get_model", fake_get_model)
    progress: list[float] = []
    result = fw.FasterWhisperProvider().transcribe(
        wav, language=None, on_progress=progress.append, is_cancelled=lambda: False
    )
    assert calls == ["cuda", "cpu"]
    assert result.params["device"] == "cpu" and result.language == "pt"
    assert result.segments[0].text == "Olá mundo" and result.segments[0].words[0].word == " Olá"
    assert progress == [50.0, 99.0]


def test_cancel_inside_provider(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    wav = tmp_path / "a.wav"
    _write_wav(wav)
    monkeypatch.setattr(fw, "get_model", lambda: (_FakeModel(fail=False), "cpu", "int8"))
    with pytest.raises(TranscriptionCancelled):
        fw.FasterWhisperProvider().transcribe(
            wav, language="pt", on_progress=lambda p: None, is_cancelled=lambda: True
        )


# --------------------------------------------------------------- API
class FakeProvider:
    name = "fake"

    def __init__(self, *, block: bool = False, error: TranscriptionError | None = None) -> None:
        self.block = block
        self.error = error
        self.languages: list[str | None] = []

    def transcribe(self, audio_path, *, language, on_progress, is_cancelled):  # noqa: ANN001, ANN201
        self.languages.append(language)
        assert audio_path.exists()
        if self.error:
            raise self.error
        if self.block:
            while not is_cancelled():
                time.sleep(0.02)
            raise TranscriptionCancelled
        on_progress(50.0)
        return TranscriptResult(
            language="pt",
            language_probability=0.99,
            segments=[
                Segment(
                    0,
                    0.0,
                    1.2,
                    "Olá, pessoal!",
                    [Word(0.0, 0.4, " Olá,", 0.9), Word(0.5, 1.2, " pessoal!", 0.95)],
                ),
                Segment(
                    1, 1.3, 2.0, "Tudo certo?", [Word(1.3, 1.6, " Tudo", 0.9), Word(1.6, 2.0, " certo?", 0.8)]
                ),
            ],
            duration_seconds=2.0,
            model_name="small",
            params={"device": "cpu", "compute_type": "int8"},
        )


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def _clean() -> Iterator[None]:
    create_limiter.reset()
    upload_limiter.reset()
    with SessionLocal() as db:
        for model in (Transcript, MediaAsset, ProcessingJob, Project):
            db.execute(delete(model))
        db.commit()
    yield


@pytest.fixture
def unloads(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    calls: list[int] = []
    monkeypatch.setattr(transcription, "unload_model", lambda: calls.append(1))
    return calls


def _wait(client: TestClient, job_id: str) -> dict:
    deadline = time.time() + 20
    while time.time() < deadline:
        job = client.get(f"/api/v1/jobs/{job_id}").json()
        if job["status"] in ("completed", "failed", "cancelled"):
            return job
        time.sleep(0.05)
    raise AssertionError("job não terminou")


def _ready_project(client: TestClient, video: Path) -> str:
    pid = client.post("/api/v1/projects", json={"source_type": "upload", "rights_confirmed": True}).json()[
        "id"
    ]
    res = client.put(
        f"/api/v1/projects/{pid}/upload",
        params={"filename": "v.mp4"},
        content=video.read_bytes(),
        headers={"Content-Type": "application/octet-stream"},
    )
    assert _wait(client, res.json()["id"])["status"] == "completed"
    return pid


@needs_ffmpeg
def test_transcription_flow(
    client: TestClient, sample_video: Path, monkeypatch: pytest.MonkeyPatch, unloads
) -> None:  # noqa: ANN001
    provider = FakeProvider()
    monkeypatch.setattr(transcription, "provider_factory", lambda: provider)
    pid = _ready_project(client, sample_video)

    assert client.get(f"/api/v1/projects/{pid}/transcript").status_code == 404
    assert client.post(f"/api/v1/projects/{pid}/process", json={"language": "xx"}).status_code == 422

    res = client.post(f"/api/v1/projects/{pid}/process", json={"language": "pt"})
    assert res.status_code == 202
    assert client.post(f"/api/v1/projects/{pid}/process", json={}).status_code in (202, 409)
    job = _wait(client, res.json()["id"])
    assert job["status"] == "completed", job
    assert provider.languages[0] == "pt" and unloads

    project = client.get(f"/api/v1/projects/{pid}").json()
    assert project["status"] == "transcribed"
    assert project["transcript"]["word_count"] == 4 and project["transcript"]["segment_count"] == 2

    tr = client.get(f"/api/v1/projects/{pid}/transcript").json()
    assert tr["language"] == "pt" and tr["full_text"] == "Olá, pessoal! Tudo certo?"
    assert tr["segments"][0]["words"][1] == {
        "start": 0.5,
        "end": 1.2,
        "word": " pessoal!",
        "probability": 0.95,
    }
    assert tr["params"]["requested_language"] == "pt"

    srt = client.get(f"/api/v1/projects/{pid}/transcript/export", params={"format": "srt"})
    assert srt.status_code == 200 and "00:00:00,000 --> 00:00:01,200" in srt.text
    assert "attachment" in srt.headers["content-disposition"]
    assert client.get(f"/api/v1/projects/{pid}/transcript/export", params={"format": "vtt"}).text.startswith(
        "WEBVTT"
    )

    # Transcrever de novo substitui a anterior (não acumula).
    again = client.post(f"/api/v1/projects/{pid}/process", json={"language": "auto"}).json()
    assert _wait(client, again["id"])["status"] == "completed"
    assert provider.languages[-1] is None
    with SessionLocal() as db:
        assert db.query(Transcript).filter_by(project_id=pid).count() == 1

    assert client.delete(f"/api/v1/projects/{pid}").status_code == 204
    with SessionLocal() as db:
        assert db.query(Transcript).count() == 0


@needs_ffmpeg
def test_transcription_cancel_and_failure_keep_video_usable(
    client: TestClient,
    sample_video: Path,
    monkeypatch: pytest.MonkeyPatch,
    unloads,  # noqa: ANN001
) -> None:
    pid = _ready_project(client, sample_video)
    monkeypatch.setattr(transcription, "provider_factory", lambda: FakeProvider(block=True))
    job = client.post(f"/api/v1/projects/{pid}/process", json={}).json()
    deadline = time.time() + 10
    while client.get(f"/api/v1/jobs/{job['id']}").json()["current_stage"] != "transcribing":
        assert time.time() < deadline
        time.sleep(0.02)
    assert client.post(f"/api/v1/jobs/{job['id']}/cancel").status_code == 200
    assert _wait(client, job["id"])["status"] == "cancelled"
    assert client.get(f"/api/v1/projects/{pid}").json()["status"] == "ready"

    monkeypatch.setattr(
        transcription,
        "provider_factory",
        lambda: FakeProvider(
            error=TranscriptionError("model_load_failed", "sem internet para baixar o modelo")
        ),
    )
    job = client.post(f"/api/v1/projects/{pid}/process", json={}).json()
    done = _wait(client, job["id"])
    assert done["status"] == "failed" and done["error_code"] == "model_load_failed"
    assert client.get(f"/api/v1/projects/{pid}").json()["status"] == "ready"
    assert len(unloads) == 2


def test_process_requires_ready_project(client: TestClient) -> None:
    pid = client.post("/api/v1/projects", json={"source_type": "upload", "rights_confirmed": True}).json()[
        "id"
    ]
    res = client.post(f"/api/v1/projects/{pid}/process", json={})
    assert res.status_code == 409 and res.json()["error"]["code"] == "not_ready"


def test_process_rejects_video_without_audio(client: TestClient) -> None:
    with SessionLocal() as db:
        p = Project(
            title="mudo", source_type="upload", status="ready", rights_confirmed=True, settings_json={}
        )
        db.add(p)
        db.flush()
        db.add(
            MediaAsset(
                project_id=p.id,
                asset_type="original",
                storage_key=f"projects/{p.id}/original.mp4",
                mime_type="video/mp4",
                size_bytes=1,
                metadata_json={"has_audio": False},
            )
        )
        db.commit()
        pid = p.id
    res = client.post(f"/api/v1/projects/{pid}/process", json={})
    assert res.status_code == 422 and res.json()["error"]["code"] == "no_audio"


def test_interrupted_transcription_returns_project_to_ready(client: TestClient) -> None:
    from app.services.projects import recover_interrupted_jobs

    with SessionLocal() as db:
        p = Project(title="x", source_type="upload", status="transcribing", settings_json={})
        db.add(p)
        db.flush()
        db.add(ProcessingJob(project_id=p.id, job_type="process", status="transcribing"))
        db.commit()
        pid = p.id
    recover_interrupted_jobs()
    assert client.get(f"/api/v1/projects/{pid}").json()["status"] == "ready"


def test_threads_default_is_conservative() -> None:
    from app.core.config import get_settings

    s = get_settings()
    assert s.whisper_cpu_threads <= 8 and s.whisper_unload_after_job is True
    assert threading.active_count() >= 1
