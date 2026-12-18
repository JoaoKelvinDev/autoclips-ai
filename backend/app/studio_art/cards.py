"""Artes do modo história (Fase 0.7F-2): celular com mensagem, abertura do episódio e “CONTINUA…”.

Tudo desenhado com Pillow uma vez por cena (em cache) e colado por quadro pelo compositor.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONTS_DIR = Path(__file__).resolve().parents[2] / "assets" / "fonts"
INK = (27, 27, 27)
WHITE = (255, 255, 255)
YELLOW = (255, 215, 0)
RED = (230, 57, 70)


@lru_cache(maxsize=32)
def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS_DIR / f"Poppins-{name}.ttf"), size)


def _wrap(text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    lines: list[str] = []
    for word in text.split():
        if lines and font.getlength(f"{lines[-1]} {word}") <= max_width:
            lines[-1] = f"{lines[-1]} {word}"
        else:
            lines.append(word)
    return lines


def _fit(text: str, name: str, max_width: int, start: int, minimum: int, max_lines: int) -> tuple:
    size = start
    while True:
        font = _font(name, size)
        lines = _wrap(text, font, max_width)
        if (
            len(lines) <= max_lines and all(font.getlength(x) <= max_width for x in lines)
        ) or size <= minimum:
            return font, lines
        size -= 4


def _photo(key: str, width: int) -> Image.Image:
    """“Foto” tirada escondida: o cenário pedido com o casal (Ana e Léo) lado a lado."""
    from app.studio_art import character_image  # noqa: PLC0415
    from app.studio_art.worlds import location_for  # noqa: PLC0415

    height = round(width * 0.75)
    loc = location_for(key, 540, 960)
    if loc is not None:
        frame = loc.frame(0.0)
        crop = frame.crop((0, 960 * 0.3, 540, 960 * 0.3 + 540 * 0.75)).resize((width, height))
    else:
        crop = Image.new("RGB", (width, height), (60, 70, 90))
    img = crop.convert("RGBA")
    size = round(width * 0.34)
    for kind, cx in (("woman", 0.38), ("man", 0.62)):
        ch = character_image(kind, size, False, "neutral", kind == "man")
        img.paste(ch, (round(width * cx - ch.width / 2), round(height * 0.95 - ch.height)), ch)
    # moldura e “granulado” de foto de longe: leve escurecida
    shade = Image.new("RGBA", img.size, (0, 0, 0, 50))
    img = Image.alpha_composite(img, shade)
    ImageDraw.Draw(img).rectangle([0, 0, width - 1, height - 1], outline=WHITE, width=max(3, width // 90))
    return img


@lru_cache(maxsize=16)
def phone_screen(message: str, contact: str, clock: str, photo: str, width: int) -> Image.Image:
    """Celular em pé com a conversa aberta: contato no topo, foto (opcional) e o balão da mensagem."""
    pw = round(width * 0.7)
    ph = round(pw * 1.85)
    border = round(pw * 0.045)
    img = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(
        [0, 0, pw - 1, ph - 1], radius=round(pw * 0.12), fill=(*INK, 255), outline=(70, 70, 80, 255), width=6
    )
    sx0, sy0, sx1, sy1 = border, border, pw - border, ph - border
    d.rounded_rectangle([sx0, sy0, sx1, sy1], radius=round(pw * 0.09), fill=(17, 24, 39, 255))
    # barra de status e cabeçalho do contato
    small = _font("SemiBold", round(pw * 0.045))
    if clock:
        d.text((sx0 + pw * 0.08, sy0 + pw * 0.03), clock, font=small, fill=(*WHITE, 255))
    d.rounded_rectangle(
        [pw * 0.38, sy0 + pw * 0.025, pw * 0.62, sy0 + pw * 0.075], radius=round(pw * 0.03), fill=(*INK, 255)
    )
    head_y = sy0 + pw * 0.13
    d.line([(sx0, head_y + pw * 0.16), (sx1, head_y + pw * 0.16)], fill=(55, 65, 81, 255), width=3)
    r = round(pw * 0.06)
    ax, ay = sx0 + pw * 0.1, head_y + pw * 0.08
    d.ellipse([ax - r, ay - r, ax + r, ay + r], fill=(107, 114, 128, 255))
    d.text((ax, ay), "?", font=_font("ExtraBold", round(r * 1.3)), fill=(*WHITE, 255), anchor="mm")
    name_font, name_lines = _fit(
        contact, "ExtraBold", round(pw * 0.66), round(pw * 0.055), round(pw * 0.038), 1
    )
    d.text((ax + r * 1.6, ay), name_lines[0], font=name_font, fill=(*WHITE, 255), anchor="lm")
    # conteúdo: foto + balão, alinhados à esquerda (mensagem recebida)
    y = head_y + pw * 0.26
    inner = sx1 - sx0
    if photo:
        pic = _photo(photo, round(inner * 0.78))
        img.paste(pic, (round(sx0 + inner * 0.06), round(y)), pic)
        y += pic.height + pw * 0.04
    font, lines = _fit(message, "SemiBold", round(inner * 0.68), round(pw * 0.075), round(pw * 0.045), 6)
    ascent, descent = font.getmetrics()
    lh = ascent + descent
    pad = round(pw * 0.04)
    bw = max(round(font.getlength(x)) for x in lines) + pad * 2
    bh = lh * len(lines) + pad * 2
    bx = sx0 + inner * 0.06
    d.rounded_rectangle([bx, y, bx + bw, y + bh], radius=round(pad * 1.2), fill=(55, 65, 81, 255))
    for i, ln in enumerate(lines):
        d.text((bx + pad, y + pad + i * lh), ln, font=font, fill=(*WHITE, 255))
    d.text(
        (bx + 4, y + bh + pw * 0.012),
        "agora",
        font=_font("SemiBold", round(pw * 0.035)),
        fill=(156, 163, 175, 255),
    )
    return img


@lru_cache(maxsize=8)
def episode_card(series: str, episode: str, title: str, width: int) -> Image.Image:
    """Abertura: nome da série pequeno, “EPISÓDIO N” e o título do episódio grande."""
    max_w = round(width * 0.82)
    rows: list[tuple[ImageFont.FreeTypeFont, list[str], tuple, int]] = []
    if series:
        f, ln = _fit(series.upper(), "SemiBold", max_w, round(width * 0.05), round(width * 0.035), 2)
        rows.append((f, ln, (200, 205, 220), round(width * 0.01)))
    if episode:
        f, ln = _fit(episode.upper(), "ExtraBold", max_w, round(width * 0.06), round(width * 0.04), 1)
        rows.append((f, ln, RED, round(width * 0.015)))
    if title:
        f, ln = _fit(title, "Black", max_w, round(width * 0.12), round(width * 0.06), 3)
        rows.append((f, ln, YELLOW, 0))
    return _stack(rows, width, line=True)


@lru_cache(maxsize=8)
def continue_card(next_title: str, cta: str, width: int, *, credit: str = "") -> Image.Image:
    """Fim do episódio: “CONTINUA…”, o título da próxima parte, o convite para comentar e o crédito."""
    max_w = round(width * 0.82)
    rows = []
    f, ln = _fit("CONTINUA…", "Black", max_w, round(width * 0.15), round(width * 0.08), 1)
    rows.append((f, ln, YELLOW, round(width * 0.03)))
    if next_title:
        f, ln = _fit(next_title, "ExtraBold", max_w, round(width * 0.065), round(width * 0.04), 3)
        rows.append((f, ln, WHITE, round(width * 0.04)))
    if cta:
        f, ln = _fit(cta, "SemiBold", max_w, round(width * 0.05), round(width * 0.035), 3)
        rows.append((f, ln, (200, 205, 220), 0))
    if credit:  # vídeo de origem, discreto no pé do cartão
        if rows:
            f0, ln0, c0, _ = rows[-1]
            rows[-1] = (f0, ln0, c0, round(width * 0.05))
        f, ln = _fit(credit, "SemiBold", max_w, round(width * 0.032), round(width * 0.024), 2)
        rows.append((f, ln, (150, 158, 178), 0))
    return _stack(rows, width, line=False, bubble=bool(cta), bubble_at=len(rows) - 2 if credit else None)


def _stack(rows: list, width: int, *, line: bool, bubble: bool = False, bubble_at: int | None = None) -> Image.Image:
    heights = [sum(f.getmetrics()) * len(ln) + gap for f, ln, _, gap in rows]
    if line and len(rows) > 1:
        heights[-2] += round(width * 0.04)
    total = sum(heights) + round(width * 0.04)
    img = Image.new("RGBA", (width, total), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    y = 0
    for i, (f, ln, color, gap) in enumerate(rows):
        lh = sum(f.getmetrics())
        last = i == (len(rows) - 1 if bubble_at is None else bubble_at)
        if bubble and last:  # CTA numa “pílula” de comentário
            bw = max(f.getlength(x) for x in ln) + width * 0.08
            d.rounded_rectangle(
                [(width - bw) / 2, y - width * 0.015, (width + bw) / 2, y + lh * len(ln) + width * 0.015],
                radius=round(lh * 0.5),
                fill=(*INK, 230),
                outline=(*WHITE, 255),
                width=4,
            )
        for j, x in enumerate(ln):
            stroke = max(3, round(f.size * 0.07))
            d.text(
                (width / 2, y + j * lh),
                x,
                font=f,
                fill=(*color, 255),
                anchor="ma",
                stroke_width=stroke,
                stroke_fill=(*INK, 255),
            )
        y += lh * len(ln) + gap
        if line and i == len(rows) - 2:
            d.line(
                [(width * 0.35, y + width * 0.015), (width * 0.65, y + width * 0.015)],
                fill=(*RED, 255),
                width=6,
            )
            y += round(width * 0.04)
    return img
