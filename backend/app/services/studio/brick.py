"""Studio "boneco 3D": roteiro conferido → vozes → planos renderizados em paralelo → MP4. Tudo local e gratuito."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import subprocess  # noqa: S404 - lista de argumentos, sem shell
import sys
import threading
import time
import wave
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from app.core.config import BACKEND_DIR, get_settings
from app.core.errors import AppError
from app.media.errors import CancelledError
from app.media.probe import ffprobe
from app.services.studio import render as sr
from app.services.studio import tts
from app.studio_art.brick import audio, spec
from app.studio_art.brick.film import CLOSE, plan

logger = logging.getLogger(__name__)

GAP = 0.09  # respiro entre falas: ritmo de vídeo curto
WORKERS = 3
_gpu_lock = threading.Lock()  # uma prévia por vez: cada uma abre a placa de vídeo


def voice_of(script: dict, who: str) -> str:
    if who == "gigante":
        return "grave"
    if who == "narrador" or who == script["narrator_is"]:
        return script["narrator_voice"]
    return next((c["voice"] for c in script["cast"] if c["id"] == who), "homem")


def _resample(x: np.ndarray, a: int, b: int) -> np.ndarray:
    if a == b:
        return x
    n = int(len(x) * b / a)
    spectrum, out = np.fft.rfft(x), np.zeros(n // 2 + 1, complex)
    k = min(len(spectrum), len(out))
    out[:k] = spectrum[:k]
    return np.fft.irfft(out, n) * (n / len(x))


def _speak(script: dict, i: int, folder: Path) -> tuple[np.ndarray, list[tuple[str, float, float]]]:
    """Fala de uma linha, sem silêncio nas pontas, e o tempo de cada palavra."""
    line = script["lines"][i]
    said, path = " ".join(line["parts"]), folder / f"fala_{i:02d}.wav"
    try:
        tts._synthesize_edge(said, path, spec.VOICES[voice_of(script, line["who"])], 1.0)
    except tts.TTSError as exc:
        raise sr.StudioRenderError("tts_failed", f"Fala {i + 1}: {exc}") from exc
    with wave.open(str(path), "rb") as wf:
        rate = wf.getframerate()
        x = np.frombuffer(wf.readframes(wf.getnframes()), "<i2").astype(float) / 32768
    words = tts.timings_for(said, path, len(x) / rate)
    loud = np.flatnonzero(np.abs(x) > 0.012)
    a, b = (
        (max(0, loud[0] - round(rate * 0.02)), min(len(x), loud[-1] + round(rate * 0.06)))
        if len(loud)
        else (0, len(x))
    )
    x = _resample(x[a:b], rate, audio.SR)
    lead = a / rate
    timed = [(w["word"].strip(), max(0.0, w["start"] - lead), max(0.05, w["end"] - lead)) for w in words]
    path.unlink(missing_ok=True)
    tts.words_path(path).unlink(missing_ok=True)
    return x / (np.sqrt((x**2).mean()) + 1e-9) * 0.13, timed


def narrate(script: dict, folder: Path) -> tuple[np.ndarray, list[dict]]:
    with ThreadPoolExecutor(4) as pool:
        said = list(pool.map(lambda i: _speak(script, i, folder), range(len(script["lines"]))))
    chunks, timing, t = [], [], 0.06
    chunks.append(np.zeros(round(audio.SR * t)))
    for line, (x, words) in zip(script["lines"], said, strict=True):
        d = len(x) / audio.SR
        timing.append({"start": t, "end": t + d, "words": [(w, a + t, b + t) for w, a, b in words]})
        rest = np.zeros(round(audio.SR * (GAP + line["pause"])))
        chunks += [x, rest]
        t += d + len(rest) / audio.SR
    voice = np.concatenate(chunks)
    return np.clip(voice, -1, 1), timing


def estimate(script: dict) -> list[dict]:
    """Tempos pelo número de palavras, para prévias sem gerar voz."""
    out, t = [], 0.06
    for line in script["lines"]:
        words = " ".join(line["parts"]).split()
        out.append(
            {
                "start": t,
                "end": t + len(words) * 0.33,
                "words": [(w, t + i * 0.33, t + i * 0.33 + 0.3) for i, w in enumerate(words)],
            }
        )
        t = out[-1]["end"] + GAP + line["pause"]
    return out


def render(
    script: dict,
    work_dir: Path,
    *,
    size: tuple[int, int] | None = None,
    fps: int | None = None,
    samples: int = 0,
    music_gain: float = 1.0,
    on_progress: Callable[[float, str], None] = lambda _p, _m: None,
    is_cancelled: Callable[[], bool] = lambda: False,
) -> sr.RenderResult:
    """Gera ``work_dir/video.mp4``."""
    s = get_settings()
    size, fps = size or (s.video_output_width, s.video_output_height), fps or s.video_output_fps
    script = spec.clean(script)
    parts = work_dir / "planos"
    parts.mkdir(parents=True, exist_ok=True)
    for old in parts.glob("plano_*.mp4"):
        old.unlink()
    on_progress(2.0, "Gravando as vozes")
    voice, timing = narrate(script, parts)
    np.save(parts / "voz.npy", voice)
    shots = plan(script, timing)
    duration = shots[-1]["end"]
    total = round(duration * fps)
    job = parts / "trabalho.json"
    job.write_text(
        json.dumps(
            {
                "script": script,
                "timing": timing,
                "folder": str(parts),
                "size": size,
                "fps": fps,
                "samples": samples,
                "ffmpeg": s.ffmpeg_binary,
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    on_progress(8.0, "Montando o mundo da história")
    _film(job, shots, total, on_progress, is_cancelled, time.monotonic() + s.video_render_timeout_seconds)

    on_progress(95.0, "Mixando o som")
    mix = audio.mixdown(voice, shots, script["mood"], script["mood_end"], total / fps, music_gain)
    with wave.open(str(parts / "som.wav"), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(audio.SR)
        wf.writeframes((mix * 32767).astype("<i2").tobytes())
    (parts / "lista.txt").write_text(
        "".join(f"file 'plano_{i:02d}.mp4'\n" for i in range(len(shots))), encoding="utf-8"
    )
    final, draft = work_dir / "video.mp4", parts / "video_pronto.mp4"
    args = [
        s.ffmpeg_binary,
        "-v",
        "error",
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        "lista.txt",
        "-i",
        "som.wav",
        "-af",
        "loudnorm=I=-15:TP=-1.5,alimiter=limit=0.84:level=false",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "19",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        "44100",
        "-movflags",
        "+faststart",
        str(draft.resolve()),
    ]
    done = subprocess.run(args, cwd=parts, capture_output=True, text=True, timeout=600, check=False)  # noqa: S603
    if done.returncode:
        raise sr.StudioRenderError(
            "render_failed", f"O FFmpeg falhou ao juntar os planos. {done.stderr[-300:]}".strip()
        )
    info = ffprobe(draft)
    if (info.width, info.height) != tuple(size) or abs((info.duration_seconds or 0) - total / fps) > 1:
        raise sr.StudioRenderError("render_invalid", "O vídeo gerado não passou na verificação.")
    draft.replace(final)  # só aparece quando está inteiro e conferido
    for f in (*parts.glob("plano_*.mp4"), parts / "voz.npy", parts / "som.wav", parts / "lista.txt"):
        f.unlink(missing_ok=True)
    on_progress(100.0, "Pronto")
    return sr.RenderResult(final, info.duration_seconds, *size, [q["dur"] for q in shots])


def _film(job: Path, shots: list[dict], total: int, on_progress, is_cancelled, deadline: float) -> None:  # noqa: ANN001, PLR0913
    """Divide os planos entre processos (cada um com a sua conexão com a placa de vídeo)."""
    loads: list[tuple[float, list[int]]] = [(0.0, []) for _ in range(min(WORKERS, len(shots)))]
    for i in sorted(range(len(shots)), key=lambda i: -shots[i]["dur"]):
        w = min(range(len(loads)), key=lambda k: loads[k][0])
        loads[w] = (
            loads[w][0] + shots[i]["dur"] * (1.3 if shots[i]["cam"] in CLOSE else 1.0) + 0.5,
            [*loads[w][1], i],
        )
    env = {**os.environ, "SHIM_MCCOMPAT": "0x800000001", "PYTHONIOENCODING": "utf-8"}
    count, errors, procs = [0], [], []

    def listen(proc: subprocess.Popen, log: Path) -> None:
        for row in proc.stdout or ():
            if row.strip() == "q":
                count[0] += 1
        if proc.wait():
            errors.append(log.read_text(encoding="utf-8", errors="replace")[-600:])

    threads = []
    try:
        for n, (_, todo) in enumerate(loads):
            log = job.parent / f"erro_{n}.log"
            with log.open("w", encoding="utf-8") as err:
                args = [
                    sys.executable,
                    "-m",
                    "app.studio_art.brick.worker",
                    str(job.resolve()),
                    ",".join(map(str, sorted(todo))),
                ]
                procs.append(
                    subprocess.Popen(  # noqa: S603
                        args, cwd=BACKEND_DIR, env=env, stdout=subprocess.PIPE, stderr=err, text=True
                    )
                )
            threads.append(threading.Thread(target=listen, args=(procs[-1], log), daemon=True))
            threads[-1].start()
        while any(t.is_alive() for t in threads):
            time.sleep(0.4)
            if is_cancelled():
                raise CancelledError
            if errors:
                break
            if time.monotonic() > deadline:
                raise sr.StudioRenderError("render_timeout", "O render passou do limite de tempo.")
            on_progress(round(10 + 84 * count[0] / max(1, total), 1), "Filmando a história em 3D")
    finally:
        for p in procs:
            if p.poll() is None:
                p.kill()
        for t in threads:
            t.join(10)
    if errors:
        logger.error("Render do boneco 3D falhou: %s", errors[0])
        if "GraphicsError" in errors[0]:
            raise sr.StudioRenderError(
                "no_gpu", "O estilo 3D precisa de uma placa de vídeo com OpenGL 3.3 neste computador."
            )
        raise sr.StudioRenderError(
            "render_failed", f"A filmagem 3D falhou: {errors[0].strip().splitlines()[-1][:200]}"
        )


def sheet(
    script: dict,
    dest: Path,
    *,
    cols: int = 7,
    size: tuple[int, int] = (432, 768),
    at: float = 0.72,
    samples: int = 10,
) -> Path:
    """Uma imagem com um quadro de cada plano (prévia rápida do vídeo inteiro)."""
    from PIL import Image  # noqa: PLC0415

    from app.studio_art.brick.film import Film  # noqa: PLC0415

    script = spec.clean(script)
    film = Film(script, estimate(script), size, samples=samples)
    try:
        frames = []
        for i, s in enumerate(film.shots):
            film.open(i)
            frames.append(film.caption(film.frame(s["dur"] * at), s["start"] + s["dur"] * at).copy())
    finally:
        film.close()
    frames += [np.zeros_like(frames[0])] * (-len(frames) % cols)
    Image.fromarray(np.vstack([np.hstack(frames[i : i + cols]) for i in range(0, len(frames), cols)])).save(
        dest, quality=87
    )
    return dest


def storyboard(raw: dict) -> list[dict]:
    """Uma cena do Studio por fala."""
    script = spec.clean(raw)
    names = {c.get("id"): c.get("name") for c in raw.get("cast") or [] if isinstance(c, dict)}
    return [
        {
            "block_id": None,
            "duration_seconds": round(max(0.5, t["end"] - t["start"] + line["pause"]), 1),
            "narration_text": " ".join(line["parts"]),
            "visual_description": f"{names.get(line['who']) or line['who']}: "
            + ", ".join(spec.CAMS[q["cam"]] for q in line["shots"]),
            "on_screen_text": None,
            "transition": None,
            "layout": "brick",
            "asset_requirements": [],
            "source_reference_ids": [],
        }
        for line, t in zip(script["lines"], estimate(script), strict=True)
    ]


# ------------------------------------------------------------------------------- prévias do Studio
def _cached(prefix: str, key: object, count: int, folder: Path, before, draw) -> list[Path]:  # noqa: ANN001, PLR0913
    """Imagens guardadas pelo conteúdo: só são refeitas quando o que mostram muda."""
    digest = hashlib.sha256(json.dumps(key, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]
    paths = [folder / f"{prefix}_{digest}_{i:02d}.jpg" for i in range(count)]
    if all(p.exists() for p in paths):
        return paths
    with _gpu_lock:
        if all(p.exists() for p in paths):
            return paths
        before()
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob(f"{prefix}_*.jpg"):
            old.unlink(missing_ok=True)
        from app.studio_art.brick.engine import GraphicsError  # noqa: PLC0415

        try:
            pictures = draw()
        except GraphicsError as exc:
            raise AppError(
                "no_gpu", "O estilo 3D precisa de uma placa de vídeo com OpenGL 3.3 neste computador.", 409
            ) from exc
        for picture, dest in zip(pictures, paths, strict=True):
            draft = dest.with_suffix(".tmp")  # outra requisição nunca lê uma imagem pela metade
            picture.save(draft, "JPEG", quality=86)
            draft.replace(dest)
    return paths


def _shots(script: dict, size: tuple[int, int]) -> dict[tuple[int, int], object]:
    from PIL import Image  # noqa: PLC0415

    from app.studio_art.brick.film import Film  # noqa: PLC0415

    film, out = Film(script, estimate(script), size, samples=8), {}
    try:
        for i, s in enumerate(film.shots):
            film.open(i)
            out[s["line"], s["part"]] = Image.fromarray(film.frame(s["dur"] * 0.72)).copy()
    finally:
        film.close()
    return out


def stills(raw: dict, folder: Path, before: Callable[[], None] = lambda: None) -> list[Path]:
    """Um quadro por plano, na ordem do roteiro, sem gerar as vozes."""
    script = spec.clean(raw)
    order = [(i, j) for i, q in enumerate(script["lines"]) for j in range(len(q["shots"]))]

    def draw() -> list:
        made, out = _shots(script, (270, 480)), []
        for k in order:  # plano curtíssimo se junta ao anterior no filme: mostra o mesmo quadro
            out.append(made.get(k) or (out[-1] if out else next(iter(made.values()))))
        return out

    return _cached("plano", script, len(order), folder, before, draw)


def portraits(raw: dict, folder: Path, before: Callable[[], None] = lambda: None) -> list[Path]:
    """Cada personagem de corpo inteiro, no mundo da história (sem objetos, para ser rápido)."""
    script = spec.clean(raw)
    pose = {"do": "acena", "feel": "feliz", "faces": "camera"}
    stage = {
        **{k: raw.get(k) for k in ("world", "cast", "seed")},
        "lines": [
            {
                "who": "narrador",
                "text": "olá pessoal tudo bem",
                "shots": [{"cam": "corpo", "look": "claro", "actors": [{"who": c["id"], **pose}]}],
            }
            for c in script["cast"]
        ],
    }
    key = [script["cast"], script["world"]]
    return _cached(
        "elenco",
        key,
        len(script["cast"]),
        folder,
        before,
        lambda: list(_shots(spec.clean(stage), (270, 480)).values()),
    )


def giant_picture(raw: dict, folder: Path, before: Callable[[], None] = lambda: None) -> Path:
    from app.studio_art.brick.film import giant_views  # noqa: PLC0415

    giant = raw.get("giant")
    return _cached("gigante", giant, 1, folder, before, lambda: [giant_views(giant, 480)])[0]
