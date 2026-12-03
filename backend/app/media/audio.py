"""Extração de áudio para transcrição: WAV mono 16 kHz (o original não é alterado)."""

from __future__ import annotations

import subprocess  # noqa: S404 - lista de argumentos, sem shell
from pathlib import Path

from app.core.config import get_settings
from app.media.errors import SourceError


def extract_audio(source: Path, dest: Path, *, timeout_seconds: int = 3600) -> Path:
    settings = get_settings()
    tmp = dest.with_suffix(".part.wav")
    args = [
        settings.ffmpeg_binary,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(source),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        str(tmp),
    ]
    try:
        res = subprocess.run(args, capture_output=True, timeout=timeout_seconds, check=False)  # noqa: S603
    except FileNotFoundError as exc:
        raise SourceError(
            "ffmpeg_missing", "FFmpeg não está instalado no servidor.", status_code=500
        ) from exc
    except subprocess.TimeoutExpired as exc:
        tmp.unlink(missing_ok=True)
        raise SourceError("audio_timeout", "A extração do áudio demorou demais.") from exc
    if res.returncode != 0 or not tmp.exists() or tmp.stat().st_size <= 44:
        tmp.unlink(missing_ok=True)
        stderr = res.stderr.decode("utf-8", errors="replace").lower()
        if "does not contain any stream" in stderr or "matches no streams" in stderr:
            raise SourceError("no_audio", "O vídeo não tem áudio para transcrever.")
        raise SourceError("audio_extract_failed", "Não foi possível extrair o áudio do vídeo.")
    tmp.replace(dest)
    return dest
