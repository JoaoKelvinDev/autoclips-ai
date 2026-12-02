"""Fase 0.7C-4: escolha de voz e velocidade."""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.studio import jobs, tts
from app.services.studio import render as studio_render
from tests.test_studio_render import _fake_wav
from tests.test_studio_render_api import _clean, _storyboard  # noqa: F401 - fixture de limpeza


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


@pytest.fixture
def fake_synth(monkeypatch: pytest.MonkeyPatch) -> list[dict]:
    calls: list[dict] = []

    def synth(text, dest, voice=None, length_scale=None):  # noqa: ANN001, ANN202
        calls.append({"text": text, "voice": voice, "speed": length_scale})
        dest.parent.mkdir(parents=True, exist_ok=True)
        _fake_wav(dest, 1.0)
        return tts.SpeechResult(dest, 1.0, 22050)

    monkeypatch.setattr(tts, "synthesize", synth)
    return calls


def test_catalogo_de_vozes():
    assert "pt_BR-faber-medium" in tts.VOICES
    assert "pt_BR-edresson-low" not in tts.VOICES  # sem som nasal
    assert {s["value"] for s in tts.SPEEDS} >= {1.0, 0.9}


def test_voz_e_velocidade_entram_no_cache_da_cena():
    fp = studio_render._fingerprint  # noqa: SLF001
    kw = {"sources": [], "caption_style": "bold", "size": (90, 160), "fps": 15}
    scene = {"layout": "prop_focus", "narration_text": "Oi"}
    a = fp({**scene, "voice": "pt_BR-faber-medium", "speed": 1.0}, **kw)
    b = fp({**scene, "voice": "pt_BR-cadu-medium", "speed": 1.0}, **kw)
    c = fp({**scene, "voice": "pt_BR-faber-medium", "speed": 0.9}, **kw)
    assert len({a, b, c}) == 3


def test_prepare_passa_voz_e_velocidade(tmp_path, fake_synth):
    scene = {
        "layout": "prop_focus",
        "narration_text": "Olá mundo",
        "voice": "pt_BR-jeff-medium",
        "speed": 0.9,
    }
    studio_render.prepare_scene(scene, 0, tmp_path, sources=[], caption_style="bold", size=(90, 160), fps=15)
    assert fake_synth[-1]["voice"] == "pt_BR-jeff-medium" and fake_synth[-1]["speed"] == 0.9


def test_voz_desconhecida_do_windows():
    with pytest.raises(tts.TTSError):
        tts.synthesize("oi", __import__("pathlib").Path("x.wav"), voice="windows-inexistente")


def test_opcoes_trazem_vozes(client: TestClient):
    opts = client.get("/api/v1/animations/options").json()
    keys = {v["value"] for v in opts["voices"]}
    assert keys == set(tts.VOICES)
    assert opts["default_voice"] == "pt_BR-faber-medium"
    assert all("available" in v and "downloaded" in v for v in opts["voices"])


def test_amostra_de_voz_e_validacao(client: TestClient, fake_synth):
    p = _storyboard(client)
    pid = p["id"]
    res = client.post(
        f"/api/v1/animations/{pid}/voice-preview", json={"voice": "pt_BR-cadu-medium", "speed": 0.9}
    )
    assert res.status_code == 200 and res.headers["content-type"] == "audio/wav"
    assert fake_synth[-1]["voice"] == "pt_BR-cadu-medium" and len(fake_synth[-1]["text"].split()) <= 28
    # mesma amostra de novo: vem do cache
    client.post(f"/api/v1/animations/{pid}/voice-preview", json={"voice": "pt_BR-cadu-medium", "speed": 0.9})
    assert len(fake_synth) == 1

    bad = client.post(f"/api/v1/animations/{pid}/voice-preview", json={"voice": "robo", "speed": 1.0})
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "invalid_voice"
    bad = client.post(
        f"/api/v1/animations/{pid}/voice-preview", json={"voice": "pt_BR-cadu-medium", "speed": 1.3}
    )
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "invalid_speed"


def test_render_guarda_voz_escolhida(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    class _NoRun:
        backend_name = "x"

        def enqueue(self, *_a):  # noqa: ANN002
            return None

    monkeypatch.setattr(jobs, "get_dispatcher", lambda: _NoRun())
    p = _storyboard(client)
    res = client.post(
        f"/api/v1/animations/{p['id']}/render", json={"voice": "pt_BR-jeff-medium", "speed": 0.9}
    )
    assert res.status_code == 202
    r = res.json()["render"]
    assert r["voice"] == "pt_BR-jeff-medium" and r["speed"] == 0.9


@pytest.mark.skipif(os.name != "nt" or not tts.sapi_available(), reason="voz do Windows indisponível")
def test_voz_do_windows_de_verdade(tmp_path):
    r = tts.synthesize("Olá, tudo bem?", tmp_path / "maria.wav", voice="windows-maria", length_scale=0.9)
    assert r.duration > 0.3 and r.sample_rate == 22050
