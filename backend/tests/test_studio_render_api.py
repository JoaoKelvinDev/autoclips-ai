"""Fase 0.7B: API do render do Studio (prévia de cena, render, cancelamento, vídeo, download)."""

from __future__ import annotations

import shutil
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.ratelimit import create_limiter
from app.main import app
from app.models.animations import AnimationProject, AnimationScene, GeneratedAsset, SourceReference
from app.services.studio import jobs, tts
from tests.test_studio_render import _fake_wav

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg não instalado")

TEXT = (
    "Você sabia que dá para proteger suas contas em dois minutos? Use uma senha diferente em cada site. "
    "Ative a verificação em duas etapas. Assim, mesmo que vazem sua senha, ninguém entra. Fica a dica!"
)


@pytest.fixture(autouse=True)
def _clean() -> Iterator[None]:
    create_limiter.reset()
    with SessionLocal() as db:
        for model in (GeneratedAsset, AnimationScene, SourceReference, AnimationProject):
            db.execute(delete(model))
        db.commit()
    yield


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


class _SyncDispatcher:
    """Roda o job na hora (o worker real é uma thread)."""

    backend_name = "sync"

    def __init__(self) -> None:
        self.enqueued: list[str] = []
        self.run = True

    def enqueue(self, task_name: str, *args: str) -> None:
        self.enqueued.append(task_name)
        if self.run:
            jobs.run_render(*args)


@pytest.fixture
def dispatcher(monkeypatch: pytest.MonkeyPatch) -> _SyncDispatcher:
    d = _SyncDispatcher()
    monkeypatch.setattr(jobs, "get_dispatcher", lambda: d)
    return d


@pytest.fixture
def small_video(monkeypatch: pytest.MonkeyPatch) -> None:
    s = get_settings()
    monkeypatch.setattr(s, "video_output_width", 180)
    monkeypatch.setattr(s, "video_output_height", 320)
    monkeypatch.setattr(s, "video_output_fps", 15)

    def synth(text, dest, **_kw):  # noqa: ANN001, ANN202
        seconds = max(0.6, len(text.split()) / 3.5)
        dest.parent.mkdir(parents=True, exist_ok=True)
        _fake_wav(dest, seconds)
        return tts.SpeechResult(dest, seconds, 22050)

    monkeypatch.setattr(tts, "synthesize", synth)
    monkeypatch.setattr(tts, "unload", lambda: None)


def _storyboard(client: TestClient) -> dict:
    p = client.post(
        "/api/v1/animations", json={"input_type": "text", "text": TEXT, "rights_confirmed": True}
    ).json()
    pid = p["id"]
    assert client.post(f"/api/v1/animations/{pid}/script").status_code == 200
    assert client.post(f"/api/v1/animations/{pid}/script/approve").status_code == 200
    p = client.post(f"/api/v1/animations/{pid}/storyboard").json()
    assert p["scenes"] and p["render"]["status"] == "idle"
    return p


def test_options_trazem_estilos_de_legenda(client: TestClient) -> None:
    opts = client.get("/api/v1/animations/options").json()
    assert {c["key"] for c in opts["caption_styles"]} >= {"bold", "dynamic"}
    assert opts["default_caption_style"] == "bold"
    assert "downloaded" in opts["voice"]


def test_render_sem_storyboard(client: TestClient, dispatcher: _SyncDispatcher) -> None:
    p = client.post(
        "/api/v1/animations", json={"input_type": "text", "text": TEXT, "rights_confirmed": True}
    ).json()
    res = client.post(f"/api/v1/animations/{p['id']}/render")
    assert res.status_code == 409 and res.json()["error"]["code"] == "no_storyboard"
    assert dispatcher.enqueued == []


def test_preview_da_cena(client: TestClient) -> None:
    p = _storyboard(client)
    res = client.get(f"/api/v1/animations/{p['id']}/scenes/{p['scenes'][0]['id']}/preview")
    assert res.status_code == 200 and res.headers["content-type"] == "image/png"
    assert res.content[:8] == b"\x89PNG\r\n\x1a\n"
    assert client.get(f"/api/v1/animations/{p['id']}/scenes/nao-existe/preview").status_code == 404


def test_video_antes_do_render(client: TestClient) -> None:
    p = _storyboard(client)
    assert client.get(f"/api/v1/animations/{p['id']}/video").status_code == 404


@needs_ffmpeg
def test_render_completo(client: TestClient, dispatcher: _SyncDispatcher, small_video: None) -> None:
    p = _storyboard(client)
    pid = p["id"]
    res = client.post(f"/api/v1/animations/{pid}/render", json={"caption_style": "dynamic"})
    assert res.status_code == 202
    p = client.get(f"/api/v1/animations/{pid}").json()
    r = p["render"]
    assert r["status"] == "completed", r
    assert r["has_video"] and r["progress"] == 100 and r["caption_style"] == "dynamic"
    assert not r["outdated"] and p["status"] == "review"
    assert all(s["render_status"] == "rendered" for s in p["scenes"])

    video = client.get(f"/api/v1/animations/{pid}/video")
    assert video.status_code == 200 and video.headers["content-type"] == "video/mp4"
    dl = client.get(f"/api/v1/animations/{pid}/video?download=1")
    assert "attachment" in dl.headers["content-disposition"]

    # Editar uma cena deixa o vídeo desatualizado.
    scene = p["scenes"][1]
    client.patch(f"/api/v1/animations/{pid}/scenes/{scene['id']}", json={"on_screen_text": "NOVO"})
    assert client.get(f"/api/v1/animations/{pid}").json()["render"]["outdated"] is True

    # Excluir apaga os arquivos.
    folder = get_settings().storage_path / "animation_projects" / pid
    assert folder.exists()
    assert client.delete(f"/api/v1/animations/{pid}").status_code == 204
    assert not folder.exists()


def test_cancelar_render_na_fila(client: TestClient, dispatcher: _SyncDispatcher, small_video: None) -> None:
    p = _storyboard(client)
    pid = p["id"]
    dispatcher.run = False  # fica na fila
    assert client.post(f"/api/v1/animations/{pid}/render").status_code == 202
    assert client.post(f"/api/v1/animations/{pid}/render").status_code == 409  # já ativo
    assert client.delete(f"/api/v1/animations/{pid}").status_code == 409  # não exclui com render ativo
    p = client.post(f"/api/v1/animations/{pid}/render/cancel").json()
    assert p["render"]["message"] == "Cancelando…"
    jobs.run_render(pid)  # o worker pega o job e vê o cancelamento logo no início
    r = client.get(f"/api/v1/animations/{pid}").json()["render"]
    assert r["status"] == "cancelled" and not r["has_video"]
    assert client.post(f"/api/v1/animations/{pid}/render/cancel").status_code == 409


def test_render_interrompido_ao_reiniciar(client: TestClient, dispatcher: _SyncDispatcher) -> None:
    p = _storyboard(client)
    dispatcher.run = False
    client.post(f"/api/v1/animations/{p['id']}/render")
    assert jobs.recover_interrupted_renders() == 1
    r = client.get(f"/api/v1/animations/{p['id']}").json()
    assert r["render"]["status"] == "failed" and "interrompido" in r["render"]["error"]
    assert r["status"] == "storyboard_ready"
