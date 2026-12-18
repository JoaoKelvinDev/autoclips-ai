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
    # Por cima de tudo, já com os personagens (ex.: noite): tom (r, g, b, força 0–1) e efeito final.
    tint: tuple[int, int, int, float] | None = None
    post: Callable[[Image.Image, float], Image.Image] | None = None

    def frame(self, t: float, pan_direction: int = 1) -> Image.Image:
        """Quadro do cenário no instante ``t`` (sem personagens)."""
        canvas = self.sky.copy()
        pan = pan_direction * PAN_PX_PER_SECOND * self.pan_scale * (self.width / 1080) * t
        self._effects(-1, canvas, t, pan)
        for i, layer in enumerate(self.layers):
            canvas.paste(layer.image, (round(layer.x - pan * layer.parallax), layer.y), layer.image)
            self._effects(i, canvas, t, pan)
        return canvas

    def finish(self, canvas: Image.Image, t: float) -> Image.Image:
        """Acabamento do quadro inteiro (cenário + personagens): tom da noite, relâmpago etc."""
        if self.tint is not None:
            r, g, b, a = self.tint
            canvas = Image.blend(canvas, _solid(self.width, self.height, (r, g, b)), a)
        if self.post is not None:
            canvas = self.post(canvas, t)
        return canvas

    def _effects(self, after: int, canvas: Image.Image, t: float, pan: float) -> None:
        for idx, fn in self.effects:
            if idx == after:
                fn(canvas, t, pan)


@lru_cache(maxsize=8)
def _solid(width: int, height: int, rgb: tuple[int, int, int]) -> Image.Image:
    return Image.new("RGB", (width, height), rgb)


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


# --- Cidade: interiores e praça (Fase 0.7E-1) ----------------------------------------------------------------


def _at(
    x0: float, y0: float, k: float, parallax: float
) -> Callable[[float, float, float], tuple[float, float]]:
    """Converte (unidade x, unidade y) de uma camada em pixels no quadro, já com a câmera (``pan``)."""

    def conv(ux: float, uy: float, pan: float) -> tuple[float, float]:
        return x0 + ux * k - pan * parallax, y0 + uy * k

    return conv


def clock_effect(conv: Callable, ux: float, uy: float, r_units: float, k: float) -> Effect:
    """Ponteiros de relógio de parede girando (minutos rápido, para dar vida)."""

    def fx(canvas: Image.Image, t: float, pan: float) -> None:
        cx, cy = conv(ux, uy, pan)
        r = r_units * k
        draw = ImageDraw.Draw(canvas)
        lw = max(2, round(r * 0.09))
        for length, ang in ((0.5, t * 0.25 + 1.0), (0.78, t * 3.0)):
            draw.line(
                [(cx, cy), (cx + math.sin(ang) * r * length, cy - math.cos(ang) * r * length)],
                fill=(27, 27, 27),
                width=lw,
            )
        draw.ellipse([cx - lw, cy - lw, cx + lw, cy + lw], fill=(230, 57, 70))

    return fx


def screens_effect(conv: Callable, rects: list[tuple[float, float, float, float]], k: float) -> Effect:
    """Telas de monitor com linhas de “texto” rolando e cursor piscando."""
    colors = [(6, 214, 160), (255, 183, 3), (142, 202, 230)]

    def fx(canvas: Image.Image, t: float, pan: float) -> None:
        draw = ImageDraw.Draw(canvas)
        for i, (ux, uy, uw, uh) in enumerate(rects):
            x, y = conv(ux, uy, pan)
            w, h = uw * k, uh * k
            step = h / 5
            off = (t * step * 0.8 + i * step * 0.37) % step
            for j in range(6):
                ly = y + step * 0.5 + j * step - off
                if y + step * 0.3 < ly < y + h - step * 0.3:
                    lw_ = w * (0.35 + 0.5 * ((j * 7 + i * 3 + int(t * 0.8)) % 5) / 5)
                    draw.line(
                        [(x + w * 0.1, ly), (x + w * 0.1 + lw_, ly)],
                        fill=colors[(i + j) % 3],
                        width=max(2, round(h / 14)),
                    )
            if int(t * 2 + i) % 2 == 0:
                draw.rectangle([x + w * 0.82, y + h * 0.72, x + w * 0.88, y + h * 0.86], fill=(248, 249, 250))

    return fx


def beacon_effect(conv: Callable, ux: float, uy: float, k: float, color=(230, 57, 70)) -> Effect:
    """Luz que pulsa (sinal de emergência)."""
    glows = [_red_glow(max(4, round(90 * k * s))) for s in (0.6, 0.8, 1.0)]

    def fx(canvas: Image.Image, t: float, pan: float) -> None:
        x, y = conv(ux, uy, pan)
        level = (math.sin(t * 5) + 1) / 2
        g = glows[min(2, int(level * 3))]
        canvas.paste(g, (round(x - g.width / 2), round(y - g.height / 2)), g)
        r = 14 * k * (0.9 + 0.2 * level)
        shade = tuple(round(c * (0.65 + 0.35 * level)) for c in color)
        ImageDraw.Draw(canvas).ellipse([x - r, y - r, x + r, y + r], fill=shade, outline=(27, 27, 27))

    return fx


@lru_cache(maxsize=8)
def _red_glow(radius: int) -> Image.Image:
    img = Image.new("RGBA", (radius * 2, radius * 2), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    for i in range(radius, 0, -max(1, radius // 12)):
        a = round(90 * (1 - i / radius) ** 1.5)
        draw.ellipse([radius - i, radius - i, radius + i, radius + i], fill=(255, 80, 80, a))
    return img


def window_tree_effect(conv: Callable, ux: float, uy: float, r_units: float, k: float) -> Effect:
    """Copa de árvore balançando ao vento, vista pela janela."""
    blobs = ((0, 0, 1.0), (-0.65, 0.25, 0.7), (0.65, 0.25, 0.7), (0, -0.55, 0.65))

    def fx(canvas: Image.Image, t: float, pan: float) -> None:
        cx, cy = conv(ux, uy, pan)
        r = r_units * k
        sway = math.sin(t * 1.8) * r * 0.08
        draw = ImageDraw.Draw(canvas)
        for dx, dy, s in blobs:
            bx, by, br = cx + dx * r + sway * (1 - dy), cy + dy * r, r * s * 0.62
            draw.ellipse(
                [bx - br, by - br, bx + br, by + br],
                fill=(82, 183, 136),
                outline=(27, 27, 27),
                width=max(2, round(k * 6)),
            )

    return fx


def fountain_effect(conv: Callable, ux: float, uy: float, k: float) -> Effect:
    """Jatos d'água em arco com gotas caindo, em loop."""

    def fx(canvas: Image.Image, t: float, pan: float) -> None:
        x, y = conv(ux, uy, pan)
        draw = ImageDraw.Draw(canvas)
        hgt = 150 * k * (0.92 + 0.08 * math.sin(t * 6))
        for side in (-1, 1):
            pts = []
            for i in range(13):
                u = i / 12
                pts.append((x + side * u * 120 * k, y - hgt * 4 * u * (1 - u) - u * 10 * k))
            draw.line(pts, fill=(144, 224, 239), width=max(3, round(14 * k)), joint="curve")
        draw.line([(x, y), (x, y - hgt * 1.15)], fill=(144, 224, 239), width=max(3, round(16 * k)))
        for j in range(10):
            ph = (t * 1.3 + j / 10) % 1
            side = -1 if j % 2 else 1
            dx = side * (40 + (j * 37) % 90) * k
            dy = -hgt * 0.6 * (1 - ph) + ph * 30 * k
            r = max(2, round(7 * k))
            draw.ellipse([x + dx - r, y + dy - r, x + dx + r, y + dy + r], fill=(202, 240, 248))

    return fx


def pigeons_effect(points: list[tuple[float, float]], parallax: float, width: int) -> Effect:
    """Pombos parados no chão, bicando de vez em quando."""

    def fx(canvas: Image.Image, t: float, pan: float) -> None:
        draw = ImageDraw.Draw(canvas)
        s = width * 0.04
        lw = max(2, round(width / 400))
        for i, (px, py) in enumerate(points):
            x = px - pan * parallax + math.sin(t * 0.7 + i) * s * 0.4
            peck = max(0.0, math.sin(t * 4 + i * 1.7)) ** 4
            face = 1 if i % 2 == 0 else -1
            draw.ellipse(
                [x - s, py - s * 0.9, x + s * 0.8, py], fill=(141, 153, 174), outline=(27, 27, 27), width=lw
            )
            hx = x + face * s * 0.8
            hy = py - s * 0.95 + peck * s * 0.8
            hr = s * 0.38
            draw.ellipse(
                [hx - hr, hy - hr, hx + hr, hy + hr], fill=(108, 117, 125), outline=(27, 27, 27), width=lw
            )
            draw.polygon(
                [
                    (hx + face * hr * 0.8, hy - hr * 0.1),
                    (hx + face * hr * 1.6, hy + hr * 0.2),
                    (hx + face * hr * 0.8, hy + hr * 0.4),
                ],
                fill=(255, 183, 3),
            )
            draw.line([(x - s * 0.2, py), (x - s * 0.2, py + s * 0.3)], fill=(239, 71, 111), width=lw)
            draw.line([(x + s * 0.3, py), (x + s * 0.3, py + s * 0.3)], fill=(239, 71, 111), width=lw)

    return fx


def _clock_svg(cx: float, cy: float, r: float) -> str:
    ticks = "".join(
        f'<path d="M{cx + math.sin(a) * r * 0.78:.1f} {cy - math.cos(a) * r * 0.78:.1f} L{cx + math.sin(a) * r * 0.9:.1f} {cy - math.cos(a) * r * 0.9:.1f}" stroke="{OUT}" stroke-width="5"/>'
        for a in (i * math.pi / 6 for i in range(12))
    )
    return f'<circle cx="{cx}" cy="{cy}" r="{r}" {_s("#FFFFFF", 8)}/>' + ticks


def _window_svg(x: float, y: float, w: float, h: float, inside: str = "", sky: str = "#A9D6E5") -> str:
    return (
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{sky}"/>'
        + inside
        + f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="none" stroke="{OUT}" stroke-width="10"/>'
        + f'<path d="M{x + w / 2} {y} V{y + h} M{x} {y + h * 0.5} H{x + w}" stroke="#FFFFFF" stroke-width="12"/>'
        + f'<path d="M{x + w / 2} {y} V{y + h} M{x} {y + h * 0.5} H{x + w}" stroke="{OUT}" stroke-width="4"/>'
        + f'<rect x="{x - 14}" y="{y + h}" width="{w + 28}" height="18" {_s("#ADB5BD", 6)}/>'
    )


# Escritório ----------------------------------------------------------------------------------------------
OFFICE_CLOCK = (0.86, 0.3, 64)  # (fração de vw, fração da altura da parede, raio)
OFFICE_DESKS = (0.04, 0.73)  # x de cada mesa (fração de vw)
DESK_W, DESK_H = 300, 300  # viewBox de cada mesa: a tela fica em (MON_X, MON_Y, MON_W, MON_H)
MON_X, MON_Y, MON_W, MON_H = 70, 20, 170, 110


def _office_wall_svg(vw: float, vh: float) -> str:
    wx, wy, ww, wh = vw * 0.3, vh * 0.22, vw * 0.4, vh * 0.56
    rng = random.Random(11)  # noqa: S311
    city = ""
    x = wx
    while x < wx + ww:
        bw, bh = rng.uniform(40, 80), rng.uniform(wh * 0.3, wh * 0.85)
        city += f'<rect x="{x:.0f}" y="{wy + wh - bh:.0f}" width="{min(bw, wx + ww - x):.0f}" height="{bh:.0f}" fill="#7895B2"/>'
        x += bw + 6
    cx, cy, cr = OFFICE_CLOCK
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vw:.0f} {vh:.0f}">'
        f'<rect x="0" y="0" width="{vw:.0f}" height="{vh:.0f}" fill="#DCE6F0"/>'
        f'<rect x="0" y="{vh - 40:.0f}" width="{vw:.0f}" height="40" fill="#B7C7D8"/>'
        + _window_svg(wx, wy, ww, wh, city, "#BDE0FE")
        + f'<rect x="{vw * 0.08:.0f}" y="{vh * 0.25:.0f}" width="210" height="150" {_s("#FFFFFF", 8)}/>'
        + f'<path d="M{vw * 0.08 + 28:.0f} {vh * 0.25 + 124:.0f} L{vw * 0.08 + 84:.0f} {vh * 0.25 + 56:.0f} L{vw * 0.08 + 126:.0f} {vh * 0.25 + 96:.0f} L{vw * 0.08 + 182:.0f} {vh * 0.25 + 34:.0f}" fill="none" stroke="#06D6A0" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"/>'
        + _clock_svg(vw * cx, vh * cy, cr)
        + "</svg>"
    )


def _desk_svg() -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {DESK_W} {DESK_H}">'
        f'<rect x="{MON_X - 12}" y="{MON_Y - 12}" width="{MON_W + 24}" height="{MON_H + 24}" rx="10" {_s("#2B2D42")}/>'
        f'<rect x="{MON_X}" y="{MON_Y}" width="{MON_W}" height="{MON_H}" fill="#14213D"/>'
        f'<rect x="{MON_X + MON_W / 2 - 14}" y="{MON_Y + MON_H + 12}" width="28" height="40" {_s("#495057", 6)}/>'
        f'<rect x="10" y="180" width="280" height="30" rx="6" {_s("#BC8A5F")}/>'
        f'<rect x="30" y="210" width="26" height="90" {_s("#8D6E63", 6)}/><rect x="244" y="210" width="26" height="90" {_s("#8D6E63", 6)}/>'
        f'<rect x="200" y="140" width="50" height="40" rx="6" {_s("#E76F51", 6)}/>'
        f'<path d="M225 140 Q205 100 215 80 M225 140 Q240 95 255 90" fill="none" stroke="#2D6A4F" stroke-width="10" stroke-linecap="round"/>'
        "</svg>"
    )


def _carpet_svg(vw: float, vh: float, base: str, line: str) -> str:
    lines = "".join(
        f'<path d="M0 {y} H{vw:.0f}" stroke="{line}" stroke-width="6"/>' for y in range(60, int(vh), 90)
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vw:.0f} {vh:.0f}">'
        f'<rect x="0" y="0" width="{vw:.0f}" height="{vh:.0f}" fill="{base}"/>'
        + lines
        + f'<path d="M0 0 H{vw:.0f}" stroke="{OUT}" stroke-width="10"/>'
        + "</svg>"
    )


@lru_cache(maxsize=8)
def city_office(width: int, height: int) -> Location:
    """Escritório: janela com a cidade, gráfico na parede, relógio girando, mesas com telas vivas."""
    wide = round(width * (1 + MARGIN * 2))
    x0 = -round(width * MARGIN)
    vw = 1000 * wide / width
    k = width / 1000
    floor_y = round(height * 0.58)
    wall_vh = 1000 * floor_y / width
    wall = _svg_layer(_office_wall_svg(vw, wall_vh), wide)
    floor = _svg_layer(_carpet_svg(vw, 1000 * (height - floor_y) / width, "#8DA9C4", "#7D98B3"), wide)
    desk = _svg_layer(_desk_svg(), round(DESK_W * k * 1.45))
    kd = desk.width / DESK_W  # px por unidade do desenho da mesa
    desk_y = floor_y - desk.height + round(height * 0.03)
    layers = [Layer(wall, 0, 0.3, x0), Layer(floor, floor_y, 1.0, x0)]
    screens: list[Effect] = []
    for fx_ in OFFICE_DESKS:
        dx = x0 + round(fx_ * vw * k)
        layers.append(Layer(desk, desk_y, 0.6, dx))
        screens.append(screens_effect(_at(dx, desk_y, kd, 0.6), [(MON_X, MON_Y, MON_W, MON_H)], kd))
    cx, cy, cr = OFFICE_CLOCK
    effects = [(0, clock_effect(_at(x0, 0, k, 0.3), vw * cx, wall_vh * cy, cr, k))]
    effects += [(2 + i, fx) for i, fx in enumerate(screens)]
    return Location(
        "office",
        "Escritório",
        width,
        height,
        Image.new("RGB", (width, height), (220, 230, 240)),
        layers,
        effects,
        pan_scale=0.6,
        shade=(60, 72, 90),
    )


# Hospital ------------------------------------------------------------------------------------------------
HOSPITAL_SIGN = (0.5, 0.1)  # centro da placa (fração de vw, fração da altura da parede)


def _hospital_wall_svg(vw: float, vh: float) -> str:
    sx, sy = vw * HOSPITAL_SIGN[0], vh * HOSPITAL_SIGN[1]

    def door(x: float) -> str:
        return (
            f'<rect x="{x}" y="{vh * 0.34:.0f}" width="190" height="{vh * 0.66 + 10:.0f}" {_s("#90E0EF")}/>'
            f'<circle cx="{x + 95}" cy="{vh * 0.5:.0f}" r="42" {_s("#CAF0F8", 7)}/>'
            f'<rect x="{x + 150}" y="{vh * 0.66:.0f}" width="18" height="50" rx="6" {_s("#ADB5BD", 5)}/>'
        )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vw:.0f} {vh:.0f}">'
        f'<rect x="0" y="0" width="{vw:.0f}" height="{vh:.0f}" fill="#E0F2F1"/>'
        f'<rect x="0" y="{vh * 0.62:.0f}" width="{vw:.0f}" height="{vh * 0.38:.0f}" fill="#80CBC4"/>'
        f'<rect x="0" y="{vh * 0.6:.0f}" width="{vw:.0f}" height="22" {_s("#ADB5BD", 6)}/>'
        + door(vw * 0.06)
        + door(vw * 0.78)
        + f'<rect x="{sx - 150:.0f}" y="{sy - 70:.0f}" width="300" height="140" rx="18" {_s("#FFFFFF")}/>'
        + f'<path d="M{sx - 18:.0f} {sy - 50:.0f} h36 v32 h32 v36 h-32 v32 h-36 v-32 h-32 v-36 h32 Z" fill="#E63946" stroke="{OUT}" stroke-width="6"/>'
        + "".join(
            f'<rect x="{x:.0f}" y="10" width="220" height="26" rx="10" fill="#FFFFFF" stroke="{OUT}" stroke-width="5"/>'
            for x in (vw * 0.1, vw * 0.45, vw * 0.8)
        )
        + "</svg>"
    )


def _gurney_svg() -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 420 230">'
        f'<rect x="20" y="70" width="380" height="40" rx="10" {_s("#FFFFFF")}/>'
        f'<rect x="20" y="40" width="120" height="40" rx="18" {_s("#BDE0FE", 7)}/>'
        f'<path d="M60 110 V190 M360 110 V190 M60 150 H360" stroke="{OUT}" stroke-width="10"/>'
        + "".join(f'<circle cx="{x}" cy="205" r="20" {_s("#495057", 7)}/>' for x in (60, 360))
        + f'<path d="M400 70 V30" stroke="{OUT}" stroke-width="10" stroke-linecap="round"/>'
        "</svg>"
    )


def _tile_floor_svg(vw: float, vh: float, base: str, tile: str, stripe: str | None = None) -> str:
    s = 120  # piso com rejunte (``tile`` = cor da linha)
    tiles = "".join(
        f'<path d="M0 {y} H{vw:.0f}" stroke="{tile}" stroke-width="5"/>' for y in range(s, int(vh), s)
    )
    tiles += "".join(
        f'<path d="M{x} 0 V{vh:.0f}" stroke="{tile}" stroke-width="5"/>' for x in range(s, int(vw), s)
    )
    band = f'<rect x="0" y="{vh * 0.25:.0f}" width="{vw:.0f}" height="26" fill="{stripe}"/>' if stripe else ""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vw:.0f} {vh:.0f}">'
        f'<rect x="0" y="0" width="{vw:.0f}" height="{vh:.0f}" fill="{base}"/>'
        + tiles
        + band
        + f'<path d="M0 0 H{vw:.0f}" stroke="{OUT}" stroke-width="10"/>'
        + "</svg>"
    )


@lru_cache(maxsize=8)
def city_hospital(width: int, height: int) -> Location:
    """Corredor de hospital: portas com visor, placa com cruz e luz de emergência pulsando, maca."""
    wide = round(width * (1 + MARGIN * 2))
    x0 = -round(width * MARGIN)
    vw = 1000 * wide / width
    k = width / 1000
    floor_y = round(height * 0.58)
    wall_vh = 1000 * floor_y / width
    wall = _svg_layer(_hospital_wall_svg(vw, wall_vh), wide)
    floor = _svg_layer(
        _tile_floor_svg(vw, 1000 * (height - floor_y) / width, "#E3EBF0", "#B8C7D3", "#06D6A0"), wide
    )
    gurney = _svg_layer(_gurney_svg(), round(420 * k))
    layers = [
        Layer(wall, 0, 0.3, x0),
        Layer(floor, floor_y, 1.0, x0),
        Layer(gurney, floor_y - gurney.height + round(height * 0.03), 0.6, round(width * 0.3)),
    ]
    sx, sy = vw * HOSPITAL_SIGN[0], wall_vh * HOSPITAL_SIGN[1]
    conv = _at(x0, 0, k, 0.3)
    effects = [(0, beacon_effect(conv, sx + 190, sy - 40, k)), (0, beacon_effect(conv, sx - 190, sy - 40, k))]
    return Location(
        "hospital",
        "Hospital",
        width,
        height,
        Image.new("RGB", (width, height), (224, 242, 241)),
        layers,
        effects,
        pan_scale=0.6,
        shade=(60, 90, 90),
    )


# Escola ---------------------------------------------------------------------------------------------------
SCHOOL_WINDOW = (0.78, 0.2, 0.18, 0.42)  # x, y, largura, altura (frações de vw e da parede)
SCHOOL_CLOCK = (0.16, 0.26, 54)


def _school_wall_svg(vw: float, vh: float) -> str:
    bx, by, bw, bh = vw * 0.26, vh * 0.16, vw * 0.44, vh * 0.5
    chalk = "#F1FAEE"
    doodles = (
        f'<path d="M{bx + 50:.0f} {by + 200:.0f} L{bx + 120:.0f} {by + 70:.0f} L{bx + 190:.0f} {by + 200:.0f} Z" fill="none" stroke="{chalk}" stroke-width="6"/>'
        + f'<circle cx="{bx + bw - 90:.0f}" cy="{by + 110:.0f}" r="50" fill="none" stroke="{chalk}" stroke-width="6"/>'
        + "".join(
            f'<path d="M{bx + 240:.0f} {by + 70 + i * 50:.0f} q20 -16 40 0 t40 0 t40 0 t40 0" fill="none" stroke="{chalk}" stroke-width="5"/>'
            for i in range(3)
        )
        + f'<path d="M{bx + 50:.0f} {by + bh - 50:.0f} q60 -80 120 -20 t140 -60" fill="none" stroke="#FFD23F" stroke-width="6"/>'
    )
    wx, wy, ww, wh = (
        vw * SCHOOL_WINDOW[0],
        vh * SCHOOL_WINDOW[1],
        vw * SCHOOL_WINDOW[2],
        vh * SCHOOL_WINDOW[3],
    )
    trunk = f'<rect x="{wx + ww / 2 - 14:.0f}" y="{wy + wh * 0.45:.0f}" width="28" height="{wh * 0.55:.0f}" fill="#7F5539"/>'
    cx, cy, cr = SCHOOL_CLOCK
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vw:.0f} {vh:.0f}">'
        f'<rect x="0" y="0" width="{vw:.0f}" height="{vh:.0f}" fill="#FFF1D6"/>'
        f'<rect x="0" y="{vh * 0.72:.0f}" width="{vw:.0f}" height="{vh * 0.28:.0f}" fill="#F4D58D"/>'
        f'<rect x="{bx - 22:.0f}" y="{by - 22:.0f}" width="{bw + 44:.0f}" height="{bh + 44:.0f}" rx="10" {_s("#BC8A5F")}/>'
        f'<rect x="{bx:.0f}" y="{by:.0f}" width="{bw:.0f}" height="{bh:.0f}" {_s("#2D6A4F", 6)}/>'
        + doodles
        + f'<rect x="{bx + bw * 0.6:.0f}" y="{by + bh + 2:.0f}" width="60" height="16" rx="4" fill="#FFFFFF" stroke="{OUT}" stroke-width="4"/>'
        + _window_svg(wx, wy, ww, wh, trunk, "#BDE0FE")
        + _clock_svg(vw * cx, vh * cy, cr)
        + "</svg>"
    )


def _school_desks_svg(vw: float) -> str:
    def desk(x: float) -> str:
        return (
            f'<rect x="{x}" y="60" width="200" height="26" rx="6" {_s("#E9C46A", 7)}/>'
            f'<path d="M{x + 20} 86 V200 M{x + 180} 86 V200" stroke="{OUT}" stroke-width="10"/>'
            f'<rect x="{x + 60}" y="40" width="70" height="20" rx="4" {_s("#3A86FF", 5)}/>'
            f'<rect x="{x + 210}" y="0" width="20" height="200" {_s("#E76F51", 6)}/>'
            f'<rect x="{x + 190}" y="110" width="80" height="20" {_s("#E76F51", 6)}/>'
        )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vw / 1.35:.0f} 210">'  # carteiras 35% maiores
        + "".join(desk(x) for x in (20, vw / 1.35 - 300))
        + "</svg>"
    )


def _wood_floor_svg(vw: float, vh: float) -> str:
    planks = "".join(
        f'<path d="M0 {y} H{vw:.0f}" stroke="#A47148" stroke-width="6"/>' for y in range(70, int(vh), 70)
    )
    joints = "".join(
        f'<path d="M{x + (r % 2) * 150} {r * 70} v70" stroke="#A47148" stroke-width="5"/>'
        for r in range(int(vh // 70) + 1)
        for x in range(100, int(vw), 300)
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vw:.0f} {vh:.0f}">'
        f'<rect x="0" y="0" width="{vw:.0f}" height="{vh:.0f}" fill="#C89F73"/>'
        + planks
        + joints
        + f'<path d="M0 0 H{vw:.0f}" stroke="{OUT}" stroke-width="10"/>'
        + "</svg>"
    )


@lru_cache(maxsize=8)
def city_school(width: int, height: int) -> Location:
    """Sala de aula: quadro com rabiscos de giz, carteiras, relógio e árvore balançando na janela."""
    wide = round(width * (1 + MARGIN * 2))
    x0 = -round(width * MARGIN)
    vw = 1000 * wide / width
    k = width / 1000
    floor_y = round(height * 0.58)
    wall_vh = 1000 * floor_y / width
    wall = _svg_layer(_school_wall_svg(vw, wall_vh), wide)
    floor = _svg_layer(_wood_floor_svg(vw, 1000 * (height - floor_y) / width), wide)
    desks = _svg_layer(_school_desks_svg(vw), wide)
    layers = [
        Layer(wall, 0, 0.3, x0),
        Layer(floor, floor_y, 1.0, x0),
        Layer(desks, floor_y - desks.height + round(height * 0.03), 0.6, x0),
    ]
    conv = _at(x0, 0, k, 0.3)
    wx, wy, ww, wh = SCHOOL_WINDOW
    cx, cy, cr = SCHOOL_CLOCK
    effects = [
        (0, window_tree_effect(conv, vw * (wx + ww / 2), wall_vh * (wy + wh * 0.38), ww * vw * 0.32, k)),
        (0, clock_effect(conv, vw * cx, wall_vh * cy, cr, k)),
    ]
    return Location(
        "school",
        "Escola",
        width,
        height,
        Image.new("RGB", (width, height), (255, 241, 214)),
        layers,
        effects,
        pan_scale=0.6,
        shade=(110, 80, 50),
    )


# Praça ----------------------------------------------------------------------------------------------------
def _fountain_svg() -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 200">'
        f'<ellipse cx="200" cy="150" rx="190" ry="44" {_s("#ADB5BD")}/>'
        f'<ellipse cx="200" cy="140" rx="160" ry="30" fill="#48CAE4"/>'
        f'<rect x="180" y="60" width="40" height="84" {_s("#CED4DA", 7)}/>'
        f'<ellipse cx="200" cy="62" rx="60" ry="16" {_s("#CED4DA", 7)}/>'
        "</svg>"
    )


def _bench_svg() -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 170">'
        + "".join(
            f'<rect x="10" y="{y}" width="300" height="22" rx="6" {_s("#BC6C25", 6)}/>' for y in (10, 44)
        )
        + f'<rect x="0" y="92" width="320" height="26" rx="6" {_s("#DDA15E", 6)}/>'
        + f'<path d="M40 118 V170 M280 118 V170 M40 33 V92 M280 33 V92" stroke="{OUT}" stroke-width="12"/>'
        "</svg>"
    )


def _plaza_svg(vw: float, vh: float) -> str:
    rings = "".join(
        f'<ellipse cx="{vw / 2:.0f}" cy="{vh * 0.1:.0f}" rx="{r}" ry="{r * 0.28:.0f}" fill="none" stroke="#D4A373" stroke-width="8"/>'
        for r in (260, 420, 600)
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vw:.0f} {vh:.0f}">'
        f'<rect x="-20" y="0" width="{vw + 40:.0f}" height="{vh:.0f}" {_s("#F1DCA7", 8)}/>'
        + rings
        + f'<path d="M-20 {vh * 0.55:.0f} Q{vw * 0.2:.0f} {vh * 0.45:.0f} {vw * 0.3:.0f} {vh + 20:.0f} H-20 Z" {_s("#74C69D", 7)}/>'
        + f'<path d="M{vw + 20:.0f} {vh * 0.5:.0f} Q{vw * 0.8:.0f} {vh * 0.45:.0f} {vw * 0.72:.0f} {vh + 20:.0f} H{vw + 20:.0f} Z" {_s("#74C69D", 7)}/>'
        + "</svg>"
    )


@lru_cache(maxsize=8)
def city_square(width: int, height: int) -> Location:
    """Praça: prédios ao longe, árvores, chafariz com jatos, banco e pombos bicando o chão."""
    sky = _gradient(width, height, (72, 149, 239), (202, 240, 248), 0.6)
    wide = round(width * (1 + MARGIN * 2))
    x0 = -round(width * MARGIN)
    vw = 1000 * wide / width
    k = width / 1000
    ground_y = round(height * 0.6)
    th = 1000 * ground_y / width
    skyline = _svg_layer(_skyline_svg(vw), wide)
    trees = _svg_layer(
        _trees_svg(vw, th * 0.75, "#6C584C", "#52B788", [60, vw * 0.5 - 330, vw * 0.5 + 330, vw - 60], 5),
        wide,
    )
    plaza = _svg_layer(_plaza_svg(vw, 1000 * (height - ground_y) / width), wide)
    fountain = _svg_layer(_fountain_svg(), round(400 * k * 1.5))
    kf = fountain.width / 400
    bench = _svg_layer(_bench_svg(), round(300 * k))
    fx_, fy_ = round(width / 2 - fountain.width / 2), ground_y - fountain.height + round(height * 0.035)
    layers = [
        Layer(skyline, ground_y - skyline.height + round(height * 0.01), 0.15, x0),
        Layer(trees, ground_y - trees.height + round(height * 0.02), 0.4, x0),
        Layer(plaza, ground_y, 1.0, x0),
        Layer(fountain, fy_, 0.7, fx_),
        Layer(bench, ground_y - bench.height + round(height * 0.04), 0.7, round(width * 0.02)),
    ]
    pigeons = [(width * 0.58, height * 0.78), (width * 0.66, height * 0.8), (width * 0.12, height * 0.74)]
    effects = [
        (-1, _clouds(width, height)),
        (-1, birds_effect(width, height)),
        (3, fountain_effect(_at(fx_, fy_, kf, 0.7), 200, 62, kf)),
        (4, pigeons_effect(pigeons, 1.0, width)),
    ]
    return Location("square", "Praça", width, height, sky, layers, effects, shade=(120, 100, 60))


from app.studio_art.home import city_home, city_home_night  # noqa: E402 - usa o motor acima
from app.studio_art.places import KEYWORDS as _PLACE_WORDS  # noqa: E402
from app.studio_art.places import LABELS as _PLACE_LABELS  # noqa: E402
from app.studio_art.places import PLACES as _DAILY_PLACES  # noqa: E402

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
    # Fase 0.7E. Um mundo com ``"hidden": True`` fica fora do seletor (protótipo em aprovação).
    "city": {
        "label": "Cidade",
        "locations": {
            "street": city_street,
            "office": city_office,
            "hospital": city_hospital,
            "school": city_school,
            "square": city_square,
            "home": city_home,  # Fase 0.7F-2: sala de estar (modo história)
            "home_night": city_home_night,
            **_DAILY_PLACES,  # Fase H-3: quarto, cozinha, lanchonete, carro, praia, mercado, parque
        },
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

# Cidade: só palavras de LUGAR (não de assunto), separadas por locação. Notícia de saúde continua no
# fundo “Saúde”; a cidade só entra quando o roteiro passeia por lugares (rua, escritório, escola...).
CITY_PLACES = {
    "street": ("rua", "avenida", "transito", "calcada", "cruzamento", "semaforo", "onibus", "metro"),
    "office": ("escritorio", "empresa", "home office", "sala de reuniao", "expediente"),
    "hospital": ("hospital", "pronto-socorro", "pronto socorro", "posto de saude", " ubs", "clinica"),
    "school": ("escola", "sala de aula", "faculdade", "universidade", "colegio", "creche"),
    "square": ("praca", "bairro", "feira livre", "calcadao"),
    "home": ("em casa", "sala de estar", "sofa", "apartamento"),
    **_PLACE_WORDS,
}
EXPLICIT_PLACES = {"city": CITY_PLACES}  # nomes de lugar que podem repetir a locação anterior
CITY_MIN_HITS = 4
CITY_MIN_PLACES = 2  # lugares diferentes da cidade citados no texto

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
    },
    # Cidade: o lugar dito na cena e também o assunto que costuma acontecer nele.
    "city": {
        "street": (
            *CITY_PLACES["street"],
            "carro",
            "motorista",
            "policia",
            "blitz",
            "entregador",
            "delivery",
            "acidente",
        ),
        "office": (
            *CITY_PLACES["office"],
            "reuniao",
            "chefe",
            "salario",
            "emprego",
            "contrato",
            "trabalho",
            "computador",
        ),
        "hospital": (
            *CITY_PLACES["hospital"],
            "saude",
            "medic",
            "enfermeir",
            "vacina",
            "paciente",
            "plantao",
            "doenca",
        ),
        "school": (*CITY_PLACES["school"], "aluno", "estudante", "professor", "prova", "enem", "aula"),
        "square": (*CITY_PLACES["square"], "passeio", "domingo", "familia", "idoso", "aposentad", "lazer"),
        "home": (*CITY_PLACES["home"], "cafe da manha", "casal", "marido", "esposa"),
        "home_night": ("madrugada", "de noite", "a noite", "chuva", "jantar", "insonia"),
        **{k: CITY_PLACES[k] for k in _PLACE_WORDS},
    },
}
# Sem pista no texto, as cenas passeiam por estes lugares (a batalha só entra quando o texto pede).
LOCATION_TOUR = {
    "medieval": ("castle", "village", "throne", "forest"),
    "city": ("street", "office", "square"),  # hospital e escola só quando o texto pede
}


def _fold(text: str) -> str:
    from app.services.news.text import fold

    return f" {fold(text or '')} "


def detect_world(text: str) -> str | None:
    """Mundo do texto: medieval com ``WORLD_MIN_HITS`` pistas; cidade com pistas fortes de lugar."""
    padded = _fold(text)
    best, hits = None, 0
    for key, words in WORLD_KEYWORDS.items():
        n = sum(padded.count(w) for w in words)
        if n > hits:
            best, hits = key, n
    if best and hits >= WORLD_MIN_HITS:
        return best
    per_place = {k: sum(padded.count(w) for w in words) for k, words in CITY_PLACES.items()}
    places = sum(1 for n in per_place.values() if n)
    if sum(per_place.values()) >= CITY_MIN_HITS and places >= CITY_MIN_PLACES:
        return "city"
    return None


def pick_locations(world: str, texts: list[str]) -> list[str]:
    """Uma locação por cena (chave ``mundo/locação``), pelo texto, sem repetir a anterior — a não ser que
    a cena diga o lugar pelo nome (“na avenida”, “no escritório”): aí o lugar dito vence.

    A primeira cena abre no lugar “cartão-postal” do mundo (o primeiro de ``LOCATION_TOUR``) quando o
    texto não pede outro.
    """
    keywords = LOCATION_KEYWORDS.get(world, {})
    tour = LOCATION_TOUR.get(world) or tuple(keywords)
    named = EXPLICIT_PLACES.get(world, {})
    out: list[str] = []
    prev: str | None = None
    tour_i = 0
    for text in texts:
        padded = _fold(text)
        scores = {k: sum(1 for w in words if w in padded) for k, words in keywords.items()}
        ranked = [k for k in sorted(scores, key=lambda k: scores[k], reverse=True) if scores[k]]
        said = [k for k in ranked if any(w in padded for w in named.get(k, ()))]
        choice = said[0] if said else next((k for k in ranked if k != prev), None)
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
    "city/office": "Escritório",
    "city/hospital": "Hospital",
    "city/school": "Escola",
    "city/square": "Praça",
    "city/home": "Sala (dia)",
    "city/home_night": "Sala (noite, chuva)",
    "medieval/castle": "Castelo (por fora)",
    "medieval/throne": "Salão do trono",
    "medieval/village": "Vila",
    "medieval/forest": "Floresta",
    "medieval/battle": "Campo de batalha",
    **_PLACE_LABELS,
}


def world_keys() -> set[str]:
    """Chaves de cenário dos mundos, no formato ``mundo/locação`` (ex.: ``medieval/castle``)."""
    return {f"{wk}/{lk}" for wk, wd in WORLDS.items() for lk in wd["locations"]}


def location_for(key: str | None, width: int, height: int) -> Location | None:
    if key and key.startswith("gen:"):  # cenário desenhado pela IA para a história (Fase V-1)
        from app.studio_art.scenery import scenery_location  # noqa: PLC0415

        return scenery_location(key, width, height)
    if not key or "/" not in key:
        return None
    world, _, loc = key.partition("/")
    factory = WORLDS.get(world, {}).get("locations", {}).get(loc)
    return factory(width, height) if factory else None
