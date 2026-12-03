"""Fase 0.7B: render do Studio (cenas → segmentos → vídeo). Voz falsa; FFmpeg real em baixa resolução."""

from __future__ import annotations

import math
import shutil
import struct
import wave
from pathlib import Path

import pytest

from app.media.errors import CancelledError
from app.services.studio import render as studio_render
from app.services.studio import tts

SIZE = (180, 320)
FPS = 15
needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg não instalado")


def _fake_wav(path: Path, seconds: float) -> None:
    rate = 22050
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        frames = b"".join(
            struct.pack("<h", int(4000 * math.sin(2 * math.pi * 220 * i / rate)))
            for i in range(int(rate * seconds))
        )
        wf.writeframes(frames)


@pytest.fixture
def fake_tts(monkeypatch):
    calls: list[str] = []

    def synth(text, dest, **_kw):  # noqa: ANN001, ANN202
        calls.append(text)
        seconds = max(0.6, len(text.split()) / 3.0)
        dest.parent.mkdir(parents=True, exist_ok=True)
        _fake_wav(dest, seconds)
        return tts.SpeechResult(dest, seconds, 22050)

    monkeypatch.setattr(tts, "synthesize", synth)
    monkeypatch.setattr(tts, "unload", lambda: None)
    return calls


SCENES = [
    {
        "layout": "title_card",
        "on_screen_text": "VAZAMENTO",
        "asset_requirements": ["character:hacker", "prop:padlock"],
        "transition": "pop",
        "narration_text": "Um ataque hacker expôs dados.",
    },
    {
        "layout": "big_text",
        "on_screen_text": "80%",
        "asset_requirements": ["prop:chart_up"],
        "transition": "zoom",
        "narration_text": "Oitenta por cento não sabiam.",
    },
    {
        "layout": "sources_end",
        "on_screen_text": "FONTES",
        "asset_requirements": [],
        "transition": "pop",
        "narration_text": "",
        "duration_seconds": 2.0,
    },
]


def test_comando_da_cena_usa_stdin_e_legenda_relativa(tmp_path):
    prep = studio_render.PreparedScene(0, SCENES[0], 3.0, [], tmp_path / "scene_000.wav", "x")
    args = studio_render.build_scene_command(
        prep, size=SIZE, fps=FPS, subtitles="scene_000.ass", output="o.mp4"
    )
    assert "pipe:0" in args and "scene_000.wav" in args
    graph = args[args.index("-filter_complex") + 1]
    assert "subtitles=f=scene_000.ass:fontsdir=fonts" in graph
    assert ":\\" not in graph  # nada de caminho absoluto do Windows no filtro


def test_cena_sem_fala_usa_silencio(tmp_path):
    prep = studio_render.PreparedScene(2, SCENES[2], 2.0, [], None, "x")
    args = studio_render.build_scene_command(prep, size=SIZE, fps=FPS, subtitles=None, output="o.mp4")
    assert any(a.startswith("anullsrc") for a in args)
    assert "[0:v]null[v]" in args[args.index("-filter_complex") + 1]


def test_prepare_usa_duracao_do_audio(tmp_path, fake_tts):
    prep = studio_render.prepare_scene(
        SCENES[0], 0, tmp_path, sources=[], caption_style="bold", size=SIZE, fps=FPS
    )
    audio = tts.wav_duration(prep.audio)
    assert prep.duration >= audio + studio_render.TAIL_SECONDS - 1 / FPS
    assert prep.words and prep.words[-1]["end"] <= audio
    assert round(prep.duration * FPS, 6) == round(prep.duration * FPS)  # alinhado aos quadros


def test_fingerprint_muda_com_o_texto():
    a = studio_render._fingerprint(SCENES[0], sources=[], caption_style="bold", size=SIZE, fps=FPS)  # noqa: SLF001
    changed = {**SCENES[0], "on_screen_text": "OUTRO"}
    b = studio_render._fingerprint(changed, sources=[], caption_style="bold", size=SIZE, fps=FPS)  # noqa: SLF001
    c = studio_render._fingerprint(SCENES[0], sources=[], caption_style="clean", size=SIZE, fps=FPS)  # noqa: SLF001
    assert len({a, b, c}) == 3


def test_sem_cenas():
    with pytest.raises(studio_render.StudioRenderError):
        studio_render.render_video([], Path("."))


@needs_ffmpeg
def test_render_completo_e_cache(tmp_path, fake_tts):
    progress: list[float] = []
    res = studio_render.render_video(
        SCENES,
        tmp_path,
        sources=["g1 — Manchete"],
        size=SIZE,
        fps=FPS,
        on_progress=lambda p, _m: progress.append(p),
    )
    assert res.path.exists() and (res.width, res.height) == SIZE
    assert abs(res.duration - sum(res.scene_durations)) < 0.5
    assert progress[-1] == 100.0 and progress == sorted(progress)
    assert len(fake_tts) == 2  # a tela de fontes não tem narração

    # Segunda vez: tudo reaproveitado, sem nova síntese.
    studio_render.render_video(SCENES, tmp_path, sources=["g1 — Manchete"], size=SIZE, fps=FPS)
    assert len(fake_tts) == 2

    # Editar uma cena refaz só ela.
    edited = [SCENES[0], {**SCENES[1], "narration_text": "Quase todos não sabiam."}, SCENES[2]]
    before = (tmp_path / "scene_000.mp4").stat().st_mtime_ns
    studio_render.render_video(edited, tmp_path, sources=["g1 — Manchete"], size=SIZE, fps=FPS)
    assert len(fake_tts) == 3
    assert (tmp_path / "scene_000.mp4").stat().st_mtime_ns == before

    # Storyboard menor: segmentos que sobraram são apagados.
    studio_render.render_video(edited[:2], tmp_path, size=SIZE, fps=FPS)
    assert not (tmp_path / "scene_002.mp4").exists()


@needs_ffmpeg
def test_cancelar_no_meio(tmp_path, fake_tts):
    with pytest.raises(CancelledError):
        studio_render.render_video(
            SCENES, tmp_path, size=SIZE, fps=FPS, is_cancelled=lambda: len(fake_tts) >= 2
        )
    assert not (tmp_path / "video.mp4").exists()
    assert not list(tmp_path.glob("*.tmp.mp4"))


def test_scene_preview(tmp_path):
    dest = studio_render.scene_preview(SCENES[0], 0, tmp_path / "p.png", size=SIZE)
    assert dest.exists()
