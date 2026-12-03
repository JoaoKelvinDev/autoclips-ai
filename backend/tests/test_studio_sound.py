"""Fase 0.7C-5: efeitos, trilhas geradas, pasta de músicas e mixagem."""

from __future__ import annotations

import shutil
from collections.abc import Iterator

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.studio import jobs
from app.services.studio import render as studio_render
from app.studio_art import sound
from tests.test_studio_render import SCENES, fake_tts  # noqa: F401 - fixture
from tests.test_studio_render_api import _clean, _storyboard  # noqa: F401 - fixture de limpeza

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg não instalado")


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


def test_efeitos_curtos_e_sem_estouro():
    longos = {"stinger": 2.5, "thunder": 3.2, "buzz": 1.1, "heartbeat": 0.7}  # sons de suspense
    for name, fn in sound.SFX.items():
        clip = fn()
        assert 0.05 < len(clip) / sound.RATE < longos.get(name, 0.6)
        assert np.abs(clip).max() <= 1.0 and np.abs(clip).max() > 0.05


@pytest.mark.parametrize("preset", list(sound.MUSIC_PRESETS))
def test_trilha_tem_o_tamanho_do_video_e_fades(preset):
    track = sound.music_track(preset, 7.5)
    assert len(track) == int(7.5 * sound.RATE)
    assert np.abs(track).max() <= 1.0
    assert abs(track[0]) < 0.01 and abs(track[-1]) < 0.01  # começa e termina em silêncio
    assert np.sqrt(np.mean(track[sound.RATE : 5 * sound.RATE] ** 2)) > 0.02  # tem som no meio


def test_trilhas_sao_diferentes():
    loops = {k: sound.music_track(k, 4)[: 3 * sound.RATE].tobytes() for k in sound.MUSIC_PRESETS}
    assert len(set(loops.values())) == len(loops)


def test_faixa_de_efeitos_posiciona_eventos():
    track = sound.sfx_track([(1.0, "pop")], 2.0)
    assert np.abs(track[: int(0.9 * sound.RATE)]).max() == 0
    assert np.abs(track[int(1.0 * sound.RATE) : int(1.1 * sound.RATE)]).max() > 0.05


def test_eventos_por_cena():
    preps = [
        studio_render.PreparedScene(0, {"layout": "title_card", "transition": "pop"}, 2.0, [], None, "a"),
        studio_render.PreparedScene(1, {"layout": "prop_focus", "transition": "slide"}, 3.0, [], None, "b"),
    ]
    ev = studio_render.sfx_events(preps)
    assert (2.0, "whoosh") in ev
    assert any(name == "pop" and t < 0.5 for t, name in ev)


def test_grafo_de_audio():
    sem = studio_render.build_audio_graph(studio_render.AudioMix())
    assert "amix" not in sem and "loudnorm" in sem
    com = studio_render.build_audio_graph(
        studio_render.AudioMix(music="music.wav", sfx="sfx.wav", duration=10, music_volume=0.22)
    )
    assert "sidechaincompress" in com and "amix=inputs=3" in com and "volume=0.22" in com
    loop = studio_render.build_audio_graph(
        studio_render.AudioMix(music="C:/x.mp3", music_loop=True, duration=10)
    )
    assert "afade=t=out:st=8.000" in loop
    args = studio_render.build_concat_command(
        "l.txt", "o.mp4", studio_render.AudioMix(music="C:/x.mp3", music_loop=True, duration=10)
    )
    i = args.index("-stream_loop")
    assert args[i + 1 : i + 4] == ["-1", "-i", "C:/x.mp3"]


def test_pasta_de_musicas_e_validacao(tmp_path):
    folder = jobs.music_dir()
    (folder / "minha.wav").write_bytes(b"RIFF")
    (folder / "nota.txt").write_text("x")
    try:
        assert "minha.wav" in jobs.user_music_files() and "nota.txt" not in jobs.user_music_files()
        assert jobs.resolve_music("user:minha.wav").endswith("minha.wav")
        assert jobs.resolve_music("calm") == "calm" and jobs.resolve_music("none") is None
        for bad in ("user:../autoclips.db", "user:nao-existe.mp3", "rock"):
            with pytest.raises(Exception, match="Trilha inválida"):
                jobs.resolve_music(bad)
    finally:
        (folder / "minha.wav").unlink()
        (folder / "nota.txt").unlink()


@needs_ffmpeg
def test_render_com_trilha_e_efeitos(tmp_path, fake_tts):  # noqa: F811
    res = studio_render.render_video(SCENES, tmp_path, size=(180, 320), fps=15, music="upbeat", sfx=True)
    assert res.path.exists() and (tmp_path / "music.wav").exists() and (tmp_path / "sfx.wav").exists()
    # trocar a trilha não refaz as cenas
    before = (tmp_path / "scene_000.mp4").stat().st_mtime_ns
    studio_render.render_video(SCENES, tmp_path, size=(180, 320), fps=15, music="none", sfx=False)
    assert (tmp_path / "scene_000.mp4").stat().st_mtime_ns == before
    assert not (tmp_path / "music.wav").exists()


def test_api_de_som(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    opts = client.get("/api/v1/animations/options").json()
    assert {"none", "calm", "upbeat", "tense"} <= {m["value"] for m in opts["musics"]}
    assert opts["default_music"] == "calm" and opts["music_folder"]

    res = client.get("/api/v1/animations/music-preview", params={"music": "tense"})
    assert res.status_code == 200 and res.headers["content-type"] == "audio/wav"
    assert client.get("/api/v1/animations/music-preview", params={"music": "rock"}).status_code == 422

    class _NoRun:
        backend_name = "x"

        def enqueue(self, *_a):  # noqa: ANN002
            return None

    monkeypatch.setattr(jobs, "get_dispatcher", lambda: _NoRun())
    p = _storyboard(client)
    assert p["render"]["music"] == "calm" and p["render"]["sfx"] is True
    r = client.post(
        f"/api/v1/animations/{p['id']}/render", json={"music": "none", "music_volume": "high", "sfx": False}
    ).json()["render"]
    assert (r["music"], r["music_volume"], r["sfx"]) == ("none", "high", False)
    bad = client.post(f"/api/v1/animations/{p['id']}/render", json={"music": "user:../x.mp3"})
    assert bad.status_code in (409, 422)
