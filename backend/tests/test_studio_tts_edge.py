"""Fase 0.7F: vozes neurais (edge-tts) — sem internet nos testes (o serviço é simulado)."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from app.services.studio import tts


def _mp3(tmp_path: Path, seconds: float = 1.5) -> bytes:
    out = tmp_path / "tom.mp3"
    subprocess.run(  # noqa: S603
        [
            shutil.which("ffmpeg") or "ffmpeg",
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"sine=d={seconds}",
            str(out),
        ],
        check=True,
    )
    return out.read_bytes()


def test_vozes_neurais_no_catalogo():
    neurais = {k for k, v in tts.VOICES.items() if v["engine"] == "edge"}
    assert {"edge-francisca", "edge-thalita", "edge-antonio", "edge-antonio-grave"} <= neurais
    assert all(tts.voice_available(k) for k in neurais)


def test_velocidade_vira_taxa_do_edge():
    assert tts._edge_rate({}, 1.0) == "+0%"  # noqa: SLF001
    assert tts._edge_rate({}, 0.8) == "+25%"  # noqa: SLF001
    assert tts._edge_rate({"rate": -8}, 1.0) == "-8%"  # noqa: SLF001


def test_sintese_neural_grava_wav_e_tempos(tmp_path, monkeypatch):
    audio = _mp3(tmp_path)
    palavras = [
        {"text": "Eu", "start": 0.1, "end": 0.3},
        {"text": "vendi", "start": 0.35, "end": 0.7},
        {"text": "o", "start": 0.72, "end": 0.8},
        {"text": "carro", "start": 0.85, "end": 1.3},
    ]

    async def falso(text, info, scale):  # noqa: ANN001, ANN202, ARG001
        return audio, palavras

    monkeypatch.setattr(tts, "_edge_stream", falso)
    dest = tmp_path / "cena.wav"
    res = tts.synthesize("Eu vendi o carro.", dest, voice="edge-antonio")
    assert dest.exists() and 1.3 < res.duration < 1.8
    assert json.loads(tts.words_path(dest).read_text(encoding="utf-8")) == palavras
    tempos = tts.timings_for("Eu vendi o carro.", dest, res.duration)
    assert [t["word"] for t in tempos] == [" Eu", " vendi", " o", " carro."]
    assert tempos[3]["start"] == 0.85  # tempo real, não estimado


def test_sem_internet_vira_erro_claro(tmp_path, monkeypatch):
    async def falha(text, info, scale):  # noqa: ANN001, ANN202, ARG001
        raise OSError("sem rede")

    esperas = []
    monkeypatch.setattr(tts, "_edge_stream", falha)
    monkeypatch.setattr(tts, "edge_sleep", esperas.append)
    with pytest.raises(tts.TTSError, match="internet"):
        tts.synthesize("Olá.", tmp_path / "x.wav", voice="edge-francisca")
    assert len(esperas) == tts.EDGE_ATTEMPTS - 1  # tentou de novo antes de desistir


def test_falha_passageira_tenta_de_novo(tmp_path, monkeypatch):
    audio = _mp3(tmp_path)
    chamadas = []

    async def instavel(text, info, scale):  # noqa: ANN001, ANN202, ARG001
        chamadas.append(1)
        if len(chamadas) < 3:
            raise OSError("close code 1006")
        return audio, [{"text": "Olá", "start": 0.1, "end": 0.5}]

    monkeypatch.setattr(tts, "_edge_stream", instavel)
    monkeypatch.setattr(tts, "edge_sleep", lambda s: None)
    dest = tmp_path / "ok.wav"
    tts.synthesize("Olá.", dest, voice="edge-francisca")
    assert dest.exists() and len(chamadas) == 3


def test_tempos_casam_com_pontuacao_e_palavra_faltando(tmp_path):
    wav = tmp_path / "a.wav"
    wav.write_bytes(b"")
    tts.words_path(wav).write_text(
        json.dumps([{"text": "Ana", "start": 0.0, "end": 0.4}, {"text": "você", "start": 0.6, "end": 0.9}]),
        encoding="utf-8",
    )
    tempos = tts.timings_for("Ana?! E você?", wav, 1.2)
    assert [t["word"] for t in tempos] == [" Ana?!", " E", " você?"]
    assert tempos[1]["start"] == 0.4 and tempos[1]["end"] == 0.6  # “E” fica no vão
