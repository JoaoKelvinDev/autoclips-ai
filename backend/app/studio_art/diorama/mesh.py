"""Malhas low-poly feitas por código. Frente do objeto = +z; chão em y = 0.

Cada vértice: posição (3), normal (3), cor (3) e ``limb`` (1). ``limb`` ≠ 0 marca perna/braço que balança:
o módulo é a altura da junta e o sinal, a fase (direita e esquerda alternam).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from functools import lru_cache

import numpy as np

Color = tuple[float, float, float]
VERTEX_FLOATS = 10


def rgb(value: str) -> Color:
    v = value.lstrip("#")
    return tuple(int(v[i : i + 2], 16) / 255 for i in (0, 2, 4))  # type: ignore[return-value]


def shade(c: Color, k: float) -> Color:
    return tuple(max(0.0, min(1.0, x * k)) for x in c)  # type: ignore[return-value]


class Mesh:
    def __init__(self) -> None:
        self._rows: list[tuple[float, ...]] = []

    def tri(self, a, b, c, color: Color, limb: float = 0.0, out=None) -> None:  # noqa: ANN001
        """``out``: ponto interno do sólido; a normal sempre aponta para longe dele."""
        a, b, c = (np.asarray(p, dtype=float) for p in (a, b, c))
        n = np.cross(b - a, c - a)
        size = np.linalg.norm(n)
        if size < 1e-9:
            return
        n = n / size
        if out is not None and np.dot(n, (a + b + c) / 3 - np.asarray(out, dtype=float)) < 0:
            n = -n
        for p in (a, b, c):
            self._rows.append((*p, *n, *color, limb))

    def quad(self, a, b, c, d, color: Color, limb: float = 0.0, out=None) -> None:  # noqa: ANN001
        self.tri(a, b, c, color, limb, out)
        self.tri(a, c, d, color, limb, out)

    def box(
        self, x: float, y: float, z: float, sx: float, sy: float, sz: float, color: Color, limb: float = 0.0
    ) -> None:
        """Caixa com base em ``y`` e centro em ``x, z``."""
        hx, hz = sx / 2, sz / 2
        corners = ((-1, -1), (1, -1), (1, 1), (-1, 1))
        p = [(x + i * hx, y + j * sy, z + k * hz) for j in (0, 1) for i, k in corners]
        center = (x, y + sy / 2, z)
        for f in ((0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
            self.quad(*(p[i] for i in f), color, limb, center)

    def cone(
        self, x: float, y: float, z: float, r0: float, r1: float, h: float, color: Color, sides: int = 6
    ) -> None:
        """Tronco de cone (cilindro se r0 = r1; ponta se r1 = 0)."""
        ring = [(math.cos(2 * math.pi * i / sides), math.sin(2 * math.pi * i / sides)) for i in range(sides)]
        mid = (x, y + h / 2, z)
        for i in range(sides):
            (c0, s0), (c1, s1) = ring[i], ring[(i + 1) % sides]
            a, b = (x + r0 * c0, y, z + r0 * s0), (x + r0 * c1, y, z + r0 * s1)
            c, d = (x + r1 * c1, y + h, z + r1 * s1), (x + r1 * c0, y + h, z + r1 * s0)
            self.quad(a, b, c, d, color, 0, mid)
            self.tri((x, y + h, z), c, d, color, 0, mid)
            self.tri((x, y, z), a, b, color, 0, mid)

    def rock(
        self,
        x: float,
        y: float,
        z: float,
        r: tuple[float, float, float] | float,
        color: Color,
        seed: int = 0,
        jitter: float = 0.12,
        tint: float = 0.10,
    ) -> None:
        """Icosaedro irregular: copa de árvore, corpo de bicho, fruta. Centro em ``x, y, z``."""
        rng = np.random.default_rng(seed)
        verts, faces = _ico()
        pts = verts * (1 + rng.uniform(-jitter, jitter, (len(verts), 1))) * np.asarray(r) + (x, y, z)
        for f in faces:
            self.tri(*pts[list(f)], shade(color, 1 + rng.uniform(-tint, tint)), 0, (x, y, z))

    def gable(
        self, x: float, y: float, z: float, sx: float, h: float, sz: float, color: Color, wall: Color
    ) -> None:
        """Telhado de duas águas (cumeeira ao longo de x)."""
        hx, hz = sx / 2, sz / 2
        a, b = (x - hx, y, z - hz), (x + hx, y, z - hz)
        c, d = (x + hx, y, z + hz), (x - hx, y, z + hz)
        e, f = (x - hx, y + h, z), (x + hx, y + h, z)
        inside = (x, y + h * 0.3, z)
        self.quad(a, b, f, e, shade(color, 0.94), 0, inside)
        self.quad(d, c, f, e, color, 0, inside)
        self.tri(a, d, e, wall, 0, inside)
        self.tri(b, c, f, wall, 0, inside)

    def array(self) -> np.ndarray:
        return np.asarray(self._rows, dtype="f4").reshape(-1, VERTEX_FLOATS)


@lru_cache(maxsize=1)
def _ico() -> tuple[np.ndarray, list[tuple[int, int, int]]]:
    t = (1 + 5**0.5) / 2
    v = np.array(
        [
            (-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t),
            (0, -1, -t), (0, 1, -t), (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1),
        ],
        dtype=float,
    )  # fmt: skip
    v /= np.linalg.norm(v[0])
    f = [
        (0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2),
        (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5),
        (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1),
    ]  # fmt: skip
    return v, f


# --------------------------------------------------------------------------- cores
WOOD, WOOD_DARK, BARK = rgb("#A9702F"), rgb("#7A4B22"), rgb("#6B4423")
SOIL, WALL, ROOF = rgb("#6B4128"), rgb("#F1EADB"), rgb("#CE5A38")
LEAF, LEAF_DARK, WHITE = rgb("#36A53C"), rgb("#2A8433"), rgb("#FAF7EE")
METAL, DARK, GLASS = rgb("#B9C3CC"), rgb("#2C3038"), rgb("#8FD3F0")
YELLOW, RED, ORANGE, PINK = rgb("#FFC62E"), rgb("#E23B33"), rgb("#F28C28"), rgb("#F2A0A8")
LIME, EAR = rgb("#7CD04B"), rgb("#E07F8A")
LAMP = rgb("#FFF0A8")  # com ``GLASS``, acende à noite (as duas cores estão no shader)

SKINS = {"clara": "#F2C9A5", "media": "#C98E5E", "escura": "#7D4E2F"}


# --------------------------------------------------------------------------- objetos
def _tree(m: Mesh, seed: int = 1) -> None:
    m.cone(0, 0, 0, 0.32, 0.24, 1.8, BARK, 6)
    m.rock(0, 2.9, 0, (1.55, 1.6, 1.55), LEAF_DARK, seed)
    m.rock(0.5, 3.9, 0.2, 1.0, LEAF, seed + 7)


def _fruit_tree(fruit: Color) -> Callable[[Mesh], None]:
    def build(m: Mesh) -> None:
        _tree(m, 5)
        for i in range(9):
            a = i * 2.4
            m.rock(1.5 * math.cos(a), 2.3 + (i % 4) * 0.45, 1.5 * math.sin(a), 0.24, fruit, i)

    return build


def _bush(m: Mesh) -> None:
    m.rock(0, 0.45, 0, (0.75, 0.6, 0.75), LEAF, 3)


def _bed(m: Mesh) -> None:
    """Canteiro de comprimento 1 (esticado em x na hora de usar)."""
    m.box(0, 0, 0, 1, 0.32, 1.25, SOIL)


def _sprout(m: Mesh) -> None:
    for i in range(4):
        a = i * math.pi / 2 + 0.4
        c, s = math.cos(a), math.sin(a)
        m.tri(
            (-0.12 * s, 0, 0.12 * c), (0.12 * s, 0, -0.12 * c), (0.5 * c, 0.95, 0.5 * s), LEAF, 0, (0, -1, 0)
        )
    m.cone(0, 0, 0, 0.2, 0, 1.15, LEAF_DARK, 4)


def _lettuce(m: Mesh) -> None:
    m.rock(0, 0.32, 0, (0.52, 0.42, 0.52), LIME, 4, 0.25, 0.16)
    m.rock(0, 0.55, 0, (0.28, 0.25, 0.28), rgb("#B5E86B"), 9, 0.2)


def _strawberry(m: Mesh) -> None:
    m.rock(0, 0.3, 0, (0.55, 0.35, 0.55), LEAF, 6, 0.25)
    for i in range(4):
        a = i * 1.7
        m.rock(0.48 * math.cos(a), 0.34, 0.48 * math.sin(a), (0.17, 0.22, 0.17), RED, i)


def _corn(m: Mesh) -> None:
    m.cone(0, 0, 0, 0.1, 0.06, 2.6, LEAF, 5)
    for i in range(5):
        a, y = i * 2.1, 0.5 + i * 0.36
        tip = (0.95 * math.cos(a), y + 0.6, 0.95 * math.sin(a))
        m.tri((0, y, 0), (0, y + 0.22, 0), tip, LEAF_DARK, 0, (0, -9, 0))
    m.cone(0.2, 1.3, 0.1, 0.17, 0.09, 0.65, YELLOW, 6)


def _vine(m: Mesh) -> None:
    m.rock(0, 1.75, 0, (0.72, 0.5, 0.6), LEAF, 8, 0.18, 0.16)


def _post(m: Mesh) -> None:
    m.box(0, 0, 0, 0.24, 2.0, 0.24, WOOD_DARK)


def _fruit(color: Color) -> Callable[[Mesh], None]:
    return lambda m: m.rock(0, 0, 0, (0.25, 0.3, 0.25), color, 2, 0.05)


def _bird(body: Color, comb: Color | None, tail: Color) -> Callable[[Mesh], None]:
    def build(m: Mesh) -> None:
        m.rock(0, 0.55, 0, (0.4, 0.4, 0.55), body, 1)
        m.rock(0, 1.0, 0.4, (0.22, 0.24, 0.22), body, 2, 0.05)
        m.box(0, 0.95, 0.66, 0.1, 0.09, 0.22, ORANGE)
        if comb:
            m.box(0, 1.2, 0.4, 0.07, 0.16, 0.26, comb)
        m.tri((-0.2, 0.55, -0.45), (0.2, 0.55, -0.45), (0, 1.05, -0.85), tail, 0, (0, 0, 0))
        for s in (-1, 1):
            m.box(0.16 * s, 0, 0, 0.07, 0.3, 0.07, ORANGE, 0.3 * s)

    return build


def _cow(m: Mesh) -> None:
    m.box(0, 0.85, 0, 1.1, 1.05, 2.0, WHITE)
    m.box(0.3, 1.2, 0.35, 0.56, 0.72, 0.7, DARK)
    m.box(-0.35, 1.05, -0.5, 0.45, 0.88, 0.6, DARK)
    m.box(0, 1.45, 1.3, 0.62, 0.66, 0.75, WHITE)
    m.box(0, 1.42, 1.72, 0.5, 0.34, 0.2, PINK)
    for s in (-1, 1):
        m.box(0.42 * s, 1.9, 1.15, 0.28, 0.14, 0.12, DARK)
        for z, k in ((0.75, 1), (-0.75, -1)):
            m.box(0.38 * s, 0, z, 0.24, 0.9, 0.24, WHITE, 0.9 * s * k)


def _pig(m: Mesh) -> None:
    m.rock(0, 0.72, 0, (0.55, 0.52, 0.85), PINK, 3, 0.04, 0.05)
    m.rock(0, 0.85, 0.85, (0.36, 0.36, 0.34), PINK, 5, 0.04, 0.05)
    m.box(0, 0.7, 1.16, 0.3, 0.22, 0.14, EAR)
    for s in (-1, 1):
        m.box(0.24 * s, 1.08, 0.85, 0.18, 0.2, 0.08, EAR)
        for z, k in ((0.4, 1), (-0.4, -1)):
            m.box(0.3 * s, 0, z, 0.18, 0.42, 0.18, PINK, 0.42 * s * k)


def _fish(m: Mesh) -> None:
    m.rock(0, 0, 0, (0.2, 0.26, 0.55), ORANGE, 3, 0.05)
    m.tri((-0.3, 0.1, -0.95), (0.3, 0.1, -0.95), (0, 0.1, -0.4), ORANGE, 0, (0, -1, 0))


def _pond(m: Mesh) -> None:
    """Lago de margem irregular, em 1 x 1 (esticado na hora de usar)."""
    n, rng = 22, np.random.default_rng(5)
    shore, deep, water = rgb("#C9B48A"), rgb("#6CC4E8"), rgb("#3FA9DC")
    edge = []
    for i, wobble in enumerate(rng.uniform(0.9, 1.05, n)):
        c, s = math.cos(2 * math.pi * i / n), math.sin(2 * math.pi * i / n)
        r = 0.5 * wobble / (abs(c) ** 2.8 + abs(s) ** 2.8) ** (1 / 2.8)
        edge.append((r * c, r * s))
    for (x0, z0), (x1, z1) in zip(edge, edge[1:] + edge[:1], strict=True):
        rings = [
            ((k * x0, y, k * z0), (k * x1, y, k * z1)) for k, y in ((1.0, 0.0), (0.95, 0.2), (0.86, 0.21))
        ]
        for (a, b), (c, d), color in ((rings[0], rings[1], shore), (rings[1], rings[2], deep)):
            m.quad(a, b, d, c, color, 0, (0, -1, 0))
        m.tri((0, 0.21, 0), *rings[2], water, 0, (0, -1, 0))


def _hive(m: Mesh) -> None:
    for s in (-0.4, 0.4):
        m.box(s, 0, 0, 0.14, 0.5, 0.8, WOOD_DARK)
    m.box(0, 0.5, 0, 1.1, 0.7, 1.0, YELLOW)
    m.box(0, 1.2, 0, 1.1, 0.5, 1.0, WHITE)
    m.box(0, 1.7, 0, 1.25, 0.14, 1.15, METAL)
    m.box(0, 0.6, 0.52, 0.5, 0.1, 0.04, DARK)


def _bee(m: Mesh) -> None:
    m.rock(0, 0, 0, (0.13, 0.13, 0.2), YELLOW, 1)
    m.box(0, 0.08, 0, 0.42, 0.03, 0.14, WHITE)


def _worm_box(m: Mesh) -> None:
    m.box(0, 0, 0, 2.9, 0.55, 1.5, WOOD)
    m.box(0, 0.05, 0, 2.6, 0.56, 1.2, rgb("#3A2417"))
    for i, (x, z) in enumerate(((-0.8, 0.2), (0.0, -0.25), (0.7, 0.15), (-0.2, 0.35))):
        for k in range(3):
            m.box(x + k * 0.17, 0.6, z + 0.09 * math.sin(k * 2 + i), 0.2, 0.12, 0.12, PINK)


def _shed(m: Mesh) -> None:
    m.box(0, 0, 0, 7.0, 2.3, 4.0, WALL)
    m.gable(0, 2.3, 0, 7.6, 1.6, 4.7, ROOF, WALL)
    m.box(-1.2, 0, 2.01, 1.3, 1.7, 0.08, WOOD_DARK)
    for x in (0.9, 2.4):
        m.box(x, 0.95, 2.01, 0.9, 0.7, 0.08, DARK)


def _house(m: Mesh) -> None:
    cream = rgb("#FFE3A8")
    m.box(0, 0, 0, 5.0, 2.7, 4.2, cream)
    m.gable(0, 2.7, 0, 5.7, 1.9, 5.0, ROOF, cream)
    m.box(0, 0, 2.11, 1.0, 1.8, 0.08, rgb("#2F7FB5"))
    for x in (-1.6, 1.6):
        m.box(x, 1.0, 2.11, 1.0, 0.95, 0.08, GLASS)
        m.box(x, 0.88, 2.15, 1.2, 0.12, 0.16, WHITE)
    m.box(1.6, 3.6, -0.8, 0.55, 1.4, 0.55, rgb("#B5513A"))


def _awning(m: Mesh, x0: float, w: float, n: int, top: tuple, bottom: tuple, colors: tuple) -> None:
    """Toldo listrado: ``top``/``bottom`` = (y, z)."""
    step = w / n
    for i in range(n):
        a, b = x0 + i * step, x0 + (i + 1) * step
        m.quad(
            (a, *top), (b, *top), (b, *bottom), (a, *bottom), colors[i % 2], 0, ((a + b) / 2, 0, top[1])
        )  # fmt: skip


def _shop(m: Mesh) -> None:
    m.box(0, 0, 0, 6.0, 3.3, 4.0, rgb("#F7F1E3"))
    m.box(0, 3.3, 0, 6.2, 0.3, 4.2, rgb("#4B5563"))
    m.box(-1.1, 0.6, 2.02, 2.9, 1.5, 0.08, GLASS)
    m.box(1.7, 0, 2.02, 1.2, 2.0, 0.08, WOOD_DARK)
    _awning(m, -3, 6, 8, (2.75, 2.0), (2.2, 3.3), (RED, WHITE))


def _stall(m: Mesh) -> None:
    """Barraca de feira."""
    for x in (-1.5, 1.5):
        for z in (-0.8, 0.8):
            m.box(x, 0, z, 0.13, 2.7, 0.13, WOOD_DARK)
    m.box(0, 0, 0.35, 3.1, 1.0, 1.0, WOOD)
    stripes = (rgb("#2FA35B"), WHITE)
    _awning(m, -1.75, 3.5, 6, (3.2, 0.0), (2.6, 1.25), stripes)
    _awning(m, -1.75, 3.5, 6, (3.2, 0.0), (2.6, -1.1), stripes)
    for i in range(12):
        x = -1.35 + (i % 4) * 0.27 + (i // 4) * 0.95
        m.rock(x, 1.12, 0.3 + 0.2 * (i % 2), 0.16, (RED, ORANGE, LIME)[i // 4], i)


def _greenhouse(m: Mesh) -> None:
    """Estufa: arcos brancos e lona clara só no topo (dá para ver as mudas embaixo)."""
    n, w, h, length = 8, 3.4, 3.2, 9.0
    arc = [(w * math.cos(math.pi * i / n), h * math.sin(math.pi * i / n)) for i in range(n + 1)]
    lo, hi = -length / 2, length / 2
    for i in range(n):
        (x0, y0), (x1, y1) = arc[i], arc[i + 1]
        if 3 <= i < n - 3:
            m.quad((x0, y0, lo), (x1, y1, lo), (x1, y1, hi), (x0, y0, hi), rgb("#DDF3F1"), 0, (0, 0, 0))
        for k in range(6):
            z = lo + k * length / 5
            a, b = (x0, y0, z - 0.12), (x1, y1, z - 0.12)
            c, d = (x1, y1, z + 0.12), (x0, y0, z + 0.12)
            m.quad(a, b, c, d, WHITE, 0, (0, -0.1, z))


def _solar(m: Mesh) -> None:
    for x in (-1.2, 1.2):
        m.box(x, 0, 0, 0.14, 1.1, 0.14, METAL)
    under = (0, -3, 0)
    m.quad((-1.7, 0.7, 0.9), (1.7, 0.7, 0.9), (1.7, 1.8, -0.7), (-1.7, 1.8, -0.7), rgb("#1F3E8C"), 0, under)
    for i in range(4):
        x = -1.7 + i * 1.133
        a, b = (x - 0.05, 0.73, 0.92), (x + 0.05, 0.73, 0.92)
        c, d = (x + 0.05, 1.84, -0.7), (x - 0.05, 1.84, -0.7)
        m.quad(a, b, c, d, METAL, 0, under)


def _truck(m: Mesh) -> None:
    m.box(0, 0.45, -0.7, 1.7, 0.9, 2.9, shade(RED, 0.9))
    m.box(0, 1.35, -0.7, 1.5, 0.2, 2.6, rgb("#C99A5B"))
    m.box(0, 0.45, 1.35, 1.65, 0.9, 1.3, RED)
    m.box(0, 1.35, 1.3, 1.5, 0.55, 1.1, GLASS)
    m.box(0, 1.9, 1.3, 1.6, 0.14, 1.2, RED)
    for x in (-0.85, 0.85):
        for z in (-1.4, 1.4):
            m.box(x, 0, z, 0.3, 0.75, 0.75, DARK)


def _food_truck(m: Mesh) -> None:
    m.box(0, 0.5, 0, 4.6, 2.4, 2.1, YELLOW)
    m.box(0, 2.9, 0, 4.7, 0.2, 2.2, WHITE)
    m.box(2.75, 0.5, 0, 1.0, 1.6, 2.0, RED)
    m.box(2.95, 1.35, 0, 0.7, 0.6, 1.7, GLASS)
    m.box(-0.4, 1.5, 1.06, 2.6, 0.95, 0.08, DARK)
    m.box(-0.4, 1.35, 1.3, 2.7, 0.12, 0.6, WOOD)
    _awning(m, -1.9, 3.0, 6, (2.6, 1.05), (2.3, 2.0), (RED, WHITE))
    for x in (-1.5, 2.4):
        for z in (-0.95, 0.95):
            m.box(x, 0, z, 0.8, 0.8, 0.3, DARK)


def _crate(fill: Color) -> Callable[[Mesh], None]:
    def build(m: Mesh) -> None:
        m.box(0, 0, 0, 1.3, 0.65, 0.95, WOOD)
        for i in range(6):
            m.rock(-0.42 + (i % 3) * 0.42, 0.7, -0.2 + (i // 3) * 0.42, 0.24, fill, i, 0.05)

    return build


def _egg_tray(m: Mesh) -> None:
    m.box(0, 0, 0, 1.7, 0.3, 1.7, rgb("#D8CBB2"))
    for i in range(16):
        m.rock(-0.6 + (i % 4) * 0.4, 0.42, -0.6 + (i // 4) * 0.4, (0.15, 0.2, 0.15), WHITE, i, 0.02, 0.02)


def _milk_can(m: Mesh) -> None:
    m.cone(0, 0, 0, 0.42, 0.42, 0.95, METAL, 8)
    m.cone(0, 0.95, 0, 0.42, 0.24, 0.25, METAL, 8)
    m.cone(0, 1.2, 0, 0.3, 0.3, 0.14, shade(METAL, 0.8), 8)


def _sack(m: Mesh) -> None:
    m.rock(0, 0.42, 0, (0.55, 0.45, 0.38), WHITE, 2, 0.06, 0.04)


def _jar(m: Mesh) -> None:
    m.cone(0, 0, 0, 0.34, 0.34, 0.6, rgb("#F0A21C"), 8)
    m.cone(0, 0.6, 0, 0.36, 0.36, 0.18, WHITE, 8)


def _trough(m: Mesh) -> None:
    m.box(0, 0, 0, 3.2, 0.6, 0.9, WOOD)
    m.box(0, 0.08, 0, 2.9, 0.56, 0.6, YELLOW)


def _sign(m: Mesh) -> None:
    m.box(0, 0, 0, 0.18, 1.9, 0.18, WOOD_DARK)
    m.box(0, 1.2, 0.1, 2.0, 1.0, 0.14, WOOD)
    m.box(0, 1.32, 0.18, 1.7, 0.75, 0.05, WHITE)


HATS = ("palha", "bone", "cabelo_longo", "coroa", "gorro", "capacete", "nenhum")


def person(
    shirt: str = "#2F6FD0",
    pants: str = "#3B4A63",
    skin: str = "media",
    hat: str = "palha",
    hair: str = "#3A2417",
) -> Mesh:
    """Pessoa low-poly cabeçuda (dá para ler de longe)."""
    m = Mesh()
    sk, sh, pa, ha = rgb(SKINS.get(skin, skin)), rgb(shirt), rgb(pants), rgb(hair)
    for s in (-1, 1):
        m.box(0.2 * s, 0.14, 0, 0.3, 0.76, 0.32, pa, 0.88 * s)
        m.box(0.2 * s, 0, 0.06, 0.32, 0.18, 0.46, rgb("#4A2E1B"), 0.88 * s)
        m.box(0.53 * s, 0.98, 0, 0.22, 0.7, 0.26, sh, -1.66 * s)
        m.box(0.53 * s, 0.8, 0, 0.2, 0.2, 0.24, sk, -1.66 * s)
        m.box(0.17 * s, 2.16, 0.345, 0.1, 0.14, 0.03, DARK)
    m.box(0, 0.86, 0, 0.84, 0.86, 0.46, sh)
    m.box(0, 0.86, 0, 0.86, 0.12, 0.48, shade(pa, 0.8))
    m.box(0, 1.72, 0, 0.26, 0.12, 0.24, sk)
    m.box(0, 1.82, 0, 0.74, 0.72, 0.68, sk)
    m.box(0, 2.02, 0.37, 0.12, 0.1, 0.08, shade(sk, 0.9))
    lip = rgb("#8C3B2E")
    m.box(0, 1.91, 0.345, 0.24, 0.05, 0.03, lip)
    for s in (-1, 1):  # cantos para cima: sorriso
        m.box(0.15 * s, 1.95, 0.345, 0.07, 0.06, 0.03, lip)
    m.box(0, 2.36, -0.03, 0.8, 0.24, 0.76, ha)
    m.box(0, 1.95, -0.33, 0.8, 0.5, 0.14, ha)
    if hat == "palha":
        straw = rgb("#EBC56A")
        m.cone(0, 2.58, 0, 0.88, 0.82, 0.1, straw, 9)
        m.cone(0, 2.68, 0, 0.46, 0.36, 0.34, straw, 8)
        m.cone(0, 2.67, 0, 0.475, 0.455, 0.1, RED, 8)
    elif hat == "bone":
        m.box(0, 2.5, -0.02, 0.84, 0.22, 0.8, RED)
        m.box(0, 2.5, 0.52, 0.66, 0.08, 0.34, RED)
    elif hat == "cabelo_longo":
        for s in (-1, 1):
            m.box(0.42 * s, 1.55, -0.12, 0.14, 0.95, 0.5, ha)
        m.box(0, 1.5, -0.38, 0.86, 1.0, 0.16, ha)
    elif hat == "coroa":
        m.box(0, 2.56, -0.02, 0.84, 0.16, 0.8, YELLOW)
        for x, z in ((-0.36, 0.34), (0, 0.34), (0.36, 0.34), (-0.36, -0.38), (0, -0.38), (0.36, -0.38)):
            m.cone(x, 2.72, z, 0.12, 0, 0.26, YELLOW, 4)
    elif hat == "gorro":
        m.box(0, 2.42, -0.02, 0.86, 0.18, 0.82, WHITE)
        m.box(0, 2.58, -0.02, 0.78, 0.26, 0.74, RED)
        m.rock(0, 2.94, 0, 0.16, WHITE, 1)
    elif hat == "capacete":  # astronauta: casco aberto na frente e mochila
        m.box(0, 2.54, -0.06, 1.02, 0.16, 0.94, WHITE)
        m.box(0, 1.72, -0.46, 1.02, 0.9, 0.14, WHITE)
        for s in (-1, 1):
            m.box(0.46 * s, 1.72, -0.06, 0.12, 0.84, 0.9, WHITE)
        m.box(0, 0.95, -0.42, 0.7, 0.85, 0.36, METAL)
    return m


MESHES: dict[str, Callable[[Mesh], None]] = {
    "tree": _tree,
    "tree2": lambda m: _tree(m, 11),
    "orange_tree": _fruit_tree(ORANGE),
    "apple_tree": _fruit_tree(RED),
    "bush": _bush,
    "bed": _bed,
    "sprout": _sprout,
    "lettuce": _lettuce,
    "strawberry": _strawberry,
    "corn": _corn,
    "vine": _vine,
    "post": _post,
    "fruit_yellow": _fruit(YELLOW),
    "fruit_purple": _fruit(rgb("#7B3FA0")),
    "chicken": _bird(WHITE, RED, rgb("#E3DCCB")),
    "quail": _bird(rgb("#8A6240"), None, rgb("#6B4A2E")),
    "cow": _cow,
    "pig": _pig,
    "fish": _fish,
    "pond": _pond,
    "hive": _hive,
    "bee": _bee,
    "worm_box": _worm_box,
    "shed": _shed,
    "house": _house,
    "shop": _shop,
    "stall": _stall,
    "greenhouse": _greenhouse,
    "solar": _solar,
    "truck": _truck,
    "food_truck": _food_truck,
    "crate_red": _crate(RED),
    "crate_orange": _crate(ORANGE),
    "crate_yellow": _crate(YELLOW),
    "crate_green": _crate(LIME),
    "egg_tray": _egg_tray,
    "milk_can": _milk_can,
    "sack": _sack,
    "jar": _jar,
    "trough": _trough,
    "sign": _sign,
}


@lru_cache(maxsize=256)
def mesh_array(name: str) -> np.ndarray:
    """``slab:#RRGGBB`` = placa de 1 x 1 da cor pedida; ``blob:`` = mancha de chão."""
    m = Mesh()
    if name.startswith("slab:"):
        m.box(0, 0, 0, 1, 1, 1, rgb(name.split(":", 1)[1]))
    elif name.startswith("blob:"):  # mancha de chão irregular, de raio 1
        color, rng = name.split(":", 1)[1], np.random.default_rng(3)
        n = 14
        ring = [
            (r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n))
            for i, r in enumerate(rng.uniform(0.86, 1.08, n))
        ]
        for (x0, z0), (x1, z1) in zip(ring, ring[1:] + ring[:1], strict=True):
            m.tri((0, 1, 0), (x0, 1, z0), (x1, 1, z1), rgb(color), 0, (0, 0, 0))
    elif name.startswith("person:"):  # person:camisa,calça,pele,chapéu,cabelo
        m = person(*name.split(":", 1)[1].split(","))
    else:
        MESHES[name](m)
    return m.array()
