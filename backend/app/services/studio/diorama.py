"""Studio 3D (maquete low-poly): roteiro → narração → filme 3D → MP4. Tudo local, sem API paga de vídeo.

O roteiro é um dicionário simples (escrito pela pessoa ou pela IA). Em ``narration``, a barra ``|`` marca a
deixa: o instante em que a próxima palavra é falada (entra o ganho, a linha do título, o desconto...).
"""

from __future__ import annotations

import re
import subprocess  # noqa: S404 - lista de argumentos, sem shell
import tempfile
import time
import wave
from collections.abc import Callable
from pathlib import Path

import numpy as np

from app.core.config import get_settings
from app.core.errors import AppError
from app.media.errors import CancelledError
from app.media.probe import ffprobe
from app.media.subtitles import build_ass
from app.services.studio import render as sr
from app.services.studio import tts
from app.studio_art import sound
from app.studio_art.diorama import hud
from app.studio_art.diorama.film import Beat, Film
from app.studio_art.diorama.kinds import KINDS
from app.studio_art.diorama.mesh import HATS, SKINS

MAX_PLOTS = 6
MAX_SCENES = 14
SCENE_TYPES = ("gancho", "pedaco", "momento", "total", "pergunta")
PLACES = ("porteira", "estrada", "campo")
CAPTION_MARGIN = 0.245  # legenda logo acima do placar
GAP = 0.22  # respiro entre as cenas
DEFAULT_VOICE, DEFAULT_SPEED = "edge-antonio", 0.9
DEFAULT_LOOK = {"shirt": "#2F6FD0", "pants": "#3B4A63", "skin": "media", "hat": "palha", "hair": "#3A2417"}
_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


# --------------------------------------------------------------------------- roteiro
def _bad(message: str) -> AppError:
    return AppError("invalid_diorama", message, 422)


def _text(value: object, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit].strip()


def _value(value: object) -> float:
    try:
        number = float(value or 0)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise _bad("O valor da cena precisa ser um número.") from exc
    if not abs(number) <= 999_999_999:  # também barra NaN
        raise _bad("Valor alto demais para o placar.")
    return number


def _look(raw: object) -> dict:
    raw = raw if isinstance(raw, dict) else {}
    out = dict(DEFAULT_LOOK)
    for key in ("shirt", "pants", "hair"):
        if _COLOR.match(str(raw.get(key) or "")):
            out[key] = raw[key]
    if raw.get("skin") in SKINS:
        out["skin"] = raw["skin"]
    if raw.get("hat") in HATS:
        out["hat"] = raw["hat"]
    return out


def _lines(raw: object) -> list[dict]:
    out = []
    for item in raw if isinstance(raw, list) else []:
        item = item if isinstance(item, dict) else {"text": item}
        text = _text(item.get("text"), 32)
        if text:
            color = item.get("color") if item.get("color") in hud.TEXT_COLORS else "branco"
            out.append({"text": text.upper(), "color": color, "big": bool(item.get("big"))})
    return out[:4]


def normalize(raw: dict) -> dict:
    """Valida e completa o roteiro; levanta ``AppError`` com mensagem para a pessoa."""
    scenes = []
    for i, s in enumerate(raw.get("scenes") or [], start=1):
        kind = s.get("type")
        if kind not in SCENE_TYPES:
            raise _bad(f"Cena {i}: tipo desconhecido.")
        narration = _text(s.get("narration"), 600)
        if not narration.replace("|", "").strip():
            raise _bad(f"Cena {i}: escreva a narração.")
        scene: dict = {"type": kind, "narration": narration}
        if kind in ("gancho", "momento"):
            scene["lines"] = _lines(s.get("lines"))
        if kind in ("pedaco", "momento"):
            scene["value"] = _value(s.get("value"))
        if kind == "pedaco":
            if s.get("kind") not in KINDS:
                raise _bad(f"Cena {i}: escolha o que nasce no pedaço.")
            scene["kind"] = s["kind"]
            scene["name"] = _text(s.get("name"), 26) or KINDS[s["kind"]][0].split(" (")[0]
            scene["detail"] = _text(s.get("detail"), 46)
        elif kind == "momento":
            place = s.get("place")
            scene["place"] = place if place in PLACES or isinstance(place, int) else "porteira"
            if s.get("friend"):
                scene["friend"] = _look(s["friend"])
        elif kind == "total":
            scene["tag"] = _text(s.get("tag"), 30)
            scene["chips"] = [c for c in (_text(x, 18) for x in s.get("chips") or []) if c][:4]
        elif kind == "pergunta":
            scene["text"] = _text(s.get("text"), 32).upper() or "O QUE VOCÊ FARIA?"
        scenes.append(scene)
    if not scenes:
        raise _bad("O roteiro não tem cenas.")
    if len(scenes) > MAX_SCENES:
        raise _bad(f"No máximo {MAX_SCENES} cenas.")
    if sum(s["type"] == "pedaco" for s in scenes) > MAX_PLOTS:
        raise _bad(f"No máximo {MAX_PLOTS} pedaços de terreno.")
    counter = raw.get("counter") or {}
    prefix = str(counter.get("prefix", "R$ "))[:4]
    return {
        "title": _text(raw.get("title"), 150),
        "protagonist": _look(raw.get("protagonist")),
        "counter": {
            "label": (_text(counter.get("label"), 26) or "FATURA POR MÊS").upper(),
            "prefix": prefix,
            "note": _text(counter.get("note"), 40),
        },
        "scenes": scenes,
        "seed": int(raw.get("seed") or 7),
    }


def split_cues(narration: str) -> tuple[str, list[int]]:
    """``"um real | mas divide"`` → (texto falado, índice da palavra de cada deixa)."""
    words: list[str] = []
    cues: list[int] = []
    for i, part in enumerate(narration.split("|")):
        if i:
            cues.append(len(words))
        words += part.split()
    return " ".join(words), [min(c, len(words) - 1) for c in cues]


# --------------------------------------------------------------------------- narração
def narrate(
    script: dict,
    work_dir: Path,
    *,
    voice: str,
    speed: float,
    on_step: Callable[[int, int], None] = lambda _i, _n: None,
    is_cancelled: Callable[[], bool] = lambda: False,
) -> tuple[list[Beat], list[dict], Path]:
    """Grava a fala de cada cena, junta num WAV e devolve as cenas com os tempos reais."""
    beats: list[Beat] = []
    words: list[dict] = []
    chunks: list[np.ndarray] = []
    rate, samples = 0, 0
    for i, scene in enumerate(script["scenes"]):
        if is_cancelled():
            raise CancelledError
        on_step(i, len(script["scenes"]))
        text, cues = split_cues(scene["narration"])
        part = work_dir / f"fala_{i:02d}.wav"
        try:
            tts.synthesize(text, part, voice=voice, length_scale=speed)
        except tts.TTSError as exc:
            raise sr.StudioRenderError("tts_failed", f"Cena {i + 1}: {exc}") from exc
        with wave.open(str(part), "rb") as wf:
            rate = wf.getframerate()
            audio = np.frombuffer(wf.readframes(wf.getnframes()), dtype="<i2")
        audio = _trim_tail(audio, rate)
        seconds, start = len(audio) / rate, samples / rate
        timed = tts.timings_for(text, part, seconds)
        words += [{**w, "start": w["start"] + start, "end": w["end"] + start} for w in timed]
        chunks += [audio, np.zeros(round(rate * GAP), dtype="<i2")]
        samples += len(chunks[-2]) + len(chunks[-1])
        cue_times = [start + timed[c]["start"] for c in cues] if timed else []
        beats.append(Beat(scene, start, samples / rate, cue_times))
        part.unlink(missing_ok=True)
        tts.words_path(part).unlink(missing_ok=True)
    tts.unload()
    tail = np.zeros(round(rate * 0.6), dtype="<i2")
    beats[-1].end += 0.6
    path = work_dir / "narracao.wav"
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(np.concatenate([*chunks, tail]).tobytes())
    return beats, words, path


def _trim_tail(audio: np.ndarray, rate: int) -> np.ndarray:
    """Tira o silêncio do fim (a voz neural deixa quase 1 s sobrando), para o ritmo não cair."""
    loud = np.flatnonzero(np.abs(audio.astype(np.int32)) > 250)
    return audio[: min(len(audio), loud[-1] + round(rate * 0.08))] if len(loud) else audio


# --------------------------------------------------------------------------- vídeo
def render(
    script: dict,
    work_dir: Path,
    *,
    voice: str = DEFAULT_VOICE,
    speed: float = DEFAULT_SPEED,
    caption_style: str = "dynamic",
    music: str | None = "upbeat",
    music_volume: str = "low",
    sfx: bool = True,
    size: tuple[int, int] | None = None,
    fps: int | None = None,
    on_progress: Callable[[float, str], None] = lambda _p, _m: None,
    is_cancelled: Callable[[], bool] = lambda: False,
) -> sr.RenderResult:
    """Gera ``work_dir/video.mp4``. Progresso: 0–15 % narração, 15–95 % quadros, 95–100 % som."""
    from app.studio_art.diorama.engine import DioramaRenderer, GraphicsError  # noqa: PLC0415

    script = normalize(script)
    s = get_settings()
    size = size or (s.video_output_width, s.video_output_height)
    fps = fps or s.video_output_fps
    work_dir.mkdir(parents=True, exist_ok=True)

    def step(i: int, n: int) -> None:
        on_progress(round(15 * i / n, 1), f"Narração da cena {i + 1} de {n}")

    beats, words, audio = narrate(
        script, work_dir, voice=voice, speed=speed, on_step=step, is_cancelled=is_cancelled
    )
    film = Film(script, beats, size)
    total = round(film.duration * fps)
    prep = sr.PreparedScene(0, {"layout": "diorama"}, total / fps, words, audio, "")

    subtitles = None
    ass = build_ass(
        words,
        clip_duration=prep.duration,
        style=caption_style,
        width=size[0],
        height=size[1],
        margin_v_ratio=CAPTION_MARGIN,
    )
    if ass:
        sr._ensure_fonts(work_dir)
        subtitles = "legenda.ass"
        (work_dir / subtitles).write_text(ass, encoding="utf-8")

    segment = work_dir / "maquete.mp4"
    args = sr.build_scene_command(prep, size=size, fps=fps, subtitles=subtitles, output=segment.name)
    deadline = time.monotonic() + s.video_render_timeout_seconds
    try:
        with DioramaRenderer(*size, film.stage.arrays()) as gpu, tempfile.TemporaryFile() as err:
            _encode(gpu, film, args, work_dir, err, total, fps, deadline, on_progress, is_cancelled)
    except GraphicsError as exc:
        raise sr.StudioRenderError(
            "no_gpu", "O estilo 3D precisa de uma placa de vídeo com OpenGL 3.3 neste computador."
        ) from exc
    except BaseException:
        segment.unlink(missing_ok=True)
        raise

    on_progress(96.0, "Mixando o som")
    mix = sr.AudioMix(duration=prep.duration, music_volume=sr.MUSIC_VOLUMES.get(music_volume, 0.22))
    if music and music != "none":
        if music in sound.MUSIC_PRESETS:
            track = sound.write_wav(sound.music_track(music, prep.duration + 0.5), work_dir / "music.wav")
            mix.music = track.name
        elif Path(music).is_file():
            mix.music, mix.music_loop = music, True
        else:
            raise sr.StudioRenderError("music_missing", "O arquivo da trilha não foi encontrado.")
    if sfx:
        mix.sfx = sound.write_wav(sound.sfx_track(film.sfx(), prep.duration + 0.5), work_dir / "sfx.wav").name
    final = sr.concat_segments([segment], work_dir, mix=mix)
    segment.unlink(missing_ok=True)
    info = ffprobe(final)
    if (info.width, info.height) != size or abs((info.duration_seconds or 0) - prep.duration) > 1:
        final.unlink(missing_ok=True)
        raise sr.StudioRenderError("render_invalid", "O vídeo gerado não passou na verificação.")
    on_progress(100.0, "Pronto")
    return sr.RenderResult(final, info.duration_seconds, *size, [b.end - b.start for b in beats])


def _encode(gpu, film, args, work_dir, err, total, fps, deadline, on_progress, is_cancelled) -> None:  # noqa: ANN001, PLR0913
    """Manda os quadros da placa de vídeo para o FFmpeg."""
    try:
        proc = subprocess.Popen(  # noqa: S603
            args, cwd=work_dir, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=err
        )
    except FileNotFoundError as exc:
        raise sr.StudioRenderError("ffmpeg_missing", "FFmpeg não está instalado no servidor.") from exc
    assert proc.stdin is not None
    try:
        for i in range(total):
            if i % 10 == 0:
                if is_cancelled():
                    raise CancelledError
                if time.monotonic() > deadline:
                    raise sr.StudioRenderError("render_timeout", "O render passou do limite de tempo.")
                on_progress(round(15 + 80 * i / total, 1), "Filmando a maquete 3D")
            t = i / fps
            proc.stdin.write(gpu.frame(t, film.camera(t), film.sprites(t)))
        proc.stdin.close()
        proc.wait(timeout=120)
    except OSError:  # o FFmpeg fechou a entrada: o erro dele está em ``err``
        proc.wait(timeout=30)
    except BaseException:
        proc.kill()
        proc.wait()
        raise
    if proc.returncode != 0:
        raise sr.StudioRenderError("render_failed", f"O FFmpeg falhou. {sr._err_tail(err)}".strip())


def still(script: dict, dest: Path, scene: int = 0, *, size: tuple[int, int] = (540, 960)) -> Path:
    """PNG de uma cena, sem gerar a narração (tempos estimados)."""
    from PIL import Image  # noqa: PLC0415

    from app.studio_art.diorama.engine import DioramaRenderer  # noqa: PLC0415

    script = normalize(script)
    film = Film(script, estimate(script), size)
    beat = film.beats[max(0, min(scene, len(film.beats) - 1))]
    t = beat.start + (beat.end - beat.start) * 0.9
    with DioramaRenderer(*size, film.stage.arrays()) as gpu:
        data = gpu.frame(t, film.camera(t), film.sprites(t))
    dest.parent.mkdir(parents=True, exist_ok=True)
    Image.frombytes("RGB", size, data).save(dest)
    return dest


def estimate(script: dict) -> list[Beat]:
    """Cenas com tempos estimados pelo número de palavras."""
    from app.services.studio.catalog import WORDS_PER_SECOND  # noqa: PLC0415

    beats, start = [], 0.0
    for scene in script["scenes"]:
        text, cues = split_cues(scene["narration"])
        seconds = max(2.0, len(text.split()) / WORDS_PER_SECOND)
        timed = tts.word_timings(text, seconds)
        beats.append(Beat(scene, start, start + seconds + GAP, [start + timed[c]["start"] for c in cues]))
        start = beats[-1].end
    return beats
