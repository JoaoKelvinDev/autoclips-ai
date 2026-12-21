"""Fase H-2: link de vídeo → história animada (baixar, transcrever, olhar quadros, escrever)."""

from __future__ import annotations

import json
import shutil
import time
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import delete

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.ratelimit import create_limiter
from app.main import app
from app.media import adapters as media_adapters
from app.media.adapters import DownloadContext, SourceInspection
from app.media.errors import CancelledError
from app.models.animations import AnimationProject, AnimationScene, GeneratedAsset, SourceReference
from app.providers.transcription.base import Segment, TranscriptResult, Word
from app.services import transcription
from app.services.studio import service, video_link
from app.services.studio.storyboard import build_story_scenes
from app.studio_art.cards import continue_card

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg não instalado")
URL = "https://cdn.example.com/historia.mp4"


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


class FakeAdapter:
    name = "direct"

    def __init__(self, source: Path | None, block: bool = False) -> None:
        self.source = source
        self.block = block
        self.downloads: list[Path] = []

    def can_handle(self, url: str) -> bool:
        return True

    def inspect(self, url: str) -> SourceInspection:
        return SourceInspection(self.name, True, title="O mistério do farol", notes=["canal: Canal Teste"])

    def download(self, url: str, dest_dir: Path, ctx: DownloadContext) -> Path:
        if self.block:
            while not ctx.is_cancelled():
                time.sleep(0.02)
            raise CancelledError
        ctx.on_progress(100.0)
        out = dest_dir / "original.mp4"
        shutil.copy(self.source, out)  # type: ignore[arg-type]
        self.downloads.append(out)
        return out


class FalaProvider:
    name = "fake"

    def transcribe(self, audio_path, *, language, on_progress, is_cancelled):  # noqa: ANN001, ANN201
        on_progress(100.0)
        seg = Segment(0, 0.0, 2.0, "O faroleiro sumiu numa noite de tempestade.", [Word(0.0, 0.5, " O", 0.9)])
        return TranscriptResult("pt", 0.99, [seg], 2.0, "small", {})


@pytest.fixture
def fakes(monkeypatch: pytest.MonkeyPatch, sample_video: Path) -> FakeAdapter:
    adapter = FakeAdapter(sample_video)
    monkeypatch.setattr(media_adapters, "adapters_factory", lambda: [adapter])
    monkeypatch.setattr(transcription, "provider_factory", lambda: FalaProvider())
    monkeypatch.setattr(transcription, "unload_model", lambda: None)
    return adapter


def _create(client: TestClient, mode: str = "retell") -> dict:
    res = client.post(
        "/api/v1/animations",
        json={
            "input_type": "video_link",
            "url": URL,
            "video_mode": mode,
            "target_duration_seconds": 45,
            "rights_confirmed": True,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def _wait(client: TestClient, pid: str) -> dict:
    for _ in range(300):
        p = client.get(f"/api/v1/animations/{pid}").json()
        if p["link"]["status"] not in video_link.LINK_ACTIVE:
            return p
        time.sleep(0.05)
    raise AssertionError("a análise do link não terminou")


@needs_ffmpeg
def test_link_sem_ia_vira_historia_com_credito(client: TestClient, fakes: FakeAdapter) -> None:
    p = _create(client)
    assert p["objective"] == "story" and p["link"]["url"] == URL
    done = _wait(client, p["id"])
    assert done["link"]["status"] == "completed", done["link"]
    assert done["link"]["source_title"] == "O mistério do farol"
    assert done["link"]["has_transcript"] and done["status"] == "script_ready"
    story = done["script"]["story"]
    assert done["script"]["kind"] == "story"
    assert story["episode"]["credit"] == "Baseado em: O mistério do farol (Canal Teste)"
    assert "faroleiro" in json.dumps(story, ensure_ascii=False)
    closing = build_story_scenes(story)[-1]
    assert "credit:Baseado em: O mistério do farol (Canal Teste)" in closing["asset_requirements"]
    # o vídeo baixado, o áudio e os quadros não ficam guardados
    folder = video_link.link_dir(p["id"])
    assert not list(folder.glob("original.*")) and not (folder / "audio.wav").exists()
    assert not (folder / "frames").exists()


class _FakeGemini:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def __call__(self, req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        parts = body["contents"][0]["parts"]
        prompt = parts[0]["text"]
        self.calls.append({"prompt": prompt, "images": len(parts) - 1})
        if "transcrição e alguns quadros" in prompt:
            data = {
                "title": "O farol apagado",
                "summary": "Um faroleiro some e a neta investiga.",
                "genre": "mistério",
                "mood": "tenso",
                "setting": "farol numa ilha",
                "characters": [{"name": "Lia", "gender": "f", "description": "neta curiosa"}],
                "events": ["o farol apaga", "Lia acha um bilhete"],
                "ending": "a luz volta sozinha",
                "visual_notes": "noite azul, chuva",
            }
        elif "ANALISE antes" in prompt:
            data = {
                "summary": "x", "characters": [], "conflict": "y",
                "missing": [], "ideas": [], "scene_plan": ["a", "b", "c"],
            }  # fmt: skip
        else:
            lines = [
                {
                    "speaker": "narrator",
                    "layout": "dialogue",
                    "text": f"Naquela noite o farol apagou, parte {i}.",
                }
                for i in range(12)
            ]
            data = {
                "series": "Ilha",
                "episode_title": "O farol",
                "next": "Parte 2",
                "cta": "Comenta!",
                "cast": [{"key": "lia", "name": "Lia", "character": "woman", "gender": "f"}],
                "beats": [
                    {"location": "city/home_night", "lines": lines[:6]},
                    {"location": "city/street", "lines": lines[6:]},
                ],
            }
        return httpx.Response(
            200, json={"candidates": [{"content": {"parts": [{"text": json.dumps(data)}]}}]}
        )


@pytest.fixture
def gemini(monkeypatch: pytest.MonkeyPatch) -> _FakeGemini:
    monkeypatch.setattr(get_settings(), "script_provider", "gemini")
    monkeypatch.setattr(get_settings(), "gemini_api_key", SecretStr("k"))
    fake = _FakeGemini()
    monkeypatch.setattr(service, "http_transport", httpx.MockTransport(fake))
    return fake


@needs_ffmpeg
def test_link_com_ia_olha_quadros_e_reconta(
    client: TestClient, fakes: FakeAdapter, gemini: _FakeGemini
) -> None:
    done = _wait(client, _create(client)["id"])
    assert done["link"]["status"] == "completed", done["link"]
    describe = gemini.calls[0]
    assert describe["images"] == video_link.FRAMES and "faroleiro sumiu" in describe["prompt"]
    escrita = [c["prompt"] for c in gemini.calls if "RECONTE A HISTÓRIA" in c["prompt"]]
    assert escrita and "a neta investiga" in escrita[0]
    assert done["title"] == "Vídeo: O farol apagado"
    assert done["script"]["provider"] == "gemini"
    assert done["link"]["summary"] == "Um faroleiro some e a neta investiga."

    # refazer no modo "inspirada": outra premissa e outro crédito
    res = client.post(f"/api/v1/animations/{done['id']}/video-link", json={"mode": "inspired"})
    assert res.status_code == 202
    again = _wait(client, done["id"])
    assert again["link"]["mode"] == "inspired"
    assert any("HISTÓRIA NOVA INSPIRADA" in c["prompt"] for c in gemini.calls)
    assert again["script"]["story"]["episode"]["credit"].startswith("Inspirado em: ")


def test_cancelar_download(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(media_adapters, "adapters_factory", lambda: [FakeAdapter(None, block=True)])
    p = _create(client)
    for _ in range(100):
        if client.get(f"/api/v1/animations/{p['id']}").json()["link"]["status"] == "running":
            break
        time.sleep(0.02)
    assert client.post(f"/api/v1/animations/{p['id']}/video-link/cancel").status_code == 200
    done = _wait(client, p["id"])
    assert done["link"]["status"] == "cancelled" and done["script"] is None
    assert client.post(f"/api/v1/animations/{p['id']}/video-link/cancel").status_code == 409


def test_link_nao_suportado(client: TestClient) -> None:
    res = client.post(
        "/api/v1/animations",
        json={
            "input_type": "video_link",
            "url": "https://www.youtube.com/watch?v=x",
            "rights_confirmed": True,
        },
    )
    assert res.status_code == 422 and res.json()["error"]["code"] == "link_download_disabled"
    res = client.post(
        "/api/v1/animations",
        json={"input_type": "video_link", "url": "https://example.com/pagina", "rights_confirmed": True},
    )
    assert res.status_code == 422 and res.json()["error"]["code"] == "unsupported_source"


def test_rota_so_para_projeto_de_link(client: TestClient) -> None:
    p = client.post(
        "/api/v1/animations", json={"input_type": "topic", "text": "Senhas fortes", "rights_confirmed": True}
    ).json()
    assert p["link"] is None
    res = client.post(f"/api/v1/animations/{p['id']}/video-link")
    assert res.status_code == 409 and res.json()["error"]["code"] == "not_video_link"


def test_recupera_analise_interrompida() -> None:
    with SessionLocal() as db:
        p = AnimationProject(
            title="t", input_type="video_link", objective="story", visual_style="cartoon_2d",
            aspect_ratio="9:16", target_duration_seconds=45, tone="informativo", status="draft",
            link_status="running", input_data_json={"video_url": URL},
        )  # fmt: skip
        db.add(p)
        db.commit()
        pid = p.id
    assert video_link.recover_interrupted_links() == 1
    with SessionLocal() as db:
        p = db.get(AnimationProject, pid)
        assert p.link_status == "failed" and "reiniciou" in p.link_error


def test_premissa_e_credito() -> None:
    a = {"summary": "S", "characters": [], "events": ["e1"], "setting": "praia"}
    assert "RECONTE" in video_link.build_premise("retell", a, "fala") and "fala" in video_link.build_premise(
        "retell", a, "fala"
    )
    insp = video_link.build_premise("inspired", a, "fala original")
    assert "INSPIRADA" in insp and "fala original" not in insp
    assert video_link.credit_line({"source_title": "T", "video_mode": "inspired"}) == "Inspirado em: T"
    assert video_link.credit_line({}) == ""


def test_cartao_final_com_credito_fica_mais_alto() -> None:
    sem = continue_card("Parte 2", "Comenta!", 540)
    com = continue_card("Parte 2", "Comenta!", 540, credit="Baseado em: O farol (Canal)")
    assert com.height > sem.height and com.width == sem.width == 540


@needs_ffmpeg
def test_link_no_estilo_maquete_3d(client: TestClient, fakes: FakeAdapter) -> None:
    res = client.post(
        "/api/v1/animations",
        json={
            "input_type": "video_link",
            "url": URL,
            "visual_style": "maquete_3d",
            "target_duration_seconds": 45,
            "rights_confirmed": True,
        },
    )
    done = _wait(client, res.json()["id"])
    assert done["link"]["status"] == "completed", done["link"]
    assert done["script"]["kind"] == "diorama" and done["status"] == "script_ready"
    assert "faroleiro sumiu" in done["script"]["diorama"]["scenes"][0]["narration"]
    assert "Baseado em: O mistério do farol (Canal Teste)" in done["script"]["notes"]
