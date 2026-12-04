"""Render de um corte com FFmpeg (spec §6 Etapas 9–10 e §9).

Enquadramentos:
* ``blur`` (padrão) — vídeo inteiro na frente, fundo ampliado/desfocado/escurecido preenchendo a tela.
* ``crop`` — corte central preenchendo a tela (bom quando o assunto já está no centro).
* ``fit``  — vídeo inteiro com faixas pretas.

Saída: MP4 H.264 (yuv420p) + AAC 48 kHz, ``+faststart`` (começa a tocar antes de baixar tudo),
volume normalizado para redes sociais (EBU R128, -14 LUFS) quando pedido.

O FFmpeg roda com ``cwd`` na pasta do corte e caminhos relativos para o filtro de legenda —
evita o escape de ``C:\\`` dentro do filtergraph no Windows.
"""

from __future__ import annotations

import subprocess  # noqa: S404 - lista de argumentos, sem shell
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from app.core.config import get_settings
from app.media.errors import CancelledError, SourceError
from app.media.probe import ffprobe

FRAMINGS = ("blur", "crop", "fit")
FRAMING_LABELS = {"blur": "Fundo desfocado", "crop": "Corte central", "fit": "Vídeo inteiro (faixas)"}
ASPECTS = ("9:16", "1:1", "16:9")


def output_size(aspect: str) -> tuple[int, int]:
    s = get_settings()
    w, h = s.video_output_width, s.video_output_height  # 9:16 base (1080x1920)
    if aspect == "1:1":
        return w, w
    if aspect == "16:9":
        return h, w
    return w, h


def _even(v: float) -> int:
    return max(2, int(v) // 2 * 2)


def build_filtergraph(
    framing: str, width: int, height: int, fps: int, subtitles: str | None, fonts: str | None
) -> str:
    if framing == "crop":
        base = (
            f"[0:v]scale=w={width}:h={height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},setsar=1,fps={fps}[base]"
        )
    elif framing == "fit":
        base = (
            f"[0:v]scale=w={width}:h={height}:force_original_aspect_ratio=decrease:force_divisible_by=2,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,fps={fps}[base]"
        )
    else:
        # Desfoque em 1/4 da resolução: mesmo visual, bem mais rápido na CPU.
        bw, bh = _even(width / 4), _even(height / 4)
        base = (
            "[0:v]split=2[bgsrc][fgsrc];"
            f"[bgsrc]scale=w={bw}:h={bh}:force_original_aspect_ratio=increase,crop={bw}:{bh},"
            f"gblur=sigma=8,scale={width}:{height},eq=brightness=-0.12:saturation=0.9[bg];"
            f"[fgsrc]scale=w={width}:h={height}:force_original_aspect_ratio=decrease:force_divisible_by=2[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1,fps={fps}[base]"
        )
    if subtitles:
        font_opt = f":fontsdir={fonts}" if fonts else ""
        return f"{base};[base]subtitles=f={subtitles}{font_opt}[v]"
    return f"{base};[base]null[v]"


@dataclass(slots=True)
class RenderRequest:
    source: Path
    out_dir: Path
    start: float
    duration: float
    framing: str
    aspect: str
    normalize_audio: bool
    has_audio: bool
    subtitles_name: str | None  # arquivo .ass dentro de out_dir
    fonts_rel: str | None  # pasta de fontes relativa a out_dir
    # Capa (Fase C-3): imagem dentro de out_dir mostrada parada antes do corte, com silêncio
    intro_image: str | None = None
    intro_seconds: float = 0.0

    @property
    def total_duration(self) -> float:
        return self.duration + (self.intro_seconds if self.intro_image else 0.0)


def build_command(req: RenderRequest, output_name: str) -> list[str]:
    s = get_settings()
    width, height = output_size(req.aspect)
    fps = s.video_output_fps
    graph = build_filtergraph(req.framing, width, height, fps, req.subtitles_name, req.fonts_rel)
    intro = bool(req.intro_image and req.intro_seconds > 0)
    loudnorm = "loudnorm=I=-14:TP=-1.5:LRA=11"
    extra_inputs: list[str] = []
    if intro:
        # entrada 1: a capa parada; entrada 2: silêncio do mesmo tamanho (quando há áudio)
        secs = f"{req.intro_seconds:.3f}"
        extra_inputs += ["-loop", "1", "-t", secs, "-i", str(req.intro_image)]
        graph = graph.replace("[v]", "[main]", 1) if graph.endswith("[v]") else graph
        graph += (
            f";[1:v]scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},"
            f"setsar=1,fps={fps},format=yuv420p[cover];[main]format=yuv420p[mainv]"
        )
        if req.has_audio:
            extra_inputs += ["-f", "lavfi", "-t", secs, "-i", "anullsrc=r=48000:cl=stereo"]
            norm = f"{loudnorm}," if req.normalize_audio else ""
            graph += (
                f";[0:a:0]{norm}aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo[maina]"
                ";[2:a]aformat=sample_fmts=fltp:channel_layouts=stereo[covera]"
                ";[cover][covera][mainv][maina]concat=n=2:v=1:a=1[v][a]"
            )
        else:
            graph += ";[cover][mainv]concat=n=2:v=1:a=0[v]"
    args = [
        s.ffmpeg_binary,
        "-hide_banner",
        "-nostdin",
        "-y",
        "-loglevel",
        "error",
        "-progress",
        "pipe:1",
        "-nostats",
        "-ss",
        f"{req.start:.3f}",
        "-t",
        f"{req.duration:.3f}",
        "-i",
        str(req.source),
        *extra_inputs,
        "-filter_complex",
        graph,
        "-map",
        "[v]",
        "-c:v",
        "libx264",
        "-preset",
        s.video_output_preset,
        "-crf",
        str(s.video_output_crf),
        "-pix_fmt",
        "yuv420p",
        "-r",
        str(s.video_output_fps),
    ]
    if s.video_render_threads:
        args += ["-threads", str(s.video_render_threads)]
    if req.has_audio and intro:
        args += ["-map", "[a]", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2"]
    elif req.has_audio:
        args += ["-map", "0:a:0?", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2"]
        if req.normalize_audio:
            args += ["-af", loudnorm]
    else:
        args += ["-an"]
    args += ["-movflags", "+faststart", output_name]
    return args


def run_render(
    req: RenderRequest,
    *,
    output_name: str = "clip.mp4",
    on_progress: Callable[[float], None] = lambda _p: None,
    is_cancelled: Callable[[], bool] = lambda: False,
) -> Path:
    """Renderiza em arquivo temporário, valida e só então troca pelo definitivo."""
    s = get_settings()
    tmp_name = "render.tmp.mp4"
    tmp = req.out_dir / tmp_name
    final = req.out_dir / output_name
    args = build_command(req, tmp_name)
    deadline = time.monotonic() + s.video_render_timeout_seconds
    with tempfile.TemporaryFile() as err:
        try:
            proc = subprocess.Popen(  # noqa: S603
                args, cwd=req.out_dir, stdout=subprocess.PIPE, stderr=err, text=True, encoding="utf-8"
            )
        except FileNotFoundError as exc:
            raise SourceError(
                "ffmpeg_missing", "FFmpeg não está instalado no servidor.", status_code=500
            ) from exc
        try:
            assert proc.stdout is not None
            for line in proc.stdout:
                if is_cancelled():
                    raise CancelledError
                if time.monotonic() > deadline:
                    raise SourceError("render_timeout", "O render demorou mais que o limite configurado.")
                key, _, value = line.strip().partition("=")
                if key in ("out_time_us", "out_time_ms") and value.isdigit():
                    done = int(value) / 1_000_000
                    on_progress(min(99.0, round(done * 100 / max(req.total_duration, 0.001), 1)))
            proc.wait(timeout=60)
        except BaseException:
            proc.kill()
            proc.wait()
            tmp.unlink(missing_ok=True)
            raise
        if proc.returncode != 0:
            err.seek(0)
            detail = err.read().decode("utf-8", errors="replace")[-400:]
            tmp.unlink(missing_ok=True)
            raise SourceError("render_failed", f"O FFmpeg não conseguiu gerar o corte. {detail}".strip())

    # Validação antes de marcar como concluído (spec Etapa 10).
    info = ffprobe(tmp)
    width, height = output_size(req.aspect)
    if (info.width, info.height) != (width, height) or not info.duration_seconds:
        tmp.unlink(missing_ok=True)
        raise SourceError("render_invalid", "O arquivo gerado não passou na verificação.")
    if abs(info.duration_seconds - req.total_duration) > 1.0:
        tmp.unlink(missing_ok=True)
        raise SourceError("render_invalid", "A duração do corte gerado não confere.")
    tmp.replace(final)
    return final
