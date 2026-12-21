"""Textos do diorama: título, etiqueta do pedaço, placar, ganhos e balões (imagens Pillow com cache)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONTS_DIR = Path(__file__).resolve().parents[3] / "assets" / "fonts"
INK = "#14210F"
PANEL = "#17321F"
TEXT_COLORS = {"branco": "#FFFFFF", "vermelho": "#FF3B30", "amarelo": "#FFD21F", "verde": "#5BE36B"}


@lru_cache(maxsize=64)
def _font(size: int, name: str = "Black") -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS_DIR / f"Poppins-{name}.ttf"), max(8, size))


def _fit(text: str, size: int, limit: float, name: str = "Black") -> ImageFont.FreeTypeFont:
    """Maior fonte até ``size`` em que o texto cabe em ``limit`` pixels."""
    font = _font(size, name)
    width = font.getlength(text)
    return font if width <= limit else _font(int(size * limit / width), name)


def money(value: float, prefix: str = "R$ ") -> str:
    """12250 → ``R$ 12.250``; negativo vira ``- R$ 800``."""
    text = f"{abs(round(value)):,}".replace(",", ".")
    return f"{'- ' if value < 0 else ''}{prefix}{text}"


def short(value: float) -> str:
    """5000 → ``5 mil``; 1250 → ``1,25 mil``; 800 → ``800``."""
    v = abs(value)
    for unit, name in ((1_000_000, "mi"), (1000, "mil")):
        if v >= unit:
            text = f"{v / unit:.2f}".rstrip("0").rstrip(".").replace(".", ",")
            return f"{'-' if value < 0 else ''}{text} {name}"
    return f"{'-' if value < 0 else ''}{round(v)}"


@lru_cache(maxsize=128)
def outlined(text: str, size: int, color: str, limit: int) -> Image.Image:
    """Texto grande com contorno escuro (título e contas)."""
    text = text.replace(" ", "  ")  # o contorno grosso come o espaço entre as palavras
    font = _fit(text, size, limit)
    stroke = max(2, round(font.size * 0.13))
    left, top, right, bottom = font.getbbox(text, stroke_width=stroke)
    img = Image.new("RGBA", (int(right - left) + 4, int(bottom - top) + 4), (0, 0, 0, 0))
    ImageDraw.Draw(img).text(
        (2 - left, 2 - top), text, font=font, fill=color, stroke_width=stroke, stroke_fill=INK
    )
    return img


@lru_cache(maxsize=128)
def pill(text: str, size: int, fill: str, color: str, limit: int, border: str = "") -> Image.Image:
    """Etiqueta arredondada com um texto."""
    pad = round(size * 0.55)
    font = _fit(text, size, limit - 2 * pad)
    w, h = round(font.getlength(text)) + 2 * pad, round(size * 1.75)
    img = Image.new("RGBA", (w + 4, h + 4), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    line = max(2, round(size * 0.1)) if border else 0
    d.rounded_rectangle((2, 2, w, h), h * 0.36, fill=fill, outline=border or None, width=line)
    d.text((w / 2 + 1, h / 2 + 1), text, font=font, fill=color, anchor="mm")
    return img


@lru_cache(maxsize=32)
def plot_tag(number: int, name: str, detail: str, color: str, k: float, limit: int) -> Image.Image:
    """``(1) PEDAÇO 1 · HORTA`` com a linha de detalhes; ``number`` 0 = sem a bolinha (nome do lugar)."""
    big, small = round(42 * k), round(28 * k)
    r, pad = round(35 * k) if number else 0, round(24 * k)
    room = limit - 3 * pad - 2 * r
    f1, f2 = _fit(name, big, room), _fit(detail or " ", small, room, "SemiBold")
    w = round(max(f1.getlength(name), f2.getlength(detail))) + 3 * pad + 2 * r
    h = round((126 if detail else 96) * k)
    img = Image.new("RGBA", (w + 4, h + 4), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((2, 2, w, h), h * 0.4, fill=color, outline="#FFFFFF", width=max(2, round(5 * k)))
    cx, cy = 2 + pad + r, h / 2 + 1
    if number:
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill="#FFFFFF")
        d.text((cx, cy), str(number), font=_font(round(44 * k)), fill=color, anchor="mm")
    x = cx + r + pad
    d.text((x, h * (0.36 if detail else 0.5)), name, font=f1, fill="#FFFFFF", anchor="lm")
    if detail:
        d.text((x, h * 0.70), detail, font=f2, fill="#FFFFFF", anchor="lm")
    return img


@lru_cache(maxsize=64)
def scoreboard(
    label: str,
    value: str,
    note: str,
    slots: tuple[tuple[str, str], ...],
    width: int,
    k: float,
    negative: bool,
) -> Image.Image:
    """Placar de baixo. ``slots``: (texto, cor) por pedaço; texto vazio = ainda não revelado (``?``)."""
    pad, h = round(30 * k), round((178 if slots else 116) * k)
    img = Image.new("RGBA", (width + 4, h + 4), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((2, 2, width, h), 30 * k, fill=PANEL, outline="#FFFFFF", width=max(2, round(5 * k)))
    y = (56 if slots else 58) * k
    vfont = _fit(value, round(62 * k), width * 0.55)
    d.text((width - pad, y), value, font=vfont, fill="#FF6A5E" if negative else "#FFD21F", anchor="rm")
    room = width - 3 * pad - vfont.getlength(value)
    lfont = _fit(label, round(32 * k), room, "ExtraBold")
    d.text((pad, y - (14 * k if note else 0)), label, font=lfont, fill="#FFFFFF", anchor="lm")
    if note:
        nfont = _fit(note, round(23 * k), room, "SemiBold")
        d.text((pad, y + 20 * k), note, font=nfont, fill="#B9CDBD", anchor="lm")
    if slots:
        gap = 14 * k
        w = (width - 2 * pad - gap * (len(slots) - 1)) / len(slots)
        for i, (text, color) in enumerate(slots):
            x = pad + i * (w + gap)
            box = (x, 104 * k, x + w, 154 * k)
            d.rounded_rectangle(box, 14 * k, fill=color if text else "#2C4A34")
            font = _fit(text or "?", round(29 * k), w - 12 * k, "ExtraBold")
            fill = "#FFFFFF" if text else "#8FA895"
            d.text((x + w / 2, 129 * k), text or "?", font=font, fill=fill, anchor="mm")
    return img
