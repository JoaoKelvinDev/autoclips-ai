"""Sala de estar (Fase 0.7F-2): a casa da Ana e do Léo, de dia e de noite com chuva.

De dia: janela com árvore balançando, luz clara. De noite: chuva escorrendo na janela, relâmpago de vez
em quando, TV piscando luz azul, abajur aceso e um tom azulado por cima de tudo (inclusive dos
personagens), para o clima de suspense.

Usa o mesmo motor de ``app.studio_art.worlds`` (camadas + efeitos); é registrada lá no mundo ``city``.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from functools import lru_cache

from PIL import Image, ImageDraw

from app.studio_art.worlds import (
    MARGIN,
    OUT,
    Effect,
    Layer,
    Location,
    _at,
    _s,
    _svg_layer,
    window_tree_effect,
)

# Posições em frações da largura útil (vw) e da altura da parede (wall_vh).
HOME_WINDOW = (0.1, 0.2, 0.24, 0.42)  # x, y, largura, altura
HOME_TV = (0.66, 0.42, 0.25, 0.2)
HOME_LAMP = (0.52, 0.5)  # cúpula do abajur (sobre o aparador)
HOME_FRAME = (0.41, 0.14)  # porta-retrato do casal

DAY = {
    "wall": "#F2E2C4",
    "base": "#D9C29C",
    "sky": "#A9D6E5",
    "floor": "#B08968",
    "floor_line": "#9C7656",
    "rug": "#E07A5F",
    "sofa": "#3D5A80",
    "sofa_dark": "#2C4462",
    "tv": "#1B1B1B",
    "shade": (110, 80, 55),
}
NIGHT = {
    "wall": "#2E3350",
    "base": "#262A43",
    "sky": "#0E1424",
    "floor": "#4A3B32",
    "floor_line": "#3D3029",
    "rug": "#7A3E3A",
    "sofa": "#24344D",
    "sofa_dark": "#1A2638",
    "tv": "#10131C",
    "shade": (14, 16, 30),
}


def _wall_svg(vw: float, vh: float, c: dict) -> str:
    wx, wy, ww, wh = (vw * HOME_WINDOW[0], vh * HOME_WINDOW[1], vw * HOME_WINDOW[2], vh * HOME_WINDOW[3])
    tx, ty, tw, th = vw * HOME_TV[0], vh * HOME_TV[1], vw * HOME_TV[2], vh * HOME_TV[3]
    fx, fy = vw * HOME_FRAME[0], vh * HOME_FRAME[1]
    lx, ly = vw * HOME_LAMP[0], vh * HOME_LAMP[1]
    rack_y = ty + th + 40
    # porta-retrato: o casal (duas cabecinhas) num fundo claro
    frame = (
        f'<rect x="{fx:.0f}" y="{fy:.0f}" width="150" height="120" {_s("#F8F9FA", 8)}/>'
        f'<rect x="{fx + 14:.0f}" y="{fy + 14:.0f}" width="122" height="92" fill="#FFD6A5"/>'
        f'<circle cx="{fx + 55:.0f}" cy="{fy + 55:.0f}" r="18" {_s("#8D5524", 5)}/>'
        f'<circle cx="{fx + 95:.0f}" cy="{fy + 55:.0f}" r="18" {_s("#C68642", 5)}/>'
        f'<path d="M{fx + 30:.0f} {fy + 106:.0f} Q{fx + 55:.0f} {fy + 70:.0f} {fx + 75:.0f} {fy + 106:.0f}" fill="#F28482"/>'
        f'<path d="M{fx + 75:.0f} {fy + 106:.0f} Q{fx + 95:.0f} {fy + 70:.0f} {fx + 120:.0f} {fy + 106:.0f}" fill="#3D5A80"/>'
    )
    curtains = "".join(
        f'<path d="M{x:.0f} {wy - 30:.0f} h{d * 70} q{d * -20} {wh * 0.5:.0f} {d * 10} {wh + 50:.0f} h{d * -70} Z" {_s("#E9C46A" if c is DAY else "#5A4E7A", 7)}/>'
        for x, d in ((wx - 40, 1), (wx + ww + 40, -1))
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vw:.0f} {vh:.0f}">'
        f'<rect x="0" y="0" width="{vw:.0f}" height="{vh:.0f}" fill="{c["wall"]}"/>'
        f'<rect x="0" y="{vh - 50:.0f}" width="{vw:.0f}" height="50" fill="{c["base"]}"/>'
        # janela (o vidro fica com a cor do céu; chuva/árvore são efeitos por cima)
        f'<rect x="{wx:.0f}" y="{wy:.0f}" width="{ww:.0f}" height="{wh:.0f}" fill="{c["sky"]}"/>'
        f'<rect x="{wx:.0f}" y="{wy:.0f}" width="{ww:.0f}" height="{wh:.0f}" fill="none" stroke="{OUT}" stroke-width="12"/>'
        f'<path d="M{wx + ww / 2:.0f} {wy:.0f} V{wy + wh:.0f}" stroke="#FFFFFF" stroke-width="12"/>'
        f'<path d="M{wx + ww / 2:.0f} {wy:.0f} V{wy + wh:.0f}" stroke="{OUT}" stroke-width="4"/>'
        f'<rect x="{wx - 16:.0f}" y="{wy + wh:.0f}" width="{ww + 32:.0f}" height="20" {_s("#ADB5BD", 6)}/>'
        + curtains
        + frame
        # aparador com abajur
        + f'<rect x="{lx - 90:.0f}" y="{ly + 120:.0f}" width="180" height="{vh - ly - 160:.0f}" {_s("#8D6E63", 7)}/>'
        + f'<rect x="{lx - 10:.0f}" y="{ly + 40:.0f}" width="20" height="80" {_s("#495057", 5)}/>'
        + f'<path d="M{lx - 60:.0f} {ly + 44:.0f} L{lx - 38:.0f} {ly - 30:.0f} H{lx + 38:.0f} L{lx + 60:.0f} {ly + 44:.0f} Z" {_s("#FFE8A3", 7)}/>'
        # TV no rack
        + f'<rect x="{tx - 14:.0f}" y="{ty - 14:.0f}" width="{tw + 28:.0f}" height="{th + 28:.0f}" rx="10" {_s("#343A40")}/>'
        + f'<rect x="{tx:.0f}" y="{ty:.0f}" width="{tw:.0f}" height="{th:.0f}" fill="{c["tv"]}"/>'
        + f'<rect x="{tx - 40:.0f}" y="{rack_y:.0f}" width="{tw + 80:.0f}" height="{vh - rack_y - 10:.0f}" rx="8" {_s("#6D4C41", 7)}/>'
        + f'<path d="M{tx + tw * 0.3:.0f} {rack_y + 20:.0f} V{vh - 30:.0f} M{tx + tw * 0.7:.0f} {rack_y + 20:.0f} V{vh - 30:.0f}" stroke="{OUT}" stroke-width="5"/>'
        + "</svg>"
    )


def _floor_svg(vw: float, vh: float, c: dict) -> str:
    boards = "".join(
        f'<path d="M0 {y} H{vw:.0f}" stroke="{c["floor_line"]}" stroke-width="6"/>'
        for y in range(70, int(vh), 80)
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vw:.0f} {vh:.0f}">'
        f'<rect x="0" y="0" width="{vw:.0f}" height="{vh:.0f}" fill="{c["floor"]}"/>'
        + boards
        + f'<ellipse cx="{vw / 2:.0f}" cy="{vh * 0.32:.0f}" rx="{vw * 0.36:.0f}" ry="{vh * 0.16:.0f}" {_s(c["rug"], 8)}/>'
        + f'<path d="M0 0 H{vw:.0f}" stroke="{OUT}" stroke-width="10"/>'
        + "</svg>"
    )


def _sofa_svg(c: dict) -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 520 240">'
        f'<rect x="30" y="20" width="460" height="130" rx="30" {_s(c["sofa"])}/>'
        f'<rect x="0" y="90" width="90" height="130" rx="26" {_s(c["sofa_dark"])}/>'
        f'<rect x="430" y="90" width="90" height="130" rx="26" {_s(c["sofa_dark"])}/>'
        f'<rect x="80" y="120" width="180" height="80" rx="18" {_s(c["sofa"])}/>'
        f'<rect x="260" y="120" width="180" height="80" rx="18" {_s(c["sofa"])}/>'
        f'<rect x="110" y="60" width="80" height="70" rx="14" transform="rotate(-10 150 95)" {_s("#F4A261", 6)}/>'
        f'<path d="M40 220 V240 M480 220 V240" stroke="{OUT}" stroke-width="12"/>'
        "</svg>"
    )


@lru_cache(maxsize=8)
def _glow(radius: int, rgb: tuple[int, int, int], peak: int) -> Image.Image:
    img = Image.new("RGBA", (radius * 2, radius * 2), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    for i in range(radius, 0, -max(1, radius // 16)):
        a = round(peak * (1 - i / radius) ** 1.6)
        draw.ellipse([radius - i, radius - i, radius + i, radius + i], fill=(*rgb, a))
    return img


def rain_effect(conv: Callable, rect: tuple[float, float, float, float], k: float, seed: int = 4) -> Effect:
    """Gotas escorrendo no vidro e chuva caindo lá fora (só dentro da janela)."""
    ux, uy, uw, uh = rect
    rng = random.Random(seed)  # noqa: S311
    streaks = [(rng.random(), rng.random(), rng.uniform(0.7, 1.3)) for _ in range(34)]
    drops = [(rng.random(), rng.random(), rng.uniform(0.08, 0.2)) for _ in range(9)]

    def fx(canvas: Image.Image, t: float, pan: float) -> None:
        x0, y0 = conv(ux, uy, pan)
        w, h = uw * k, uh * k
        draw = ImageDraw.Draw(canvas)
        length = h * 0.09
        for px, py, sp in streaks:  # chuva lá fora: riscos rápidos e inclinados
            y = y0 + ((py + t * 1.6 * sp) % 1.0) * (h - length)
            x = x0 + px * (w - length * 0.3)
            draw.line(
                [(x, y), (x + length * 0.25, y + length)], fill=(120, 150, 200), width=max(1, round(k * 3))
            )
        for px, py, sp in drops:  # gotas grossas descendo devagar no vidro
            y = y0 + ((py + t * sp) % 1.0) * h * 0.92
            x = x0 + px * w * 0.95
            r = max(2, round(k * 7))
            draw.line([(x, max(y0, y - h * 0.08)), (x, y)], fill=(160, 185, 225), width=max(1, round(k * 3)))
            draw.ellipse([x - r, y - r, x + r, y + r], fill=(185, 205, 235))

    return fx


def tv_glow_effect(conv: Callable, rect: tuple[float, float, float, float], k: float) -> Effect:
    """TV ligada no escuro: tela que muda de cor e luz azul pulsando na parede."""
    ux, uy, uw, uh = rect
    colors = [(70, 110, 200), (90, 140, 230), (50, 80, 160), (110, 160, 240)]
    glow = _glow(round(uw * k * 0.95), (90, 140, 255), 110)

    def fx(canvas: Image.Image, t: float, pan: float) -> None:
        x, y = conv(ux, uy, pan)
        w, h = uw * k, uh * k
        level = 0.55 + 0.45 * abs(math.sin(t * 2.3) * math.sin(t * 0.7 + 1))
        g = glow if level > 0.75 else glow.resize((round(glow.width * 0.85), round(glow.height * 0.85)))
        canvas.paste(g, (round(x + w / 2 - g.width / 2), round(y + h / 2 - g.height / 2)), g)
        base = colors[int(t * 1.7) % len(colors)]
        draw = ImageDraw.Draw(canvas)
        draw.rectangle([x, y, x + w, y + h], fill=tuple(round(c * level) for c in base))
        draw.rectangle([x, y + h * 0.7, x + w, y + h], fill=tuple(round(c * level * 0.6) for c in base))

    return fx


def lamp_glow_effect(conv: Callable, ux: float, uy: float, k: float) -> Effect:
    """Abajur aceso: luz amarela quente em volta da cúpula (quase parada)."""
    glow = _glow(round(260 * k), (255, 200, 110), 120)

    def fx(canvas: Image.Image, t: float, pan: float) -> None:
        x, y = conv(ux, uy, pan)
        canvas.paste(glow, (round(x - glow.width / 2), round(y - glow.height / 2)), glow)

    return fx


def _lightning(width: int, height: int) -> Callable[[Image.Image, float], Image.Image]:
    """Relâmpago: um clarão curto (duplo) a cada ~7 s."""
    white = Image.new("RGB", (width, height), (225, 232, 255))

    def post(canvas: Image.Image, t: float) -> Image.Image:
        phase = (t + 2.2) % 7.0
        level = 0.0
        if phase < 0.12:
            level = 0.3 * (1 - phase / 0.12)
        elif 0.2 < phase < 0.32:
            level = 0.2 * (1 - (phase - 0.2) / 0.12)
        return Image.blend(canvas, white, level) if level > 0 else canvas

    return post


def _home(width: int, height: int, night: bool) -> Location:
    c = NIGHT if night else DAY
    wide = round(width * (1 + MARGIN * 2))
    x0 = -round(width * MARGIN)
    vw = 1000 * wide / width
    k = width / 1000
    floor_y = round(height * 0.6)
    wall_vh = 1000 * floor_y / width
    wall = _svg_layer(_wall_svg(vw, wall_vh, c), wide)
    floor = _svg_layer(_floor_svg(vw, 1000 * (height - floor_y) / width, c), wide)
    sofa = _svg_layer(_sofa_svg(c), round(520 * k * 1.15))
    layers = [
        Layer(wall, 0, 0.3, x0),
        Layer(floor, floor_y, 1.0, x0),
        Layer(sofa, floor_y - round(sofa.height * 0.72), 0.55, round(width / 2 - sofa.width / 2)),
    ]
    conv = _at(x0, 0, k, 0.3)
    wx, wy, ww, wh = HOME_WINDOW
    window = (vw * wx, wall_vh * wy, vw * ww, wall_vh * wh)
    tv = (vw * HOME_TV[0], wall_vh * HOME_TV[1], vw * HOME_TV[2], wall_vh * HOME_TV[3])
    if night:
        effects: list[tuple[int, Effect]] = [
            (0, rain_effect(conv, window, k)),
            (0, tv_glow_effect(conv, tv, k)),
            (0, lamp_glow_effect(conv, vw * HOME_LAMP[0], wall_vh * HOME_LAMP[1], k)),
        ]
        loc = Location(
            "home_night",
            "Sala (noite, chuva)",
            width,
            height,
            Image.new("RGB", (width, height), (20, 24, 40)),
            layers,
            effects,
            pan_scale=0.5,
            shade=c["shade"],
        )
        loc.tint = (18, 24, 70, 0.22)
        loc.post = _lightning(width, height)
        return loc
    cx, cy = window[0] + window[2] * 0.5, window[1] + window[3] * 0.42
    effects = [(0, window_tree_effect(conv, cx, cy, window[2] * 0.32, k))]
    return Location(
        "home",
        "Sala (dia)",
        width,
        height,
        Image.new("RGB", (width, height), (242, 226, 196)),
        layers,
        effects,
        pan_scale=0.5,
        shade=c["shade"],
    )


@lru_cache(maxsize=8)
def city_home(width: int, height: int) -> Location:
    return _home(width, height, night=False)


@lru_cache(maxsize=8)
def city_home_night(width: int, height: int) -> Location:
    return _home(width, height, night=True)
