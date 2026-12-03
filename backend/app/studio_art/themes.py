"""Cenários do Studio: fundo com cor e padrão conforme o assunto do vídeo.

Cada tema tem um degradê escuro (para o texto amarelo e os personagens saltarem) e um padrão sutil
desenhado com Pillow. ``detect_theme`` escolhe o tema pelas palavras do roteiro; sem pistas, usa
``tech`` (o azul-marinho com pontos da Fase 0.7B).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from app.services.news.text import fold

FONTS_DIR = Path(__file__).resolve().parents[2] / "assets" / "fonts"


@dataclass(frozen=True, slots=True)
class Theme:
    label: str
    top: tuple[int, int, int]
    bottom: tuple[int, int, int]
    accent: tuple[int, int, int]  # cor do padrão
    ground: tuple[int, int, int]  # sombra do chão
    pattern: str
    keywords: tuple[str, ...]


THEMES: dict[str, Theme] = {
    "tech": Theme(
        "Tecnologia (azul)",
        (14, 27, 61),
        (8, 16, 38),
        (36, 56, 104),
        (5, 10, 26),
        "dots",
        (
            "internet",
            "celular",
            "aplicativo",
            "hacker",
            "senha",
            "dados",
            "inteligencia artificial",
            "golpe digital",
            "computador",
            "tecnologia",
            "rede social",
            "whatsapp",
            "site",
        ),
    ),
    "money": Theme(
        "Dinheiro (verde)",
        (10, 52, 38),
        (5, 28, 20),
        (24, 88, 64),
        (2, 16, 11),
        "coins",
        (
            "dinheiro",
            "salario",
            "preco",
            "inflacao",
            "juros",
            "banco",
            "pix",
            "imposto",
            "economia",
            "investiment",
            "reais",
            "bolsa",
            "divida",
            "credito",
            "emprestimo",
            "aposentad",
            "inss",
        ),
    ),
    "health": Theme(
        "Saúde (turquesa)",
        (8, 64, 72),
        (4, 36, 42),
        (22, 104, 112),
        (2, 20, 24),
        "plus",
        (
            "saude",
            "hospital",
            "medic",
            "vacina",
            "doenca",
            "remedio",
            "sus",
            "dengue",
            "virus",
            "tratamento",
            "paciente",
            "gripe",
            "covid",
        ),
    ),
    "alert": Theme(
        "Alerta (vermelho)",
        (70, 14, 22),
        (38, 6, 12),
        (88, 22, 32),
        (20, 3, 6),
        "stripes",
        (
            "alerta",
            "perigo",
            "urgente",
            "crime",
            "morte",
            "ataque",
            "incendio",
            "tragedia",
            "acidente",
            "policia",
            "preso",
            "violencia",
            "enchente",
            "desastre",
        ),
    ),
    "sports": Theme(
        "Esporte (roxo)",
        (46, 20, 84),
        (24, 10, 48),
        (78, 44, 128),
        (12, 4, 26),
        "rings",
        (
            "futebol",
            "jogo",
            "campeonato",
            "copa",
            "time",
            "esporte",
            "gol",
            "jogador",
            "olimpiad",
            "campeao",
            "selecao",
            "partida",
        ),
    ),
    "politics": Theme(
        "Política (vinho)",
        (56, 20, 46),
        (30, 10, 26),
        (90, 40, 76),
        (16, 4, 14),
        "stars",
        (
            "governo",
            "presidente",
            "eleicao",
            "congresso",
            "senado",
            "ministro",
            "lei",
            "stf",
            "deputado",
            "voto",
            "politica",
            "prefeito",
            "camara",
        ),
    ),
    "education": Theme(
        "Educação (índigo)",
        (30, 32, 86),
        (16, 18, 52),
        (40, 43, 104),
        (8, 8, 28),
        "grid",
        (
            "escola",
            "enem",
            "estudante",
            "aluno",
            "professor",
            "universidade",
            "faculdade",
            "educacao",
            "prova",
            "vestibular",
            "curso",
            "aprender",
        ),
    ),
}
DEFAULT_THEME = "tech"


def detect_theme(text: str) -> str:
    """Tema com mais palavras-chave no texto; empate ou nada → ``tech``."""
    padded = f" {fold(text or '')} "
    scores = {k: sum(padded.count(w) for w in t.keywords) for k, t in THEMES.items()}
    best = max(scores, key=lambda k: (scores[k], k == DEFAULT_THEME))
    return best if scores[best] else DEFAULT_THEME


def resolve_theme(selected: str | None, text: str) -> str:
    """Tema ou mundo (Fase 0.7D) efetivo. Em "auto", um mundo só vence com pistas fortes no texto."""
    from app.studio_art.worlds import detect_world, public_worlds

    if selected and (selected in THEMES or selected in public_worlds()):
        return selected
    return detect_world(text) or detect_theme(text)


@lru_cache(maxsize=16)
def theme_background(key: str, width: int, height: int) -> Image.Image:
    t = THEMES.get(key, THEMES[DEFAULT_THEME])
    img = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(img)
    for y in range(height):
        k = y / (height - 1)
        draw.line(
            [(0, y), (width, y)],
            fill=tuple(round(a + (b - a) * k) for a, b in zip(t.top, t.bottom, strict=True)),
        )
    _PATTERNS[t.pattern](draw, width, height, t.accent)
    return img


# --- padrões ---------------------------------------------------------------------------------------


def _grid_points(width: int, height: int, step: int, offset_rows: bool = True):  # noqa: ANN202
    for row, gy in enumerate(range(step // 2, height, step)):
        shift = step // 2 if offset_rows and row % 2 else 0
        for gx in range(step // 2 + shift, width + step, step):
            yield gx, gy


def _dots(draw: ImageDraw.ImageDraw, w: int, h: int, c: tuple[int, int, int]) -> None:
    step, r = round(w / 14), max(2, round(w / 360))
    for x, y in _grid_points(w, h, step):
        draw.ellipse([x - r, y - r, x + r, y + r], fill=c)


def _plus(draw: ImageDraw.ImageDraw, w: int, h: int, c: tuple[int, int, int]) -> None:
    step, arm, thick = round(w / 9), round(w / 70), max(2, round(w / 300))
    for x, y in _grid_points(w, h, step):
        draw.rectangle([x - arm, y - thick, x + arm, y + thick], fill=c)
        draw.rectangle([x - thick, y - arm, x + thick, y + arm], fill=c)


def _coins(draw: ImageDraw.ImageDraw, w: int, h: int, c: tuple[int, int, int]) -> None:
    step = round(w / 7)
    font = ImageFont.truetype(str(FONTS_DIR / "Poppins-ExtraBold.ttf"), round(w / 22))
    for x, y in _grid_points(w, h, step):
        draw.text((x, y), "$", font=font, fill=c, anchor="mm")


def _stripes(draw: ImageDraw.ImageDraw, w: int, h: int, c: tuple[int, int, int]) -> None:
    gap, thick = round(w / 8), max(6, round(w / 60))
    for x0 in range(-h, w + h, gap):
        draw.line([(x0, h), (x0 + h, 0)], fill=c, width=thick)


def _rings(draw: ImageDraw.ImageDraw, w: int, h: int, c: tuple[int, int, int]) -> None:
    cx, cy = w / 2, h * 0.42
    thick = max(3, round(w / 200))
    for i in range(1, 14):
        r = i * w / 7
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=c, width=thick)


def _stars(draw: ImageDraw.ImageDraw, w: int, h: int, c: tuple[int, int, int]) -> None:
    step, r = round(w / 7), round(w / 70)
    for x, y in _grid_points(w, h, step):
        pts = []
        for i in range(10):
            ang = -math.pi / 2 + i * math.pi / 5
            rr = r if i % 2 == 0 else r * 0.45
            pts.append((x + rr * math.cos(ang), y + rr * math.sin(ang)))
        draw.polygon(pts, fill=c)


def _grid(draw: ImageDraw.ImageDraw, w: int, h: int, c: tuple[int, int, int]) -> None:
    step, thick = round(w / 12), max(1, round(w / 540))
    for x in range(0, w, step):
        draw.line([(x, 0), (x, h)], fill=c, width=thick)
    for y in range(0, h, step):
        draw.line([(0, y), (w, y)], fill=c, width=thick)


_PATTERNS = {
    "dots": _dots,
    "plus": _plus,
    "coins": _coins,
    "stripes": _stripes,
    "rings": _rings,
    "stars": _stars,
    "grid": _grid,
}
