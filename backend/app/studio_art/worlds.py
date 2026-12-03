"""Mundos ilustrados (Fase 0.7D): cenários desenhados em camadas, com câmera e animações em loop.

Um *mundo* (ex.: ``medieval``) tem *locações* (castelo por fora, salão do trono, vila...). Cada locação é
uma pilha de camadas, do fundo para a frente. Quando a “câmera” desliza devagar, as camadas mais distantes
andam menos (``parallax``), o que dá profundidade. Elementos vivos (nuvens, bandeiras, pássaros) são
desenhados por quadro.

As camadas estáticas são SVG próprios (mesmo traço dos personagens), rasterizados uma vez com resvg e
guardados em cache; por quadro só há colagens e alguns polígonos.
"""

from __future__ import annotations

import io
import math
import random
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import lru_cache

from PIL import Image, ImageDraw

OUT = "#1B1B1B"
PAN_PX_PER_SECOND = 14  # deslocamento da câmera na camada mais próxima (px/s em 1080 de largura)
MARGIN = 0.12  # sobra lateral das camadas para a câmera deslizar


def _raster(svg: str) -> Image.Image:
    import resvg_py  # noqa: PLC0415

    return Image.open(io.BytesIO(bytes(resvg_py.svg_to_bytes(svg_string=svg)))).convert("RGBA")


def _s(fill: str, sw: int = 8) -> str:
    return f'fill="{fill}" stroke="{OUT}" stroke-width="{sw}" stroke-linejoin="round" stroke-linecap="round"'


# --- arte da Idade Média (viewBox 1000 de largura; a altura varia por camada) -----------------------------


def _mountains_svg() -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 300">'
        f'<path d="M-20 300 L90 120 L170 210 L300 60 L420 200 L520 110 L640 230 L760 80 L880 190 L1020 100 V300 Z" {_s("#6D7BA8", 6)}/>'
        '<path d="M300 60 L262 112 L292 100 L318 118 L338 92 Z" fill="#F1FAEE"/>'
        '<path d="M760 80 L726 126 L752 116 L776 130 L792 104 Z" fill="#F1FAEE"/>'
        "</svg>"
    )


def _hills_svg() -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 260">'
        f'<path d="M-20 260 V120 Q120 40 260 110 Q400 180 520 90 Q660 0 800 100 Q920 170 1020 90 V260 Z" {_s("#52B788", 7)}/>'
        + "".join(
            f'<circle cx="{x}" cy="{y}" r="{r}" {_s("#2D6A4F", 5)}/><rect x="{x - 4}" y="{y + r - 4}" width="8" height="16" fill="#6C584C"/>'
            for x, y, r in ((120, 100, 18), (160, 96, 14), (620, 70, 16), (880, 120, 18), (915, 118, 13))
        )
        + "</svg>"
    )


# Posições (em unidades do viewBox do castelo) dos mastros das bandeiras.
CASTLE_FLAGS = ((150, 40), (500, 0), (850, 40))


def _castle_svg() -> str:
    stone, dark, roof = "#CED4DA", "#868E96", "#9D0208"

    def tower(x: float, w: float, top: float) -> str:
        merlons = "".join(
            f'<rect x="{x + i * w / 4 + 4}" y="{top - 22}" width="{w / 4 - 8}" height="26" {_s(stone, 6)}/>'
            for i in range(4)
        )
        return (
            merlons
            + f'<rect x="{x}" y="{top}" width="{w}" height="{560 - top}" {_s(stone)}/>'
            + f'<path d="M{x - 10} {top} L{x + w / 2} {top - 120} L{x + w + 10} {top} Z" {_s(roof)}/>'
            + f'<rect x="{x + w / 2 - 14}" y="{top + 70}" width="28" height="46" rx="14" {_s(dark, 6)}/>'
        )

    wall_merlons = "".join(
        f'<rect x="{x}" y="232" width="34" height="30" {_s(stone, 6)}/>' for x in range(205, 800, 56)
    )
    bricks = "".join(
        f'<path d="M{x} {y} h40" stroke="{dark}" stroke-width="5" stroke-linecap="round"/>'
        for x, y in ((260, 330), (340, 380), (620, 330), (700, 400), (300, 460), (660, 470))
    )
    poles = "".join(
        f'<path d="M{x} {y + 120} V{y}" stroke="{OUT}" stroke-width="8" stroke-linecap="round"/>'
        for x, y in CASTLE_FLAGS
    )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 560">'
        + poles
        + f'<rect x="200" y="260" width="600" height="300" {_s(stone)}/>'
        + wall_merlons
        + bricks
        + tower(80, 140, 160)
        + tower(780, 140, 160)
        + tower(420, 160, 120)
        + f'<path d="M430 560 V450 Q500 370 570 450 V560 Z" {_s("#6C584C")}/>'
        + "".join(f'<path d="M{x} 420 V560" stroke="{OUT}" stroke-width="6"/>' for x in (465, 500, 535))
        + "</svg>"
    )


def _ground_svg() -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 700">'
        f'<path d="M-20 60 Q500 0 1020 60 V700 H-20 Z" {_s("#74C69D", 8)}/>'
        f'<path d="M430 30 Q500 20 570 30 L760 700 H240 Z" {_s("#D4A373", 7)}/>'
        + "".join(
            f'<ellipse cx="{x}" cy="{y}" rx="{rx}" ry="{rx * 0.45}" {_s("#B08968", 5)}/>'
            for x, y, rx in ((480, 110, 20), (530, 190, 26), (450, 300, 32), (560, 420, 38), (430, 560, 44))
        )
        + "".join(
            f'<path d="M{x} {y} l8 -22 l8 22 M{x + 18} {y} l6 -16 l6 16" fill="none" stroke="#2D6A4F" stroke-width="5" stroke-linecap="round"/>'
            for x, y in ((90, 160), (200, 300), (820, 200), (900, 380), (130, 520), (780, 560))
        )
        + "</svg>"
    )


def _bush_svg() -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 160">'
        f'<path d="M10 160 Q0 90 60 90 Q70 30 140 50 Q190 10 240 60 Q300 60 290 160 Z" {_s("#2D6A4F", 8)}/>'
        '<circle cx="90" cy="110" r="9" fill="#E63946"/><circle cx="200" cy="95" r="9" fill="#E63946"/>'
        '<circle cx="150" cy="130" r="9" fill="#E63946"/>'
        "</svg>"
    )


def _cloud_svg() -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 140">'
        f'<path d="M30 120 Q0 120 10 90 Q15 60 55 70 Q60 20 120 30 Q160 0 200 40 Q260 30 265 80 Q300 90 280 120 Z" {_s("#FFFFFF", 7)}/>'
        "</svg>"
    )


# --- motor --------------------------------------------------------------------------------------------


@dataclass(slots=True)
class Layer:
    image: Image.Image
    y: int  # topo da camada no quadro
    parallax: float  # 0 = parada (céu), 1 = anda junto com o chão
    x: int = 0  # posição horizontal base (antes da câmera)


# Efeito animado: desenhado por quadro depois da camada ``after`` (-1 = logo depois do céu).
Effect = Callable[[Image.Image, float, float], None]  # (canvas, t, pan)


@dataclass(slots=True)
class Location:
    key: str
    label: str
    width: int
    height: int
    sky: Image.Image
    layers: list[Layer] = field(default_factory=list)
    effects: list[tuple[int, Effect]] = field(default_factory=list)
    pan_scale: float = 1.0  # interiores: câmera mais contida
    shade: tuple[int, int, int] = (24, 56, 32)  # cor da sombra sob os personagens (chão)

    def frame(self, t: float, pan_direction: int = 1) -> Image.Image:
        """Quadro do cenário no instante ``t`` (sem personagens)."""
        canvas = self.sky.copy()
        pan = pan_direction * PAN_PX_PER_SECOND * self.pan_scale * (self.width / 1080) * t
        self._effects(-1, canvas, t, pan)
        for i, layer in enumerate(self.layers):
            canvas.paste(layer.image, (round(layer.x - pan * layer.parallax), layer.y), layer.image)
            self._effects(i, canvas, t, pan)
        return canvas

    def _effects(self, after: int, canvas: Image.Image, t: float, pan: float) -> None:
        for idx, fn in self.effects:
            if idx == after:
                fn(canvas, t, pan)


def _gradient(width: int, height: int, top: tuple, bottom: tuple, until: float = 1.0) -> Image.Image:
    img = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(img)
    stop = max(1, height * until)
    for y in range(height):
        k = min(1.0, y / stop)
        draw.line(
            [(0, y), (width, y)], fill=tuple(round(a + (b - a) * k) for a, b in zip(top, bottom, strict=True))
        )
    return img


def _svg_layer(svg: str, w_px: int, h_px: int | None = None) -> Image.Image:
    size = f'width="{w_px}" ' + (f'height="{h_px}" preserveAspectRatio="none" ' if h_px else "")
    return _raster(svg.replace("<svg ", f"<svg {size}", 1))


# --- efeitos ---------------------------------------------------------------------------------------------


def clouds_effect(items: list[tuple[Image.Image, float, float, float]], width: int) -> Effect:
    def fx(canvas: Image.Image, t: float, _pan: float) -> None:
        for img, x0, y, vel in items:
            span = width + img.width
            canvas.paste(img, (round((x0 + vel * t) % span - img.width), round(y)), img)

    return fx


def birds_effect(width: int, height: int) -> Effect:
    def fx(canvas: Image.Image, t: float, _pan: float) -> None:
        draw = ImageDraw.Draw(canvas)
        lw = max(3, round(width / 320))
        for k, (y0, speed, phase) in enumerate(((0.2, 70, 0.0), (0.24, 60, 0.4), (0.18, 80, 0.7))):
            span = width * 1.4
            x = (phase * span + speed * (width / 1080) * t) % span - width * 0.2
            y = height * y0 + math.sin(t * 2 + k) * height * 0.006
            flap = math.sin(t * 10 + k) * width * 0.008
            s = width * 0.018
            draw.line(
                [(x - s, y - flap), (x, y), (x + s, y - flap)], fill=(27, 27, 27), width=lw, joint="curve"
            )

    return fx


def flags_effect(
    points: list[tuple[float, float]], parallax: float, width: int, color=(255, 210, 63)
) -> Effect:
    """Bandeiras tremulando: polígono com onda que corre ao longo do pano."""

    def fx(canvas: Image.Image, t: float, pan: float) -> None:
        draw = ImageDraw.Draw(canvas)
        length, hgt = width * 0.075, width * 0.045
        for k, (px, py) in enumerate(points):
            x = px - pan * parallax
            top, bottom = [], []
            for i in range(11):
                u = i / 10
                wave = math.sin(t * 7 - u * 5 + k) * hgt * 0.18 * u
                top.append((x + u * length, py + wave))
                bottom.append((x + u * length * 0.96, py + hgt + wave))
            draw.polygon(
                top + bottom[::-1], fill=color, outline=(27, 27, 27), width=max(3, round(width / 300))
            )

    return fx


@lru_cache(maxsize=8)
def _glow(radius: int) -> Image.Image:
    img = Image.new("RGBA", (radius * 2, radius * 2), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    for i in range(radius, 0, -max(1, radius // 12)):
        a = round(70 * (1 - i / radius) ** 1.5)
        draw.ellipse([radius - i, radius - i, radius + i, radius + i], fill=(255, 190, 80, a))
    return img


def torches_effect(points: list[tuple[float, float]], parallax: float, width: int) -> Effect:
    """Chama tremeluzente com brilho suave em volta (sprite de brilho em cache)."""
    glow = _glow(round(width * 0.09))

    def fx(canvas: Image.Image, t: float, pan: float) -> None:
        draw = ImageDraw.Draw(canvas)
        for k, (px, py) in enumerate(points):
            x = px - pan * parallax
            flick = 0.85 + 0.15 * math.sin(t * 17 + k * 2.1) + 0.08 * math.sin(t * 31 + k)
            canvas.paste(glow, (round(x - glow.width / 2), round(py - glow.height / 2)), glow)
            fh, fw = width * 0.05 * flick, width * 0.022
            sway = math.sin(t * 9 + k) * fw * 0.25
            outer = [
                (x - fw, py),
                (x - fw * 0.6, py - fh * 0.5),
                (x + sway, py - fh),
                (x + fw * 0.6, py - fh * 0.5),
                (x + fw, py),
            ]
            draw.polygon(outer, fill=(247, 127, 0), outline=(27, 27, 27), width=max(2, round(width / 400)))
            inner = [(x - fw * 0.5, py), (x + sway * 0.6, py - fh * 0.6), (x + fw * 0.5, py)]
            draw.polygon(inner, fill=(255, 210, 63))

    return fx


@lru_cache(maxsize=8)
def _puffs(radius: int) -> tuple[Image.Image, ...]:
    out = []
    for i in range(8):
        r = round(radius * (0.6 + i * 0.12))
        a = round(170 * (1 - i / 8))
        img = Image.new("RGBA", (r * 2, r * 2), (0, 0, 0, 0))
        ImageDraw.Draw(img).ellipse([0, 0, r * 2 - 1, r * 2 - 1], fill=(225, 225, 225, a))
        out.append(img)
    return tuple(out)


def smoke_effect(points: list[tuple[float, float]], parallax: float, width: int, height: int) -> Effect:
    """Fumaça de chaminé: bolinhas que sobem, crescem e somem."""
    puffs = _puffs(round(width * 0.02))

    def fx(canvas: Image.Image, t: float, pan: float) -> None:
        for k, (px, py) in enumerate(points):
            for j in range(4):
                phase = (t * 0.35 + j / 4 + k * 0.13) % 1
                img = puffs[min(len(puffs) - 1, int(phase * len(puffs)))]
                x = px - pan * parallax + math.sin(phase * 4 + k) * width * 0.012 + phase * width * 0.03
                y = py - phase * height * 0.09
                canvas.paste(img, (round(x - img.width / 2), round(y - img.height / 2)), img)

    return fx


def particles_effect(width: int, height: int, *, kind: str, count: int = 14, seed: int = 1) -> Effect:
    """Folhas caindo (``leaves``) ou brasas subindo (``embers``), em loop."""
    rng = random.Random(seed)  # noqa: S311 - só para variar o desenho
    items = [(rng.random(), rng.random(), rng.uniform(0.6, 1.4), rng.random() * 6.28) for _ in range(count)]
    leaf_colors = [(233, 196, 106), (231, 111, 81), (244, 162, 97), (82, 183, 136)]

    def fx(canvas: Image.Image, t: float, _pan: float) -> None:
        draw = ImageDraw.Draw(canvas)
        for k, (x0, y0, speed, ph) in enumerate(items):
            if kind == "leaves":
                y = ((y0 + t * 0.07 * speed) % 1.1 - 0.05) * height * 0.75
                x = (x0 * width + math.sin(t * 1.5 * speed + ph) * width * 0.05) % width
                s = width * 0.012
                ang = math.sin(t * 3 + ph)
                dx, dy = s * math.cos(ang), s * 0.55 * math.sin(ang + 1.2)
                draw.polygon(
                    [
                        (x - dx, y - dy),
                        (x + dy * 0.6, y - s * 0.5),
                        (x + dx, y + dy),
                        (x - dy * 0.6, y + s * 0.5),
                    ],
                    fill=leaf_colors[k % len(leaf_colors)],
                    outline=(27, 27, 27),
                )
            else:  # brasas
                y = height * 0.66 - ((y0 + t * 0.09 * speed) % 1) * height * 0.55
                x = x0 * width + math.sin(t * 2 * speed + ph) * width * 0.02
                r = max(2, round(width * 0.004 * (1 + 0.5 * math.sin(t * 12 + ph))))
                draw.ellipse([x - r, y - r, x + r, y + r], fill=(255, 166 + k % 3 * 20, 60))

    return fx


def banners_effect(points: list[tuple[float, float]], parallax: float, width: int, height: int) -> Effect:
    """Estandartes pendurados balançando de leve (salão do trono)."""

    def fx(canvas: Image.Image, t: float, pan: float) -> None:
        draw = ImageDraw.Draw(canvas)
        bw, bh = width * 0.12, height * 0.2
        lw = max(3, round(width / 300))
        for k, (px, py) in enumerate(points):
            x = px - pan * parallax
            sway = math.sin(t * 1.6 + k * 1.3) * bw * 0.08
            pts = [
                (x - bw / 2, py),
                (x + bw / 2, py),
                (x + bw / 2 + sway, py + bh),
                (x + sway, py + bh * 0.82),
                (x - bw / 2 + sway, py + bh),
            ]
            draw.polygon(pts, fill=(157, 2, 8), outline=(27, 27, 27), width=lw)
            cx, cy, r = x + sway * 0.5, py + bh * 0.42, bw * 0.22
            draw.polygon(
                [(cx, cy - r), (cx + r * 0.8, cy), (cx, cy + r), (cx - r * 0.8, cy)],
                fill=(255, 210, 63),
                outline=(27, 27, 27),
                width=lw,
            )
            draw.rectangle(
                [x - bw / 2 - bw * 0.1, py - lw * 2, x + bw / 2 + bw * 0.1, py + lw],
                fill=(108, 88, 76),
                outline=(27, 27, 27),
            )

    return fx


# --- locações da Idade Média -------------------------------------------------------------------------------


def _clouds(width: int, height: int) -> Effect:
    cloud = _svg_layer(_cloud_svg(), round(width * 0.3))
    small = cloud.resize((round(cloud.width * 0.6), round(cloud.height * 0.6)), Image.LANCZOS)
    return clouds_effect(
        [
            (cloud, width * 0.05, height * 0.06, width * 0.025),
            (small, width * 0.6, height * 0.15, width * 0.04),
            (small, width * 1.1, height * 0.03, width * 0.03),
        ],
        width,
    )


@lru_cache(maxsize=8)
def medieval_castle(width: int, height: int) -> Location:
    """Castelo visto de fora, no fim de tarde (céu azul → laranja para o texto amarelo contrastar)."""
    sky = _gradient(width, height, (46, 92, 138), (244, 162, 97), 0.5)
    sun_r = width * 0.065
    ImageDraw.Draw(sky).ellipse(
        [width * 0.86 - sun_r, height * 0.25 - sun_r, width * 0.86 + sun_r, height * 0.25 + sun_r],
        fill=(255, 221, 120),
    )
    wide = round(width * (1 + MARGIN * 2))
    x0 = -round(width * MARGIN)
    mountains = _svg_layer(_mountains_svg(), wide)
    mountains = mountains.resize((mountains.width, round(mountains.height * 1.6)), Image.LANCZOS)
    hills = _svg_layer(_hills_svg(), wide)
    castle_w = round(width * 1.02)
    castle = _svg_layer(_castle_svg(), castle_w)
    ground = _svg_layer(_ground_svg(), wide)
    bush = _svg_layer(_bush_svg(), round(width * 0.34))

    ground_y = round(height * 0.6)
    castle_x = round(width * 0.5 - castle_w / 2)
    castle_y = ground_y - castle.height + round(height * 0.012)
    scale = castle_w / 1000
    layers = [
        Layer(mountains, round(height * 0.6) - mountains.height + round(height * 0.04), 0.15, x0),
        Layer(hills, ground_y - hills.height + round(height * 0.05), 0.35, x0),
        Layer(castle, castle_y, 0.55, castle_x),
        Layer(ground, ground_y, 1.0, x0),
        Layer(bush, height - bush.height + round(height * 0.02), 1.25, -round(width * 0.08)),
        Layer(
            bush.transpose(Image.FLIP_LEFT_RIGHT),
            height - bush.height + round(height * 0.03),
            1.25,
            round(width * 0.74),
        ),
    ]
    flags = [(castle_x + fx * scale, castle_y + fy * scale) for fx, fy in CASTLE_FLAGS]
    effects = [
        (-1, _clouds(width, height)),
        (-1, birds_effect(width, height)),
        (2, flags_effect(flags, 0.55, width)),
    ]
    return Location("castle", "Castelo (por fora)", width, height, sky, layers, effects)


def _throne_wall_svg(vw: float, vh: float) -> str:
    stone, mortar = "#5C5470", "#3E3650"
    rows = []
    bh = 70
    for r, y in enumerate(range(0, int(vh), bh)):
        off = 0 if r % 2 == 0 else 60
        rows.append(f'<path d="M0 {y} H{vw}" stroke="{mortar}" stroke-width="5"/>')
        rows += [
            f'<path d="M{x} {y} V{y + bh}" stroke="{mortar}" stroke-width="5"/>'
            for x in range(off, int(vw), 120)
        ]
    win = ""
    for cx in (vw * 0.22, vw * 0.78):
        win += (
            f'<path d="M{cx - 60} {vh * 0.62} V{vh * 0.36} Q{cx} {vh * 0.24} {cx + 60} {vh * 0.36} V{vh * 0.62} Z" {_s("#A9D6E5", 8)}/>'
            f'<path d="M{cx} {vh * 0.3} V{vh * 0.62} M{cx - 60} {vh * 0.47} H{cx + 60}" stroke="{OUT}" stroke-width="7"/>'
        )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vw} {vh}">'
        f'<rect x="0" y="0" width="{vw}" height="{vh}" fill="{stone}"/>' + "".join(rows) + win + "</svg>"
    )


def _throne_svg() -> str:
    gold, red = "#FFD23F", "#9D0208"
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 520">'
        f'<rect x="20" y="430" width="360" height="90" rx="8" {_s("#6C584C")}/>'
        f'<rect x="50" y="390" width="300" height="50" rx="8" {_s("#7F5539")}/>'
        f'<path d="M110 400 V90 Q200 0 290 90 V400 Z" {_s(gold)}/>'
        f'<path d="M135 380 V110 Q200 45 265 110 V380 Z" {_s(red)}/>'
        f'<rect x="90" y="300" width="220" height="60" rx="14" {_s(red)}/>'
        f'<rect x="80" y="250" width="40" height="150" rx="12" {_s(gold)}/><rect x="280" y="250" width="40" height="150" rx="12" {_s(gold)}/>'
        f'<circle cx="200" cy="40" r="22" {_s(gold, 6)}/>'
        "</svg>"
    )


def _floor_svg(vw: float, vh: float) -> str:
    tiles = []
    s = 110
    for r, y in enumerate(range(0, int(vh), s)):
        for c, x in enumerate(range(-s, int(vw) + s, s)):
            if (r + c) % 2 == 0:
                tiles.append(f'<rect x="{x}" y="{y}" width="{s}" height="{s}" fill="#9C8FB0"/>')
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vw} {vh}">'
        f'<rect x="0" y="0" width="{vw}" height="{vh}" fill="#B8ADC9"/>'
        + "".join(tiles)
        + f'<path d="M{vw * 0.42} 0 H{vw * 0.58} L{vw * 0.72} {vh} H{vw * 0.28} Z" {_s("#C1121F", 8)}/>'
        + f'<path d="M{vw * 0.445} 0 L{vw * 0.32} {vh} M{vw * 0.555} 0 L{vw * 0.68} {vh}" stroke="#FFD23F" stroke-width="10"/>'
        + f'<path d="M0 0 H{vw}" stroke="{OUT}" stroke-width="10"/>'
        + "</svg>"
    )


@lru_cache(maxsize=8)
def medieval_throne(width: int, height: int) -> Location:
    """Salão do trono: parede de pedra, janelas, estandartes, tochas tremeluzindo e tapete vermelho."""
    wide = round(width * (1 + MARGIN * 2))
    x0 = -round(width * MARGIN)
    floor_y = round(height * 0.58)
    vw = 1000 * wide / width
    wall = _svg_layer(_throne_wall_svg(vw, 1000 * floor_y / width), wide)
    floor = _svg_layer(_floor_svg(vw, 1000 * (height - floor_y) / width), wide)
    throne = _svg_layer(_throne_svg(), round(width * 0.34))
    sky = Image.new("RGB", (width, height), (40, 34, 54))
    tx = round(width / 2 - throne.width / 2)
    layers = [
        Layer(wall, 0, 0.3, x0),
        Layer(throne, floor_y - throne.height + round(height * 0.035), 0.5, tx),
        Layer(floor, floor_y, 1.0, x0),
    ]
    torches = [
        (width * 0.08, height * 0.36),
        (width * 0.92, height * 0.36),
        (width * 0.36, height * 0.3),
        (width * 0.64, height * 0.3),
    ]
    banners = [(width * 0.22, height * 0.06), (width * 0.78, height * 0.06)]
    effects = [
        (0, banners_effect(banners, 0.3, width, height)),
        (0, _torch_holders(torches, 0.3, width)),
        (0, torches_effect(torches, 0.3, width)),
    ]
    return Location("throne", "Salão do trono", width, height, sky, layers, effects, pan_scale=0.6)


def _torch_holders(points: list[tuple[float, float]], parallax: float, width: int) -> Effect:
    def fx(canvas: Image.Image, _t: float, pan: float) -> None:
        draw = ImageDraw.Draw(canvas)
        lw = max(3, round(width / 300))
        for px, py in points:
            x = px - pan * parallax
            draw.polygon(
                [
                    (x - width * 0.02, py),
                    (x + width * 0.02, py),
                    (x + width * 0.008, py + width * 0.08),
                    (x - width * 0.008, py + width * 0.08),
                ],
                fill=(108, 88, 76),
                outline=(27, 27, 27),
                width=lw,
            )

    return fx


def _houses_svg(vw: float) -> str:
    def house(x: float, w: float, h: float, roof: str, wall: str) -> str:
        base = 420
        return (
            f'<rect x="{x}" y="{base - h}" width="{w}" height="{h}" {_s(wall)}/>'
            f'<path d="M{x - 20} {base - h + 6} L{x + w / 2} {base - h - w * 0.5} L{x + w + 20} {base - h + 6} Z" {_s(roof)}/>'
            f'<path d="M{x} {base - h * 0.55} H{x + w} M{x + w * 0.33} {base - h} V{base} M{x + w * 0.66} {base - h} V{base}" stroke="#6C584C" stroke-width="8"/>'
            f'<rect x="{x + w * 0.4}" y="{base - h * 0.42}" width="{w * 0.2}" height="{h * 0.42}" rx="6" {_s("#7F5539", 6)}/>'
            f'<rect x="{x + w * 0.1}" y="{base - h * 0.85}" width="{w * 0.16}" height="{w * 0.16}" {_s("#FFE8A3", 6)}/>'
            f'<rect x="{x + w * 0.72}" y="{base - h - w * 0.42}" width="{w * 0.12}" height="{w * 0.28}" {_s("#8D99AE", 6)}/>'
        )

    houses = [
        (40, 200, 190, "#E9C46A", "#F1E3C6"),
        (300, 230, 230, "#BC6C25", "#FEFAE0"),
        (580, 190, 170, "#E9C46A", "#F1E3C6"),
        (820, 220, 210, "#BC6C25", "#FEFAE0"),
        (1060, 180, 180, "#E9C46A", "#F1E3C6"),
    ]
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vw} 430">'
        + "".join(house(*hs) for hs in houses if hs[0] < vw)
        + "</svg>"
    )


VILLAGE_HOUSES = ((40, 200, 190), (300, 230, 230), (580, 190, 170), (820, 220, 210), (1060, 180, 180))


def _square_svg(vw: float, vh: float) -> str:
    stones = "".join(
        f'<ellipse cx="{x}" cy="{y}" rx="{r}" ry="{r * 0.5}" {_s("#B08968", 5)}/>'
        for x, y, r in (
            (150, 120, 30),
            (380, 260, 36),
            (700, 150, 28),
            (900, 330, 40),
            (250, 480, 44),
            (620, 560, 46),
            (1050, 520, 40),
        )
        if x < vw
    )
    well_x = vw * 0.82
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vw} {vh}">'
        f'<path d="M-20 30 Q{vw / 2} 0 {vw + 20} 30 V{vh} H-20 Z" {_s("#D4A373", 8)}/>'
        + stones
        + f'<path d="M{well_x - 60} 150 V60 M{well_x + 60} 150 V60" stroke="{OUT}" stroke-width="10"/>'
        + f'<path d="M{well_x - 90} 66 L{well_x} 10 L{well_x + 90} 66 Z" {_s("#BC6C25", 7)}/>'
        + f'<rect x="{well_x - 70}" y="140" width="140" height="80" rx="10" {_s("#ADB5BD")}/>'
        + f'<path d="M{well_x - 66} 170 H{well_x + 66}" stroke="#6C757D" stroke-width="6"/>'
        + "</svg>"
    )


@lru_cache(maxsize=8)
def medieval_village(width: int, height: int) -> Location:
    """Vila de dia: casas de enxaimel com chaminés soltando fumaça, praça de terra e poço."""
    sky = _gradient(width, height, (72, 149, 239), (189, 224, 254), 0.6)
    wide = round(width * (1 + MARGIN * 2))
    x0 = -round(width * MARGIN)
    vw = 1000 * wide / width
    hills = _svg_layer(_hills_svg(), wide)
    houses = _svg_layer(_houses_svg(vw), wide)
    ground_y = round(height * 0.6)
    square = _svg_layer(_square_svg(vw, 1000 * (height - ground_y) / width), wide)
    hy = ground_y - houses.height + round(height * 0.02)
    k = wide / vw  # px por unidade
    chimneys = [
        (x0 + (x + w * 0.78) * k, hy + (420 - h - w * 0.42) * k) for x, w, h in VILLAGE_HOUSES if x < vw
    ]
    layers = [
        Layer(hills, ground_y - hills.height + round(height * 0.03), 0.3, x0),
        Layer(houses, hy, 0.6, x0),
        Layer(square, ground_y, 1.0, x0),
    ]
    effects = [
        (-1, _clouds(width, height)),
        (-1, birds_effect(width, height)),
        (1, smoke_effect(chimneys, 0.6, width, height)),
    ]
    return Location("village", "Vila", width, height, sky, layers, effects)


def _trees_svg(vw: float, h: float, trunk: str, leaf: str, xs: list[float], seed: int) -> str:
    rng = random.Random(seed)  # noqa: S311 - só para variar o desenho
    out = []
    for x in xs:
        r = rng.uniform(110, 150)
        out.append(f'<rect x="{x - 26}" y="{h * 0.35}" width="52" height="{h * 0.65 + 10}" {_s(trunk, 7)}/>')
        out.append(
            f'<circle cx="{x}" cy="{h * 0.3}" r="{r}" {_s(leaf, 7)}/>'
            f'<circle cx="{x - r * 0.6}" cy="{h * 0.38}" r="{r * 0.7}" {_s(leaf, 7)}/>'
            f'<circle cx="{x + r * 0.6}" cy="{h * 0.38}" r="{r * 0.7}" {_s(leaf, 7)}/>'
        )
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vw} {h}">' + "".join(out) + "</svg>"


def _forest_floor_svg(vw: float, vh: float) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vw} {vh}">'
        f'<path d="M-20 40 Q{vw / 2} 0 {vw + 20} 40 V{vh} H-20 Z" {_s("#40916C", 8)}/>'
        f'<path d="M{vw * 0.44} 20 Q{vw * 0.5} 10 {vw * 0.56} 20 L{vw * 0.7} {vh} H{vw * 0.3} Z" {_s("#BC8A5F", 7)}/>'
        + "".join(
            f'<circle cx="{x}" cy="{y}" r="16" {_s(c, 5)}/>'
            for x, y, c in (
                (120, 200, "#E63946"),
                (260, 420, "#FFD23F"),
                (980, 260, "#E63946"),
                (1100, 480, "#FFD23F"),
            )
            if x < vw
        )
        + "</svg>"
    )


@lru_cache(maxsize=8)
def medieval_forest(width: int, height: int) -> Location:
    """Floresta: três fileiras de árvores (perto anda mais), trilha e folhas caindo."""
    sky = _gradient(width, height, (149, 213, 178), (216, 243, 220), 0.6)
    wide = round(width * (1 + MARGIN * 2))
    x0 = -round(width * MARGIN)
    vw = 1000 * wide / width
    ground_y = round(height * 0.6)
    th = 1000 * ground_y / width
    far = _svg_layer(_trees_svg(vw, th, "#52796F", "#84A98C", [x for x in range(60, int(vw), 170)], 1), wide)
    mid = _svg_layer(
        _trees_svg(vw, th, "#6C584C", "#52B788", [80, 380, 860, 1160][: 3 + (vw > 1160)], 2), wide
    )
    floor = _svg_layer(_forest_floor_svg(vw, 1000 * (height - ground_y) / width), wide)
    near = _svg_layer(_trees_svg(vw, th * 1.1, "#5E503F", "#2D6A4F", [-40, vw + 40], 3), wide)
    layers = [
        Layer(far, ground_y - far.height + round(height * 0.04), 0.25, x0),
        Layer(mid, ground_y - mid.height + round(height * 0.03), 0.55, x0),
        Layer(floor, ground_y, 1.0, x0),
        Layer(near, ground_y - near.height + round(height * 0.12), 1.3, x0),
    ]
    effects = [(3, particles_effect(width, height, kind="leaves", count=12, seed=4))]
    return Location("forest", "Floresta", width, height, sky, layers, effects)


def _tents_svg(vw: float) -> str:
    tents = []
    for i, x in enumerate(range(60, int(vw), 260)):
        color = "#F1E3C6" if i % 2 else "#E9C46A"
        tents.append(
            f'<path d="M{x} 260 L{x + 90} 80 L{x + 180} 260 Z" {_s(color, 7)}/>'
            f'<path d="M{x + 90} 80 L{x + 70} 260 H{x + 110} Z" fill="#6C584C" stroke="{OUT}" stroke-width="6"/>'
            f'<path d="M{x + 90} 80 V20" stroke="{OUT}" stroke-width="7" stroke-linecap="round"/>'
        )
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vw} 270">' + "".join(tents) + "</svg>"


def _battle_ground_svg(vw: float, vh: float) -> str:
    rocks = "".join(
        f'<path d="M{x - 40} {y} Q{x - 30} {y - 40} {x} {y - 46} Q{x + 34} {y - 40} {x + 44} {y} Z" {_s("#8D99AE", 6)}/>'
        for x, y in ((140, 160), (920, 220), (300, 520), (1080, 560))
        if x < vw
    )
    arrows = "".join(
        f'<path d="M{x} {y} l40 -90" stroke="#6C584C" stroke-width="8"/><path d="M{x + 40} {y - 90} l-6 -26 l20 18 Z" {_s("#F1FAEE", 4)}/>'
        for x, y in ((220, 320), (820, 380), (700, 230))
        if x < vw
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vw} {vh}">'
        f'<path d="M-20 40 Q{vw / 2} 0 {vw + 20} 40 V{vh} H-20 Z" {_s("#A68A64", 8)}/>'
        + rocks
        + arrows
        + "</svg>"
    )


@lru_cache(maxsize=8)
def medieval_battle(width: int, height: int) -> Location:
    """Campo de batalha: céu de tempestade, acampamento com estandartes e brasas no ar."""
    sky = _gradient(width, height, (52, 58, 64), (231, 111, 81), 0.6)
    wide = round(width * (1 + MARGIN * 2))
    x0 = -round(width * MARGIN)
    vw = 1000 * wide / width
    ground_y = round(height * 0.6)
    mountains = _svg_layer(_mountains_svg(), wide)
    tents = _svg_layer(_tents_svg(vw), wide)
    ground = _svg_layer(_battle_ground_svg(vw, 1000 * (height - ground_y) / width), wide)
    ty = ground_y - tents.height + round(height * 0.02)
    k = wide / vw
    poles = [(x0 + (x + 90) * k, ty + 20 * k) for x in range(60, int(vw), 260)]
    layers = [
        Layer(mountains, ground_y - mountains.height + round(height * 0.02), 0.15, x0),
        Layer(tents, ty, 0.5, x0),
        Layer(ground, ground_y, 1.0, x0),
    ]
    effects = [
        (1, flags_effect(poles, 0.5, width, color=(157, 2, 8))),
        (2, particles_effect(width, height, kind="embers", count=18, seed=9)),
    ]
    return Location("battle", "Campo de batalha", width, height, sky, layers, effects)


# --- Cidade moderna (Fase 0.7E) ----------------------------------------------------------------------------

CITY_BUILDINGS = (  # (x, largura, altura, parede, toldo) em unidades do viewBox (1000 = largura do quadro)
    (-60, 230, 560, "#E76F51", "#FFB703"),
    (180, 190, 470, "#F4A261", "#06D6A0"),
    (380, 250, 620, "#8ECAE6", "#E63946"),
    (640, 200, 500, "#A8DADC", "#3A86FF"),
    (850, 240, 590, "#E9C46A", "#E63946"),
    (1100, 200, 520, "#F4A261", "#FFB703"),
)


def _skyline_svg(vw: float) -> str:
    rng = random.Random(7)  # noqa: S311 - só para variar o desenho
    out, x = [], -40.0
    while x < vw + 40:
        w, h = rng.uniform(90, 160), rng.uniform(260, 520)
        out.append(
            f'<rect x="{x:.0f}" y="{600 - h:.0f}" width="{w:.0f}" height="{h + 10:.0f}" {_s("#7895B2", 6)}/>'
        )
        for wy in range(int(600 - h + 30), 580, 46):
            for wx in range(int(x + 18), int(x + w - 24), 34):
                if rng.random() < 0.55:
                    out.append(f'<rect x="{wx}" y="{wy}" width="14" height="20" fill="#AEC6DF"/>')
        if rng.random() < 0.35:  # antena
            out.append(f'<path d="M{x + w / 2:.0f} {600 - h:.0f} v-50" stroke="{OUT}" stroke-width="6"/>')
        x += w - 4
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vw:.0f} 600">' + "".join(out) + "</svg>"


def _city_buildings_svg(vw: float) -> str:
    base = 700
    out = []
    for x, w, h, wall, awning in CITY_BUILDINGS:
        if x > vw:
            continue
        top = base - h
        out.append(f'<rect x="{x}" y="{top}" width="{w}" height="{h + 10}" {_s(wall)}/>')
        out.append(f'<rect x="{x - 8}" y="{top - 18}" width="{w + 16}" height="24" {_s("#6C757D", 6)}/>')
        cols = max(2, int((w - 30) // 56))
        gap = (w - cols * 36) / (cols + 1)
        for wy in range(int(top + 40), base - 200, 78):
            for c in range(cols):
                wx = x + gap + c * (36 + gap)
                out.append(f'<rect x="{wx:.0f}" y="{wy}" width="36" height="48" rx="4" {_s("#CAF0F8", 5)}/>')
        # térreo: loja com toldo listrado, vitrine e porta
        stripes = "".join(
            f'<rect x="{x + i * w / 6:.0f}" y="{base - 190}" width="{w / 12:.0f}" height="44" fill="#FFFFFF"/>'
            for i in range(6)
        )
        out.append(f'<rect x="{x}" y="{base - 190}" width="{w}" height="44" {_s(awning, 6)}/>' + stripes)
        out.append(
            f'<rect x="{x}" y="{base - 190}" width="{w}" height="44" fill="none" stroke="{OUT}" stroke-width="6"/>'
        )
        out.append(
            f'<rect x="{x + 16}" y="{base - 130}" width="{w * 0.5:.0f}" height="90" rx="4" {_s("#90E0EF", 6)}/>'
        )
        out.append(
            f'<rect x="{x + w * 0.62:.0f}" y="{base - 136}" width="{w * 0.26:.0f}" height="136" rx="4" {_s("#495057", 6)}/>'
        )
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vw:.0f} {base}">' + "".join(out) + "</svg>"


CITY_SIDEWALK = 250  # unidades: a calçada vai de 0 até aqui; depois, meio-fio e asfalto
CITY_LANES = (0.42, 0.78)  # centro das faixas (fração do asfalto), de cima para baixo


def _street_svg(vw: float, vh: float) -> str:
    sw, curb = CITY_SIDEWALK, CITY_SIDEWALK + 18
    tiles = "".join(
        f'<path d="M{x} 0 L{x - 40} {sw}" stroke="#ADB5BD" stroke-width="5"/>'
        for x in range(60, int(vw) + 80, 120)
    )
    mid = curb + (vh - curb) * 0.6
    dashes = "".join(
        f'<rect x="{x}" y="{mid - 7:.0f}" width="70" height="14" rx="4" fill="#F8F9FA"/>'
        for x in range(20, int(vw), 160)
    )
    zebra = "".join(
        f'<rect x="{vw * 0.5 - 150 + i * 60:.0f}" y="{curb + 26}" width="34" height="{vh - curb - 50:.0f}" fill="#E9ECEF" opacity="0.9"/>'
        for i in range(5)
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vw:.0f} {vh:.0f}">'
        f'<rect x="-20" y="0" width="{vw + 40:.0f}" height="{sw + 10}" {_s("#DEE2E6", 8)}/>'
        + tiles
        + f'<rect x="-20" y="{sw}" width="{vw + 40:.0f}" height="18" {_s("#ADB5BD", 6)}/>'
        + f'<rect x="-20" y="{curb}" width="{vw + 40:.0f}" height="{vh - curb + 20:.0f}" fill="#495057"/>'
        + zebra
        + dashes
        + "</svg>"
    )


def _traffic_light_svg() -> str:
    """Semáforo apagado (viewBox 120×700); o efeito acende a luz da vez."""
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 700">'
        f'<rect x="50" y="200" width="20" height="500" {_s("#495057", 6)}/>'
        f'<rect x="18" y="4" width="84" height="214" rx="16" {_s("#2B2D42", 8)}/>'
        + "".join(
            f'<circle cx="60" cy="{cy}" r="26" fill="#3D405B" stroke="{OUT}" stroke-width="5"/>'
            for cy in (42, 111, 180)
        )
        + "</svg>"
    )


def _street_lamp_svg() -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 760">'
        f'<path d="M150 760 V80 Q150 30 100 30 H40" fill="none" stroke="{OUT}" stroke-width="26" stroke-linecap="round"/>'
        f'<path d="M150 760 V80 Q150 30 100 30 H40" fill="none" stroke="#6C757D" stroke-width="12" stroke-linecap="round"/>'
        f'<path d="M10 40 H80 L68 70 H22 Z" {_s("#495057", 6)}/>'
        '<ellipse cx="45" cy="74" rx="20" ry="8" fill="#FFE8A3"/>'
        "</svg>"
    )


def _car_svg(body: str, taxi: bool = False) -> str:
    sign = f'<rect x="130" y="4" width="50" height="20" rx="4" {_s("#FFFFFF", 5)}/>' if taxi else ""
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 150">'
        + sign
        + f'<path d="M20 110 V80 Q22 62 50 58 L95 24 H215 L262 58 Q300 64 302 86 V110 Z" {_s(body)}/>'
        + f'<path d="M110 36 H150 V60 H82 Z" {_s("#CAF0F8", 6)}/><path d="M165 36 H205 L240 60 H165 Z" {_s("#CAF0F8", 6)}/>'
        + '<rect x="282" y="72" width="18" height="12" rx="3" fill="#FFE8A3"/><rect x="20" y="72" width="14" height="12" rx="3" fill="#E63946"/>'
        + "".join(
            f'<circle cx="{cx}" cy="112" r="30" {_s("#2B2D42")}/><circle cx="{cx}" cy="112" r="12" fill="#ADB5BD"/>'
            for cx in (82, 240)
        )
        + "</svg>"
    )


def traffic_light_effect(x: float, y: float, k: float, parallax: float) -> Effect:
    """Acende verde → amarelo → vermelho em ciclo (4 s, 1 s, 4 s); ``k`` = px por unidade do SVG."""
    colors = ((180, (6, 214, 160)), (111, (255, 183, 3)), (42, (230, 57, 70)))
    glow = _glow(max(4, round(52 * k)))

    def fx(canvas: Image.Image, t: float, pan: float) -> None:
        phase = t % 9
        i = 0 if phase < 4 else 1 if phase < 5 else 2
        cy, color = colors[i]
        cx = x + 60 * k - pan * parallax
        py = y + cy * k
        canvas.paste(glow, (round(cx - glow.width / 2), round(py - glow.height / 2)), glow)
        r = 24 * k
        ImageDraw.Draw(canvas).ellipse([cx - r, py - r, cx + r, py + r], fill=color, outline=(27, 27, 27))

    return fx


def cars_effect(cars: list[tuple[Image.Image, float, float, float]], width: int) -> Effect:
    """Carros cruzando a rua: (sprite, base y, velocidade px/s com sinal, fase 0–1)."""

    def fx(canvas: Image.Image, t: float, _pan: float) -> None:
        for img, base, speed, phase in cars:
            span = width + img.width * 3
            d = (phase * span + abs(speed) * t) % span
            x = d - img.width if speed > 0 else width - d
            canvas.paste(img, (round(x), round(base - img.height)), img)

    return fx


@lru_cache(maxsize=8)
def city_street(width: int, height: int) -> Location:
    """Rua de cidade à tarde: prédios coloridos com lojas, calçada, faixa de pedestres e carros passando."""
    sky = _gradient(width, height, (58, 134, 255), (255, 214, 165), 0.55)
    wide = round(width * (1 + MARGIN * 2))
    x0 = -round(width * MARGIN)
    vw = 1000 * wide / width
    ground_y = round(height * 0.6)
    skyline = _svg_layer(_skyline_svg(vw), wide)
    buildings = _svg_layer(_city_buildings_svg(vw), wide)
    street_vh = 1000 * (height - ground_y) / width
    street = _svg_layer(_street_svg(vw, street_vh), wide)
    k = width / 1000  # px por unidade
    light = _svg_layer(_traffic_light_svg(), round(120 * k * 1.1))
    lamp = _svg_layer(_street_lamp_svg(), round(200 * k * 1.1))
    sidewalk_back = ground_y + round(height * 0.012)
    light_x, light_y = round(width * 0.02), sidewalk_back - light.height
    lamp_x, lamp_y = round(width * 0.84), sidewalk_back - lamp.height
    layers = [
        Layer(skyline, ground_y - skyline.height + round(height * 0.01), 0.2, x0),
        Layer(buildings, ground_y - buildings.height + round(height * 0.01), 0.55, x0),
        Layer(street, ground_y, 1.0, x0),
        Layer(light, light_y, 0.9, light_x),
        Layer(lamp, lamp_y, 0.9, lamp_x),
    ]
    asphalt_top = ground_y + (CITY_SIDEWALK + 18) * k
    asphalt_h = height - asphalt_top
    car_w = round(width * 0.36)
    sprites = [
        _svg_layer(_car_svg("#E63946"), car_w),
        _svg_layer(_car_svg("#FFB703", taxi=True), car_w),
        _svg_layer(_car_svg("#3A86FF"), car_w),
    ]
    upper = asphalt_top + asphalt_h * CITY_LANES[0] + sprites[0].height * 0.4
    lower = asphalt_top + asphalt_h * CITY_LANES[1] + sprites[0].height * 0.4
    speed = width * 0.42
    cars = [
        (sprites[0].transpose(Image.FLIP_LEFT_RIGHT), upper, -speed * 0.8, 0.1),
        (sprites[1], lower, speed, 0.0),
        (sprites[2], lower, speed, 0.55),
    ]
    effects = [
        (-1, _clouds(width, height)),
        (-1, birds_effect(width, height)),
        (4, cars_effect(cars, width)),  # na frente do semáforo e do poste
        (3, traffic_light_effect(light_x, light_y, light.width / 120, 0.9)),
    ]
    return Location("street", "Rua", width, height, sky, layers, effects, shade=(52, 58, 64))


WORLDS = {
    "medieval": {
        "label": "Idade Média",
        "locations": {
            "castle": medieval_castle,
            "throne": medieval_throne,
            "village": medieval_village,
            "forest": medieval_forest,
            "battle": medieval_battle,
        },
    },
    # Protótipo (0.7E): ainda fora do seletor e da detecção até o visual ser aprovado.
    "city": {
        "label": "Cidade",
        "hidden": True,
        "locations": {"street": city_street},
    },
}


def public_worlds() -> list[str]:
    """Mundos que aparecem no seletor e podem ser escolhidos (os protótipos ficam de fora)."""
    return [k for k, w in WORLDS.items() if not w.get("hidden")]


# Palavras (já sem acento, como em ``fold``) que puxam o mundo e cada locação.
WORLD_KEYWORDS = {
    "medieval": (
        "idade media",
        "medieval",
        "castelo",
        "cavaleiro",
        " rei ",
        " rei,",
        " rei.",
        "rainha",
        "reino",
        "feudal",
        "feudo",
        "senhor feudal",
        "servo",
        "campones",
        "monge",
        "cruzada",
        "trono",
        "mago",
        "dragao",
        "princesa",
        "nobreza",
        "vassalo",
        "armadura",
        "espada",
    ),
}
WORLD_MIN_HITS = 3  # abaixo disso, o texto não “é” daquele mundo (evita trocar por um “rei” solto)

LOCATION_KEYWORDS = {
    "medieval": {
        "castle": ("castelo", "muralha", "fortaleza", "torre", "reino", "cerco"),
        "throne": (
            "trono",
            " rei ",
            " rei,",
            " rei.",
            "rainha",
            "corte",
            "decreto",
            "coroa",
            "nobreza",
            "palacio",
        ),
        "village": (
            "vila",
            "aldeia",
            "campones",
            "servo",
            "povo",
            "feira",
            "mercado",
            "colheita",
            "fome",
            "mosteiro",
            "monge",
        ),
        "forest": ("floresta", "bosque", "mata", "lenda", "mago", "misterio", "fuga", "caca", "dragao"),
        "battle": ("batalha", "guerra", "exercito", "combate", "invasao", "luta", "cavaleiro", "cruzada"),
    }
}
# Sem pista no texto, as cenas passeiam por estes lugares (a batalha só entra quando o texto pede).
LOCATION_TOUR = {"medieval": ("castle", "village", "throne", "forest")}


def _fold(text: str) -> str:
    from app.services.news.text import fold

    return f" {fold(text or '')} "


def detect_world(text: str) -> str | None:
    """Mundo cujas palavras aparecem pelo menos ``WORLD_MIN_HITS`` vezes no texto."""
    padded = _fold(text)
    best, hits = None, 0
    for key, words in WORLD_KEYWORDS.items():
        n = sum(padded.count(w) for w in words)
        if n > hits:
            best, hits = key, n
    return best if hits >= WORLD_MIN_HITS else None


def pick_locations(world: str, texts: list[str]) -> list[str]:
    """Uma locação por cena (chave ``mundo/locação``), pelo texto, sem repetir a anterior.

    A primeira cena abre no lugar “cartão-postal” do mundo (o primeiro de ``LOCATION_TOUR``) quando o
    texto não pede outro.
    """
    keywords = LOCATION_KEYWORDS.get(world, {})
    tour = LOCATION_TOUR.get(world) or tuple(keywords)
    out: list[str] = []
    prev: str | None = None
    tour_i = 0
    for text in texts:
        padded = _fold(text)
        scores = {k: sum(1 for w in words if w in padded) for k, words in keywords.items()}
        ranked = [k for k in sorted(scores, key=lambda k: scores[k], reverse=True) if scores[k]]
        choice = next((k for k in ranked if k != prev), None)
        if choice is None:
            while len(tour) > 1 and tour[tour_i % len(tour)] == prev:
                tour_i += 1
            choice = tour[tour_i % len(tour)]
            tour_i += 1
        out.append(f"{world}/{choice}")
        prev = choice
    return out


LOCATION_LABELS = {
    "city/street": "Rua",
    "medieval/castle": "Castelo (por fora)",
    "medieval/throne": "Salão do trono",
    "medieval/village": "Vila",
    "medieval/forest": "Floresta",
    "medieval/battle": "Campo de batalha",
}


def world_keys() -> set[str]:
    """Chaves de cenário dos mundos, no formato ``mundo/locação`` (ex.: ``medieval/castle``)."""
    return {f"{wk}/{lk}" for wk, wd in WORLDS.items() for lk in wd["locations"]}


def location_for(key: str | None, width: int, height: int) -> Location | None:
    if not key or "/" not in key:
        return None
    world, _, loc = key.partition("/")
    factory = WORLDS.get(world, {}).get("locations", {}).get(loc)
    return factory(width, height) if factory else None
