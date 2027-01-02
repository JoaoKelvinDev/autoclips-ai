"""Frutas realistas: gera no Google Flow o que falta (personagens → cenas → clipes) e monta o vídeo.

Cada imagem e cada clipe fica guardado pela chave do seu conteúdo (``novela_writer.plan``). Se algo falhar no
meio ou a pessoa mudar uma cena, só o que falta é gerado: crédito gasto nunca é gasto de novo.
"""

from __future__ import annotations

import difflib
import json
import logging
import re
import subprocess  # noqa: S404 - lista de argumentos, sem shell
import time
import wave
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from app.core.config import BACKEND_DIR, get_settings
from app.media.audio import extract_audio
from app.media.errors import CancelledError, SourceError
from app.media.probe import ffprobe
from app.providers.transcription.base import TranscriptionCancelled, TranscriptionError
from app.services import transcription
from app.services.news.text import fold
from app.services.studio import flow_robot
from app.services.studio import novela_writer as writer
from app.services.studio import render as sr
from app.services.studio.flow_robot import CLIP_COST, FlowError
from app.studio_art.brick import audio

logger = logging.getLogger(__name__)

FPS = 24  # o mesmo do Veo: converter deixaria o movimento irregular
ZOOM = 1.26  # aproxima em quem responde e esconde o corte da pausa
LONG_PAUSE = 0.7
Progress = Callable[[float, str], None]


# ------------------------------------------------------------------------------- o que já está pronto
def _patient(action: Callable[[], object]) -> object:
    """No Windows, trocar um arquivo que a tela está lendo naquele instante falha: tenta de novo."""
    for _ in range(40):
        try:
            return action()
        except PermissionError:
            time.sleep(0.05)
    return action()


class Store:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.path = folder / "estado.json"
        try:
            self.data = json.loads(_patient(lambda: self.path.read_text(encoding="utf-8")))
        except (FileNotFoundError, ValueError):
            self.data = {}
        self.items: dict = self.data.setdefault("items", {})

    def save(self) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        draft = self.path.with_suffix(".tmp")
        draft.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
        _patient(lambda: draft.replace(self.path))

    def image(self, key: str) -> Path:
        return self.folder / "imagens" / f"{key}.jpg"

    def clip(self, key: str) -> Path:
        return self.folder / "clipes" / f"{key}.mp4"


def missing(novela: dict, folder: Path) -> dict:
    """Quantas imagens (grátis) e quantos clipes (com crédito) faltam."""
    todo, store = writer.plan(novela), Store(folder)
    images = [c["key"] for c in todo["cast"].values()] + [s["image"]["key"] for s in todo["scenes"]]
    clips = [s["clip"]["key"] for s in todo["scenes"] if not store.clip(s["clip"]["key"]).is_file()]
    return {
        "images": sum(not store.image(k).is_file() for k in images),
        "clips": len(clips),
        # já gerado no Flow, só falta baixar: não gasta crédito
        "credits": CLIP_COST * sum(not store.items.get(k, {}).get("made") for k in clips),
    }


# ------------------------------------------------------------------------------- Google Flow
def _name(key: str) -> str:
    return f"AC-{key}"


def _small(source: Path, dest: Path) -> None:
    """A imagem do Flow tem 2K; para a prévia do Studio basta 720 de largura."""
    with Image.open(source) as im:
        im = im.convert("RGB")
        im.thumbnail((720, 1280))
        im.save(source, "JPEG", quality=88)
    _patient(lambda: source.replace(dest))


def generate(
    novela: dict,
    folder: Path,
    *,
    clips: bool,
    on_progress: Progress = lambda _v, _m: None,
    is_cancelled: Callable[[], bool] = lambda: False,
) -> None:
    """Gera o que falta. ``clips=False`` faz só as imagens, que não gastam crédito."""
    todo, lack = writer.plan(novela), missing(novela, folder)
    if not lack["images"] and not (clips and lack["clips"]):
        return
    store = Store(folder)
    names = {c["id"]: c["name"] for c in novela["cast"]}
    jobs: list[tuple[str, str, dict]] = [
        ("imagem", f"Criando {names[i]}", c)
        for i, c in todo["cast"].items()
        if not store.image(c["key"]).is_file()
    ]
    total = len(todo["scenes"])
    for i, s in enumerate(todo["scenes"]):
        if not store.image(s["image"]["key"]).is_file():
            jobs.append(("imagem", f"Imagem da cena {i + 1} de {total}", s["image"]))
    if clips:
        for i, s in enumerate(todo["scenes"]):
            if not store.clip(s["clip"]["key"]).is_file():
                jobs.append(("clipe", f"Filmando a cena {i + 1} de {total}", {**s["clip"], "from": s["image"]}))
    weights = [1.0 if kind == "imagem" else 1.8 for kind, _, _ in jobs]
    recipes = {c["key"]: c for c in todo["cast"].values()} | {
        s["image"]["key"]: s["image"] for s in todo["scenes"]
    }

    on_progress(1, "Abrindo o Google Flow (não mexa na janela)")
    with flow_robot.session(folder / "fotos", is_cancelled) as robot:
        store.data["project"] = robot.open_project(store.data.get("project"))
        store.save()
        if clips and lack["credits"]:
            have = robot.credits()
            if have is not None and have < lack["credits"]:
                raise FlowError(
                    "credits",
                    f"Este vídeo precisa de {lack['credits']} créditos do Flow e a sua conta tem {have}. "
                    "Nada foi gasto. Espere a renovação do plano.",
                )

        def draw(recipe: dict, tell: Callable[[float], None]) -> None:
            """Gera a imagem e, antes, as referências que tenham sumido do Flow (também sem custo)."""
            for ref in recipe["refs"]:
                if not robot.find(_name(ref)):
                    draw(recipes[ref], lambda _v: None)
            robot.image(recipe["prompt"], [_name(r) for r in recipe["refs"]], _name(recipe["key"]), tell)
            dest = store.image(recipe["key"])
            full = dest.with_name(f"{dest.stem}_2k.jpg")  # a tela só vê a imagem já pronta
            robot.download(_name(recipe["key"]), full, "2K", "1K")
            _small(full, dest)

        for j, (kind, label, item) in enumerate(jobs):
            robot.check()

            def tell(part: float, j: int = j, label: str = label) -> None:
                done = sum(weights[:j]) + weights[j] * part
                on_progress(2 + 96 * done / sum(weights), label)

            tell(0)
            try:
                if kind == "imagem":
                    if not store.image(item["key"]).is_file():  # pode ter saído como referência de outra
                        draw(item, tell)
                else:
                    _film(robot, store, item, draw, tell)
            except FlowError as exc:
                if exc.code == "refused":
                    raise FlowError("refused", f"{label}: {exc.message}") from exc
                raise
        if clips and lack["credits"]:
            robot.credits()


def _film(robot: flow_robot.Robot, store: Store, item: dict, draw, tell) -> None:  # noqa: ANN001
    """Um clipe. O estado é gravado antes do clique: se cair no meio, o clipe pago é recuperado."""
    key, source = item["key"], item["from"]
    state = store.items.setdefault(key, {})
    if state.get("started") and not state.get("made") and (robot.find(_name(key)) or robot.adopt(_name(key))):
        state["made"] = True  # já pago: caiu antes ou logo depois de ganhar o nome
    if state.get("made") and not robot.find(_name(key)):
        state.clear()
    if not state.get("made"):
        if not robot.find(_name(source["key"])):
            draw(source, lambda _v: None)
        state["started"] = True
        store.save()
        robot.clip(_name(source["key"]), item["prompt"], _name(key), tell)
        state["made"] = True
    store.save()
    robot.download(_name(key), store.clip(key), "1080p", "720p")


# ------------------------------------------------------------------------------- falas
def _listen(store: Store, keys: list[str], on_progress: Progress, is_cancelled: Callable[[], bool]) -> None:
    """Tempo de cada palavra dita em cada clipe (transcrição local, guardada)."""
    new = [k for k in keys if "words" not in store.items.get(k, {})]
    if not new:
        return
    try:
        for i, key in enumerate(new):
            on_progress(5 + 40 * i / len(new), f"Ouvindo as falas ({i + 1} de {len(new)})")
            wav = store.folder / "fala.wav"
            try:
                extract_audio(store.clip(key), wav)
                result = transcription.provider_factory().transcribe(
                    wav, language="pt", on_progress=lambda _p: None, is_cancelled=is_cancelled
                )
                words = [[w.word.strip(), w.start, w.end] for s in result.segments for w in s.words]
            except TranscriptionCancelled as exc:
                raise CancelledError from exc
            except (TranscriptionError, SourceError) as exc:  # sem os tempos, o clipe entra inteiro
                logger.warning("Fala do clipe %s não lida: %s", key, type(exc).__name__)
                continue
            finally:
                wav.unlink(missing_ok=True)
            store.items.setdefault(key, {})["words"] = words
            store.save()
    finally:
        if get_settings().whisper_unload_after_job:
            transcription.unload_model()


def heard_problem(scene: dict, words: list | None) -> str | None:
    """Avisa quando o que se ouve no clipe não bate com o roteiro."""
    if words is None:
        return None
    heard = " ".join(w[0] for w in words)

    def plain(text: str) -> str:
        return re.sub(r"[^a-z0-9 ]", "", fold(text))

    wanted = plain(" ".join(q["text"] for q in scene["lines"]))
    if difflib.SequenceMatcher(None, wanted, plain(heard)).ratio() >= 0.62:
        return None
    return f"a fala pode ter saído diferente (ouvi: “{heard[:120] or 'nada'}”)"


def cuts(scene: dict, words: list | None, duration: float, last: bool) -> list[dict]:
    """Trechos do clipe: sem a sobra do fim e sem a pausa longa entre uma fala e a resposta."""
    end = duration - 0.1
    if not words:
        return [{"a": 0.0, "b": end, "zoom": None}]
    # o Whisper gruda o silêncio no começo da palavra: palavra de mais de 0,9 s começa perto do fim dela
    timed = [(max(a, b - 0.5) if b - a > 0.9 else a, b) for _, a, b in words]
    first = max(0.0, timed[0][0] - 0.5) if timed[0][0] > 1.2 else 0.0
    stop = min(end, timed[-1][1] + (2.4 if last else 0.6))
    whole = [{"a": first, "b": stop, "zoom": None}]
    if len(scene["lines"]) < 2 or scene["lines"][0]["who"] == scene["lines"][1]["who"] or len(timed) < 2:
        return whole
    turn = len(scene["lines"][0]["text"].split())
    wanted = turn + len(scene["lines"][1]["text"].split())
    gaps = [timed[i][0] - timed[i - 1][1] for i in range(1, len(timed))]
    at = turn if abs(len(timed) - wanted) <= 1 and turn < len(timed) else gaps.index(max(gaps)) + 1
    if gaps[at - 1] < LONG_PAUSE:
        return whole
    side = "left" if scene["lines"][1]["who"] == scene["left"] else "right"
    return [
        {"a": first, "b": min(end, timed[at - 1][1] + 0.3), "zoom": None},
        {"a": max(0.0, timed[at][0] - 0.2), "b": stop, "zoom": side},
    ]


# ------------------------------------------------------------------------------- montagem
def _ffmpeg(*args: object) -> None:
    cmd = [get_settings().ffmpeg_binary, "-hide_banner", "-loglevel", "error", "-y", *map(str, args)]
    done = subprocess.run(cmd, capture_output=True, text=True, timeout=600, check=False)  # noqa: S603
    if done.returncode:
        raise sr.StudioRenderError("render_failed", f"O FFmpeg falhou na montagem. {done.stderr[-300:]}".strip())


def _sign(path: Path, text: str, height: float, size: tuple[int, int]) -> None:
    w, h = size
    im = Image.new("RGBA", size)
    font = ImageFont.truetype(str(BACKEND_DIR / "assets/fonts/Poppins-Black.ttf"), round(w * height))
    ImageDraw.Draw(im).text(
        (w / 2, h * 0.19), text, font=font, anchor="mm", fill="white", stroke_width=round(w / 120), stroke_fill="black"
    )
    im.save(path)


def _context(path: Path, text: str, size: tuple[int, int]) -> None:
    """Quem é quem, quanto tempo passou: faixa abaixo dos rostos e acima da legenda do TikTok."""
    w, h = size
    im = Image.new("RGBA", size)
    draw = ImageDraw.Draw(im)
    points = round(w * 0.052)
    while True:
        font = ImageFont.truetype(str(BACKEND_DIR / "assets/fonts/Poppins-Black.ttf"), points)
        rows = [""]
        for word in text.split():
            longer = f"{rows[-1]} {word}".strip()
            if rows[-1] and draw.textlength(longer, font=font) > w * 0.74:
                rows.append(word)
            else:
                rows[-1] = longer
        if (len(rows) <= 2 and max(draw.textlength(r, font=font) for r in rows) <= w * 0.78) or points <= w * 0.03:
            break
        points -= 2
    step, pad = round(points * 1.3), round(points * 0.55)
    wide = max(draw.textlength(r, font=font) for r in rows)
    top = h * 0.7 - step * len(rows) / 2
    box = (w / 2 - wide / 2 - pad, top - pad * 0.7, w / 2 + wide / 2 + pad, top + step * len(rows) + pad * 0.7)
    draw.rounded_rectangle(box, radius=round(points * 0.5), fill=(12, 12, 16, 205))
    for i, row in enumerate(rows):
        draw.text((w / 2, top + step * (i + 0.5)), row, font=font, anchor="mm", fill="white")
    im.save(path)


def _sound(voice: np.ndarray, spans: list[tuple[float, float, str]], gain: float) -> np.ndarray:
    """Trilha própria por baixo das falas; muda com o clima de cada grupo de cenas."""
    bed = np.zeros(len(voice))
    for a, b, mood in spans:
        x = audio.music(mood, b - a)
        k = min(int(0.35 * audio.SR), len(x) // 2)
        x[:k] *= np.linspace(0, 1, k)
        x[-k:] *= np.linspace(1, 0, k)
        i = int(a * audio.SR)
        n = min(len(x), len(bed) - i)
        bed[i : i + n] += x[:n]
    env = audio.lowpass(np.abs(voice), 3.0)
    duck = 1 - 0.5 * np.clip(env / (env.max() + 1e-9) * 2.2, 0, 1)
    return np.clip(voice * 0.95 + bed * duck * 0.52 * gain, -1, 1)


def assemble(
    novela: dict,
    folder: Path,
    work_dir: Path,
    *,
    music_gain: float = 1.0,
    on_progress: Progress = lambda _v, _m: None,
    is_cancelled: Callable[[], bool] = lambda: False,
) -> sr.RenderResult:
    s = get_settings()
    size = (s.video_output_width, s.video_output_height)
    store, todo = Store(folder), writer.plan(novela)
    keys = [q["clip"]["key"] for q in todo["scenes"]]
    _listen(store, keys, on_progress, is_cancelled)
    parts = work_dir / "partes"
    parts.mkdir(parents=True, exist_ok=True)

    segments: list[dict] = []
    for i, (scene, key) in enumerate(zip(novela["scenes"], keys, strict=True)):
        length = ffprobe(store.clip(key)).duration_seconds or flow_robot.CLIP_SECONDS
        words = store.items.get(key, {}).get("words")
        for c in cuts(scene, words, length, i == len(keys) - 1):
            # múltiplo exato de quadro: imagem e som não se afastam ao juntar
            frames = max(6, round((c["b"] - c["a"]) * FPS))
            segments.append({**c, "scene": i, "key": key, "d": frames / FPS, "frames": frames})

    def cut(item: tuple[int, dict]) -> None:
        if is_cancelled():
            raise CancelledError
        n, c = item
        frame = f"scale={size[0]}:{size[1]}:flags=lanczos,setsar=1,fps={FPS}"
        if c["zoom"]:
            x = 0 if c["zoom"] == "left" else 1 - 1 / ZOOM
            frame = f"crop=iw/{ZOOM}:ih/{ZOOM}:iw*{x:.4f}:ih*0.07,{frame}"
        fade = f"aresample={audio.SR},apad,afade=t=in:d=0.03,afade=t=out:st={c['d'] - 0.06:.3f}:d=0.06"
        source = ("-ss", f"{c['a']:.3f}", "-i", store.clip(c["key"]))
        _ffmpeg(
            *source, "-vf", frame, "-an", "-frames:v", c["frames"], "-c:v", "libx264", "-preset", "fast",
            "-crf", 16, "-pix_fmt", "yuv420p", "-threads", 2, parts / f"p{n:02d}.mp4",
        )  # fmt: skip
        _ffmpeg(
            *source, "-vn", "-af", fade, "-t", f"{c['d']:.4f}", "-ac", 1, "-c:a", "pcm_s16le", parts / f"p{n:02d}.wav"
        )

    on_progress(50, "Cortando as cenas")
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(cut, enumerate(segments)))

    on_progress(75, "Juntando as cenas com a trilha")
    voice, spans, t = [], [], 0.0
    for n, c in enumerate(segments):
        with wave.open(str(parts / f"p{n:02d}.wav")) as wf:
            x = np.frombuffer(wf.readframes(wf.getnframes()), "<i2").astype(float) / 32768
        want = round((t + c["d"]) * audio.SR) - round(t * audio.SR)
        voice.append(np.pad(x[:want], (0, max(0, want - len(x)))))
        mood = novela["scenes"][c["scene"]]["mood"]
        if spans and spans[-1][2] == mood:
            spans[-1] = (spans[-1][0], t + c["d"], mood)
        else:
            spans.append((t, t + c["d"], mood))
        t += c["d"]
    mix = _sound(np.concatenate(voice), spans, music_gain)
    with wave.open(str(parts / "som.wav"), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(audio.SR)
        wf.writeframes((mix * 32000).astype("<i2").tobytes())
    (parts / "lista.txt").write_text("".join(f"file 'p{n:02d}.mp4'\n" for n in range(len(segments))), "utf-8")
    _sign(parts / "parte.png", f"Parte {novela['part']}", 0.085, size)
    _sign(parts / "continua.png", "CONTINUA...", 0.1, size)
    if is_cancelled():
        raise CancelledError
    draft, final = parts / "pronto.mp4", work_dir / "video.mp4"
    notes, chain, last, at = [], "", "b", 0.0
    for i, scene in enumerate(novela["scenes"]):
        lasts = sum(c["d"] for c in segments if c["scene"] == i)
        if scene.get("context"):
            path = parts / f"contexto{i}.png"
            _context(path, scene["context"], size)
            until = at + min(lasts - 0.1, max(2.6, 1.0 + 0.055 * len(scene["context"])))
            chain += f"[{last}][{4 + len(notes) // 2}:v]overlay=enable='between(t,{at:.2f},{until:.2f})'[c{i}];"
            last = f"c{i}"
            notes += ["-i", path]
        at += lasts
    signs = (
        f"[0:v][2:v]overlay=enable='lt(t,2.4)'[a];[a][3:v]overlay=enable='gte(t,{max(0, t - 2):.2f})'[b];"
        f"{chain}[{last}]null[v];"
        "[1:a]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[s]"
    )
    _ffmpeg(
        "-f", "concat", "-safe", 0, "-i", parts / "lista.txt", "-i", parts / "som.wav", "-i", parts / "parte.png",
        "-i", parts / "continua.png", *notes, "-filter_complex", signs, "-map", "[v]", "-map", "[s]", "-c:v", "libx264",
        "-preset", "fast", "-crf", 20, "-threads", s.video_render_threads, "-pix_fmt", "yuv420p", "-c:a", "aac",
        "-b:a", "192k", "-ac", 2, "-t", f"{t:.3f}", "-movflags", "+faststart", draft,
    )  # fmt: skip
    info = ffprobe(draft)
    if (info.width, info.height) != size or not info.has_audio or abs((info.duration_seconds or 0) - t) > 0.6:
        raise sr.StudioRenderError("render_invalid", "O vídeo gerado não passou na verificação.")
    _patient(lambda: draft.replace(final))  # a pessoa pode estar assistindo à versão anterior
    for f in parts.iterdir():
        f.unlink(missing_ok=True)
    per_scene = [sum(c["d"] for c in segments if c["scene"] == i) for i in range(len(keys))]
    return sr.RenderResult(final, info.duration_seconds, *size, per_scene)


def render(
    novela: dict,
    folder: Path,
    work_dir: Path,
    *,
    music_gain: float = 1.0,
    on_progress: Progress = lambda _v, _m: None,
    is_cancelled: Callable[[], bool] = lambda: False,
) -> sr.RenderResult:
    """Gera ``work_dir/video.mp4``."""
    try:
        generate(
            novela,
            folder,
            clips=True,
            on_progress=lambda v, m: on_progress(v * 0.88, m),
            is_cancelled=is_cancelled,
        )
    except FlowError as exc:
        raise sr.StudioRenderError(exc.code, exc.message) from exc
    return assemble(
        novela,
        folder,
        work_dir,
        music_gain=music_gain,
        on_progress=lambda v, m: on_progress(88 + v * 0.12, m),
        is_cancelled=is_cancelled,
    )
