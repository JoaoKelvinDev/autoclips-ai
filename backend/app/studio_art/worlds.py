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


@dataclass(slots=True)
class Location:
    key: str
    label: str
    width: int
    height: int
    sky: Image.Image
    layers: list[Layer] = field(default_factory=list)
    clouds: list[tuple[Image.Image, float, float, float]] = field(default_factory=list)  # img, x0, y, vel
    flags: list[tuple[float, float, float]] = field(default_factory=list)  # x, y no quadro, parallax
    birds: bool = False

    def frame(self, t: float, pan_direction: int = 1) -> Image.Image:
        """Quadro do cenário no instante ``t`` (sem personagens)."""
        w, h = self.width, self.height
        canvas = self.sky.copy()
        pan = pan_direction * PAN_PX_PER_SECOND * (w / 1080) * t
        for img, x0, y, vel in self.clouds:
            span = w + img.width
            x = (x0 + vel * t) % span - img.width
            canvas.paste(img, (round(x), round(y)), img)
        if self.birds:
            _draw_birds(canvas, t, w, h)
        for i, layer in enumerate(self.layers):
            dx = -pan * layer.parallax
            canvas.paste(layer.image, (round(layer.x + dx), layer.y), layer.image)
            if i == 2:  # bandeiras presas ao castelo (camada 2), mesma câmera
                for fx, fy, par in self.flags:
                    _draw_flag(canvas, fx - pan * par, fy, t, w)
        return canvas


def _draw_flag(canvas: Image.Image, x: float, y: float, t: float, w: int) -> None:
    """Bandeira tremulando: polígono com onda que corre ao longo do pano."""
    draw = ImageDraw.Draw(canvas)
    length, height = w * 0.075, w * 0.045
    top, bottom = [], []
    steps = 10
    for i in range(steps + 1):
        u = i / steps
        wave = math.sin(t * 7 - u * 5) * height * 0.18 * u
        top.append((x + u * length, y + wave))
        bottom.append((x + u * length * 0.96, y + height + wave))
    pts = top + bottom[::-1]
    draw.polygon(pts, fill=(255, 210, 63), outline=(27, 27, 27), width=max(3, round(w / 300)))


def _draw_birds(canvas: Image.Image, t: float, w: int, h: int) -> None:
    draw = ImageDraw.Draw(canvas)
    lw = max(3, round(w / 320))
    for k, (y0, speed, phase) in enumerate(((0.2, 70, 0.0), (0.24, 60, 0.4), (0.18, 80, 0.7))):
        span = w * 1.4
        x = (phase * span + speed * (w / 1080) * t) % span - w * 0.2
        y = h * y0 + math.sin(t * 2 + k) * h * 0.006
        flap = math.sin(t * 10 + k) * w * 0.008
        s = w * 0.018
        draw.line([(x - s, y - flap), (x, y), (x + s, y - flap)], fill=(27, 27, 27), width=lw, joint="curve")


@lru_cache(maxsize=8)
def medieval_castle(width: int, height: int) -> Location:
    """Castelo visto de fora, no fim de tarde (céu azul → laranja para o texto amarelo contrastar)."""
    sky = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(sky)
    top, horizon = (46, 92, 138), (244, 162, 97)
    horizon_y = height * 0.5
    for y in range(height):
        k = min(1.0, y / horizon_y)
        draw.line(
            [(0, y), (width, y)],
            fill=tuple(round(a + (b - a) * k) for a, b in zip(top, horizon, strict=True)),
        )
    sun_r = width * 0.065
    draw.ellipse(
        [width * 0.86 - sun_r, height * 0.25 - sun_r, width * 0.86 + sun_r, height * 0.25 + sun_r],
        fill=(255, 221, 120),
    )

    wide = round(width * (1 + MARGIN * 2))
    x0 = -round(width * MARGIN)

    def svg_layer(svg: str, w_px: int) -> Image.Image:
        return _raster(svg.replace("<svg ", f'<svg width="{w_px}" ', 1))

    mountains = svg_layer(_mountains_svg(), wide)
    mountains = mountains.resize((mountains.width, round(mountains.height * 1.6)), Image.LANCZOS)
    hills = svg_layer(_hills_svg(), wide)
    castle_w = round(width * 1.02)
    castle = svg_layer(_castle_svg(), castle_w)
    ground = svg_layer(_ground_svg(), wide)
    bush = svg_layer(_bush_svg(), round(width * 0.34))
    cloud = svg_layer(_cloud_svg(), round(width * 0.3))
    cloud_small = cloud.resize((round(cloud.width * 0.6), round(cloud.height * 0.6)), Image.LANCZOS)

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
    flags = [(castle_x + fx * scale, castle_y + fy * scale, 0.55) for fx, fy in CASTLE_FLAGS]
    clouds = [
        (cloud, width * 0.05, height * 0.06, width * 0.025),
        (cloud_small, width * 0.6, height * 0.15, width * 0.04),
        (cloud_small, width * 1.1, height * 0.03, width * 0.03),
    ]
    return Location("castle", "Castelo (por fora)", width, height, sky, layers, clouds, flags, birds=True)


WORLDS = {"medieval": {"label": "Idade Média", "locations": {"castle": medieval_castle}}}


def world_keys() -> set[str]:
    """Chaves de cenário dos mundos, no formato ``mundo/locação`` (ex.: ``medieval/castle``)."""
    return {f"{wk}/{lk}" for wk, wd in WORLDS.items() for lk in wd["locations"]}


def location_for(key: str | None, width: int, height: int) -> Location | None:
    if not key or "/" not in key:
        return None
    world, _, loc = key.partition("/")
    factory = WORLDS.get(world, {}).get("locations", {}).get(loc)
    return factory(width, height) if factory else None
