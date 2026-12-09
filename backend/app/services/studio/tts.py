"""Narração gratuita: Piper (local), voz do Windows (SAPI) e vozes neurais do Edge (internet).

As vozes neurais (Francisca, Thalita, Antonio) soam bem mais humanas. Usam a biblioteca gratuita
``edge-tts`` (serviço de leitura em voz alta do Microsoft Edge): precisam de internet e o texto da fala é
enviado à Microsoft. Elas devolvem o tempo exato de cada palavra, gravado ao lado do WAV
(``<cena>.words.json``) para a legenda. O Piper continua como opção offline.

A voz (.onnx + .onnx.json) é baixada uma única vez do repositório público rhasspy/piper-voices
para ``storage/models/piper``. A síntese roda na CPU e é rápida (segundos de fala em décimos de
segundo), então não há fila separada: cada cena vira um WAV mono.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import shutil
import subprocess  # noqa: S404 - lista de argumentos, sem shell
import tempfile
import threading
import time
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
    # Fase 0.7F: vozes neurais (mais humanas), precisam de internet.
    "edge-francisca": {
        "label": "Francisca (feminina, neural)",
        "engine": "edge",
        "name": "pt-BR-FranciscaNeural",
    },
    "edge-thalita": {
        "label": "Thalita (feminina, neural)",
        "engine": "edge",
        "name": "pt-BR-ThalitaMultilingualNeural",
    },
    "edge-antonio": {"label": "Antonio (masculina, neural)", "engine": "edge", "name": "pt-BR-AntonioNeural"},
    "edge-antonio-grave": {
        "label": "Antonio grave (narrador, neural)",
        "engine": "edge",
        "name": "pt-BR-AntonioNeural",
        "pitch": "-6Hz",
        "rate": -8,
    },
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
    if info["engine"] == "edge":
        return _edge_installed()
    return sapi_available(info.get("culture", "pt-BR")) if info["engine"] == "sapi" else True


def _edge_installed() -> bool:
    try:
        import edge_tts  # noqa: F401, PLC0415
    except ImportError:
        return False
    return True


def voice_options() -> list[dict]:
    folder = voice_dir()
    out = []
    for key, info in VOICES.items():
        downloaded = info["engine"] in ("sapi", "edge") or (folder / f"{key}.onnx").exists()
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


def words_path(audio: Path) -> Path:
    return audio.with_suffix(".words.json")


def _edge_rate(info: dict, length_scale: float) -> str:
    """length_scale (Piper: >1 = mais devagar) → taxa do Edge em % (+ ajuste fixo da voz)."""
    pct = round((1 / max(0.5, length_scale) - 1) * 100) + int(info.get("rate", 0))
    return f"{pct:+d}%"


async def _edge_stream(text: str, info: dict, length_scale: float) -> tuple[bytes, list[dict]]:
    import edge_tts  # noqa: PLC0415

    com = edge_tts.Communicate(
        text,
        info["name"],
        rate=_edge_rate(info, length_scale),
        pitch=info.get("pitch", "+0Hz"),
        boundary="WordBoundary",
    )
    audio = bytearray()
    words: list[dict] = []
    async for chunk in com.stream():
        if chunk["type"] == "audio":
            audio += chunk["data"]
        elif chunk["type"] == "WordBoundary":
            start = chunk["offset"] / 1e7  # unidades de 100 ns
            words.append({"text": chunk["text"], "start": start, "end": start + chunk["duration"] / 1e7})
    return bytes(audio), words


EDGE_ATTEMPTS = 4
EDGE_BACKOFF_SECONDS = 3.0
edge_sleep = time.sleep  # substituível nos testes


def _synthesize_edge(text: str, dest: Path, info: dict, length_scale: float) -> None:
    if not _edge_installed():
        raise TTSError("Vozes neurais indisponíveis: instale o pacote edge-tts (uv sync).")
    # O serviço às vezes fecha a conexão sem áudio (instabilidade ou limite por IP): tenta de novo,
    # esperando um pouco mais a cada vez, antes de desistir.
    audio, words, last = b"", [], None
    for attempt in range(EDGE_ATTEMPTS):
        if attempt:
            edge_sleep(EDGE_BACKOFF_SECONDS * attempt)
        try:
            audio, words = asyncio.run(_edge_stream(text, info, length_scale))
        except Exception as exc:  # noqa: BLE001 - rede, bloqueio do serviço etc.
            last = exc
            continue
        if audio:
            break
    if not audio and last is not None:
        raise TTSError(
            "Não foi possível gerar a voz neural (precisa de internet). Tente de novo ou escolha uma voz "
            f"Piper (offline). Detalhe: {last}"
        ) from last
    if not audio:
        raise TTSError("A voz neural não devolveu áudio. Tente de novo ou use uma voz Piper.")
    ffmpeg = shutil.which("ffmpeg") or "ffmpeg"
    with tempfile.TemporaryDirectory() as td:
        mp3 = Path(td) / "fala.mp3"
        mp3.write_bytes(audio)
        proc = subprocess.run(  # noqa: S603
            [
                ffmpeg,
                "-v",
                "error",
                "-y",
                "-i",
                str(mp3),
                "-ac",
                "1",
                "-ar",
                "24000",
                "-c:a",
                "pcm_s16le",
                str(dest),
            ],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
    if proc.returncode != 0 or not dest.exists():
        raise TTSError(f"Falha ao converter a voz neural: {(proc.stderr or '').strip()[-200:]}")
    words_path(dest).write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")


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
    words_path(dest).unlink(missing_ok=True)  # tempos de uma síntese anterior não valem mais
    if info and info["engine"] == "edge":
        tmp.unlink(missing_ok=True)
        _synthesize_edge(text, tmp, info, scale)
        tmp.replace(dest)
        words_path(tmp).replace(words_path(dest))
        with wave.open(str(dest), "rb") as wf:
            rate = wf.getframerate()
            duration = wf.getnframes() / float(rate)
        return SpeechResult(path=dest, duration=duration, sample_rate=rate)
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


def _fold_word(w: str) -> str:
    import unicodedata  # noqa: PLC0415

    nfkd = unicodedata.normalize("NFKD", w.lower())
    return "".join(ch for ch in nfkd if ch.isalnum())


def timings_for(text: str, audio: Path, duration: float) -> list[dict]:
    """Tempos reais (voz neural) quando existem; senão, a estimativa proporcional de ``word_timings``.

    Cada palavra do texto (com a pontuação, como aparece na legenda) é casada em ordem com as palavras
    que a voz informou; o que não casar fica entre as vizinhas.
    """
    path = words_path(audio)
    tokens = (text or "").split()
    if not tokens or not path.exists():
        return word_timings(text, duration)
    try:
        spoken = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return word_timings(text, duration)
    out: list[dict | None] = []
    j = 0
    for tok in tokens:
        key = _fold_word(tok)
        hit = None
        for k in range(j, min(j + 3, len(spoken))):
            sk = _fold_word(spoken[k]["text"])
            if key and sk and (key == sk or key.startswith(sk) or sk.startswith(key)):
                hit = k
                break
        if hit is None:
            out.append(None)
            continue
        out.append(
            {"word": f" {tok}", "start": round(spoken[hit]["start"], 3), "end": round(spoken[hit]["end"], 3)}
        )
        j = hit + 1
    if sum(1 for o in out if o) < len(tokens) / 2:
        return word_timings(text, duration)
    # palavras sem par: ocupam o vão entre a anterior e a próxima
    for i, o in enumerate(out):
        if o is None:
            prev_end = next((out[k]["end"] for k in range(i - 1, -1, -1) if out[k]), 0.0)
            nxt = next((out[k]["start"] for k in range(i + 1, len(out)) if out[k]), duration)
            out[i] = {
                "word": f" {tokens[i]}",
                "start": round(prev_end, 3),
                "end": round(max(prev_end, nxt), 3),
            }
    return [o for o in out if o]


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
