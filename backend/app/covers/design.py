"""Capas 1080x1920 no estilo de cada vídeo (Fase C-1, Pillow, sem IA e sem custo).

Cada estilo trata o quadro (cor, contraste) e desenha o texto do seu jeito:

* ``game``: ação de jogo — cores saturadas, faixas diagonais, letra condensada inclinada.
* ``cartoon``: desenho/animação — explosão colorida, letra arredondada com contorno duplo.
* ``talk``: podcast/conversa — fundo escurecido embaixo, letra pesada, palavra-chave num bloco.
* ``news``: notícia — faixa de manchete atravessando a tela.
* ``sports``: esporte — barras diagonais, letra condensada itálica.
* ``default``: qualquer vídeo — branco e amarelo com contorno grosso (como a legenda "bold").

O perfil do TikTok mostra a capa cortada (mais quadrada), então o texto fica sempre na área central
(``SAFE_TOP``..``SAFE_BOTTOM``). Inspirado em gêneros, nunca em marcas: nada de logos ou fontes oficiais.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

from app.covers.frames import palette

W, H = 1080, 1920
SAFE_TOP, SAFE_BOTTOM = 330, 1590  # o que aparece no corte 3:4 da grade do perfil, com folga
FONTS = Path(__file__).resolve().parents[2] / "assets" / "fonts"

STYLES = {
    "game": "Jogo / ação",
    "cartoon": "Desenho / animação",
    "talk": "Podcast / conversa",
    "news": "Notícia",
    "sports": "Esporte",
    "default": "Padrão",
}
_FONT_FILES = {
    "game": "Anton-Regular.ttf",
    "cartoon": "LuckiestGuy-Regular.ttf",
    "talk": "Poppins-Black.ttf",
    "news": "Anton-Regular.ttf",
    "sports": "Anton-Regular.ttf",
    "default": "Poppins-Black.ttf",
}
WHITE, BLACK, YELLOW = (255, 255, 255), (12, 12, 14), (255, 214, 10)


@lru_cache(maxsize=64)
def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / name), size)


# --------------------------------------------------------------------------- texto
def clean_text(text: str, max_words: int = 6) -> list[str]:
    words = [w for w in re.split(r"\s+", (text or "").strip()) if w]
    return [w.upper() for w in words[:max_words]] or ["ASSISTA"]


def emphasis_index(words: list[str]) -> int:
    """Palavra de destaque: a que tem número; senão a mais longa (desempate: a última)."""
    for i, w in enumerate(words):
        if any(ch.isdigit() for ch in w):
            return i
    best = max(range(len(words)), key=lambda i: (len(re.sub(r"\W", "", words[i])), i))
    return best


def _wrap(words: list[str], font_name: str, max_w: int, max_lines: int, size: int, min_size: int):
    """Maior fonte em que as palavras cabem em ``max_lines`` linhas de até ``max_w`` px."""
    while size >= min_size:
        font = _font(font_name, size)
        space = font.getlength(" ")
        lines: list[list[int]] = [[]]
        width = 0.0
        ok = True
        for i, w in enumerate(words):
            wl = font.getlength(w)
            if wl > max_w:
                ok = False
                break
            add = wl if not lines[-1] else space + wl
            if width + add > max_w and lines[-1]:
                lines.append([i])
                width = wl
            else:
                lines[-1].append(i)
                width += add
        if ok and len(lines) <= max_lines:
            return font, lines
        size -= 6
    font = _font(font_name, min_size)
    return font, [[i] for i in range(len(words))][:max_lines]


@dataclass(slots=True)
class TextStyle:
    fill: tuple
    accent: tuple
    stroke: int = 0
    stroke_fill: tuple = BLACK
    outer_stroke: int = 0  # contorno extra por fora (desenho)
    outer_fill: tuple = WHITE
    shadow: tuple | None = None  # (dx, dy, cor)
    line_gap: float = 0.02
    highlight_box: tuple | None = None  # cor do bloco atrás da palavra de destaque (talk)
    box_text: tuple = BLACK


def text_block(words: list[str], lines: list[list[int]], font, st: TextStyle, emph: int) -> Image.Image:
    """Bloco de texto em RGBA (transparente), centralizado, pronto para inclinar/girar."""
    space = font.getlength(" ")
    asc, desc = font.getmetrics()
    lh = asc + desc
    gap = int(lh * st.line_gap)
    pad = st.stroke + st.outer_stroke + 40 + (max(abs(st.shadow[0]), abs(st.shadow[1])) if st.shadow else 0)
    widths = [sum(font.getlength(words[i]) for i in ln) + space * (len(ln) - 1) for ln in lines]
    bw = int(max(widths) + pad * 2)
    bh = int(lh * len(lines) + gap * (len(lines) - 1) + pad * 2)
    img = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    def each_word():  # (x, y, índice)
        y = pad
        for ln, lw in zip(lines, widths, strict=True):
            x = (bw - lw) / 2
            for i in ln:
                yield x, y, i
                x += font.getlength(words[i]) + space
            y += lh + gap

    if st.highlight_box:
        for x, y, i in each_word():
            if i == emph:
                wl = font.getlength(words[i])
                d.rounded_rectangle(
                    (x - 22, y + lh * 0.08, x + wl + 22, y + lh * 0.98), radius=18, fill=st.highlight_box
                )
    if st.shadow:
        dx, dy, sc = st.shadow
        for x, y, i in each_word():
            d.text((x + dx, y + dy), words[i], font=font, fill=sc, stroke_width=st.stroke, stroke_fill=sc)
    if st.outer_stroke:
        for x, y, i in each_word():
            d.text(
                (x, y),
                words[i],
                font=font,
                fill=st.outer_fill,
                stroke_width=st.stroke + st.outer_stroke,
                stroke_fill=st.outer_fill,
            )
    for x, y, i in each_word():
        boxed = st.highlight_box and i == emph
        color = st.box_text if boxed else (st.accent if i == emph else st.fill)
        d.text(
            (x, y),
            words[i],
            font=font,
            fill=color,
            stroke_width=0 if boxed else st.stroke,
            stroke_fill=st.stroke_fill,
        )
    return img


def _paste_center(canvas: Image.Image, layer: Image.Image, cx: int, cy: int) -> None:
    canvas.alpha_composite(layer, (int(cx - layer.width / 2), int(cy - layer.height / 2)))


def _shear(layer: Image.Image, k: float) -> Image.Image:
    """Itálico: inclina o bloco (k > 0 deita para a direita)."""
    extra = int(abs(k) * layer.height)
    return layer.transform(
        (layer.width + extra, layer.height),
        Image.Transform.AFFINE,
        (1, k, -extra if k > 0 else 0, 0, 1, 0),
        resample=Image.Resampling.BICUBIC,
    )


def _fit_block(layer: Image.Image, max_w: int, max_h: int) -> Image.Image:
    scale = min(1.0, max_w / layer.width, max_h / layer.height)
    if scale < 1.0:
        layer = layer.resize((int(layer.width * scale), int(layer.height * scale)), Image.Resampling.LANCZOS)
    return layer


# --------------------------------------------------------------------------- fundo
def fill_frame(frame: Image.Image) -> Image.Image:
    """Quadro preenchendo 9:16 (corte central)."""
    return ImageOps.fit(frame.convert("RGB"), (W, H), Image.Resampling.LANCZOS, centering=(0.5, 0.42))


def _vignette(img: Image.Image, strength: float = 0.55) -> Image.Image:
    mask = Image.new("L", (W // 8, H // 8), 0)
    d = ImageDraw.Draw(mask)
    d.ellipse((-W // 16, -H // 20, W // 8 + W // 16, H // 8 + H // 20), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(18)).resize((W, H))
    dark = Image.new("RGB", (W, H), BLACK)
    return Image.composite(img, Image.blend(img, dark, strength), mask)


def _gradient(img: Image.Image, top: int, color: tuple = BLACK, alpha: int = 215) -> Image.Image:
    """Escurece de ``top`` para baixo (texto legível sobre qualquer quadro)."""
    grad = Image.new("L", (1, H), 0)
    for y in range(top, H):
        grad.putpixel((0, y), int(alpha * min((y - top) / 420, 1.0)))
    grad = grad.resize((W, H))
    return Image.composite(Image.new("RGB", (W, H), color), img, grad)


def _starburst(d: ImageDraw.ImageDraw, cx: int, cy: int, r_out: int, r_in: int, fill, outline) -> None:
    pts = []
    n = 14
    for k in range(n * 2):
        ang = math.pi * k / n - math.pi / 2
        r = r_out if k % 2 == 0 else r_in
        pts.append((cx + r * math.cos(ang) * 1.15, cy + r * math.sin(ang) * 0.82))
    d.polygon(pts, fill=fill, outline=outline, width=12)


# --------------------------------------------------------------------------- estilos
def _game(bg: Image.Image, words: list[str], pal: dict) -> Image.Image:
    bg = ImageEnhance.Contrast(ImageEnhance.Color(bg).enhance(1.55)).enhance(1.25)
    bg = _vignette(bg, 0.6)
    canvas = bg.convert("RGBA")
    # 2 linhas grandes ficam melhores que 3 apertadas: tenta 2 antes de aceitar 3
    font, lines = _wrap(words, _FONT_FILES["game"], 960, 2, 260, 150)
    if len(lines) > 2 or font.size < 160:
        font, lines = _wrap(words, _FONT_FILES["game"], 960, 3, 240, 120)
    st = TextStyle(WHITE, pal["accent"], stroke=11, shadow=(18, 18, (*BLACK, 255)), line_gap=-0.08)
    layer = _shear(text_block(words, lines, font, st, emphasis_index(words)), 0.16).rotate(
        4, resample=Image.Resampling.BICUBIC, expand=True
    )
    layer = _fit_block(layer, 1070, 820)
    cy = SAFE_BOTTOM - 70 - layer.height // 2
    half = layer.height // 2 - 30
    over = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    d.polygon(
        [(0, cy - half + 70), (W, cy - half - 60), (W, cy + half - 40), (0, cy + half + 90)],
        fill=(*BLACK, 200),
    )
    d.polygon(
        [(0, cy + half + 90), (W, cy + half - 40), (W, cy + half), (0, cy + half + 130)],
        fill=(*pal["accent"], 255),
    )
    canvas.alpha_composite(over)
    _paste_center(canvas, layer, W // 2, cy)
    return canvas


def _cartoon(bg: Image.Image, words: list[str], pal: dict) -> Image.Image:
    bg = ImageEnhance.Brightness(ImageEnhance.Color(bg).enhance(1.35)).enhance(1.05)
    canvas = bg.convert("RGBA")
    over = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    cy = 1200
    _starburst(d, W // 2, cy, 470, 330, (*pal["accent"], 255), (*BLACK, 255))
    canvas.alpha_composite(over)
    font, lines = _wrap(words, _FONT_FILES["cartoon"], 780, 3, 170, 90)
    st = TextStyle(WHITE, YELLOW if pal["accent"] != YELLOW else WHITE, stroke=12, outer_stroke=14,
                   outer_fill=WHITE, line_gap=0.0, shadow=(0, 14, (*BLACK, 255)))  # fmt: skip
    st.stroke_fill = BLACK
    layer = text_block(words, lines, font, st, emphasis_index(words)).rotate(
        -5, resample=Image.Resampling.BICUBIC, expand=True
    )
    _paste_center(canvas, _fit_block(layer, 1000, 600), W // 2, cy)
    return canvas


def _talk(bg: Image.Image, words: list[str], pal: dict) -> Image.Image:
    bg = _gradient(ImageEnhance.Contrast(bg).enhance(1.1), 760)
    canvas = bg.convert("RGBA")
    font, lines = _wrap(words, _FONT_FILES["talk"], 940, 3, 150, 80)
    st = TextStyle(WHITE, pal["accent"], stroke=6, highlight_box=(*pal["accent"], 255), box_text=BLACK)
    layer = _fit_block(text_block(words, lines, font, st, emphasis_index(words)), 1040, 560)
    _paste_center(canvas, layer, W // 2, SAFE_BOTTOM - 40 - layer.height // 2)
    return canvas


def _news(bg: Image.Image, words: list[str], pal: dict) -> Image.Image:
    bg = ImageEnhance.Color(bg).enhance(0.85)
    canvas = _gradient(bg, 900, BLACK, 160).convert("RGBA")
    font, lines = _wrap(words, _FONT_FILES["news"], 960, 2, 170, 90)
    st = TextStyle(WHITE, WHITE, stroke=0)
    layer = _fit_block(text_block(words, lines, font, st, -1), 1040, 420)
    band_h = layer.height + 20
    cy = 1300
    over = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    red = (214, 22, 40)
    d.rectangle((0, cy - band_h // 2, W, cy + band_h // 2), fill=(*red, 245))
    d.rectangle((0, cy - band_h // 2 - 16, W, cy - band_h // 2), fill=(*WHITE, 255))
    d.rectangle((0, cy + band_h // 2, W, cy + band_h // 2 + 10), fill=(*BLACK, 255))
    canvas.alpha_composite(over)
    _paste_center(canvas, layer, W // 2, cy)
    return canvas


def _sports(bg: Image.Image, words: list[str], pal: dict) -> Image.Image:
    bg = ImageEnhance.Contrast(ImageEnhance.Color(bg).enhance(1.3)).enhance(1.2)
    canvas = _gradient(bg, 950, BLACK, 190).convert("RGBA")
    over = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    for k, x in enumerate((-260, -150, 860, 970)):
        col = pal["accent"] if k % 2 == 0 else WHITE
        d.polygon([(x, H), (x + 90, H), (x + 470, 900), (x + 380, 900)], fill=(*col, 150))
    canvas.alpha_composite(over)
    font, lines = _wrap(words, _FONT_FILES["sports"], 920, 3, 220, 110)
    st = TextStyle(WHITE, pal["accent"], stroke=9, shadow=(10, 10, (*BLACK, 230)), line_gap=-0.05)
    layer = _fit_block(_shear(text_block(words, lines, font, st, emphasis_index(words)), 0.22), 1040, 600)
    _paste_center(canvas, layer, W // 2, SAFE_BOTTOM - 60 - layer.height // 2)
    return canvas


def _default(bg: Image.Image, words: list[str], pal: dict) -> Image.Image:
    canvas = _gradient(_vignette(bg, 0.35), 820, BLACK, 170).convert("RGBA")
    font, lines = _wrap(words, _FONT_FILES["default"], 920, 3, 160, 84)
    st = TextStyle(WHITE, YELLOW, stroke=12, shadow=(0, 12, (*BLACK, 200)), line_gap=-0.06)
    layer = _fit_block(text_block(words, lines, font, st, emphasis_index(words)), 1040, 600)
    _paste_center(canvas, layer, W // 2, 1250)
    return canvas


_RENDER = {
    "game": _game,
    "cartoon": _cartoon,
    "talk": _talk,
    "news": _news,
    "sports": _sports,
    "default": _default,
}


def render_cover(
    frame: Image.Image, text: str, style: str = "default", pal: dict | None = None
) -> Image.Image:
    """Capa final 1080x1920 (RGB)."""
    fn = _RENDER.get(style, _default)
    bg = fill_frame(frame)
    return fn(bg, clean_text(text), pal or palette(frame)).convert("RGB")


def grid_preview(cover: Image.Image) -> Image.Image:
    """Como a capa aparece na grade do perfil (corte central 3:4)."""
    h = int(W * 4 / 3)
    top = (H - h) // 2
    return cover.crop((0, top, W, top + h))
