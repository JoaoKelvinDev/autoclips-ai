"""Narração local e gratuita com Piper TTS.

A voz (.onnx + .onnx.json) é baixada uma única vez do repositório público rhasspy/piper-voices
para ``storage/models/piper``. A síntese roda na CPU e é rápida (segundos de fala em décimos de
segundo), então não há fila separada: cada cena vira um WAV mono.
"""

from __future__ import annotations

import logging
import threading
import wave
from dataclasses import dataclass
from pathlib import Path

import httpx

from app.core.config import get_settings

log = logging.getLogger(__name__)

_lock = threading.Lock()
_voice_cache: dict[str, object] = {}


class TTSError(Exception):
    """Falha ao baixar a voz ou sintetizar a narração."""


@dataclass(frozen=True, slots=True)
class SpeechResult:
    path: Path
    duration: float
    sample_rate: int


def voice_dir() -> Path:
    path = get_settings().storage_path / "models" / "piper"
    path.mkdir(parents=True, exist_ok=True)
    return path


def voice_url(voice: str, suffix: str) -> str:
    """``pt_BR-faber-medium`` → ``.../pt/pt_BR/faber/medium/pt_BR-faber-medium.onnx``."""
    try:
        locale, name, quality = voice.split("-", 2)
    except ValueError as exc:
        raise TTSError(f"Nome de voz Piper inválido: {voice!r}.") from exc
    lang = locale.split("_", 1)[0]
    base = get_settings().piper_voice_base_url.rstrip("/")
    return f"{base}/{lang}/{locale}/{name}/{quality}/{voice}{suffix}"


def _download(url: str, dest: Path) -> None:
    tmp = dest.with_suffix(dest.suffix + ".part")
    try:
        with httpx.stream("GET", url, follow_redirects=True, timeout=120) as resp:
            resp.raise_for_status()
            with tmp.open("wb") as fh:
                for chunk in resp.iter_bytes(1 << 16):
                    fh.write(chunk)
        tmp.replace(dest)
    except httpx.HTTPError as exc:
        tmp.unlink(missing_ok=True)
        raise TTSError(f"Não foi possível baixar a voz ({url}): {exc}") from exc


def ensure_voice(voice: str | None = None) -> Path:
    """Garante a voz no disco e devolve o caminho do .onnx."""
    voice = voice or get_settings().piper_voice
    folder = voice_dir()
    model = folder / f"{voice}.onnx"
    config = folder / f"{voice}.onnx.json"
    with _lock:
        if not config.exists():
            log.info("Baixando configuração da voz Piper %s", voice)
            _download(voice_url(voice, ".onnx.json"), config)
        if not model.exists():
            log.info("Baixando voz Piper %s (~60 MB, uma vez só)", voice)
            _download(voice_url(voice, ".onnx"), model)
    return model


def voice_status(voice: str | None = None) -> dict:
    voice = voice or get_settings().piper_voice
    model = voice_dir() / f"{voice}.onnx"
    return {"voice": voice, "downloaded": model.exists() and (voice_dir() / f"{voice}.onnx.json").exists()}


def _load(voice: str):  # noqa: ANN202
    with _lock:
        cached = _voice_cache.get(voice)
        if cached is not None:
            return cached
    model = ensure_voice(voice)
    try:
        from piper import PiperVoice  # noqa: PLC0415
    except ImportError as exc:  # pragma: no cover - dependência declarada no pyproject
        raise TTSError("piper-tts não está instalado (uv sync).") from exc
    loaded = PiperVoice.load(str(model))
    with _lock:
        _voice_cache[voice] = loaded
    return loaded


def unload() -> None:
    with _lock:
        _voice_cache.clear()


def wav_duration(path: Path) -> float:
    with wave.open(str(path), "rb") as wf:
        return wf.getnframes() / float(wf.getframerate())


def synthesize(
    text: str, dest: Path, *, voice: str | None = None, length_scale: float | None = None
) -> SpeechResult:
    """Sintetiza ``text`` em ``dest`` (WAV mono 16 bits)."""
    text = " ".join((text or "").split())
    if not text:
        raise TTSError("Texto de narração vazio.")
    settings = get_settings()
    voice = voice or settings.piper_voice
    scale = length_scale if length_scale is not None else settings.piper_length_scale
    piper_voice = _load(voice)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part.wav")
    try:
        with wave.open(str(tmp), "wb") as wf:
            try:
                from piper import SynthesisConfig  # noqa: PLC0415

                piper_voice.synthesize_wav(text, wf, syn_config=SynthesisConfig(length_scale=scale))
            except ImportError:  # pragma: no cover - versões antigas do piper
                piper_voice.synthesize_wav(text, wf)
        tmp.replace(dest)
    except Exception as exc:
        tmp.unlink(missing_ok=True)
        if isinstance(exc, TTSError):
            raise
        raise TTSError(f"Falha na síntese de voz: {exc}") from exc
    with wave.open(str(dest), "rb") as wf:
        rate = wf.getframerate()
        duration = wf.getnframes() / float(rate)
    return SpeechResult(path=dest, duration=duration, sample_rate=rate)


def word_timings(text: str, duration: float, *, lead: float = 0.08, tail: float = 0.12) -> list[dict]:
    """Tempos aproximados de cada palavra, proporcionais ao número de letras.

    Suficiente para a legenda palavra por palavra (o Piper não devolve alinhamento). Palavras com
    pontuação final ganham uma pequena pausa, como o Piper faz na fala.
    """
    words = (text or "").split()
    if not words or duration <= 0:
        return []
    usable = max(0.1, duration - lead - tail)
    weights = []
    for w in words:
        letters = sum(ch.isalnum() for ch in w) or 1
        pause = 2.5 if w[-1] in ".!?…" else 1.2 if w[-1] in ",;:" else 0.0
        weights.append(letters + 1.5 + pause)
    unit = usable / sum(weights)
    out: list[dict] = []
    t = lead
    for w, weight in zip(words, weights, strict=True):
        span = weight * unit
        # Espaço inicial = palavra nova (mesma convenção do Whisper usada pelo legendador).
        out.append({"word": f" {w}", "start": round(t, 3), "end": round(t + span * 0.92, 3)})
        t += span
    return out
