"""Narração local e gratuita com Piper TTS.

A voz (.onnx + .onnx.json) é baixada uma única vez do repositório público rhasspy/piper-voices
para ``storage/models/piper``. A síntese roda na CPU e é rápida (segundos de fala em décimos de
segundo), então não há fila separada: cada cena vira um WAV mono.
"""

from __future__ import annotations

import logging
import os
import subprocess  # noqa: S404 - lista de argumentos, sem shell
import tempfile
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


# Vozes oferecidas no Studio. Piper: baixada uma vez (~63 MB cada). Windows: voz "Maria" do sistema
# (SAPI), só no Windows. A pt_BR-edresson-low ficou de fora: não pronuncia o som nasal (“milhões”).
SAPI_PREFIX = "windows-"
VOICES: dict[str, dict] = {
    "pt_BR-faber-medium": {"label": "Faber (masculina)", "engine": "piper"},
    "pt_BR-cadu-medium": {"label": "Cadu (masculina)", "engine": "piper"},
    "pt_BR-jeff-medium": {"label": "Jeff (masculina)", "engine": "piper"},
    "windows-maria": {"label": "Maria (feminina, voz do Windows)", "engine": "sapi", "culture": "pt-BR"},
}
# length_scale do Piper: >1 = mais devagar.
SPEEDS = (
    {"value": 1.15, "label": "Mais lenta"},
    {"value": 1.0, "label": "Normal"},
    {"value": 0.9, "label": "Mais rápida"},
    {"value": 0.8, "label": "Bem rápida"},
)

_SAPI_SCRIPT = r"""
param([string]$TextPath, [string]$OutPath, [string]$Culture, [int]$Rate)
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$v = $s.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.Name -eq $Culture } | Select-Object -First 1
if (-not $v) { Write-Error "voz nao instalada"; exit 3 }
$s.SelectVoice($v.VoiceInfo.Name)
$s.Rate = $Rate
$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(22050, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
$s.SetOutputToWaveFile($OutPath, $fmt)
$s.Speak([System.IO.File]::ReadAllText($TextPath, [System.Text.Encoding]::UTF8))
$s.Dispose()
"""
_sapi_cache: dict[str, bool] = {}


def _powershell() -> str:
    return "powershell"


def sapi_available(culture: str = "pt-BR") -> bool:
    """Há voz do Windows instalada para o idioma? (resultado em cache)"""
    if os.name != "nt":
        return False
    if culture not in _sapi_cache:
        cmd = (
            "Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            f"@($s.GetInstalledVoices() | Where-Object {{ $_.Enabled -and $_.VoiceInfo.Culture.Name -eq '{culture}' }}).Count"
        )
        try:
            out = subprocess.run(  # noqa: S603
                [_powershell(), "-NoProfile", "-NonInteractive", "-Command", cmd],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            ).stdout.strip()
            _sapi_cache[culture] = out.isdigit() and int(out) > 0
        except (OSError, subprocess.SubprocessError):
            _sapi_cache[culture] = False
    return _sapi_cache[culture]


def voice_available(voice: str) -> bool:
    info = VOICES.get(voice)
    if info is None:
        return False
    return sapi_available(info.get("culture", "pt-BR")) if info["engine"] == "sapi" else True


def voice_options() -> list[dict]:
    folder = voice_dir()
    out = []
    for key, info in VOICES.items():
        downloaded = info["engine"] == "sapi" or (folder / f"{key}.onnx").exists()
        out.append(
            {
                "value": key,
                "label": info["label"],
                "downloaded": downloaded,
                "available": voice_available(key),
            }
        )
    return out


def _synthesize_sapi(text: str, tmp: Path, culture: str, length_scale: float) -> None:
    rate = max(-10, min(10, round((1 - length_scale) * 10)))
    with tempfile.TemporaryDirectory() as td:
        script = Path(td) / "speak.ps1"
        script.write_text(_SAPI_SCRIPT, encoding="utf-8-sig")
        text_file = Path(td) / "text.txt"
        text_file.write_text(text, encoding="utf-8")
        try:
            proc = subprocess.run(  # noqa: S603
                [
                    _powershell(),
                    "-NoProfile",
                    "-NonInteractive",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(script),
                    str(text_file),
                    str(tmp),
                    culture,
                    str(rate),
                ],
                capture_output=True,
                text=True,
                timeout=120,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise TTSError(f"Voz do Windows indisponível: {exc}") from exc
    if proc.returncode != 0 or not tmp.exists():
        raise TTSError(f"Voz do Windows falhou: {(proc.stderr or '').strip()[-200:]}")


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
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part.wav")
    info = VOICES.get(voice)
    if info and info["engine"] == "sapi":
        if not voice_available(voice):
            raise TTSError("A voz do Windows não está instalada neste computador.")
        tmp.unlink(missing_ok=True)
        _synthesize_sapi(text, tmp, info.get("culture", "pt-BR"), scale)
        tmp.replace(dest)
        with wave.open(str(dest), "rb") as wf:
            rate = wf.getframerate()
            duration = wf.getnframes() / float(rate)
        return SpeechResult(path=dest, duration=duration, sample_rate=rate)
    if voice.startswith(SAPI_PREFIX):
        raise TTSError(f"Voz desconhecida: {voice}.")
    piper_voice = _load(voice)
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
