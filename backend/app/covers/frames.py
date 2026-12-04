"""Escolha do quadro da capa e das cores do vídeo (Fase C-1, tudo local).

* ``sample_frames``: tira quadros pequenos espalhados pelo trecho (FFmpeg, busca rápida).
* ``frame_score``: nitidez (variância do Laplaciano), exposição e contraste, para fugir de tela preta,
  quadro borrado de transição ou estourado.
* ``palette``: cor de destaque tirada do próprio quadro (a mais viva entre as dominantes), para a capa
  combinar com o vídeo.
"""

from __future__ import annotations

import colorsys
import io
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

SAMPLE_WIDTH = 360


@dataclass(slots=True)
class Candidate:
    t: float
    image: Image.Image
    score: float


def grab_frame(video: Path, t: float, width: int | None = None) -> Image.Image:
    """Um quadro em ``t`` segundos (``width`` reduz para análise; None = resolução original)."""
    vf = ["-vf", f"scale={width}:-2"] if width else []
    cmd = [
        "ffmpeg", "-v", "error", "-ss", f"{max(t, 0):.3f}", "-i", str(video),
        "-frames:v", "1", *vf, "-f", "image2pipe", "-vcodec", "png", "-",
    ]  # fmt: skip
    out = subprocess.run(cmd, capture_output=True, check=True, timeout=60).stdout  # noqa: S603 - lista fixa
    if not out:
        raise ValueError(f"sem quadro em {t:.2f}s")
    return Image.open(io.BytesIO(out)).convert("RGB")


def frame_score(img: Image.Image) -> float:
    g = np.asarray(img.convert("L"), dtype=np.float32)
    lap = -4 * g[1:-1, 1:-1] + g[:-2, 1:-1] + g[2:, 1:-1] + g[1:-1, :-2] + g[1:-1, 2:]
    sharp = float(lap.var())
    mean, std = float(g.mean()), float(g.std())
    exposure = 1.0 - min(abs(mean - 125) / 125, 1.0)  # meio-tom é o melhor
    contrast = min(std / 64, 1.0)
    hsv = np.asarray(img.convert("HSV"), dtype=np.float32)
    color = min(float(hsv[..., 1].mean()) / 160, 1.0)
    if mean < 25 or mean > 235 or std < 12:  # preto, branco ou chapado: quase nunca serve
        return 0.0
    return round(min(sharp / 400, 1.0) * 0.45 + exposure * 0.25 + contrast * 0.2 + color * 0.1, 4)


def sample_frames(video: Path, start: float, end: float, count: int = 10) -> list[Candidate]:
    span = max(end - start, 0.1)
    # evita as bordas do trecho (corte no meio de transição)
    times = [start + span * (0.08 + 0.84 * i / max(count - 1, 1)) for i in range(count)]
    out = []
    for t in times:
        try:
            img = grab_frame(video, t, SAMPLE_WIDTH)
        except (subprocess.SubprocessError, ValueError, OSError):
            continue
        out.append(Candidate(t=t, image=img, score=frame_score(img)))
    return out


def best_time(video: Path, start: float, end: float, count: int = 10) -> float:
    cands = sample_frames(video, start, end, count)
    if not cands:
        return start + (end - start) / 3
    return max(cands, key=lambda c: c.score).t


def palette(img: Image.Image) -> dict:
    """Cores do quadro: ``accent`` (viva, para destaques) e ``dark`` (para faixas e contornos)."""
    small = img.convert("RGB").resize((96, 96))
    q = small.quantize(colors=8, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()[: 8 * 3]
    counts = sorted(q.getcolors() or [], reverse=True)
    colors = [tuple(pal[i * 3 : i * 3 + 3]) for _, i in counts]

    def vivid(c: tuple) -> float:
        h, light, s = colorsys.rgb_to_hls(*(x / 255 for x in c))
        return s * (1 - abs(light - 0.55) * 1.6)

    best = max(colors, key=vivid) if colors else (255, 210, 0)
    h, light, s = colorsys.rgb_to_hls(*(x / 255 for x in best))
    if s < 0.35:  # vídeo sem cor forte: amarelo clássico de capa
        accent = (255, 214, 10)
    else:  # mesma cor, mais viva e clara o bastante para ler
        r, g, b = colorsys.hls_to_rgb(h, min(max(light, 0.52), 0.62), min(s * 1.35, 1.0))
        accent = (round(r * 255), round(g * 255), round(b * 255))
    dr, dg, db = colorsys.hls_to_rgb(h, 0.16, min(s, 0.7))
    return {"accent": accent, "dark": (round(dr * 255), round(dg * 255), round(db * 255)), "colors": colors}
