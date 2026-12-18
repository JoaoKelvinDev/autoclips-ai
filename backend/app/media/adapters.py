"""Adaptadores de origem de mídia (spec §4.2).

* ``DirectMediaSourceAdapter`` — link direto para arquivo de vídeo (https://.../video.mp4).
* ``YtDlpSourceAdapter``       — plataformas (YouTube) via yt-dlp. **Desligado por padrão**:
  baixar vídeos de terceiros pode violar os termos da plataforma. Só com autorização.
* Upload local é tratado direto no serviço (``app.services.projects``).

O domínio só conhece ``MediaSourceAdapter``; nada de yt-dlp espalhado pelo código.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol
from urllib.parse import urljoin, urlsplit

import httpx

from app.core.config import get_settings
from app.media.errors import CancelledError, SourceError
from app.media.probe import ALLOWED_EXTENSIONS, sniff_container
from app.media.url_safety import host_matches, validate_public_url

CHUNK = 1024 * 1024
MAX_REDIRECTS = 5
_OK_CONTENT_TYPES = ("video/", "application/octet-stream", "binary/octet-stream", "application/mp4")


@dataclass(slots=True)
class SourceInspection:
    adapter: str
    supported: bool
    title: str | None = None
    duration_seconds: float | None = None
    size_bytes: int | None = None
    notes: list[str] = field(default_factory=list)


@dataclass(slots=True)
class DownloadContext:
    """Progresso real (0–100) e verificação de cancelamento entre blocos."""

    on_progress: Callable[[float | None], None] = lambda _p: None
    is_cancelled: Callable[[], bool] = lambda: False


class MediaSourceAdapter(Protocol):
    name: str

    def can_handle(self, url: str) -> bool: ...

    def inspect(self, url: str) -> SourceInspection: ...

    def download(self, url: str, dest_dir: Path, ctx: DownloadContext) -> Path: ...


def _max_bytes() -> int:
    return get_settings().max_upload_size_mb * 1024 * 1024


class DirectMediaSourceAdapter:
    name = "direct"

    def __init__(self, transport: httpx.BaseTransport | None = None, resolver=None) -> None:  # noqa: ANN001
        self._transport = transport
        self._resolver = resolver

    def can_handle(self, url: str) -> bool:
        path = urlsplit(url).path.lower()
        return any(path.endswith(ext) for ext in ALLOWED_EXTENSIONS)

    def _validate(self, url: str) -> str:
        if self._resolver is not None:
            return validate_public_url(url, resolver=self._resolver)
        return validate_public_url(url)

    def _client(self) -> httpx.Client:
        return httpx.Client(
            transport=self._transport,
            follow_redirects=False,  # cada salto é validado manualmente contra SSRF
            timeout=httpx.Timeout(30.0, read=60.0),
            headers={"User-Agent": "AutoClipsAI/0.1"},
        )

    def _open(self, client: httpx.Client, url: str, method: str) -> httpx.Response:
        current = self._validate(url)
        for _ in range(MAX_REDIRECTS + 1):
            req = client.build_request(method, current)
            res = client.send(req, stream=True)
            if res.status_code in (301, 302, 303, 307, 308) and res.headers.get("Location"):
                res.close()
                current = self._validate(urljoin(current, res.headers["Location"]))
                continue
            return res
        raise SourceError("too_many_redirects", "O link redireciona vezes demais.")

    @staticmethod
    def _check_response(res: httpx.Response) -> int | None:
        if res.status_code in (401, 403):
            raise SourceError(
                "source_forbidden", "O servidor recusou o acesso a este arquivo (exige login?)."
            )
        if res.status_code == 404:
            raise SourceError("source_not_found", "Arquivo não encontrado neste link.")
        if res.status_code != 200:
            raise SourceError("source_error", f"O servidor respondeu HTTP {res.status_code}.")
        ctype = res.headers.get("Content-Type", "").lower()
        if ctype and not ctype.startswith(_OK_CONTENT_TYPES):
            raise SourceError("not_a_video", "O link não aponta para um arquivo de vídeo.")
        length = res.headers.get("Content-Length")
        size = int(length) if length and length.isdigit() else None
        if size is not None and size > _max_bytes():
            raise SourceError("too_large", f"O arquivo passa de {get_settings().max_upload_size_mb} MB.")
        return size

    def inspect(self, url: str) -> SourceInspection:
        with self._client() as client:
            res = self._open(client, url, "HEAD")
            try:
                if res.status_code == 405:  # servidor sem HEAD: confirma só na hora de baixar
                    return SourceInspection(self.name, True, notes=["O servidor não informou o tamanho."])
                size = self._check_response(res)
            finally:
                res.close()
        name = Path(urlsplit(url).path).name or None
        return SourceInspection(self.name, True, title=name, size_bytes=size)

    def download(self, url: str, dest_dir: Path, ctx: DownloadContext) -> Path:
        settings = get_settings()
        deadline = time.monotonic() + settings.source_download_timeout_seconds
        part = dest_dir / "download.part"
        received = 0
        head = b""
        with self._client() as client:
            res = self._open(client, url, "GET")
            try:
                total = self._check_response(res)
                with part.open("wb") as fh:
                    for chunk in res.iter_bytes(CHUNK):
                        if ctx.is_cancelled():
                            raise CancelledError
                        if time.monotonic() > deadline:
                            raise SourceError("download_timeout", "O download demorou mais que o limite.")
                        received += len(chunk)
                        if received > _max_bytes():
                            raise SourceError(
                                "too_large", f"O arquivo passa de {settings.max_upload_size_mb} MB."
                            )
                        if len(head) < 64:
                            head += chunk[: 64 - len(head)]
                        fh.write(chunk)
                        ctx.on_progress(round(received * 100 / total, 1) if total else None)
            except BaseException:
                part.unlink(missing_ok=True)
                raise
            finally:
                res.close()
        container = sniff_container(head)
        if container is None:
            part.unlink(missing_ok=True)
            raise SourceError("not_a_video", "O conteúdo baixado não é um vídeo MP4, MOV, MKV ou WebM.")
        final = dest_dir / f"original.{container}"
        part.replace(final)
        return final


class YtDlpSourceAdapter:
    name = "ytdlp"

    def __init__(self, ydl_factory=None) -> None:  # noqa: ANN001
        self._factory = ydl_factory

    def can_handle(self, url: str) -> bool:
        return host_matches(url, get_settings().source_ytdlp_allowed_domains)

    def _ydl(self, opts: dict):  # noqa: ANN202
        settings = get_settings()
        if not settings.source_ytdlp_enabled:
            raise SourceError(
                "link_download_disabled",
                "Baixar vídeos por link de plataforma está desligado. Envie o arquivo do vídeo "
                "ou ative SOURCE_YTDLP_ENABLED (só para conteúdo seu ou autorizado).",
                status_code=409,
            )
        if self._factory is not None:
            return self._factory(opts)
        try:
            import yt_dlp  # noqa: PLC0415
        except ImportError as exc:
            raise SourceError(
                "ytdlp_missing", "yt-dlp não está instalado. Rode: uv sync --extra links", status_code=500
            ) from exc
        return yt_dlp.YoutubeDL(opts)

    def _base_opts(self) -> dict:
        settings = get_settings()
        return {
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "socket_timeout": 30,
            "max_filesize": _max_bytes(),
            # Sem cookies/sessão do navegador: nunca contornar login ou restrições.
            "cookiefile": None,
            "ffmpeg_location": None if settings.ffmpeg_binary == "ffmpeg" else settings.ffmpeg_binary,
        }

    def _check_info(self, info: dict) -> None:
        if info.get("_type") == "playlist":
            raise SourceError(
                "playlist_not_supported", "Envie o link de um único vídeo, não de uma playlist."
            )
        if info.get("is_live") or info.get("live_status") in ("is_live", "is_upcoming", "post_live"):
            raise SourceError("live_not_supported", "Lives em andamento ainda não são suportadas.")
        duration = info.get("duration")
        limit = get_settings().max_source_duration_minutes * 60
        if duration and duration > limit:
            raise SourceError("too_long", "O vídeo passa do limite de duração configurado.")

    def inspect(self, url: str) -> SourceInspection:
        with self._ydl(self._base_opts()) as ydl:
            try:
                info = ydl.extract_info(url, download=False)
            except Exception as exc:  # erros do yt-dlp variam por site
                raise SourceError(
                    "source_unavailable", "A plataforma não permitiu acessar este vídeo."
                ) from exc
        self._check_info(info or {})
        channel = (info or {}).get("channel") or (info or {}).get("uploader")
        return SourceInspection(
            self.name,
            True,
            title=(info or {}).get("title"),
            duration_seconds=(info or {}).get("duration"),
            notes=[f"canal: {channel}"] if channel else [],
        )

    def download(self, url: str, dest_dir: Path, ctx: DownloadContext) -> Path:
        def hook(d: dict) -> None:
            if ctx.is_cancelled():
                raise CancelledError
            if d.get("status") == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate")
                done = d.get("downloaded_bytes")
                ctx.on_progress(round(done * 100 / total, 1) if total and done else None)

        opts = {
            **self._base_opts(),
            "format": "bv*[height<=1080]+ba/b[height<=1080]/b",
            "merge_output_format": "mp4",
            "outtmpl": str(dest_dir / "original.%(ext)s"),
            "progress_hooks": [hook],
        }
        with self._ydl(opts) as ydl:
            try:
                info = ydl.extract_info(url, download=False)
                self._check_info(info or {})
                ydl.download([url])
            except (CancelledError, SourceError):
                raise
            except Exception as exc:
                raise SourceError(
                    "download_failed", "Não foi possível baixar o vídeo desta plataforma."
                ) from exc
        files = sorted(p for p in dest_dir.glob("original.*") if p.suffix.lower() in ALLOWED_EXTENSIONS)
        if not files:
            raise SourceError("download_failed", "O download terminou sem gerar um arquivo de vídeo.")
        return files[0]


def default_adapters() -> list[MediaSourceAdapter]:
    return [YtDlpSourceAdapter(), DirectMediaSourceAdapter()]


# Substituível nos testes.
adapters_factory: Callable[[], list[MediaSourceAdapter]] = default_adapters


def pick_adapter(url: str) -> MediaSourceAdapter:
    settings = get_settings()
    for adapter in adapters_factory():
        if not adapter.can_handle(url):
            continue
        if adapter.name == "direct" and not settings.source_direct_url_enabled:
            raise SourceError(
                "direct_url_disabled", "Links diretos de arquivo estão desligados.", status_code=409
            )
        return adapter
    raise SourceError(
        "unsupported_source",
        "Este link não é suportado. Envie o arquivo do vídeo, ou use um link direto para um arquivo "
        "MP4/MOV/MKV/WebM.",
    )
