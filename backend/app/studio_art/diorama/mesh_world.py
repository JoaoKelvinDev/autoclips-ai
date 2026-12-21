"""Peças dos ambientes e lugares das histórias (cidade, praia, sertão, floresta, neve, reino, espaço).

Mesmas regras de ``mesh.py``: frente = +z, chão em y = 0. ``GLASS`` e ``LAMP`` acendem à noite (shader).
"""

from __future__ import annotations

import math
from collections.abc import Callable

from app.studio_art.diorama.mesh import (
    BARK,
    DARK,
    GLASS,
    LAMP,
    LEAF,
    LEAF_DARK,
    MESHES,
    METAL,
    ORANGE,
    RED,
    ROOF,
    WALL,
    WHITE,
    WOOD,
    WOOD_DARK,
    YELLOW,
    Color,
    Mesh,
    rgb,
    shade,
)

STONE, STONE_DARK = rgb("#A8ABB3"), rgb("#7E828C")
CONCRETE, SNOW, WATER = rgb("#D5D3CB"), rgb("#FBFDFF"), rgb("#3FA9DC")
PINE, DRY = rgb("#2E7D4A"), rgb("#8A6A48")


# --------------------------------------------------------------------------- natureza
def _palm(m: Mesh) -> None:
    for i in range(5):
        m.cone(0.09 * i * i, i * 0.95, 0, 0.27 - 0.02 * i, 0.22 - 0.02 * i, 1.0, rgb("#A67C4A"), 6)
    x, y = 1.6, 4.75
    for i in range(7):
        a = i * 2 * math.pi / 7
        c, s = math.cos(a), math.sin(a)
        mid, tip = (x + 1.2 * c, y + 0.45, 1.2 * s), (x + 2.4 * c, y - 0.55, 2.4 * s)
        side = (-0.42 * s, 0, 0.42 * c)
        left = tuple(p + q for p, q in zip(mid, side, strict=True))
        right = tuple(p - q for p, q in zip(mid, side, strict=True))
        m.quad((x, y, 0), left, tip, right, LEAF if i % 2 else LEAF_DARK, 0, (x, y - 9, 0))
    for i in range(3):
        m.rock(x + 0.3 * math.cos(i * 2.1), y - 0.2, 0.3 * math.sin(i * 2.1), 0.22, rgb("#6E4A25"), i)


def _pine(leaf: Color, top: Color) -> Callable[[Mesh], None]:
    def build(m: Mesh) -> None:
        m.cone(0, 0, 0, 0.3, 0.24, 1.1, BARK, 6)
        for i, (y, r, h) in enumerate(((0.9, 1.7, 2.0), (2.1, 1.3, 1.8), (3.3, 0.9, 1.7))):
            m.cone(0, y, 0, r, 0, h, top if i == 2 else leaf, 7)

    return build


def _cactus(m: Mesh) -> None:
    green = rgb("#4F9A4B")
    m.cone(0, 0, 0, 0.42, 0.38, 3.4, green, 7)
    m.cone(0, 3.4, 0, 0.38, 0.1, 0.3, green, 7)
    for s, y, h in ((-1, 1.3, 1.3), (1, 1.8, 1.0)):
        m.box(0.62 * s, y, 0, 0.8, 0.4, 0.4, green)
        m.cone(0.98 * s, y, 0, 0.25, 0.2, h, green, 6)
    m.rock(0, 3.75, 0, 0.18, rgb("#E86AA0"), 2)


def _dry_tree(m: Mesh) -> None:
    m.cone(0, 0, 0, 0.3, 0.16, 2.6, DRY, 6)
    for i in range(6):
        a, y = i * 2.2, 1.3 + 0.25 * i
        c, s = math.cos(a), math.sin(a)
        tip = (1.5 * c, y + 1.2, 1.5 * s)
        m.tri((0.1 * s, y, -0.1 * c), (-0.1 * s, y + 0.25, 0.1 * c), tip, DRY, 0, (0, -9, 0))


def _stone(m: Mesh) -> None:
    m.rock(0, 0.45, 0, (0.95, 0.65, 0.8), STONE, 5, 0.2)
    m.rock(0.9, 0.25, 0.4, (0.45, 0.35, 0.4), STONE_DARK, 7, 0.2)


def _mushroom(m: Mesh) -> None:
    m.cone(0, 0, 0, 0.22, 0.18, 0.7, WHITE, 7)
    m.cone(0, 0.65, 0, 0.65, 0.12, 0.5, RED, 8)


def _snowman(m: Mesh) -> None:
    for y, r in ((0.7, 0.85), (1.9, 0.6), (2.8, 0.42)):
        m.rock(0, y, 0, r, SNOW, 3, 0.03, 0.02)
    m.cone(0, 3.1, 0, 0.55, 0.55, 0.08, DARK, 8)
    m.cone(0, 3.18, 0, 0.34, 0.34, 0.45, DARK, 8)
    m.box(0, 2.72, 0.5, 0.1, 0.1, 0.5, ORANGE)
    for s in (-1, 1):
        m.box(0.15 * s, 2.92, 0.38, 0.08, 0.08, 0.06, DARK)


# --------------------------------------------------------------------------- rua
def _building(wall: Color, floors: int) -> Callable[[Mesh], None]:
    def build(m: Mesh) -> None:
        h = floors * 1.7 + 0.6
        m.box(0, 0, 0, 5.0, h, 4.6, wall)
        m.box(0, h, 0, 5.3, 0.3, 4.9, shade(wall, 0.75))
        m.box(1.2, h + 0.3, -0.8, 1.4, 0.9, 1.4, METAL)
        m.box(0, 0, 2.31, 1.2, 1.5, 0.08, DARK)
        for f in range(floors):
            for x in (-1.6, 0, 1.6):
                if f or x:
                    m.box(x, 0.75 + f * 1.7, 2.31, 0.9, 0.95, 0.08, GLASS)
            for z in (-1.3, 0, 1.3):
                for s in (-1, 1):
                    m.box(2.51 * s, 0.75 + f * 1.7, z, 0.08, 0.95, 0.8, GLASS)

    return build


def _lamp(m: Mesh) -> None:
    m.cone(0, 0, 0, 0.18, 0.1, 4.2, DARK, 6)
    m.box(0, 4.1, 0.45, 0.16, 0.14, 1.1, DARK)
    m.box(0, 3.85, 0.85, 0.42, 0.28, 0.5, LAMP)


def _car(color: Color) -> Callable[[Mesh], None]:
    def build(m: Mesh) -> None:
        m.box(0, 0.35, 0, 1.7, 0.6, 3.6, color)
        m.box(0, 0.95, -0.15, 1.45, 0.55, 1.9, GLASS)
        m.box(0, 1.5, -0.15, 1.5, 0.1, 1.8, color)
        for s in (-1, 1):
            m.box(0.55 * s, 0.6, 1.8, 0.35, 0.2, 0.06, LAMP)
            for z in (-1.1, 1.1):
                m.box(0.78 * s, 0, z, 0.3, 0.7, 0.7, DARK)

    return build


def _bench(m: Mesh) -> None:
    m.box(0, 0.6, 0, 2.6, 0.16, 0.7, WOOD)
    m.box(0, 0.85, -0.35, 2.6, 0.6, 0.12, WOOD)
    for x in (-1, 1):
        m.box(x, 0, 0, 0.16, 0.6, 0.6, DARK)


def _fountain(m: Mesh) -> None:
    m.cone(0, 0, 0, 2.6, 2.6, 0.7, STONE, 10)
    m.cone(0, 0.3, 0, 2.25, 2.25, 0.45, WATER, 10)
    m.cone(0, 0.7, 0, 0.35, 0.3, 1.5, STONE, 8)
    m.cone(0, 2.1, 0, 0.5, 1.2, 0.35, STONE, 8)
    m.cone(0, 2.45, 0, 0.5, 0.05, 0.9, rgb("#A9E1F7"), 6)


def _umbrella(m: Mesh) -> None:
    m.cone(0, 0, 0, 0.08, 0.08, 3.2, WHITE, 5)
    n = 8
    for i in range(n):
        a, b = 2 * math.pi * i / n, 2 * math.pi * (i + 1) / n
        p, q = (1.8 * math.cos(a), 2.6, 1.8 * math.sin(a)), (1.8 * math.cos(b), 2.6, 1.8 * math.sin(b))
        m.tri(p, q, (0, 3.4, 0), RED if i % 2 else WHITE, 0, (0, 0, 0))
    m.box(1.3, 0, 0.7, 0.9, 0.3, 2.2, YELLOW)


def _table(m: Mesh) -> None:
    m.cone(0, 0, 0, 0.12, 0.12, 1.0, DARK, 6)
    m.cone(0, 1.0, 0, 1.0, 1.0, 0.12, WOOD, 9)
    m.cone(0.2, 1.12, 0.1, 0.35, 0.4, 0.08, WHITE, 8)
    for s in (-1, 1):
        m.box(1.5 * s, 0, 0, 0.6, 0.6, 0.6, WOOD_DARK)
        m.box(1.78 * s, 0.6, 0, 0.1, 0.7, 0.6, WOOD_DARK)


# --------------------------------------------------------------------------- construções
def _school(m: Mesh) -> None:
    wall = rgb("#F4C95D")
    m.box(0, 0, 0, 9.0, 3.6, 4.0, wall)
    m.box(0, 3.6, 0, 9.4, 0.3, 4.4, rgb("#B5513A"))
    m.box(0, 0, 0.4, 2.8, 4.8, 4.0, WHITE)
    m.gable(0, 4.8, 0.4, 3.2, 1.0, 4.4, ROOF, WHITE)
    m.box(0, 0, 2.41, 1.4, 2.0, 0.08, WOOD_DARK)
    m.box(0, 3.0, 2.44, 0.9, 0.9, 0.08, DARK)
    m.box(0, 3.1, 2.47, 0.7, 0.7, 0.08, WHITE)
    for x in (-3.8, -2.3, 2.3, 3.8):
        m.box(x, 1.2, 2.01, 1.0, 1.3, 0.08, GLASS)
    m.box(5.4, 0, 1.6, 0.12, 5.2, 0.12, METAL)
    m.box(6.1, 4.2, 1.6, 1.4, 0.9, 0.06, rgb("#2FA35B"))


def _hospital(m: Mesh) -> None:
    m.box(0, 0, 0, 8.0, 5.2, 4.4, WHITE)
    m.box(0, 5.2, 0, 8.3, 0.3, 4.7, rgb("#9FB6C4"))
    m.box(0, 0, 2.6, 3.0, 2.3, 1.2, rgb("#CFE3EE"))
    m.box(0, 0, 3.21, 1.5, 1.7, 0.06, GLASS)
    m.box(0, 3.0, 2.24, 0.55, 1.8, 0.14, RED)
    m.box(0, 3.62, 2.24, 1.8, 0.55, 0.14, RED)
    for x in (-3.0, -1.8, 1.8, 3.0):
        for y in (0.9, 3.1):
            m.box(x, y, 2.21, 0.85, 1.1, 0.08, GLASS)


def _church(m: Mesh) -> None:
    m.box(0, 0, -0.8, 4.4, 3.8, 6.0, WALL)
    for s in (-1, 1):  # telhado com a cumeeira para o fundo
        a, b = (2.7 * s, 3.6, 2.4), (2.7 * s, 3.6, -4.0)
        m.quad(a, b, (0, 5.8, -4.0), (0, 5.8, 2.4), ROOF, 0, (0, 3.6, -0.8))
    m.tri((-2.2, 3.8, 2.2), (2.2, 3.8, 2.2), (0, 5.6, 2.2), WALL, 0, (0, 4, -9))
    m.box(0, 0, 2.6, 2.0, 6.6, 1.8, WHITE)
    m.cone(0, 6.6, 2.6, 1.5, 0, 2.0, ROOF, 4)
    m.box(0, 8.5, 2.6, 0.16, 1.2, 0.16, YELLOW)
    m.box(0, 9.1, 2.6, 0.7, 0.16, 0.16, YELLOW)
    m.box(0, 0, 3.51, 1.1, 1.9, 0.08, WOOD_DARK)
    m.box(0, 4.6, 3.51, 0.7, 1.1, 0.08, GLASS)
    for s in (-1, 1):
        for z in (-2.6, -0.6):
            m.box(2.21 * s, 1.3, z, 0.08, 1.5, 0.7, GLASS)


def _castle(m: Mesh) -> None:
    m.box(0, 0, 0, 7.0, 4.2, 5.0, STONE)
    for i in range(7):
        m.box(-3.0 + i, 4.2, 2.3, 0.5, 0.6, 0.4, STONE_DARK)
    m.box(0, 0, 2.51, 1.8, 2.6, 0.1, WOOD_DARK)
    m.box(0, 4.2, -0.6, 2.8, 3.0, 2.8, STONE)
    m.cone(0, 7.2, -0.6, 2.2, 0, 2.8, rgb("#7B3FA0"), 4)
    m.box(0, 5.2, 0.82, 0.7, 1.1, 0.08, GLASS)
    for x in (-3.6, 3.6):
        for z in (2.3, -2.3):
            m.cone(x, 0, z, 1.2, 1.1, 5.8, shade(STONE, 1.05), 8)
            m.cone(x, 5.8, z, 1.5, 0, 2.4, rgb("#2F6FD0"), 8)
        m.box(x, 3.6, 3.42, 0.4, 0.8, 0.12, GLASS)
        m.box(x + 0.4, 8.0, 2.3, 0.9, 0.5, 0.05, RED)


def _cottage(m: Mesh) -> None:
    cream = rgb("#EFE0BE")
    m.box(0, 0, 0, 3.8, 2.2, 3.2, cream)
    m.gable(0, 2.2, 0, 4.4, 2.0, 4.0, rgb("#B98A3E"), cream)
    m.box(-0.8, 0, 1.61, 0.9, 1.5, 0.08, WOOD_DARK)
    m.box(0.9, 0.9, 1.61, 0.8, 0.8, 0.08, GLASS)
    for x in (-1.85, 0, 1.85):
        m.box(x, 0, 1.62, 0.14, 2.2, 0.08, WOOD)


def _factory(m: Mesh) -> None:
    wall = rgb("#C4745A")
    m.box(0, 0, 0, 9.0, 3.2, 5.0, wall)
    for i in range(3):  # telhado dente de serra
        x = -3.0 + 3 * i
        a, b = (x - 1.5, 3.2, 2.5), (x + 1.5, 3.2, 2.5)
        c, d = (x + 1.5, 3.2, -2.5), (x - 1.5, 3.2, -2.5)
        e, f = (x - 1.5, 4.7, 2.5), (x - 1.5, 4.7, -2.5)
        inside = (x - 0.5, 3.6, 0)
        m.quad(b, c, f, e, STONE_DARK, 0, inside)
        m.quad(a, d, f, e, GLASS, 0, inside)
        m.tri(a, b, e, wall, 0, inside)
        m.tri(d, c, f, wall, 0, inside)
    for x in (2.6, 4.0):
        m.cone(x, 0, -3.2, 0.6, 0.42, 7.4, rgb("#B8B2A6"), 8)
        m.cone(x, 6.4, -3.2, 0.49, 0.47, 0.5, RED, 8)
    m.box(0, 0, 2.51, 2.4, 2.3, 0.08, METAL)
    for x in (-3.2, 3.2):
        m.box(x, 1.2, 2.51, 1.8, 1.1, 0.08, GLASS)


def _garage(m: Mesh) -> None:
    light = rgb("#DCE1E6")
    m.box(0, 0, -1.6, 8.0, 3.4, 1.6, light)
    for x in (-3.8, 0, 3.8):
        m.box(x, 0, 0.6, 0.4, 3.4, 3.0, light)
    m.box(0, 3.4, -0.1, 8.6, 0.8, 4.8, rgb("#3D6FA8"))
    m.box(0, 3.55, 2.32, 3.4, 0.5, 0.06, WHITE)
    for i in range(4):
        m.cone(1.0 + 0.62 * i, 0.1, 1.7, 0.3, 0.3, 0.55, DARK, 8)
    m.box(-1.9, 0, -0.6, 2.2, 1.0, 0.7, RED)


def _lighthouse(m: Mesh) -> None:
    for i in range(5):
        m.cone(0, i * 1.7, 0, 1.6 - 0.16 * i, 1.44 - 0.16 * i, 1.7, WHITE if i % 2 else RED, 9)
    m.cone(0, 8.5, 0, 1.15, 1.15, 0.2, DARK, 9)
    m.cone(0, 8.7, 0, 0.62, 0.62, 1.1, LAMP, 8)
    m.cone(0, 9.8, 0, 0.95, 0, 0.9, RED, 9)
    m.box(0, 0, 1.55, 0.9, 1.6, 0.2, WOOD_DARK)


def _cave(m: Mesh) -> None:
    m.rock(0, 1.6, -1.2, (5.2, 4.6, 3.4), STONE_DARK, 4, 0.14)
    m.rock(-3.6, 0.8, 0.4, (2.2, 2.0, 1.8), STONE, 6, 0.2)
    m.rock(3.8, 0.9, 0.2, (2.3, 2.3, 1.9), STONE, 8, 0.2)
    m.box(0, 0, 1.6, 2.5, 2.6, 1.6, rgb("#15161B"))
    for s in (-1, 1):
        m.box(1.35 * s, 0, 2.5, 0.3, 2.8, 0.3, WOOD)
    m.box(0, 2.7, 2.5, 3.2, 0.34, 0.34, WOOD)


def _tent(m: Mesh) -> None:
    a, b, top = (-2.0, 0, 1.8), (2.0, 0, 1.8), (0, 2.8, 1.8)
    c, d, back = (-2.0, 0, -1.8), (2.0, 0, -1.8), (0, 2.8, -1.8)
    inside, cloth = (0, 0.8, 0), rgb("#F0812B")
    m.quad(a, c, back, top, cloth, 0, inside)
    m.quad(b, d, back, top, shade(cloth, 0.9), 0, inside)
    m.tri(a, b, top, rgb("#FFD79A"), 0, inside)
    m.tri(c, d, back, cloth, 0, inside)
    m.tri((-0.7, 0, 1.84), (0.7, 0, 1.84), (0, 2.0, 1.84), DARK, 0, inside)


def _campfire(m: Mesh) -> None:
    for i in range(6):
        a = i * math.pi / 3
        m.rock(0.9 * math.cos(a), 0.15, 0.9 * math.sin(a), 0.26, STONE, i)
    m.box(0, 0.1, 0, 1.3, 0.22, 0.24, WOOD_DARK)
    m.box(0, 0.1, 0, 0.24, 0.22, 1.3, WOOD_DARK)
    m.cone(0, 0.25, 0, 0.5, 0, 1.4, ORANGE, 6)
    m.cone(0.05, 0.25, 0.28, 0.3, 0, 1.0, LAMP, 6)


def _boat(m: Mesh) -> None:
    ring = [(-1, -2.4), (1, -2.4), (1.2, 0), (0.8, 1.6), (0, 3.0), (-0.8, 1.6), (-1.2, 0)]
    for (x0, z0), (x1, z1) in zip(ring, ring[1:] + ring[:1], strict=True):
        low0, low1 = (x0 * 0.65, 0, z0 * 0.8), (x1 * 0.65, 0, z1 * 0.8)
        m.quad(low0, low1, (x1, 0.9, z1), (x0, 0.9, z0), rgb("#C9422F"), 0, (0, 0.5, 0))
        m.tri((x0, 0.8, z0), (x1, 0.8, z1), (0, 0.8, 0), WOOD, 0, (0, -9, 0))
    m.cone(0, 0.8, 0.3, 0.09, 0.07, 4.2, WOOD_DARK, 5)
    m.tri((0.05, 1.3, 0.2), (0.05, 4.8, 0.2), (0.05, 1.3, -2.1), WHITE, 0, (9, 1, 0))
    m.tri((0.1, 1.3, 0.45), (0.1, 4.2, 0.45), (0.1, 1.3, 2.0), YELLOW, 0, (9, 1, 0))


def _pier(m: Mesh) -> None:
    m.box(0, 0.45, 0, 2.4, 0.2, 8.0, WOOD)
    for x in (-1, 1):
        for z in (-3.6, 0, 3.6):
            m.box(x, 0, z, 0.3, 1.2, 0.3, WOOD_DARK)


def _goal(m: Mesh) -> None:
    for s in (-1, 1):
        m.box(2.4 * s, 0, 0, 0.18, 2.6, 0.18, WHITE)
        m.box(2.4 * s, 0, -0.7, 0.1, 0.1, 1.4, WHITE)
    m.box(0, 2.5, 0, 5.0, 0.18, 0.18, WHITE)
    for i in range(9):
        m.box(-2.2 + i * 0.55, 0, -0.9, 0.05, 2.3, 0.05, CONCRETE)


def _ball(m: Mesh) -> None:
    m.rock(0, 0.4, 0, 0.42, WHITE, 1, 0.02, 0.25)


def _chest(m: Mesh) -> None:
    m.box(0, 0, 0, 1.8, 0.9, 1.1, WOOD)
    m.box(0, 0.88, 0, 1.6, 0.2, 0.9, YELLOW)
    m.box(0, 1.0, -0.55, 1.8, 0.9, 0.25, WOOD_DARK)
    for x in (-0.6, 0.6):
        m.box(x, 0, 0.56, 0.14, 0.9, 0.05, YELLOW)


# --------------------------------------------------------------------------- espaço
def _rocket(m: Mesh) -> None:
    m.cone(0, 0.9, 0, 0.95, 1.15, 2.2, WHITE, 10)
    m.cone(0, 3.1, 0, 1.15, 0.95, 2.2, WHITE, 10)
    m.cone(0, 5.3, 0, 0.95, 0, 2.0, RED, 10)
    m.cone(0, 0.3, 0, 0.8, 0.55, 0.6, DARK, 8)
    m.box(0, 3.0, 1.0, 0.8, 0.8, 0.3, GLASS)
    for i in range(3):
        a = i * 2 * math.pi / 3 + 0.5
        c, s = math.cos(a), math.sin(a)
        m.tri((0.9 * c, 2.2, 0.9 * s), (2.1 * c, 0, 2.1 * s), (0.8 * c, 0.8, 0.8 * s), RED, 0, (0, 1, 9))


def _crater(m: Mesh) -> None:
    m.cone(0, 0, 0, 2.2, 1.7, 0.4, rgb("#9C98B4"), 10)
    m.cone(0, 0.05, 0, 1.5, 1.5, 0.37, rgb("#5F5B78"), 10)


def _dome(m: Mesh) -> None:
    m.cone(0, 0, 0, 3.0, 3.0, 0.6, WHITE, 10)
    m.cone(0, 0.6, 0, 2.8, 2.2, 1.4, GLASS, 10)
    m.cone(0, 2.0, 0, 2.2, 0.7, 1.0, GLASS, 10)
    m.cone(0, 3.0, 0, 0.7, 0.5, 0.2, METAL, 8)
    m.box(0, 0, 2.9, 1.5, 1.8, 0.9, METAL)
    m.box(0, 0, 3.36, 0.9, 1.4, 0.06, DARK)


def _rover(m: Mesh) -> None:
    m.box(0, 0.7, 0, 1.6, 0.5, 2.6, WHITE)
    m.box(0, 1.2, 0.2, 1.3, 0.8, 1.2, GLASS)
    m.cone(0.4, 1.2, -0.9, 0.06, 0.06, 1.4, METAL, 5)
    m.cone(0.4, 2.6, -0.9, 0.1, 0.5, 0.25, METAL, 7)
    for s in (-1, 1):
        for z in (-1, 0, 1):
            m.box(0.95 * s, 0, z, 0.35, 0.8, 0.75, DARK)


# --------------------------------------------------------------------------- bichos
def _dog(m: Mesh) -> None:
    fur, dark = rgb("#C98A4B"), rgb("#7A4B22")
    m.box(0, 0.5, 0, 0.55, 0.5, 1.15, fur)
    m.box(0, 0.85, 0.72, 0.55, 0.52, 0.5, fur)
    m.box(0, 0.88, 1.05, 0.3, 0.24, 0.26, WHITE)
    m.box(0, 1.02, 1.18, 0.12, 0.1, 0.06, DARK)
    m.box(0, 0.8, -0.65, 0.12, 0.5, 0.14, dark)
    for s in (-1, 1):
        m.box(0.3 * s, 0.95, 0.68, 0.1, 0.42, 0.26, dark)
        m.box(0.14 * s, 1.16, 0.98, 0.08, 0.09, 0.03, DARK)
        for z, k in ((0.42, 1), (-0.42, -1)):
            m.box(0.18 * s, 0, z, 0.16, 0.52, 0.18, fur, 0.52 * s * k)


def _cat(m: Mesh) -> None:
    fur = rgb("#8C8F99")
    m.box(0, 0.38, 0, 0.42, 0.4, 0.9, fur)
    m.box(0, 0.7, 0.55, 0.46, 0.42, 0.4, fur)
    m.box(0, 0.6, -0.55, 0.1, 0.8, 0.1, fur)
    for s in (-1, 1):
        m.cone(0.15 * s, 1.1, 0.55, 0.12, 0, 0.24, fur, 4)
        m.box(0.12 * s, 0.9, 0.76, 0.08, 0.09, 0.03, LEAF)
        for z, k in ((0.3, 1), (-0.3, -1)):
            m.box(0.14 * s, 0, z, 0.12, 0.4, 0.14, fur, 0.4 * s * k)


def _horse(m: Mesh) -> None:
    fur, mane = rgb("#9A5B2E"), rgb("#3A2417")
    m.box(0, 1.2, 0, 0.8, 0.9, 1.9, fur)
    m.box(0, 1.7, 1.0, 0.45, 1.1, 0.55, fur)
    m.box(0, 2.5, 1.35, 0.42, 0.5, 1.0, fur)
    m.box(0, 1.9, 0.72, 0.16, 1.1, 0.2, mane)
    m.box(0, 1.1, -1.05, 0.2, 0.95, 0.2, mane)
    for s in (-1, 1):
        m.box(0.13 * s, 2.98, 1.0, 0.1, 0.22, 0.1, fur)
        m.box(0.22 * s, 2.72, 1.4, 0.04, 0.12, 0.14, DARK)
        for z, k in ((0.7, 1), (-0.7, -1)):
            m.box(0.26 * s, 0, z, 0.24, 1.25, 0.26, fur, 1.25 * s * k)


def _robot(m: Mesh) -> None:
    body = rgb("#D9DEE5")
    m.box(0, 0.7, 0, 1.0, 1.0, 0.7, body)
    m.box(0, 1.05, 0.36, 0.55, 0.4, 0.05, LAMP)
    m.box(0, 1.7, 0, 0.3, 0.14, 0.3, METAL)
    m.box(0, 1.84, 0, 0.95, 0.75, 0.75, body)
    m.box(0, 2.02, 0.38, 0.75, 0.38, 0.05, DARK)
    m.box(0, 2.59, 0, 0.08, 0.4, 0.08, METAL)
    m.rock(0, 3.05, 0, 0.13, RED, 1)
    for s in (-1, 1):
        m.box(0.2 * s, 2.12, 0.42, 0.16, 0.18, 0.04, GLASS)
        m.box(0.62 * s, 0.75, 0, 0.2, 0.85, 0.24, METAL, -1.6 * s)
        m.box(0.27 * s, 0, 0, 0.3, 0.72, 0.42, METAL, 0.72 * s)


# --------------------------------------------------------------------------- clima
def _drop(m: Mesh) -> None:
    m.box(0, 0, 0, 0.045, 1.4, 0.045, (1.5, 1.6, 1.7))  # mais claro que branco: aparece à noite


def _flake(m: Mesh) -> None:
    m.box(0, 0, 0, 0.24, 0.24, 0.24, SNOW)


MESHES.update(
    {
        "palm": _palm,
        "pine": _pine(PINE, shade(PINE, 1.2)),
        "snow_pine": _pine(rgb("#4E8F7A"), SNOW),
        "cactus": _cactus,
        "dry_tree": _dry_tree,
        "stone": _stone,
        "mushroom": _mushroom,
        "snowman": _snowman,
        "building_a": _building(rgb("#E8B27A"), 5),
        "building_b": _building(rgb("#8FB4CE"), 7),
        "building_c": _building(rgb("#D98C7E"), 4),
        "building_d": _building(rgb("#E9E2D2"), 6),
        "lamp": _lamp,
        "car_red": _car(RED),
        "car_blue": _car(rgb("#2F6FD0")),
        "car_white": _car(WHITE),
        "bench": _bench,
        "fountain": _fountain,
        "umbrella": _umbrella,
        "table": _table,
        "school": _school,
        "hospital": _hospital,
        "church": _church,
        "castle": _castle,
        "cottage": _cottage,
        "factory": _factory,
        "garage": _garage,
        "lighthouse": _lighthouse,
        "cave": _cave,
        "tent": _tent,
        "campfire": _campfire,
        "boat": _boat,
        "pier": _pier,
        "goal": _goal,
        "ball": _ball,
        "chest": _chest,
        "rocket": _rocket,
        "crater": _crater,
        "dome": _dome,
        "rover": _rover,
        "dog": _dog,
        "cat": _cat,
        "horse": _horse,
        "robot": _robot,
        "drop": _drop,
        "flake": _flake,
    }
)
