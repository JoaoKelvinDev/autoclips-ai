"""Render do Studio: storyboard → MP4 vertical com narração e legenda (tudo local e gratuito).

Para cada cena:
1. Piper gera o WAV da narração (``tts.synthesize``); a duração real do áudio define a da cena.
2. Os tempos de cada palavra são estimados (``tts.word_timings``) e viram legenda ASS
   (mesmo gerador dos cortes, posição mais baixa para não cobrir o personagem).
3. O compositor (``app.studio_art.compose``) desenha os quadros, que vão como RGB bruto pelo stdin
   do FFmpeg; o FFmpeg aplica a legenda, junta o áudio e grava ``scene_NNN.mp4``.

No fim, os segmentos são concatenados (vídeo copiado, áudio reencodado e normalizado a -14 LUFS).
Cada segmento guarda uma "impressão digital" do que o gerou: re-renderizar depois de editar uma cena
só refaz aquela cena.

O FFmpeg roda com ``cwd`` na pasta de trabalho e caminhos relativos (evita o escape de ``C:\\`` no
filtro de legenda no Windows).
"""

from __future__ import annotations

import hashlib
import json
import logging
import shutil
import subprocess  # noqa: S404 - lista de argumentos, sem shell
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from app.core.config import get_settings
from app.media.errors import CancelledError
from app.media.probe import ffprobe
from app.media.subtitles import build_ass
from app.services.studio import tts
from app.studio_art import sound
from app.studio_art.compose import FONTS_DIR, SceneRenderer, SceneSpec, preview_png

log = logging.getLogger(__name__)

CAPTION_MARGIN_RATIO = 0.17  # legenda mais baixa que nos cortes (personagem apoiado em 0,68 da altura)
TAIL_SECONDS = 0.45  # respiro depois da fala antes da próxima cena
MIN_SCENE_SECONDS = 1.5
RENDER_VERSION = 2  # mude para invalidar segmentos antigos quando o visual mudar


class StudioRenderError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(slots=True)
class PreparedScene:
    index: int
    scene: dict
    duration: float
    words: list[dict]
    audio: Path | None
    fingerprint: str

    @property
    def stem(self) -> str:
        return f"scene_{self.index:03d}"


# --- preparação (narração + tempos) -----------------------------------------------------------------


def _fingerprint(
    scene: dict, *, sources: list[str], caption_style: str, size: tuple[int, int], fps: int
) -> str:
    s = get_settings()
    payload = {
        "v": RENDER_VERSION,
        "scene": {
            k: scene.get(k)
            for k in (
                "layout",
                "narration_text",
                "on_screen_text",
                "transition",
                "asset_requirements",
                "theme",
            )
        },
        "duration": scene.get("duration_seconds") if scene.get("layout") == "sources_end" else None,
        "sources": sources if scene.get("layout") == "sources_end" else [],
        "caption": caption_style,
        "voice": [scene.get("voice") or s.piper_voice, scene.get("speed") or s.piper_length_scale],
        "size": [*size, fps],
    }
    return hashlib.sha1(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()  # noqa: S324


def prepare_scene(
    scene: dict,
    index: int,
    work_dir: Path,
    *,
    sources: list[str],
    caption_style: str,
    size: tuple[int, int],
    fps: int,
) -> PreparedScene:
    """Gera (ou reaproveita) a narração da cena e calcula duração e tempos das palavras."""
    fp = _fingerprint(scene, sources=sources, caption_style=caption_style, size=size, fps=fps)
    text = " ".join((scene.get("narration_text") or "").split())
    stem = f"scene_{index:03d}"
    if not text:
        duration = max(MIN_SCENE_SECONDS, float(scene.get("duration_seconds") or 3.0))
        return PreparedScene(index, scene, _snap(duration, fps), [], None, fp)
    audio = work_dir / f"{stem}.wav"
    meta = _read_meta(work_dir / f"{stem}.json")
    if audio.exists() and meta.get("fingerprint") == fp:
        audio_seconds = tts.wav_duration(audio)
    else:
        try:
            audio_seconds = tts.synthesize(
                text, audio, voice=scene.get("voice"), length_scale=scene.get("speed")
            ).duration
        except tts.TTSError as exc:
            raise StudioRenderError("tts_failed", f"Cena {index + 1}: {exc}") from exc
    duration = _snap(max(MIN_SCENE_SECONDS, audio_seconds + TAIL_SECONDS), fps)
    return PreparedScene(index, scene, duration, tts.timings_for(text, audio, audio_seconds), audio, fp)


def _snap(seconds: float, fps: int) -> float:
    return max(1, round(seconds * fps)) / fps


def _read_meta(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _ensure_fonts(work_dir: Path) -> None:
    dest = work_dir / "fonts"
    dest.mkdir(parents=True, exist_ok=True)
    for font in FONTS_DIR.glob("*.ttf"):
        target = dest / font.name
        if not target.exists():
            shutil.copy2(font, target)


# --- FFmpeg -----------------------------------------------------------------------------------------


def build_scene_command(
    prep: PreparedScene, *, size: tuple[int, int], fps: int, subtitles: str | None, output: str
) -> list[str]:
    s = get_settings()
    width, height = size
    args = [
        s.ffmpeg_binary,
        "-hide_banner",
        "-y",
        "-loglevel",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{width}x{height}",
        "-r",
        str(fps),
        "-i",
        "pipe:0",
    ]
    if prep.audio is not None:
        args += ["-i", prep.audio.name]
    else:
        args += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
    video = f"[0:v]subtitles=f={subtitles}:fontsdir=fonts[v]" if subtitles else "[0:v]null[v]"
    graph = f"{video};[1:a]aresample=48000,apad[a]"
    args += [
        "-filter_complex",
        graph,
        "-map",
        "[v]",
        "-map",
        "[a]",
        "-t",
        f"{prep.duration:.3f}",
        "-c:v",
        "libx264",
        "-preset",
        s.video_output_preset,
        "-crf",
        str(s.video_output_crf),
        "-pix_fmt",
        "yuv420p",
        "-r",
        str(fps),
    ]
    if s.video_render_threads:
        args += ["-threads", str(s.video_render_threads)]
    args += ["-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2", output]
    return args


MUSIC_VOLUMES = {"low": 0.22, "medium": 0.35, "high": 0.5}
LOUDNORM = "loudnorm=I=-14:TP=-1.5:LRA=11"


@dataclass(slots=True)
class AudioMix:
    """Trilha e efeitos misturados na junção final (não mexem no cache das cenas)."""

    music: str | None = None  # caminho da trilha (relativo à pasta de trabalho ou absoluto)
    music_loop: bool = False  # arquivo do usuário: repete até o fim do vídeo
    music_volume: float = MUSIC_VOLUMES["low"]
    sfx: str | None = None  # caminho da faixa de efeitos
    duration: float = 0.0


def build_audio_graph(mix: AudioMix) -> str:
    """Narração + trilha abaixando durante a fala (sidechain) + efeitos, normalizado a -14 LUFS."""
    parts = ["[0:a]aresample=48000,aformat=channel_layouts=stereo"]
    labels = ["[voice]"]
    idx = 1
    if mix.music:
        parts[0] += ",asplit=2[voice][key]"
        fade = ""
        if mix.music_loop and mix.duration > 3:
            fade = f",afade=t=in:d=1,afade=t=out:st={mix.duration - 2:.3f}:d=2"
        parts.append(
            f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,volume={mix.music_volume}{fade}[mus]"
        )
        parts.append("[mus][key]sidechaincompress=threshold=0.02:ratio=8:attack=20:release=450[duck]")
        labels.append("[duck]")
        idx += 1
    else:
        parts[0] += "[voice]"
    if mix.sfx:
        parts.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.8[fx]")
        labels.append("[fx]")
    if len(labels) == 1:
        parts.append(f"[voice]{LOUDNORM}[a]")
    else:
        parts.append(f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0:duration=first,{LOUDNORM}[a]")
    return ";".join(parts)


def build_concat_command(list_name: str, output: str, mix: AudioMix | None = None) -> list[str]:
    s = get_settings()
    mix = mix or AudioMix()
    args = [
        s.ffmpeg_binary,
        "-hide_banner",
        "-nostdin",
        "-y",
        "-loglevel",
        "error",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        list_name,
    ]
    if mix.music:
        if mix.music_loop:
            args += ["-stream_loop", "-1"]
        args += ["-i", mix.music]
    if mix.sfx:
        args += ["-i", mix.sfx]
    return args + [
        "-filter_complex",
        build_audio_graph(mix),
        "-map",
        "0:v",
        "-map",
        "[a]",
        "-c:v",
        "copy",
        "-c:a",
        "aac",
        "-b:a",
        "160k",
        "-ar",
        "48000",
        "-ac",
        "2",
        "-movflags",
        "+faststart",
        output,
    ]


def _err_tail(err) -> str:  # noqa: ANN001
    err.seek(0)
    return err.read().decode("utf-8", errors="replace")[-400:].strip()


def render_scene(
    prep: PreparedScene,
    work_dir: Path,
    *,
    sources: list[str],
    caption_style: str,
    size: tuple[int, int],
    fps: int,
    on_frames: Callable[[int], None] = lambda _n: None,
    is_cancelled: Callable[[], bool] = lambda: False,
) -> Path:
    """Renderiza (ou reaproveita) ``scene_NNN.mp4``. ``on_frames`` recebe quantos quadros já saíram."""
    output = work_dir / f"{prep.stem}.mp4"
    meta_path = work_dir / f"{prep.stem}.json"
    total_frames = round(prep.duration * fps)
    if output.exists() and _read_meta(meta_path).get("fingerprint") == prep.fingerprint:
        on_frames(total_frames)
        return output

    _ensure_fonts(work_dir)
    width, height = size
    subtitles = None
    if prep.words and caption_style != "none":
        ass = build_ass(
            prep.words,
            clip_duration=prep.duration,
            style=caption_style,
            width=width,
            height=height,
            margin_v_ratio=CAPTION_MARGIN_RATIO,
        )
        if ass:
            subtitles = f"{prep.stem}.ass"
            (work_dir / subtitles).write_text(ass, encoding="utf-8")

    spec = SceneSpec.from_scene(
        prep.scene, duration=prep.duration, words=prep.words, sources=sources, index=prep.index
    )
    renderer = SceneRenderer(spec, width, height)
    tmp_name = f"{prep.stem}.tmp.mp4"
    args = build_scene_command(prep, size=size, fps=fps, subtitles=subtitles, output=tmp_name)
    deadline = time.monotonic() + get_settings().video_render_timeout_seconds
    with tempfile.TemporaryFile() as err:
        try:
            proc = subprocess.Popen(  # noqa: S603
                args, cwd=work_dir, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=err
            )
        except FileNotFoundError as exc:
            raise StudioRenderError("ffmpeg_missing", "FFmpeg não está instalado no servidor.") from exc
        assert proc.stdin is not None
        try:
            for k in range(total_frames):
                if is_cancelled():
                    raise CancelledError
                if time.monotonic() > deadline:
                    raise StudioRenderError(
                        "render_timeout", "O render demorou mais que o limite configurado."
                    )
                proc.stdin.write(renderer.frame(k / fps).tobytes())
                if k % fps == 0:
                    on_frames(k)
            proc.stdin.close()
            proc.wait(timeout=120)
        except OSError:  # FFmpeg fechou o stdin (no Windows pode vir como EINVAL)
            proc.wait(timeout=30)
        except BaseException:
            proc.kill()
            proc.wait()
            (work_dir / tmp_name).unlink(missing_ok=True)
            raise
        if proc.returncode != 0:
            (work_dir / tmp_name).unlink(missing_ok=True)
            raise StudioRenderError(
                "render_failed", f"Cena {prep.index + 1}: o FFmpeg falhou. {_err_tail(err)}".strip()
            )
    (work_dir / tmp_name).replace(output)
    meta_path.write_text(
        json.dumps({"fingerprint": prep.fingerprint, "duration": prep.duration}, ensure_ascii=False),
        encoding="utf-8",
    )
    on_frames(total_frames)
    return output


def concat_segments(
    segments: list[Path], work_dir: Path, output_name: str = "video.mp4", mix: AudioMix | None = None
) -> Path:
    list_path = work_dir / "segments.txt"
    list_path.write_text("".join(f"file '{p.name}'\n" for p in segments), encoding="utf-8")
    tmp_name = "video.tmp.mp4"
    with tempfile.TemporaryFile() as err:
        try:
            proc = subprocess.run(  # noqa: S603
                build_concat_command(list_path.name, tmp_name, mix),
                cwd=work_dir,
                stdout=subprocess.DEVNULL,
                stderr=err,
                timeout=get_settings().video_render_timeout_seconds,
                check=False,
            )
        except FileNotFoundError as exc:
            raise StudioRenderError("ffmpeg_missing", "FFmpeg não está instalado no servidor.") from exc
        if proc.returncode != 0:
            (work_dir / tmp_name).unlink(missing_ok=True)
            raise StudioRenderError("concat_failed", f"Falha ao juntar as cenas. {_err_tail(err)}".strip())
    final = work_dir / output_name
    (work_dir / tmp_name).replace(final)
    return final


# --- API do módulo -------------------------------------------------------------------------------------


@dataclass(slots=True)
class RenderResult:
    path: Path
    duration: float
    width: int
    height: int
    scene_durations: list[float]


def render_video(
    scenes: list[dict],
    work_dir: Path,
    *,
    sources: list[str] | None = None,
    caption_style: str = "bold",
    size: tuple[int, int] | None = None,
    fps: int | None = None,
    on_progress: Callable[[float, str], None] = lambda _p, _m: None,
    is_cancelled: Callable[[], bool] = lambda: False,
    music: str | None = None,
    music_volume: str = "low",
    sfx: bool = False,
) -> RenderResult:
    """Renderiza o vídeo completo em ``work_dir/video.mp4``.

    ``music``: ``None``/``"none"``, um preset de ``sound.MUSIC_PRESETS`` ou o caminho de um arquivo
    do usuário. ``sfx``: efeitos “pop”/“whoosh” nas entradas.

    Progresso: 0–10 % narração, 10–95 % cenas (por quadros), 95–100 % junção e verificação.
    """
    if not scenes:
        raise StudioRenderError("no_scenes", "O storyboard não tem cenas.")
    s = get_settings()
    size = size or (s.video_output_width, s.video_output_height)
    fps = fps or s.video_output_fps
    sources = sources or []
    work_dir.mkdir(parents=True, exist_ok=True)

    prepared: list[PreparedScene] = []
    for i, scene in enumerate(scenes):
        if is_cancelled():
            raise CancelledError
        on_progress(round(10 * i / len(scenes), 1), f"Narração da cena {i + 1} de {len(scenes)}")
        prepared.append(
            prepare_scene(
                scene, i, work_dir, sources=sources, caption_style=caption_style, size=size, fps=fps
            )
        )
    tts.unload()  # libera a memória da voz antes do trabalho pesado

    total_frames = sum(round(p.duration * fps) for p in prepared)
    done_before = 0
    segments: list[Path] = []
    for p in prepared:

        def frames(n: int, base: int = done_before, idx: int = p.index) -> None:
            pct = 10 + 85 * (base + n) / max(1, total_frames)
            on_progress(round(min(95.0, pct), 1), f"Cena {idx + 1} de {len(prepared)}")

        segments.append(
            render_scene(
                p,
                work_dir,
                sources=sources,
                caption_style=caption_style,
                size=size,
                fps=fps,
                on_frames=frames,
                is_cancelled=is_cancelled,
            )
        )
        done_before += round(p.duration * fps)

    if is_cancelled():
        raise CancelledError
    on_progress(96.0, "Juntando as cenas e mixando o som")
    final = concat_segments(
        segments, work_dir, mix=_prepare_mix(prepared, work_dir, music, music_volume, sfx)
    )

    expected = sum(p.duration for p in prepared)
    info = ffprobe(final)
    if (info.width, info.height) != size or not info.duration_seconds:
        final.unlink(missing_ok=True)
        raise StudioRenderError("render_invalid", "O vídeo gerado não passou na verificação.")
    if abs(info.duration_seconds - expected) > 1.0:
        final.unlink(missing_ok=True)
        raise StudioRenderError("render_invalid", "A duração do vídeo gerado não confere com as cenas.")
    _cleanup_stale(work_dir, len(prepared))
    on_progress(100.0, "Pronto")
    return RenderResult(final, info.duration_seconds, size[0], size[1], [p.duration for p in prepared])


def sfx_events(prepared: list[PreparedScene]) -> list[tuple[float, str]]:
    """Efeitos nas entradas: whoosh nas cenas que deslizam, pop nas demais e no segundo elemento."""
    events: list[tuple[float, str]] = []
    t = 0.0
    for p in prepared:
        layout = p.scene.get("layout")
        events.append((t, "whoosh") if p.scene.get("transition") == "slide" else (t + 0.02, "pop"))
        if layout in ("title_card", "character_prop", "big_text"):
            events.append((t + 0.25, "pop"))
        events += _story_sfx(p, t)
        t += p.duration
    return events


def _story_sfx(p: PreparedScene, t: float) -> list[tuple[float, str]]:
    """Modo história: sons pedidos na cena (``sfx:heartbeat`` etc.), vibração do celular e trovões."""
    assets = [str(a) for a in p.scene.get("asset_requirements") or []]
    wanted = {a.split(":", 1)[1] for a in assets if a.startswith("sfx:")}
    out: list[tuple[float, str]] = []
    if p.scene.get("layout") == "phone_message":
        wanted.add("buzz")
    if "buzz" in wanted:
        out.append((t + 0.02, "buzz"))
    if "stinger" in wanted:
        out.append((t + 0.05, "stinger"))
    if "heartbeat" in wanted:
        k = 0.0
        while k < p.duration - 0.4:
            out.append((t + k, "heartbeat"))
            k += sound.HEARTBEAT_EVERY
    location = next((a.split(":", 1)[1] for a in assets if a.startswith("location:")), p.scene.get("theme"))
    if location == "city/home_night":  # trovão logo depois de cada relâmpago
        k = sound.LIGHTNING_FIRST
        while k < p.duration:
            out.append((t + k + 0.35, "thunder"))
            k += sound.LIGHTNING_EVERY
    return out


def _prepare_mix(
    prepared: list[PreparedScene], work_dir: Path, music: str | None, volume: str, sfx: bool
) -> AudioMix:
    duration = sum(p.duration for p in prepared)
    mix = AudioMix(duration=duration, music_volume=MUSIC_VOLUMES.get(volume, MUSIC_VOLUMES["low"]))
    if music and music != "none":
        if music in sound.MUSIC_PRESETS:
            mix.music = sound.write_wav(sound.music_track(music, duration + 0.5), work_dir / "music.wav").name
        else:
            path = Path(music)
            if not path.is_file():
                raise StudioRenderError("music_missing", "O arquivo da trilha não foi encontrado.")
            mix.music, mix.music_loop = str(path), True
    else:
        (work_dir / "music.wav").unlink(missing_ok=True)
    if sfx:
        mix.sfx = sound.write_wav(
            sound.sfx_track(sfx_events(prepared), duration + 0.5), work_dir / "sfx.wav"
        ).name
    return mix


def _cleanup_stale(work_dir: Path, count: int) -> None:
    """Remove segmentos de cenas que não existem mais (storyboard encurtado)."""
    for path in work_dir.glob("scene_*.*"):
        try:
            idx = int(path.name[6:9])
        except ValueError:
            continue
        if idx >= count:
            path.unlink(missing_ok=True)


def scene_preview(
    scene: dict,
    index: int,
    dest: Path,
    *,
    sources: list[str] | None = None,
    size: tuple[int, int] | None = None,
) -> Path:
    """PNG de uma cena sem narração real (tempos estimados pelo número de palavras)."""
    from app.services.studio.catalog import WORDS_PER_SECOND  # noqa: PLC0415

    s = get_settings()
    width, height = size or (s.video_output_width, s.video_output_height)
    text = scene.get("narration_text") or ""
    duration = float(scene.get("duration_seconds") or max(2.0, len(text.split()) / WORDS_PER_SECOND))
    spec = SceneSpec.from_scene(
        scene,
        duration=duration,
        words=tts.word_timings(text, duration),
        sources=sources or [],
        index=index,
    )
    return preview_png(spec, dest, width=width, height=height)
