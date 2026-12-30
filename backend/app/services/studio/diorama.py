"""Studio 3D (maquete low-poly): roteiro → narração → filme 3D → MP4. Tudo local, sem API paga de vídeo.

O roteiro é um dicionário simples (escrito pela pessoa ou pela IA). Em ``narration``, a barra ``|`` marca a
deixa: o instante em que a próxima palavra é falada (entra o ganho, a linha do título, o desconto...).
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import subprocess  # noqa: S404 - lista de argumentos, sem shell
import tempfile
import threading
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
from app.services.news.text import fold
from app.services.studio import render as sr
from app.services.studio import tts
from app.studio_art import sound
from app.studio_art.diorama import bodies, hud, sets
from app.studio_art.diorama.acting import ACTIONS, FEELS
from app.studio_art.diorama.film import Beat, Film
from app.studio_art.diorama.kinds import KINDS
from app.studio_art.diorama.mesh import HATS, SKINS
from app.studio_art.diorama.worlds import TIMES, WEATHERS, WORLDS

MAX_PLOTS = 6
MAX_SCENES = 14
MAX_CAST = 6
MAX_ACTS = 8
MAX_ON_STAGE = 4
SCENE_TYPES = ("gancho", "pedaco", "momento", "total", "pergunta")
PLACES = ("porteira", "estrada", "campo")
CAPTION_MARGIN = 0.245  # legenda logo acima do placar
GAP = 0.22  # respiro entre as cenas
DEFAULT_VOICE, DEFAULT_SPEED = "edge-antonio", 0.9
DEFAULT_LOOK = {
    "shirt": "#2F6FD0",
    "pants": "#3B4A63",
    "skin": "media",
    "hat": "nenhum",
    "hair": "#3A2417",
    "age": "adulto",
}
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
    if raw.get("age") in ("adulto", "crianca", "idoso"):
        out["age"] = raw["age"]
    return out


def _slug(value: object) -> str:
    return re.sub(r"[^a-z0-9]+", "-", fold(str(value or ""))).strip("-")[:24]


class _Cast:
    """Elenco do roteiro. Roteiros antigos (``protagonist``/``friend``) viram personagens também."""

    def __init__(self, raw: dict) -> None:
        self.members: list[dict] = []
        given = raw.get("cast") if isinstance(raw.get("cast"), list) else []
        for c in (c for c in given[:MAX_CAST] if isinstance(c, dict)):
            name = _text(c.get("name"), 30) or f"Personagem {len(self.members) + 1}"
            self.add(name, bodies.clean_body(c.get("body")), _text(c.get("about"), 300), c.get("id"))
        if not self.members:
            self.add("Protagonista", bodies.from_look(_look(raw.get("protagonist"))))
        self._old: dict[str, str] = {}

    def add(self, name: str, body: dict, about: str = "", key: object = None) -> str:
        base = key = _slug(key or name) or "personagem"
        taken = {m["id"] for m in self.members}
        n = 2
        while key in taken:
            key, n = f"{base}-{n}", n + 1
        self.members.append({"id": key, "name": name, "about": about, "body": body})
        return key

    def friend(self, raw: dict) -> str | None:
        """Acompanhante de um roteiro antigo: o mesmo visual é sempre o mesmo personagem."""
        pet = raw.get("animal")
        mark = json.dumps(raw, sort_keys=True)
        if mark not in self._old:
            if len(self.members) >= MAX_CAST:
                return None
            known = pet in bodies.PETS
            body = bodies.pet(pet) if known else bodies.from_look(_look(raw))
            self._old[mark] = self.add(pet.capitalize() if known else "Amigo", body)
        return self._old[mark]

    def acts(self, scene: dict) -> list[dict]:
        """Atuações válidas; sem nenhuma, o protagonista entra andando."""
        ids = [m["id"] for m in self.members]
        out, on_stage = [], set()
        given = scene.get("acts") if isinstance(scene.get("acts"), list) else []
        for a in (a for a in given if isinstance(a, dict)):
            who = _slug(a.get("who"))
            if who not in ids or a.get("do") not in ACTIONS or len(on_stage | {who}) > MAX_ON_STAGE:
                continue
            on_stage.add(who)
            part = int(bodies._number(a.get("part"), 1, 1, 4))
            feel = a["feel"] if a.get("feel") in FEELS else "calma"
            out.append({"who": who, "do": a["do"], "feel": feel, "part": part})
        if len(on_stage) == 1:  # não dá para abraçar ninguém
            out = [{**a, "do": "comemora"} if a["do"] == "abraca" else a for a in out]
        if not out:
            kind, hero = scene.get("type"), ids[0]
            after = {"pedaco": "procura", "pergunta": "acena"}.get(str(kind), "parado")
            out = [
                {"who": hero, "do": "anda", "feel": "calma", "part": 1},
                {"who": hero, "do": after, "feel": "calma", "part": 2},
            ]
            if isinstance(scene.get("friend"), dict) and (key := self.friend(scene["friend"])):
                out.append({"who": key, "do": "fala", "feel": "calma", "part": 1})
        return sorted(out[:MAX_ACTS], key=lambda a: a["part"])


def _place(value: object, plots: int) -> str | int:
    """``porteira``, ``estrada``, ``campo`` ou o número (1, 2...) de um lugar do roteiro."""
    text = str(value or "").strip()
    if text.isdigit() and 1 <= int(text) <= plots:
        return int(text)
    return text if text in PLACES else "porteira"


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
    given = [s for s in raw.get("scenes") or [] if isinstance(s, dict)]
    plots = sum(s.get("type") == "pedaco" for s in given)
    cast = _Cast(raw)
    for i, s in enumerate(given, start=1):
        kind = s.get("type")
        if kind not in SCENE_TYPES:
            raise _bad(f"Cena {i}: tipo desconhecido.")
        narration = _text(s.get("narration"), 600)
        if not narration.replace("|", "").strip():
            raise _bad(f"Cena {i}: escreva a narração.")
        scene: dict = {
            "type": kind,
            "narration": narration,
            "time": s["time"] if s.get("time") in TIMES else "dia",
            "weather": s["weather"] if s.get("weather") in WEATHERS else "limpo",
        }
        if kind in ("gancho", "momento"):
            scene["lines"] = _lines(s.get("lines"))
        if kind in ("pedaco", "momento"):
            scene["value"] = _value(s.get("value"))
        if kind == "pedaco":
            if s.get("kind") not in KINDS:
                raise _bad(f"Cena {i}: escolha o que existe no lugar.")
            scene["kind"] = s["kind"]
            scene["name"] = _text(s.get("name"), 26) or KINDS[s["kind"]][0].split(" (")[0]
            scene["detail"] = _text(s.get("detail"), 46)
            if project := sets.clean_set(s.get("set")):  # sem projeto, o lugar vem do catálogo
                scene["set"], scene["about"] = project, _text(s.get("about"), 400)
        elif kind == "momento":
            scene["place"] = _place(s.get("place"), plots)
        elif kind == "total":
            scene["tag"] = _text(s.get("tag"), 30)
            scene["chips"] = [c for c in (_text(x, 18) for x in s.get("chips") or []) if c][:4]
        elif kind == "pergunta":
            scene["text"] = _text(s.get("text"), 32).upper() or "O QUE VOCÊ FARIA?"
        scene["acts"] = cast.acts(s)
        scenes.append(scene)
    if not scenes:
        raise _bad("O roteiro não tem cenas.")
    if len(scenes) > MAX_SCENES:
        raise _bad(f"No máximo {MAX_SCENES} cenas.")
    if sum(s["type"] == "pedaco" for s in scenes) > MAX_PLOTS:
        raise _bad(f"No máximo {MAX_PLOTS} lugares por história.")
    counter = raw.get("counter") or {}
    prefix = str(counter.get("prefix", "R$ "))[:4]
    prefix = "R$ " if prefix.strip() == "R$" else prefix
    return {
        "title": _text(raw.get("title"), 150),
        "world": raw["world"] if raw.get("world") in WORLDS else "sitio",
        "scenery": sets.clean_scenery(raw.get("scenery")),
        "cast": cast.members,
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
    from app.studio_art.diorama.engine import GraphicsError  # noqa: PLC0415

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
        with (
            _renderer(film) as gpu,
            tempfile.TemporaryFile() as err,
        ):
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


def _renderer(film: Film):  # noqa: ANN202
    from app.studio_art.diorama.engine import DioramaRenderer  # noqa: PLC0415

    skins = {k: b.array for k, b in film.bodies.items()}
    return DioramaRenderer(*film.size, film.stage.arrays(), film.world.ground, skins, film.stage.meshes)


def shoot(gpu, film: Film, t: float) -> bytes:  # noqa: ANN001
    """Um quadro do filme (RGB)."""
    camera = film.camera(t)
    return gpu.frame(t, camera, film.sprites(t), film.light(t), film.hide(t), film.actors(t, camera[3]))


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
            proc.stdin.write(shoot(gpu, film, t))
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


def portrait(body: dict, dest: Path, *, size: tuple[int, int] = (240, 300)) -> Path:
    """Retrato animado (WebP) de um personagem: ele anda, acena e comemora."""
    from PIL import Image  # noqa: PLC0415

    from app.studio_art.diorama.engine import GraphicsError  # noqa: PLC0415

    acts = [{"who": "a", "do": d, "part": i + 1} for i, d in enumerate(("anda", "acena", "comemora"))]
    scene = {"type": "momento", "narration": "a b c | d e f | g h i", "place": "campo", "acts": acts}
    script = normalize({"cast": [{"id": "a", "body": body}], "scenes": [scene]})
    beat = Beat(script["scenes"][0], 0.0, 5.4, [1.6, 3.4])
    film = Film(script, [beat], size)
    x, z = film.tracks[0][0].segs[-1].goal
    tall = 4.5 * (body["height"] / 1.7) ** 0.75
    away = max(3.1 * tall, 2.7 * film._width("a")) + 3.5
    try:
        with _stills_lock, _renderer(film) as gpu:
            frames = []
            for i in range(54):
                t = 0.45 + i / 11
                camera = (x, z - 0.17 * away, away, 0.25, 0.3)
                data = gpu.frame(t, camera, [], actors=film.actors(min(t, 5.1), 0.25))
                frames.append(Image.frombytes("RGB", size, data))
    except GraphicsError as exc:
        raise AppError("no_gpu", "O estilo 3D precisa de uma placa de vídeo com OpenGL 3.3.", 409) from exc
    return _animate(frames, dest)


def tour(script: dict, key: str, dest: Path, *, size: tuple[int, int] = (320, 300)) -> Path:
    """Volta de câmera (WebP) em torno de um lugar (``key`` = 1, 2...) ou do mapa todo (``paisagem``)."""
    from PIL import Image  # noqa: PLC0415

    from app.studio_art.diorama.engine import GraphicsError  # noqa: PLC0415

    script = normalize(script)
    clear = [{**s, "time": "dia", "weather": "limpo", "value": 0} for s in script["scenes"]]
    if key != "paisagem":
        clear = [[s for s in clear if s["type"] == "pedaco"][int(key) - 1]]
    script = normalize({**script, "scenes": clear})
    film = Film(script, estimate(script), size)
    if key == "paisagem":
        x, z = film.middle
        away, yaw, pitch = min(105.0, 34 + 0.95 * max(film.extent)), 0.0, 0.62
    else:
        x, z = film.places[0].at(0, 0)
        away, yaw, pitch = 36.0, film.places[0].turn, 0.5
    try:
        with _stills_lock, _renderer(film) as gpu:
            frames = []
            for i in range(44):
                swing = yaw + 0.55 * math.sin(2 * math.pi * i / 44)
                t = film.duration + 30 + i / 11  # tudo já brotou; o que se mexe continua se mexendo
                data = gpu.frame(t, (x, z, away, swing, pitch), [])
                frames.append(Image.frombytes("RGB", size, data))
    except GraphicsError as exc:
        raise AppError("no_gpu", "O estilo 3D precisa de uma placa de vídeo com OpenGL 3.3.", 409) from exc
    return _animate(frames, dest)


def _animate(frames: list, dest: Path) -> Path:
    """Quadros → WebP que repete."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    temp = dest.with_suffix(".tmp")
    frames[0].save(temp, "WEBP", save_all=True, append_images=frames[1:], duration=90, loop=0, quality=80)
    temp.replace(dest)
    return dest


_stills_lock = threading.Lock()  # uma prévia por vez: cada uma abre a placa de vídeo


def stills(script: dict, folder: Path, *, size: tuple[int, int] = (432, 768)) -> list[Path]:
    """PNG de cada cena sem gerar a narração (tempos estimados). O nome muda quando o roteiro muda."""
    from PIL import Image  # noqa: PLC0415

    from app.studio_art.diorama.engine import GraphicsError  # noqa: PLC0415

    script = normalize(script)
    key = json.dumps([script, size], sort_keys=True, ensure_ascii=False)
    digest = hashlib.sha256(key.encode()).hexdigest()[:12]
    paths = [folder / f"maquete_{digest}_{i:02d}.png" for i in range(len(script["scenes"]))]
    with _stills_lock:
        if all(p.exists() for p in paths):
            return paths
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob("maquete_*.png"):
            old.unlink(missing_ok=True)
        film = Film(script, estimate(script), size)
        try:
            with _renderer(film) as gpu:
                for beat, dest in zip(film.beats, paths, strict=True):
                    t = beat.start + (beat.end - beat.start) * 0.88
                    Image.frombytes("RGB", size, shoot(gpu, film, t)).save(dest)
        except GraphicsError as exc:
            raise AppError(
                "no_gpu", "O estilo 3D precisa de uma placa de vídeo com OpenGL 3.3 neste computador.", 409
            ) from exc
    return paths


def storyboard(script: dict) -> list[dict]:
    """Cenas do roteiro no formato do storyboard do Studio."""
    return [
        {
            "block_id": None,
            "duration_seconds": round(beat.end - beat.start, 1),
            "narration_text": split_cues(beat.scene["narration"])[0],
            "visual_description": beat.scene.get("name") or beat.scene["type"],
            "on_screen_text": None,
            "transition": None,
            "layout": "diorama",
            "asset_requirements": [],
            "source_reference_ids": [],
        }
        for beat in estimate(script)
    ]


def warnings(script: dict, target_seconds: int) -> list[str]:
    out = []
    seconds = estimate(script)[-1].end
    if not 0.65 <= seconds / target_seconds <= 1.4:
        size = "curta" if seconds < target_seconds else "longa"
        out.append(f"A narração está {size}: ~{seconds:.0f} s para um alvo de {target_seconds} s.")
    if any(s.get("value") for s in script["scenes"]):
        out.append("O vídeo mostra valores em dinheiro: confira cada um antes de aprovar.")
    return out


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
