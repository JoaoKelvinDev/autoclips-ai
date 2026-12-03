"""Inspeção de mídia com ffprobe e geração de miniatura com FFmpeg.

Processos externos sempre com lista de argumentos (sem shell) e timeout.
"""

from __future__ import annotations

import json
import subprocess  # noqa: S404 - chamadas controladas com lista de argumentos
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path

from app.core.config import get_settings
from app.media.errors import SourceError

ALLOWED_EXTENSIONS = {
    ".mp4": "video/mp4",
    ".m4v": "video/mp4",
    ".mov": "video/quicktime",
    ".mkv": "video/x-matroska",
    ".webm": "video/webm",
}


@dataclass(slots=True)
class MediaInfo:
    duration_seconds: float | None
    width: int | None
    height: int | None
    fps: float | None
    video_codec: str | None
    audio_codec: str | None
    has_audio: bool
    container: str | None
    rotation: int | None
    bit_rate: int | None
    extra: dict = field(default_factory=dict)

    def to_json(self) -> dict:
        return {
            "width": self.width,
            "height": self.height,
            "fps": self.fps,
            "video_codec": self.video_codec,
            "audio_codec": self.audio_codec,
            "has_audio": self.has_audio,
            "container": self.container,
            "rotation": self.rotation,
            "bit_rate": self.bit_rate,
        }


def sniff_container(head: bytes) -> str | None:
    """Identifica o contêiner pelos primeiros bytes (não confia na extensão)."""
    if len(head) >= 12 and head[4:8] == b"ftyp":
        brand = head[8:12]
        return "mov" if brand == b"qt  " else "mp4"
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return "webm" if b"webm" in head[:64] else "mkv"
    return None


def _fps(value: str | None) -> float | None:
    if not value or value in ("0/0", "0"):
        return None
    try:
        return round(float(Fraction(value)), 3)
    except (ValueError, ZeroDivisionError):
        return None


def _int(value: object) -> int | None:
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return None


def parse_ffprobe(data: dict) -> MediaInfo:
    streams = data.get("streams") or []
    fmt = data.get("format") or {}
    video = next(
        (
            s
            for s in streams
            if s.get("codec_type") == "video" and not (s.get("disposition") or {}).get("attached_pic")
        ),
        None,
    )
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if video is None:
        raise SourceError("no_video_stream", "O arquivo não contém uma faixa de vídeo.")

    rotation = None
    for side in video.get("side_data_list") or []:
        if "rotation" in side:
            rotation = _int(side.get("rotation"))
    if rotation is None:
        rotation = _int((video.get("tags") or {}).get("rotate"))

    duration = None
    for candidate in (fmt.get("duration"), video.get("duration")):
        try:
            duration = float(candidate) if candidate is not None else None
        except ValueError:
            duration = None
        if duration:
            break

    width, height = _int(video.get("width")), _int(video.get("height"))
    if rotation in (90, -90, 270, -270) and width and height:
        width, height = height, width  # dimensões como o vídeo é exibido
    return MediaInfo(
        duration_seconds=round(duration, 3) if duration else None,
        width=width,
        height=height,
        fps=_fps(video.get("avg_frame_rate")) or _fps(video.get("r_frame_rate")),
        video_codec=video.get("codec_name"),
        audio_codec=audio.get("codec_name") if audio else None,
        has_audio=audio is not None,
        container=fmt.get("format_name"),
        rotation=rotation,
        bit_rate=_int(fmt.get("bit_rate")),
    )


def ffprobe(path: Path) -> MediaInfo:
    settings = get_settings()
    args = [
        settings.ffprobe_binary,
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(path),
    ]
    try:
        res = subprocess.run(  # noqa: S603
            args, capture_output=True, timeout=settings.ffprobe_timeout_seconds, check=False
        )
    except FileNotFoundError as exc:
        raise SourceError(
            "ffprobe_missing", "ffprobe não está instalado no servidor.", status_code=500
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise SourceError("probe_timeout", "A análise do arquivo demorou demais.") from exc
    if res.returncode != 0:
        raise SourceError("invalid_media", "O arquivo não é um vídeo válido ou está corrompido.")
    try:
        data = json.loads(res.stdout.decode("utf-8", errors="replace"))
    except json.JSONDecodeError as exc:
        raise SourceError("invalid_media", "Não foi possível ler os metadados do vídeo.") from exc
    return parse_ffprobe(data)


def validate_limits(info: MediaInfo) -> None:
    settings = get_settings()
    if info.duration_seconds is None:
        raise SourceError("unknown_duration", "Não foi possível determinar a duração do vídeo.")
    max_seconds = settings.max_source_duration_minutes * 60
    if info.duration_seconds > max_seconds:
        raise SourceError(
            "too_long",
            f"O vídeo tem mais de {settings.max_source_duration_minutes} minutos (limite configurado).",
        )
    if max(info.height or 0, info.width or 0) > settings.source_max_dimension:
        raise SourceError("resolution_too_high", "A resolução do vídeo passa do limite suportado.")


def make_thumbnail(source: Path, dest: Path, duration: float | None) -> bool:
    """Gera JPG de prévia; devolve False se não conseguir (não bloqueia a ingestão)."""
    settings = get_settings()
    at = max(0.0, min((duration or 0) * 0.1, 30.0))
    args = [
        settings.ffmpeg_binary,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-ss",
        f"{at:.2f}",
        "-i",
        str(source),
        "-frames:v",
        "1",
        "-vf",
        "scale=480:-2",
        "-q:v",
        "4",
        str(dest),
    ]
    try:
        res = subprocess.run(args, capture_output=True, timeout=120, check=False)  # noqa: S603
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False
    return res.returncode == 0 and dest.exists() and dest.stat().st_size > 0
