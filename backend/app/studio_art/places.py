"""Cenários prontos do dia a dia (Fase H-3): quarto, cozinha, lanchonete, carro, praia, mercado e parque.

São a reserva das histórias enquanto (ou quando) a IA não desenha o lugar (Fase V-1), e a IA pode
escolhê-los no campo ``location``. Mesmo motor e mesmo traço de ``app.studio_art.worlds``: camadas
com parallax, contorno escuro grosso, cores chapadas e um ou dois efeitos animados por lugar.
Registrados no mundo ``city`` (``city/bedroom`` etc.).
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

from app.studio_art.cards import FONTS_DIR
from app.studio_art.worlds import (
    MARGIN,
    OUT,
    Effect,
    Layer,
    Location,
    _at,
    _bench_svg,
    _clouds,
    _gradient,
    _s,
    _svg_layer,
    _trees_svg,
    _window_svg,
    _wood_floor_svg,
    birds_effect,
    particles_effect,
    smoke_effect,
    window_tree_effect,
)


def _svg(vw: float, vh: float, body: str) -> str:
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vw:.0f} {vh:.0f}">{body}</svg>'


class _Room:
    """Medidas comuns de um interior: parede até 60% da altura, chão embaixo."""

    def __init__(self, width: int, height: int, floor_ratio: float = 0.6) -> None:
        self.width, self.height = width, height
        self.wide = round(width * (1 + MARGIN * 2))
        self.x0 = -round(width * MARGIN)
        self.vw = 1000 * self.wide / width
        self.k = width / 1000
        self.floor_y = round(height * floor_ratio)
        self.wall_vh = 1000 * self.floor_y / width
        self.floor_vh = 1000 * (height - self.floor_y) / width

    def layer(self, svg: str) -> Image.Image:
        return _svg_layer(svg, self.wide)

    def prop(self, svg: str, units: float, scale: float = 1.0) -> Image.Image:
        return _svg_layer(svg, round(units * self.k * scale))


def _tiles_svg(vw: float, vh: float, base: str, line: str, size: int = 90) -> str:
    grid = "".join(
        f'<path d="M0 {y} H{vw:.0f}" stroke="{line}" stroke-width="4"/>' for y in range(size, int(vh), size)
    )
    grid += "".join(
        f'<path d="M{x} 0 V{vh:.0f}" stroke="{line}" stroke-width="4"/>' for x in range(size, int(vw), size)
    )
    return _svg(
        vw,
        vh,
        f'<rect width="{vw:.0f}" height="{vh:.0f}" fill="{base}"/>{grid}'
        f'<path d="M0 0 H{vw:.0f}" stroke="{OUT}" stroke-width="10"/>',
    )


# Quarto ------------------------------------------------------------------------------------------------


def _bedroom_wall(vw: float, vh: float) -> str:
    wx, wy, ww, wh = vw * 0.62, vh * 0.16, vw * 0.24, vh * 0.38
    stars = "".join(
        f'<circle cx="{x:.0f}" cy="{y:.0f}" r="6" fill="#FFFFFF" opacity="0.5"/>'
        for x, y in (
            (vw * 0.1, vh * 0.12),
            (vw * 0.3, vh * 0.08),
            (vw * 0.5, vh * 0.16),
            (vw * 0.92, vh * 0.1),
        )
    )
    return _svg(
        vw,
        vh,
        f'<rect width="{vw:.0f}" height="{vh:.0f}" fill="#C8B6E2"/>'
        + stars
        + f'<rect x="0" y="{vh - 50:.0f}" width="{vw:.0f}" height="50" fill="#A995C9"/>'
        + _window_svg(wx, wy, ww, wh)
        # pôster e prateleira com livros
        + f'<rect x="{vw * 0.14:.0f}" y="{vh * 0.2:.0f}" width="190" height="250" {_s("#F4A261", 7)}/>'
        + f'<circle cx="{vw * 0.14 + 95:.0f}" cy="{vh * 0.2 + 100:.0f}" r="55" {_s("#FFD23F", 6)}/>'
        + f'<path d="M{vw * 0.14 + 30:.0f} {vh * 0.2 + 220:.0f} l65 -60 l65 60 Z" {_s("#2A9D8F", 6)}/>'
        + f'<rect x="{vw * 0.36:.0f}" y="{vh * 0.34:.0f}" width="260" height="18" {_s("#8D6E63", 6)}/>'
        + "".join(
            f'<rect x="{vw * 0.36 + 20 + i * 42:.0f}" y="{vh * 0.34 - h:.0f}" width="34" height="{h}" {_s(c, 5)}/>'
            for i, (h, c) in enumerate(
                ((90, "#E63946"), (110, "#457B9D"), (80, "#FFD23F"), (100, "#2A9D8F"), (70, "#F4A261"))
            )
        ),
    )


def _bed_svg() -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 460 300">'
        f'<rect x="10" y="20" width="60" height="270" rx="10" {_s("#8D6E63")}/>'
        f'<rect x="40" y="150" width="410" height="110" rx="14" {_s("#FFFFFF")}/>'
        f'<rect x="170" y="130" width="280" height="130" rx="20" {_s("#4D908E")}/>'
        f'<rect x="70" y="105" width="120" height="60" rx="22" {_s("#F1FAEE", 7)}/>'
        f'<path d="M60 260 V295 M430 260 V295" stroke="{OUT}" stroke-width="12"/>'
        "</svg>"
    )


@lru_cache(maxsize=8)
def city_bedroom(width: int, height: int) -> Location:
    """Quarto: pôster, prateleira de livros, cama de lado e árvore balançando na janela."""
    r = _Room(width, height)
    wall = r.layer(_bedroom_wall(r.vw, r.wall_vh))
    floor = r.layer(_wood_floor_svg(r.vw, r.floor_vh))
    bed = r.prop(_bed_svg(), 460, 1.25)
    layers = [
        Layer(wall, 0, 0.3, r.x0),
        Layer(floor, r.floor_y, 1.0, r.x0),
        Layer(bed, r.floor_y - round(bed.height * 0.55), 0.55, -round(width * 0.2)),
    ]
    conv = _at(r.x0, 0, r.k, 0.3)
    wx, wy, ww, wh = r.vw * 0.62, r.wall_vh * 0.16, r.vw * 0.24, r.wall_vh * 0.38
    effects = [(0, window_tree_effect(conv, wx + ww * 0.5, wy + wh * 0.45, ww * 0.32, r.k))]
    return Location(
        "bedroom", "Quarto", width, height, Image.new("RGB", (width, height), (200, 182, 226)),
        layers, effects, pan_scale=0.5, shade=(110, 80, 55),
    )  # fmt: skip


# Cozinha -----------------------------------------------------------------------------------------------

KITCHEN_POT = (0.13, 0.6)  # panela no fogão (fração de vw, fração da altura da parede)


def _kitchen_wall(vw: float, vh: float) -> str:
    top = vh * 0.48  # azulejo da bancada para baixo
    counter_y = vh * 0.66
    cabinets = "".join(
        f'<rect x="{x:.0f}" y="{vh * 0.08:.0f}" width="170" height="{vh * 0.26:.0f}" {_s("#F2E8CF", 7)}/>'
        f'<circle cx="{x + 150:.0f}" cy="{vh * 0.08 + vh * 0.13:.0f}" r="8" fill="{OUT}"/>'
        for x in (vw * 0.06, vw * 0.06 + 180, vw * 0.06 + 360)
    )
    tiles = "".join(
        f'<rect x="{x}" y="{y:.0f}" width="80" height="60" fill="none" stroke="#9FC2CC" stroke-width="3"/>'
        for x in range(0, int(vw), 80)
        for y in (top + i * 60 for i in range(int((counter_y - top) // 60) + 1))
    )
    px, py = vw * KITCHEN_POT[0], vh * KITCHEN_POT[1]
    return _svg(
        vw,
        vh,
        f'<rect width="{vw:.0f}" height="{vh:.0f}" fill="#FFE8D6"/>'
        f'<rect x="0" y="{top:.0f}" width="{vw:.0f}" height="{counter_y - top:.0f}" fill="#CDE7EE"/>'
        + tiles
        + cabinets
        + _window_svg(vw * 0.56, vh * 0.1, vw * 0.18, vh * 0.3)
        # bancada, fogão e panela
        + f'<rect x="0" y="{counter_y:.0f}" width="{vw * 0.8:.0f}" height="{vh - counter_y:.0f}" {_s("#B5838D")}/>'
        + f'<rect x="0" y="{counter_y - 24:.0f}" width="{vw * 0.8:.0f}" height="30" {_s("#6D6875", 7)}/>'
        + f'<rect x="{px - 120:.0f}" y="{counter_y - 30:.0f}" width="240" height="{vh - counter_y + 30:.0f}" {_s("#ADB5BD")}/>'
        + f'<rect x="{px - 80:.0f}" y="{counter_y + 40:.0f}" width="160" height="100" rx="8" {_s("#343A40", 6)}/>'
        + f'<path d="M{px - 70:.0f} {py:.0f} h140 v{counter_y - py - 30:.0f} h-140 Z" {_s("#E63946", 7)}/>'
        + f'<path d="M{px - 90:.0f} {py:.0f} h180" stroke="{OUT}" stroke-width="12"/>'
        # geladeira
        + f'<rect x="{vw * 0.82:.0f}" y="{vh * 0.12:.0f}" width="{vw * 0.15:.0f}" height="{vh * 0.88:.0f}" rx="18" {_s("#E9ECEF")}/>'
        + f'<path d="M{vw * 0.82:.0f} {vh * 0.45:.0f} h{vw * 0.15:.0f}" stroke="{OUT}" stroke-width="7"/>'
        + f'<path d="M{vw * 0.84:.0f} {vh * 0.25:.0f} v80 M{vw * 0.84:.0f} {vh * 0.52:.0f} v80" stroke="{OUT}" stroke-width="10"/>'
        + f'<rect x="{vw * 0.88:.0f}" y="{vh * 0.2:.0f}" width="40" height="50" {_s("#FFD23F", 5)}/>',
    )


@lru_cache(maxsize=8)
def city_kitchen(width: int, height: int) -> Location:
    """Cozinha: armários, azulejo, fogão com panela soltando vapor, geladeira e árvore na janela."""
    r = _Room(width, height)
    wall = r.layer(_kitchen_wall(r.vw, r.wall_vh))
    floor = r.layer(_tiles_svg(r.vw, r.floor_vh, "#E9EDC9", "#CCD5AE"))
    layers = [Layer(wall, 0, 0.3, r.x0), Layer(floor, r.floor_y, 1.0, r.x0)]
    conv = _at(r.x0, 0, r.k, 0.3)
    px, py = conv(r.vw * KITCHEN_POT[0], r.wall_vh * KITCHEN_POT[1], 0)
    wx, wy, ww, wh = r.vw * 0.56, r.wall_vh * 0.1, r.vw * 0.18, r.wall_vh * 0.3
    effects = [
        (0, window_tree_effect(conv, wx + ww * 0.5, wy + wh * 0.5, ww * 0.34, r.k)),
        (0, smoke_effect([(px, py - height * 0.01)], 0.3, width, height)),
    ]
    return Location(
        "kitchen", "Cozinha", width, height, Image.new("RGB", (width, height), (255, 232, 214)),
        layers, effects, pan_scale=0.5, shade=(120, 110, 80),
    )  # fmt: skip


# Lanchonete --------------------------------------------------------------------------------------------

DINER_SIGN = (0.5, 0.13)  # letreiro de neon (centro)


def _diner_wall(vw: float, vh: float) -> str:
    stripe = "".join(
        f'<rect x="{x}" y="{vh * 0.56:.0f}" width="40" height="{vh * 0.44:.0f}" fill="{"#E63946" if (x // 40) % 2 else "#FFFFFF"}"/>'
        for x in range(0, int(vw), 40)
    )
    menu = "".join(
        f'<rect x="{vw * 0.08 + 30:.0f}" y="{vh * 0.3 + 40 + i * 50:.0f}" width="{w}" height="14" rx="7" fill="#F1FAEE"/>'
        f'<rect x="{vw * 0.08 + 270:.0f}" y="{vh * 0.3 + 40 + i * 50:.0f}" width="50" height="14" rx="7" fill="#FFD23F"/>'
        for i, w in enumerate((180, 150, 200, 130))
    )
    sx, sy = vw * DINER_SIGN[0], vh * DINER_SIGN[1]
    return _svg(
        vw,
        vh,
        f'<rect width="{vw:.0f}" height="{vh:.0f}" fill="#FFF3B0"/>'
        + stripe
        + f'<path d="M0 {vh * 0.56:.0f} H{vw:.0f}" stroke="{OUT}" stroke-width="10"/>'
        # cardápio
        + f'<rect x="{vw * 0.08:.0f}" y="{vh * 0.3:.0f}" width="350" height="250" rx="12" {_s("#2B2D42")}/>'
        + menu
        # placa do neon (o brilho é efeito)
        + f'<rect x="{sx - 230:.0f}" y="{sy - 60:.0f}" width="460" height="120" rx="20" {_s("#1D3557")}/>'
        # janela com toldo
        + _window_svg(vw * 0.66, vh * 0.24, vw * 0.24, vh * 0.26)
        + "".join(
            f'<path d="M{vw * 0.64 + i * 50:.0f} {vh * 0.2:.0f} h50 l-8 40 h-34 Z" {_s("#E63946" if i % 2 else "#FFFFFF", 5)}/>'
            for i in range(int(vw * 0.28 // 50))
        ),
    )


def _counter_svg(vw: float) -> str:
    stools = "".join(
        f'<rect x="{x - 8:.0f}" y="150" width="16" height="90" fill="{OUT}"/>'
        f'<ellipse cx="{x:.0f}" cy="150" rx="55" ry="22" {_s("#E63946", 7)}/>'
        for x in (vw * 0.12, vw * 0.88)
    )
    return _svg(
        vw,
        240,
        f'<rect x="0" y="20" width="{vw * 0.3:.0f}" height="200" {_s("#457B9D")}/>'
        f'<rect x="{vw * 0.7:.0f}" y="20" width="{vw * 0.3:.0f}" height="200" {_s("#457B9D")}/>'
        f'<rect x="0" y="0" width="{vw * 0.32:.0f}" height="34" {_s("#E9ECEF", 7)}/>'
        f'<rect x="{vw * 0.68:.0f}" y="0" width="{vw * 0.32:.0f}" height="34" {_s("#E9ECEF", 7)}/>'
        # milk-shake e lanche no balcão
        f'<path d="M{vw * 0.2:.0f} -0 l-22 -90 h60 l-22 90 Z" {_s("#FFAFCC", 6)}/>' + stools,
    )


def neon_effect(conv: Callable, ux: float, uy: float, k: float, text_w: float) -> Effect:
    """Letreiro de neon: pisca às vezes e brilha pulsando."""
    glow = Image.new("RGBA", (round(text_w * k * 1.3), round(170 * k)), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    for i in range(10, 0, -1):
        gd.rounded_rectangle(
            [i * 6 * k, i * 4 * k, glow.width - i * 6 * k, glow.height - i * 4 * k],
            radius=round(40 * k),
            fill=(255, 90, 160, 9),
        )

    font = ImageFont.truetype(str(FONTS_DIR / "Bangers-Regular.ttf"), round(84 * k))

    def fx(canvas: Image.Image, t: float, pan: float) -> None:
        on = not (2.1 < t % 5.3 < 2.25 or 2.4 < t % 5.3 < 2.5)
        x, y = conv(ux, uy, pan)
        if on:
            canvas.paste(glow, (round(x - glow.width / 2), round(y - glow.height / 2)), glow)
        d = ImageDraw.Draw(canvas)
        color = (255, 120, 190) if on else (120, 60, 90)
        d.text(
            (x, y),
            "LANCHES",
            font=font,
            fill=color,
            anchor="mm",
            stroke_width=max(2, round(4 * k)),
            stroke_fill=(255, 230, 245) if on else (60, 30, 45),
        )

    return fx


@lru_cache(maxsize=8)
def city_diner(width: int, height: int) -> Location:
    """Lanchonete: azulejo xadrez vermelho, cardápio, toldo, letreiro de neon e balcão com banquetas."""
    r = _Room(width, height, 0.64)
    wall = r.layer(_diner_wall(r.vw, r.wall_vh))
    floor = r.layer(_tiles_svg(r.vw, r.floor_vh, "#F1FAEE", "#1D3557", 110))
    counter = _svg_layer(_counter_svg(r.vw), r.wide)
    layers = [
        Layer(wall, 0, 0.3, r.x0),
        Layer(floor, r.floor_y, 1.0, r.x0),
        Layer(counter, height - counter.height - round(height * 0.02), 1.0, r.x0),
    ]
    conv = _at(r.x0, 0, r.k, 0.3)
    effects = [(0, neon_effect(conv, r.vw * DINER_SIGN[0], r.wall_vh * DINER_SIGN[1], r.k, 420))]
    return Location(
        "diner", "Lanchonete", width, height, Image.new("RGB", (width, height), (255, 243, 176)),
        layers, effects, pan_scale=0.5, shade=(90, 60, 60),
    )  # fmt: skip


# Carro (por dentro) ------------------------------------------------------------------------------------


def _car_inside_svg(vw: float, vh: float) -> str:
    """Moldura do carro visto de dentro: teto, colunas, painel e volante (o para-brisa fica vazado)."""
    dash_y = vh * 0.72
    return _svg(
        vw,
        vh,
        f'<path d="M0 0 H{vw:.0f} V{vh * 0.14:.0f} Q{vw / 2:.0f} {vh * 0.08:.0f} 0 {vh * 0.14:.0f} Z" {_s("#3D405B")}/>'
        f'<path d="M0 {vh * 0.14:.0f} L{vw * 0.1:.0f} {vh * 0.12:.0f} L{vw * 0.03:.0f} {dash_y:.0f} H0 Z" {_s("#3D405B")}/>'
        f'<path d="M{vw:.0f} {vh * 0.14:.0f} L{vw * 0.9:.0f} {vh * 0.12:.0f} L{vw * 0.97:.0f} {dash_y:.0f} H{vw:.0f} Z" {_s("#3D405B")}/>'
        f'<rect x="{vw / 2 - 50:.0f}" y="{vh * 0.12:.0f}" width="100" height="36" rx="10" {_s("#ADB5BD", 6)}/>'
        f'<path d="M0 {dash_y:.0f} Q{vw / 2:.0f} {dash_y - 60:.0f} {vw:.0f} {dash_y:.0f} V{vh:.0f} H0 Z" {_s("#2B2D42")}/>'
        f'<rect x="{vw / 2 - 90:.0f}" y="{dash_y + 10:.0f}" width="180" height="70" rx="10" {_s("#14213D", 6)}/>'
        f'<rect x="{vw / 2 - 70:.0f}" y="{dash_y + 25:.0f}" width="140" height="40" rx="6" fill="#4CC9F0"/>'
        f'<circle cx="{vw * 0.22:.0f}" cy="{dash_y + 90:.0f}" r="120" fill="none" stroke="{OUT}" stroke-width="36"/>'
        f'<circle cx="{vw * 0.22:.0f}" cy="{dash_y + 90:.0f}" r="120" fill="none" stroke="#495057" stroke-width="20"/>'
        f'<path d="M{vw * 0.22 - 110:.0f} {dash_y + 90:.0f} H{vw * 0.22 + 110:.0f}" stroke="#495057" stroke-width="18"/>',
    )


def road_effect(width: int, height: int, horizon: float) -> Effect:
    """Estrada vista pelo para-brisa: faixas e postes vindo na direção da câmera."""
    rng = random.Random(7)  # noqa: S311
    trees = [rng.random() for _ in range(6)]

    def fx(canvas: Image.Image, t: float, _pan: float) -> None:
        d = ImageDraw.Draw(canvas)
        cx, hy = width / 2, height * horizon
        bottom = height
        d.polygon(
            [(cx - width * 0.04, hy), (cx + width * 0.04, hy), (width * 1.1, bottom), (-width * 0.1, bottom)],
            fill=(73, 80, 87),
        )
        for i in range(6):  # faixas no meio, aceleram perto da câmera
            p = ((t * 0.7 + i / 6) % 1) ** 2
            p2 = min(1, p + 0.05 + p * 0.1)
            y1, y2 = hy + (bottom - hy) * p, hy + (bottom - hy) * p2
            w1, w2 = 4 + 40 * p, 4 + 40 * p2
            d.polygon(
                [(cx - w1 / 2, y1), (cx + w1 / 2, y1), (cx + w2 / 2, y2), (cx - w2 / 2, y2)],
                fill=(255, 210, 63),
            )
        for j, off in enumerate(trees):  # árvores passando dos dois lados
            p = ((t * 0.5 + off) % 1) ** 2
            side = -1 if j % 2 else 1
            x = cx + side * (width * 0.05 + width * 0.9 * p)
            y = hy + (bottom - hy) * p * 0.6
            r = 10 + 150 * p
            d.rectangle(
                [x - r * 0.12, y, x + r * 0.12, y + r * 1.2], fill=(108, 88, 76), outline=(27, 27, 27)
            )
            d.ellipse(
                [x - r, y - r * 1.4, x + r, y + r * 0.4],
                fill=(82, 183, 136),
                outline=(27, 27, 27),
                width=max(2, round(r / 25)),
            )

    return fx


@lru_cache(maxsize=8)
def city_car(width: int, height: int) -> Location:
    """Dentro do carro: estrada andando pelo para-brisa, painel, volante e retrovisor."""
    horizon = 0.36
    sky = _gradient(width, height, (72, 149, 239), (202, 240, 248), horizon)
    ImageDraw.Draw(sky).rectangle([0, round(height * horizon), width, height], fill=(149, 213, 178))
    frame = _svg_layer(_car_inside_svg(1000, 1000 * height / width), width, height)
    layers = [Layer(frame, 0, 0.0, 0)]
    effects = [(-1, _clouds(width, height)), (-1, road_effect(width, height, horizon))]
    return Location(
        "car", "Carro (por dentro)", width, height, sky, layers, effects, pan_scale=0.0, shade=(30, 30, 40)
    )


# Praia -------------------------------------------------------------------------------------------------


def _beach_svg(vw: float, vh: float) -> str:
    """Areia com guarda-sol, toalha, balde e conchas."""
    return _svg(
        vw,
        vh,
        f'<rect width="{vw:.0f}" height="{vh:.0f}" fill="#F6D7A7"/>'
        f'<path d="M0 0 Q{vw * 0.25:.0f} 30 {vw * 0.5:.0f} 10 T{vw:.0f} 14 V0 Z" fill="#FFFFFF" opacity="0.7"/>'
        f'<path d="M0 0 H{vw:.0f}" stroke="{OUT}" stroke-width="8"/>'
        f'<rect x="{vw * 0.66:.0f}" y="{vh * 0.25:.0f}" width="260" height="110" rx="10" transform="rotate(-6 {vw * 0.66 + 130:.0f} {vh * 0.25 + 55:.0f})" {_s("#4CC9F0", 7)}/>'
        + "".join(
            f'<path d="M{x:.0f} {y:.0f} q18 -26 36 0 Z" {_s("#FFAFCC", 5)}/>'
            for x, y in ((vw * 0.2, vh * 0.6), (vw * 0.45, vh * 0.8), (vw * 0.8, vh * 0.7))
        )
        + f'<path d="M{vw * 0.12:.0f} {vh * 0.32:.0f} l12 70 h56 l12 -70 Z" {_s("#E63946", 6)}/>',
    )


def _umbrella_svg() -> str:
    stripes = "".join(
        f'<path d="M200 60 L{20 + i * 72} 190 Q{56 + i * 72} 170 {92 + i * 72} 190 Z" {_s("#E63946" if i % 2 else "#FFFFFF", 6)}/>'
        for i in range(5)
    )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 560">'
        f'<path d="M200 60 V560" stroke="{OUT}" stroke-width="16"/><path d="M200 60 V560" stroke="#F1FAEE" stroke-width="6"/>'
        + stripes
        + "</svg>"
    )


def waves_effect(width: int, top: float, bottom: float) -> Effect:
    """Mar: faixas de espuma indo e voltando e brilho na água."""

    def fx(canvas: Image.Image, t: float, pan: float) -> None:
        d = ImageDraw.Draw(canvas)
        d.rectangle([0, top, width, bottom], fill=(0, 150, 199))
        for i in range(4):
            y = top + (bottom - top) * (0.2 + i * 0.22)
            shift = math.sin(t * 1.2 + i) * width * 0.03 - pan * 0.2
            for x0 in range(-200, width + 200, 160):
                x = x0 + shift + (i % 2) * 80
                d.arc(
                    [x, y - 12, x + 90, y + 12],
                    200,
                    340,
                    fill=(202, 240, 248),
                    width=max(3, round(width / 300)),
                )
        reach = (math.sin(t * 0.9) + 1) / 2  # espuma na beira da areia
        d.rectangle([0, bottom - 8 - reach * 24, width, bottom + 4], fill=(240, 250, 255))

    return fx


@lru_cache(maxsize=8)
def city_beach(width: int, height: int) -> Location:
    """Praia: sol, nuvens, gaivotas, mar com ondas, areia e guarda-sol listrado."""
    r = _Room(width, height, 0.62)
    sea_top = round(height * 0.44)
    sky = _gradient(width, height, (76, 201, 240), (230, 247, 255), 0.44)
    d = ImageDraw.Draw(sky)
    sr = round(width * 0.09)
    d.ellipse(
        [width * 0.72 - sr, height * 0.1 - sr, width * 0.72 + sr, height * 0.1 + sr],
        fill=(255, 210, 63),
        outline=(27, 27, 27),
        width=6,
    )
    sand = r.layer(_beach_svg(r.vw, r.floor_vh))
    umbrella = r.prop(_umbrella_svg(), 400, 1.1)
    layers = [
        Layer(sand, r.floor_y, 1.0, r.x0),
        Layer(umbrella, r.floor_y - round(umbrella.height * 0.62), 0.8, round(width * 0.7)),
    ]
    effects = [
        (-1, _clouds(width, height)),
        (-1, birds_effect(width, height)),
        (-1, waves_effect(width, sea_top, r.floor_y)),
    ]
    return Location(
        "beach", "Praia", width, height, sky, layers, effects, pan_scale=0.6, shade=(150, 110, 60)
    )


# Mercado -----------------------------------------------------------------------------------------------

MARKET_SIGN = (0.5, 0.08)


def _shelves_svg(vw: float, vh: float) -> str:
    colors = ("#E63946", "#FFD23F", "#2A9D8F", "#F4A261", "#457B9D", "#FFAFCC", "#8AC926")
    rng = random.Random(3)  # noqa: S311
    out = [f'<rect width="{vw:.0f}" height="{vh:.0f}" fill="#E9F5DB"/>']
    for sx in (vw * 0.02, vw * 0.36, vw * 0.7):
        w = vw * 0.28
        out.append(
            f'<rect x="{sx:.0f}" y="{vh * 0.2:.0f}" width="{w:.0f}" height="{vh * 0.8:.0f}" {_s("#ADB5BD")}/>'
        )
        for row in range(4):
            y = vh * 0.2 + 40 + row * vh * 0.19
            x = sx + 16
            while x < sx + w - 50:
                bw, bh = rng.choice((40, 50, 60)), rng.choice((60, 80, 100))
                out.append(
                    f'<rect x="{x:.0f}" y="{y + 110 - bh:.0f}" width="{bw}" height="{bh}" rx="6" {_s(rng.choice(colors), 5)}/>'
                )
                x += bw + 10
            out.append(
                f'<rect x="{sx:.0f}" y="{y + 110:.0f}" width="{w:.0f}" height="20" {_s("#6C757D", 6)}/>'
            )
    return _svg(vw, vh, "".join(out))


def _cart_svg() -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 260">'
        f'<path d="M10 20 H50 L80 170 H250 L280 60 H64" fill="none" stroke="{OUT}" stroke-width="16" stroke-linejoin="round"/>'
        f'<path d="M10 20 H50 L80 170 H250 L280 60 H64" fill="none" stroke="#ADB5BD" stroke-width="7" stroke-linejoin="round"/>'
        f'<rect x="110" y="70" width="60" height="70" rx="6" {_s("#FFD23F", 6)}/><rect x="180" y="90" width="50" height="50" rx="6" {_s("#E63946", 6)}/>'
        f'<circle cx="100" cy="225" r="24" {_s("#343A40")}/><circle cx="230" cy="225" r="24" {_s("#343A40")}/>'
        "</svg>"
    )


def swing_sign_effect(conv: Callable, ux: float, uy: float, k: float) -> Effect:
    """Placa de “OFERTA” pendurada balançando (desenhada uma vez, só gira)."""
    w, h = round(300 * k), round(130 * k)
    sign = Image.new("RGBA", (w, h * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(sign)
    lw = max(3, round(7 * k))
    d.line([(w * 0.2, 0), (w * 0.2, h * 0.5)], fill=(27, 27, 27), width=lw)
    d.line([(w * 0.8, 0), (w * 0.8, h * 0.5)], fill=(27, 27, 27), width=lw)
    d.rounded_rectangle(
        [0, h * 0.5, w - 1, h * 1.5], radius=round(18 * k), fill=(230, 57, 70), outline=(27, 27, 27), width=lw
    )
    d.ellipse([w * 0.38, h * 0.72, w * 0.62, h * 1.28], fill=(255, 210, 63), outline=(27, 27, 27), width=lw)
    d.text((w / 2, h), "%", fill=(27, 27, 27), anchor="mm", font_size=round(60 * k))

    def fx(canvas: Image.Image, t: float, pan: float) -> None:
        img = sign.rotate(math.sin(t * 2.2) * 6, resample=Image.BICUBIC, center=(w / 2, 0))
        x, y = conv(ux, uy, pan)
        canvas.paste(img, (round(x - w / 2), round(y)), img)

    return fx


@lru_cache(maxsize=8)
def city_market(width: int, height: int) -> Location:
    """Mercado: prateleiras coloridas, piso xadrez, carrinho e placa de oferta balançando."""
    r = _Room(width, height, 0.62)
    shelves = r.layer(_shelves_svg(r.vw, r.wall_vh))
    floor = r.layer(_tiles_svg(r.vw, r.floor_vh, "#F8F9FA", "#CED4DA", 100))
    cart = r.prop(_cart_svg(), 300, 1.1)
    layers = [
        Layer(shelves, 0, 0.3, r.x0),
        Layer(floor, r.floor_y, 1.0, r.x0),
        Layer(cart, r.floor_y - round(cart.height * 0.35), 0.8, round(width * 0.68)),
    ]
    conv = _at(r.x0, 0, r.k, 0.3)
    effects = [(0, swing_sign_effect(conv, r.vw * MARKET_SIGN[0], 0, r.k))]
    return Location(
        "market", "Mercado", width, height, Image.new("RGB", (width, height), (233, 245, 219)),
        layers, effects, pan_scale=0.5, shade=(100, 110, 100),
    )  # fmt: skip


# Parque ------------------------------------------------------------------------------------------------


def _park_ground_svg(vw: float, vh: float) -> str:
    flowers = "".join(
        f'<circle cx="{x:.0f}" cy="{y:.0f}" r="10" {_s(c, 4)}/>'
        for x, y, c in (
            (vw * 0.08, vh * 0.2, "#FFAFCC"),
            (vw * 0.15, vh * 0.5, "#FFD23F"),
            (vw * 0.88, vh * 0.3, "#FFAFCC"),
            (vw * 0.93, vh * 0.65, "#FFFFFF"),
        )
    )
    return _svg(
        vw,
        vh,
        f'<rect width="{vw:.0f}" height="{vh:.0f}" fill="#80B918"/>'
        f'<path d="M{vw * 0.42:.0f} 0 H{vw * 0.58:.0f} L{vw * 0.78:.0f} {vh:.0f} H{vw * 0.22:.0f} Z" {_s("#DDB892", 7)}/>'
        f'<ellipse cx="{vw * 0.14:.0f}" cy="{vh * 0.1:.0f}" rx="{vw * 0.12:.0f}" ry="40" {_s("#48CAE4", 7)}/>'
        f'<path d="M0 0 H{vw:.0f}" stroke="{OUT}" stroke-width="8"/>' + flowers,
    )


@lru_cache(maxsize=8)
def city_park(width: int, height: int) -> Location:
    """Parque: árvores, lago, caminho de terra, banco, folhas caindo, nuvens e passarinhos."""
    r = _Room(width, height, 0.6)
    sky = _gradient(width, height, (72, 149, 239), (202, 240, 248), 0.6)
    th = 1000 * r.floor_y / width
    hills = r.layer(
        _svg(
            r.vw,
            200,
            f'<path d="M0 200 Q{r.vw * 0.3:.0f} 40 {r.vw * 0.6:.0f} 150 T{r.vw:.0f} 90 V200 Z" {_s("#55A630", 7)}/>',
        )
    )
    trees = r.layer(
        _trees_svg(r.vw, th * 0.8, "#6C584C", "#2D6A4F", [80, r.vw * 0.3, r.vw * 0.72, r.vw - 70], 9)
    )
    ground = r.layer(_park_ground_svg(r.vw, r.floor_vh))
    bench = r.prop(_bench_svg(), 300, 1.0)
    layers = [
        Layer(hills, r.floor_y - hills.height + round(height * 0.01), 0.15, r.x0),
        Layer(trees, r.floor_y - trees.height + round(height * 0.02), 0.4, r.x0),
        Layer(ground, r.floor_y, 1.0, r.x0),
        Layer(bench, r.floor_y - bench.height + round(height * 0.05), 0.7, round(width * 0.7)),
    ]
    effects = [
        (-1, _clouds(width, height)),
        (-1, birds_effect(width, height)),
        (3, particles_effect(width, height, kind="leaves", count=10, seed=4)),
    ]
    return Location("park", "Parque", width, height, sky, layers, effects, shade=(40, 80, 30))


PLACES = {
    "bedroom": city_bedroom,
    "kitchen": city_kitchen,
    "diner": city_diner,
    "car": city_car,
    "beach": city_beach,
    "market": city_market,
    "park": city_park,
}
LABELS = {
    "city/bedroom": "Quarto",
    "city/kitchen": "Cozinha",
    "city/diner": "Lanchonete",
    "city/car": "Carro (por dentro)",
    "city/beach": "Praia",
    "city/market": "Mercado",
    "city/park": "Parque",
}
KEYWORDS = {  # sem acento, como em worlds._fold
    "bedroom": ("quarto", "cama", "dormitorio"),
    "kitchen": ("cozinha", "fogao", "geladeira", "panela"),
    "diner": ("lanchonete", "hamburgueria", "padaria", "restaurante", "cafeteria", "balcao"),
    "car": ("no carro", "dentro do carro", "dirigindo", "volante", "estrada", "viagem de carro"),
    "beach": ("praia", "areia", " mar ", "litoral", "onda"),
    "market": ("mercado", "supermercado", "prateleira", "carrinho de compras"),
    "park": ("parque", "lago", "trilha", "piquenique"),
}
