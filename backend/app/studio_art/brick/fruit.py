"""Frutas humanizadas do estilo "novela das frutas": cabeça de fruta esculpida, rosto expressivo e corpo de gente."""

import math
import random
from functools import lru_cache

import numpy as np

from app.studio_art.brick import people as pp
from app.studio_art.brick.mesh import (
    RX,
    RY,
    RZ,
    Batch,
    S,
    T,
    blade,
    box,
    cylinder,
    frame,
    grid,
    lathe,
    linear,
    merge,
    tube,
)
from app.studio_art.brick.parts import BALL, BALL_S, _palm

FRUTA, CASCA = 37, 38
FACE = {
    pp.CABECA, pp.OE, pp.OD, pp.IE, pp.ID, pp.SE, pp.SD, pp.BOCA, pp.SORRISO, pp.TRISTE, pp.FE, pp.FD,
}  # fmt: skip


def _smooth(x, a, b):  # noqa: ANN001, ANN202
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


# fruta: raio, altura, quadratura, cor, material, altura dos olhos (0 a 1), afastamento dos olhos, topo
FRUITS = {
    "laranja": dict(r=0.44, h=0.82, n=2.1, cor="#f5861a", mat=CASCA, olho=0.56, topo="folha"),
    "melancia": dict(r=0.45, h=0.92, n=2.2, cor="#8cc152", mat=FRUTA, olho=0.56, topo="cabinho", pele="#5da03c"),
    "coco": dict(r=0.44, h=0.84, n=2.1, cor="#7a4b28", mat=26, olho=0.56, topo="fibra", pele="#8a5a34"),
    "banana": dict(r=0.33, h=1.12, n=2.7, cor="#f7cf2e", mat=FRUTA, olho=0.50, dx=0.125, topo="ponta"),
    "abacate": dict(r=0.46, h=1.04, n=2.1, cor="#4d7a2b", mat=CASCA, olho=0.47, topo="ponta", pele="#6c9a3c"),
    "uva": dict(r=0.43, h=0.82, n=2.1, cor="#6d3a9c", mat=FRUTA, olho=0.56, topo="cachos"),
    "limao": dict(r=0.41, h=0.80, n=2.0, cor="#a9cf33", mat=CASCA, olho=0.54, topo="bico"),
    "maca": dict(r=0.46, h=0.78, n=2.2, cor="#cf2027", mat=FRUTA, olho=0.56, topo="folha"),
    "pera": dict(r=0.45, h=1.0, n=2.1, cor="#c6cf45", mat=FRUTA, olho=0.45, topo="folha"),
    "tomate": dict(r=0.48, h=0.74, n=2.2, cor="#e23a1f", mat=FRUTA, olho=0.56, topo="calice"),
    "morango": dict(r=0.47, h=0.88, n=2.1, cor="#e0202f", mat=FRUTA, olho=0.60, topo="calice"),
    "berinjela": dict(r=0.39, h=1.06, n=2.4, cor="#5a2a78", mat=FRUTA, olho=0.48, dx=0.14, topo="calice", pele="#74409a"),
}  # fmt: skip


class Head:
    """Casca da fruta (malha com cor por vértice) e a superfície onde o rosto se apoia."""

    def __init__(self, kind: str, res: tuple[int, int] = (56, 84)) -> None:
        self.f = f = FRUITS[kind]
        self.kind, self.h = kind, f["h"]
        a = np.linspace(0, math.pi, 160)
        u = -np.cos(a)
        r = f["r"] * np.maximum(1 - np.abs(u) ** f["n"], 0) ** (1 / f["n"])
        t = (u + 1) / 2
        y = t * f["h"]
        if kind == "banana":
            r = r * (1 - 0.50 * t**3) * (0.90 + 0.10 * _smooth(t, 0, 0.3))
        elif kind == "abacate":
            r = r * (1 - 0.34 * _smooth(t, 0.42, 1.0))
        elif kind == "pera":
            r = r * (1 - 0.46 * _smooth(t, 0.40, 0.95))
        elif kind == "berinjela":
            r = r * (1 - 0.26 * _smooth(t, 0.30, 1.0))
        elif kind == "morango":
            r = r * (0.70 + 0.34 * _smooth(t, 0.0, 0.75))
        elif kind == "maca":
            r = r * (0.90 + 0.14 * t)
        if kind == "limao":
            y = y + 0.10 * np.exp(-((r / 0.075) ** 2)) * (t > 0.5)
        dip = {"laranja": 0.035, "maca": 0.12, "tomate": 0.07, "melancia": 0.02}.get(kind, 0)
        y = y - dip * np.exp(-((r / 0.13) ** 2)) * (t > 0.5)
        self.r, self.y = r, y
        i = np.linspace(0, 159, res[0]).round().astype(int)
        self.mesh = self._mesh(r[i], y[i], t[i], res[1])
        k = t > 0.02
        self._y, self._r = np.maximum.accumulate(y[k]), r[k]

    def bend(self, y):  # noqa: ANN001, ANN201
        return -0.20 * (np.clip(y, 0, 2) / self.h) ** 2.2 if self.kind == "banana" else 0.0 * y

    def _mesh(self, r, y, t, n):  # noqa: ANN001, ANN202
        b = np.linspace(0, 2 * math.pi, n + 1)
        P = np.stack([r[:, None] * np.sin(b), np.repeat(y[:, None], n + 1, 1), r[:, None] * np.cos(b)], -1)
        P[..., 2] += self.bend(P[..., 1])
        if self.kind == "tomate":  # gomos
            k = 1 + 0.045 * np.cos(b * 7)[None] * _smooth(t, 0.35, 1)[:, None]
            P[..., 0] *= k
            P[..., 2] *= k
        N = np.cross(np.gradient(P, axis=0), np.gradient(P, axis=1))
        c = np.stack(
            [np.zeros_like(P[..., 0]), np.full_like(P[..., 0], self.h / 2), self.bend(P[..., 1])], -1
        )
        N *= np.sign((N * (P - c)).sum(-1, keepdims=True)) + 1e-9
        N /= np.linalg.norm(N, axis=-1, keepdims=True) + 1e-12
        N[0], N[-1] = (0, -1, 0), (0, 1, 0)
        return grid(P, N, self._paint(t, b))

    def _paint(self, t, b):  # noqa: ANN001, ANN202
        lin = lambda h: np.array(linear(h))
        base = lin(self.f["cor"])
        tt, bb = np.meshgrid(t, b, indexing="ij")
        C = np.tile(base, (*tt.shape, 1))
        mix = lambda C, c, k: C * (1 - k[..., None]) + c * k[..., None]
        if self.kind == "melancia":
            w = 0.55 * np.sin(tt * 17 + 1) + 0.35 * np.sin(tt * 41 + bb * 2) + 0.25 * np.sin(tt * 73)
            s = np.sin(bb * 9 + w * 0.8 + math.pi / 2)
            C = mix(C, lin("#1d5a26"), _smooth(s, -0.05, 0.45) * 0.95)
            C = mix(C, lin("#b7d77a"), _smooth(-s, 0.75, 1.0) * 0.5)
        elif self.kind == "banana":
            C = mix(C, lin("#9aa03a"), _smooth(tt, 0.86, 0.97) * 0.8)
            C = mix(C, lin("#4a3018"), _smooth(tt, 0.965, 0.99))
            edge = np.abs(np.sin(bb * 2.5 + 0.0)) ** 14
            C = mix(C, lin("#d9a51c"), edge * 0.6)
            r = np.random.RandomState(5)
            for _ in range(26):  # pintinhas
                a, q, s = r.uniform(1.0, 5.3), r.uniform(0.08, 0.9), r.uniform(0.010, 0.022)
                C = mix(
                    C, lin("#6b431a"), np.exp(-(((bb - a) * 0.3) ** 2 + ((tt - q) * 1.1) ** 2) / s**2) * 0.75
                )
        elif self.kind == "maca":
            s = np.sin(bb * 13 + 2 * np.sin(tt * 9)) * 0.5 + np.sin(bb * 29 + 5) * 0.3
            C = mix(C, lin("#e8a63a"), _smooth(s, 0.1, 0.8) * 0.35 * _smooth(tt, 0.45, 1))
            C = mix(C, lin("#a8b03a"), _smooth(tt, 0.90, 1.0) * 0.8)
        elif self.kind == "pera":
            C = mix(C, lin("#d98a3a"), _smooth(np.sin(bb + 0.6), 0.2, 1) * 0.45 * (1 - _smooth(tt, 0.4, 0.9)))
        elif self.kind == "abacate":
            C = mix(C, lin("#7fae3f"), _smooth(tt, 0.7, 1) * 0.55)
        elif self.kind == "limao":
            C = mix(C, lin("#6f9a24"), _smooth(tt, 0.8, 1) * 0.6)
        elif self.kind == "morango":
            C = mix(C, lin("#f4b08a"), _smooth(tt, 0.90, 1) * 0.5)
        return C

    def front(self, x: float, y: float) -> float:
        r = float(np.interp(y, self._y, self._r))
        return math.sqrt(max(r * r - x * x, 0.0004)) + float(self.bend(np.float64(y)))

    def radius(self, y: float) -> float:
        return float(np.interp(y, self._y, self._r))


@lru_cache(None)
def head(kind: str, low: bool = False) -> Head:
    return Head(kind, (22, 30) if low else (56, 84))


# ------------------------------------------------------------------------------- cabeleira
def _leaves(add, y, n, size, color, up=0.3, wide=0.45, curve=-0.25, seed=1, z=0.0, spread=0.03):  # noqa: ANN001, PLR0913, ANN202
    r, m = random.Random(seed), blade(1.0, wide, curve, 7, 5)
    for i in range(n):
        a = i / n * 2 * math.pi + r.uniform(-0.15, 0.15)
        d = np.array([math.sin(a), up + r.uniform(-0.1, 0.1), math.cos(a)])
        add(
            m,
            T(d[0] * spread, y, z + d[2] * spread)
            @ frame((0, 0, 0), d, (0, 1, 0))
            @ S(size * r.uniform(0.85, 1.12)),
            tuple(v * r.uniform(0.8, 1.2) for v in linear(color)),
            8,
        )


def topping(L: Batch, H: Head, kind: str, bone: int, k: float = 1.0, color: str | None = None) -> None:
    """Folha, cálice, casca aberta, coqueiro, cachos... no alto da cabeça."""
    y, z = float(H.y[-1]), float(H.bend(np.float64(H.h)))
    K = T(0, y, z) @ S(k) @ T(0, -y, -z)
    add = lambda m, M, c, mat: L.add(m, K @ M, c, mat, bone)
    r = random.Random(7)
    if kind in ("folha", "cabinho", "ponta"):
        if kind != "ponta":
            stem = tuple(
                (0.05 * t * t * (1 + (kind == "cabinho") * 1.5), 0.17 * t, 0.02 * t)
                for t in np.linspace(0, 1, 7)
            )
            add(tube(stem, 0.024, 8, 0.8), T(0, y - 0.02, z), "#5d4522", 4)
        else:
            add(cylinder(0.05, 0.09, 0.02, 10), T(0, y - 0.03, z) @ RX(-0.3), "#4a3018", 4)
        if kind == "folha":
            for a, s in ((0.7, 0.36), (-1.1, 0.26)):
                add(
                    blade(1.0, 0.46, 0.16, 8, 5), T(0.02, y + 0.08, z) @ RY(a) @ RX(1.05) @ S(s), "#4b8f2c", 8
                )
    elif kind == "calice":
        _leaves(add, y + 0.0, 7, 0.33, "#4a8d2e", up=0.10, wide=0.34, curve=-0.30)
        add(
            tube(((0, 0, 0), (0.01, 0.07, 0), (0.04, 0.14, 0)), 0.03, 8, 0.8), T(0, y - 0.01, z), "#5b7d2e", 8
        )
    elif kind == "bico":
        _leaves(add, y - 0.02, 2, 0.24, "#4b8f2c", up=0.5)
    elif kind == "fibra":
        m = blade(1.0, 0.10, -0.2, 5, 3)
        for _ in range(46):
            a, up = r.uniform(0, 6.3), r.uniform(0.5, 2.2)
            add(
                m,
                T(0, y - 0.04, z)
                @ frame((0, 0, 0), (math.sin(a), up, math.cos(a)), (0, 1, 0.1))
                @ S(r.uniform(0.14, 0.27)),
                "#9a6a3c",
                11,
            )
    elif kind == "casca_banana":  # casca de banana aberta, caindo como cabelo

        def flap(a: float, size: float, lift: float):  # noqa: ANN202
            t, u = np.linspace(0, 1, 16), np.linspace(-1, 1, 9)
            ang = lift - 2.75 * t**0.85  # sobe e depois cai
            dy = np.concatenate([[0], np.cumsum(np.sin(ang[:-1]) / 15)])
            dz = np.concatenate([[0], np.cumsum(np.cos(ang[:-1]) / 15)])
            w = 0.27 * (np.sin(np.pi * np.clip(0.18 + 0.80 * t, 0, 1)) ** 0.75) + 0.012
            P = np.stack(
                [w[:, None] * u, dy[:, None] - 0.10 * (u**2) * w[:, None] * 2, np.repeat(dz[:, None], 9, 1)],
                -1,
            )
            N = np.cross(np.gradient(P, axis=1), np.gradient(P, axis=0))
            N /= np.linalg.norm(N, axis=-1, keepdims=True) + 1e-9
            c = np.array(linear("#f9d235"))[None, None] * (0.86 + 0.18 * np.abs(u))[None, :, None]
            c = np.repeat(c, 16, 0)
            tip = _smooth(t, 0.90, 1.0)[:, None, None]
            c = c * (1 - tip) + np.array(linear("#5a3a1a")) * tip
            inner = np.repeat(np.repeat(np.array(linear("#fff3c4"))[None, None], 16, 0), 9, 1)
            N = N * np.sign(N[2, 4, 1] + 1e-9)
            G = grid(P, N, c), grid(P - N * 0.022, -N, inner)
            return np.concatenate(G), T(0, y - 0.05, z) @ RY(a) @ T(0, 0, 0.02) @ S(size)

        for a, s, l in (
            (0.78, 0.66, 1.30),
            (-0.86, 0.64, 1.25),
            (1.85, 0.82, 1.15),
            (-1.95, 0.80, 1.15),
            (3.14, 0.86, 1.1),
            (0.0, 0.42, 1.50),
        ):
            m, M = flap(a, s, l)
            add(m, M, (1, 1, 1), FRUTA)
        add(cylinder(0.07, 0.10, 0.03, 12), T(0, y + 0.10, z), "#d9b32a", FRUTA)
    elif kind == "coqueiro":
        for m, M, c, _k, _o in _palm_batch(color or "#4f9a35").p:
            add(m, T(0, y - 0.05, z) @ M, c, 8)
        for a in (0.5, 2.6, 4.6):
            add(
                BALL,
                T(math.sin(a) * 0.12, y + 0.03, z + math.cos(a) * 0.12) @ S(0.15, 0.16, 0.15),
                "#7a4b28",
                26,
            )
    elif kind == "cachos":
        c = linear(color or "#6d2fa8")
        n = 120
        for i in range(n):
            v = 1 - 2 * (i + 0.5) / n
            a = i * 2.39996
            q = math.sqrt(1 - v * v)
            d = np.array([math.sin(a) * q, v, math.cos(a) * q])
            yy = H.h * 0.55 + d[1] * H.h * 0.50
            if yy < H.h * (0.86 if d[2] > 0.35 else 0.70 if d[2] > -0.15 else 0.34):
                continue
            R = max(H.radius(min(yy, H.h * 0.985)), 0.10 if yy > H.h * 0.95 else 0.2)
            s = r.uniform(0.15, 0.20)
            p = (
                d[0] / (q + 1e-6) * R * min(1, q * 1.4),
                yy + 0.03,
                z + d[2] / (q + 1e-6) * R * min(1, q * 1.4),
            )
            add(BALL, T(*p) @ S(s, s * 1.08, s), tuple(w * r.uniform(0.7, 1.45) for w in c), FRUTA)
        add(
            tube(((0, 0, 0), (0.02, 0.08, 0), (0.07, 0.15, 0)), 0.022, 8, 0.8),
            T(0, y + 0.09, z),
            "#5d4522",
            4,
        )
        add(blade(1.0, 0.75, 0.16, 8, 5), T(0.04, y + 0.12, z) @ RY(0.9) @ RX(1.15) @ S(0.30), "#5c9a34", 8)


@lru_cache(None)
def _palm_batch(color: str) -> Batch:
    L = Batch()
    _palm(L, np.eye(4), 1.34, 0.46, linear(color), 8, 0, random.Random(4))
    _palm(L, RY(0.35) @ T(0, 0.05, 0), 0.92, 0.62, linear(color), 8, 0, random.Random(9))
    return L


# ------------------------------------------------------------------------------- rosto
def _cap(angle: float, n: int = 9, flip: bool = False):  # noqa: ANN202
    """Calota de esfera de raio 1 voltada para +z (íris, pupila)."""
    a = np.linspace(angle, 0, n)
    m = lathe(tuple((math.sin(q), math.cos(q)) for q in a), 26)
    return merge([(m, RX(math.pi / 2), np.ones(3))])


@lru_cache(None)
def _dome():  # noqa: ANN202
    """Pálpebra: meia esfera (eixo +y) com a borda dobrada para dentro."""
    a = np.linspace(0, math.pi / 2, 12)
    return lathe(((0.90, 0.02), (0.96, -0.045), (1.0, 0), *((math.cos(q), math.sin(q)) for q in a[1:])), 34)


@lru_cache(None)
def _rim(a0: float, a1: float, thick: float):  # noqa: ANN202
    return tube(
        tuple((math.sin(a) * 1.0, -0.02, math.cos(a) * 1.0) for a in np.linspace(a0, a1, 15)), thick, 6
    )


IRIS, RING, PUPIL = _cap(0.55), _cap(0.62), _cap(0.27)


class Face:
    """Onde cada parte do rosto fica nesta fruta."""

    def __init__(self, kind: str, low: bool = False) -> None:
        H = self.head = head(kind, low)
        f = FRUITS[kind]
        self.re = 0.128 if kind != "banana" else 0.112
        self.x = f.get("dx", 0.152)
        self.ey = f["olho"] * f["h"]
        self.ez = H.front(self.x, self.ey) - self.re * 0.42
        self.my = self.ey - 0.262
        self.ny = self.ey - 0.115
        dy = 0.03
        self.tilt = math.atan2(H.front(0, self.my + dy) - H.front(0, self.my - dy), 2 * dy)
        self.mz = H.front(0, self.my) + 0.004


@lru_cache(None)
def face(kind: str, low: bool = False) -> Face:
    return Face(kind, low)


def _shade(c, k):  # noqa: ANN001, ANN202
    return tuple(v * k for v in (linear(c) if isinstance(c, str) else c))


@lru_cache(None)
def _lips(kind: str, form: str):  # noqa: ANN202
    """Boca encostada na curva da fruta: anel (aberta), sorriso ou bico triste."""
    F = face(kind)
    sag = lambda x: F.head.front(x, F.my) - F.head.front(0, F.my)
    if form == "anel":
        a = np.linspace(0, 2 * math.pi, 31)
        pts = tuple((math.sin(q) * 0.118, math.cos(q) * 0.088, sag(math.sin(q) * 0.118)) for q in a)
        return tube(pts, 0.021, 9)
    k = 1 if form == "sorriso" else -0.75
    x = np.linspace(-0.118, 0.118, 15)
    pts = tuple((q, k * (q * q * 3.6 - 0.022), sag(q)) for q in x)
    return merge(
        [
            (tube(pts, 0.017, 8), T(0, 0.013, 0), np.array([0.92] * 3)),
            (tube(pts, 0.019, 8), T(0, -0.014, 0.002), np.array([1.12] * 3)),
            (tube(pts, 0.007, 6), T(0, 0.0, 0.014), np.array([0.10] * 3)),
        ]
    )


def _add_face(L: Batch, d: dict, F: Face) -> None:
    kind = d["fruta"]
    f = FRUITS[kind]
    skin = linear(d["pele"])
    if kind == "melancia":
        skin = linear("#6fae45")
    mat = CASCA if f["mat"] == CASCA else FRUTA
    H, re = F.head, F.re
    L.add(H.mesh, np.eye(4), (1, 1, 1), f["mat"], pp.CABECA)
    if kind == "morango":
        n = 150
        for i in range(n):
            u = 1 - 2 * (i + 0.5) / n
            a = i * 2.39996
            y = (u + 1) / 2 * H.h * 0.93 + 0.02
            R = H.radius(y)
            x, z = math.sin(a) * R, math.cos(a) * R
            if z > 0 and (
                min(math.hypot(x - F.x, y - F.ey), math.hypot(x + F.x, y - F.ey)) < re * 1.35
                or math.hypot(x, (y - F.my) * 1.2) < 0.17
            ):
                continue
            L.add(
                BALL_S,
                T(x, y, z)
                @ frame((0, 0, 0), (0, 1, 0), (math.sin(a), 0.2, math.cos(a)))
                @ S(0.020, 0.034, 0.016),
                "#f3cf5a",
                13,
                pp.CABECA,
            )
    for t in d["topo"] if d.get("topo") is not None else [f["topo"]]:
        topping(L, H, t, pp.CABECA, d.get("topo_k", 1.0))
    # nariz e bochechas
    nz = H.front(0, F.ny)
    L.add(BALL, T(0, F.ny, nz + 0.012) @ S(0.105, 0.088, 0.12), _shade(skin, 0.93), mat, pp.CABECA)
    for s in (-1, 1):
        L.add(
            BALL_S,
            T(s * 0.040, F.ny - 0.012, nz + 0.008) @ S(0.055, 0.05, 0.07),
            _shade(skin, 0.86),
            mat,
            pp.CABECA,
        )
    lid, brow = d.get("palpebra") or _shade(skin, 0.80), d.get("sobr_cor") or _shade(skin, 0.30)
    for s, o, i, fe, sb in ((1, pp.OE, pp.IE, pp.FE, pp.SE), (-1, pp.OD, pp.ID, pp.FD, pp.SD)):
        L.add(BALL, S(2 * re), "#f6f2ea", 13, o)
        L.add(_dome(), RX(0.66) @ RZ(math.pi) @ S(re * 1.09), lid, mat, o)  # pálpebra de baixo
        L.add(RING, S(re * 1.004), "#1c0f08", 13, i)
        L.add(IRIS, S(re * 1.012), d.get("olhos", "#8a4b1c"), 22, i)
        L.add(PUPIL, S(re * 1.022), "#050303", 13, i)
        L.add(
            BALL_S, T(0.30 * re, 0.36 * re, 0.93 * re) @ S(0.24 * re, 0.26 * re, 0.10 * re), "#ffffff", 9, i
        )
        L.add(_dome(), S(re * 1.11), lid, mat, fe)
        if d.get("cilios"):
            L.add(_rim(-1.35, 1.35, 0.045), S(re * 1.13), "#120a08", 0, fe)
            for q in (0.45, 0.80, 1.12):
                a = s * q
                p = np.array([math.sin(a), 0, math.cos(a)]) * 1.10
                L.add(
                    lathe(((0, 0), (0.05, 0.02), (0.03, 0.3), (0, 0.55)), 6),
                    S(re) @ frame(p, (math.sin(a) * 1.1, 0.75, math.cos(a) * 0.8), (0, 0, 1)),
                    "#120a08", 0, fe,
                )  # fmt: skip
        thick = d.get("sobr_k", 1.0)
        arc = tuple(
            (q, 0.020 * (1 - (q / 0.11) ** 2) * (1.6 if d.get("cilios") else 1), -0.9 * q * q)
            for q in np.linspace(-0.11, 0.11, 9)
        )
        L.add(
            tube(arc, 0.021 * thick * (0.7 if d.get("cilios") else 1.25), 8, 0.75),
            S(-s, 1.15, 0.8),
            brow,
            11,
            sb,
        )
    lips = _shade(skin, 0.62) if not d.get("batom") else linear(d["batom"])
    L.add(BALL, T(0, 0, -0.010) @ S(0.235, 0.175, 0.055), "#2b0808", 0, pp.BOCA)
    L.add(box(0.15, 0.036, 0.03, 0.012, 2), T(0, 0.058, 0.004), "#fffaf0", 13, pp.BOCA)
    L.add(BALL_S, T(0, -0.048, 0.006) @ S(0.13, 0.06, 0.03), "#c24a4c", 13, pp.BOCA)
    L.add(_lips(kind, "anel"), np.eye(4), lips, mat, pp.BOCA)
    L.add(_lips(kind, "sorriso"), np.eye(4), lips, mat, pp.SORRISO)
    L.add(_lips(kind, "triste"), np.eye(4), lips, mat, pp.TRISTE)
    if d.get("bigode"):
        for s in (-1, 1):
            z = H.front(0.07, F.my + 0.07)
            pts = tuple(
                (s * (0.008 + 0.15 * t), 0.02 * math.sin(t * 3) - 0.035 * t, -0.10 * t * t)
                for t in np.linspace(0, 1, 8)
            )
            L.add(tube(pts, 0.036, 8, 0.25), T(0, F.my + 0.078, z + 0.028), d["bigode"], 11, pp.CABECA)
    if d.get("lagrima"):
        for s in (-1, 1):
            for q in range(4):
                y = F.ey - re * 1.0 - 0.055 * q
                L.add(
                    BALL_S,
                    T(s * (F.x + 0.02), y, H.front(F.x + 0.02, y) + 0.006) @ S(0.030, 0.066, 0.020),
                    "#8fd0ff",
                    13,
                    pp.CABECA,
                )
    if d.get("oculos"):
        for s in (-1, 1):
            ring = tuple(
                (math.cos(a) * re * 1.16, math.sin(a) * re * 1.12, 0) for a in np.linspace(0, 2 * math.pi, 26)
            )
            L.add(tube(ring, 0.012, 7), T(s * F.x, F.ey, F.ez + re * 1.02), d["oculos"], 12, pp.CABECA)
        L.add(
            box(0.07, 0.016, 0.016, 0.006, 1), T(0, F.ey + 0.02, F.ez + re * 1.04), d["oculos"], 12, pp.CABECA
        )


# ------------------------------------------------------------------------------- chapéus
def _hat(L: Batch, d: dict, F: Face) -> None:
    kind, c = d["chapeu"], d.get("cor_chapeu", "#2f4a2a")
    H = F.head
    y = H.h * d.get("chapeu_y", 0.80)
    R = H.radius(y) + 0.025
    z = float(H.bend(np.float64(y)))
    add = lambda m, M, cc, k: L.add(m, T(0, y, z) @ M, cc, k, pp.CABECA)
    if kind == "quepe":
        add(
            lathe(
                (
                    (R, 0),
                    (R + 0.015, 0.05),
                    (R + 0.015, 0.11),
                    (R + 0.13, 0.20),
                    (R + 0.12, 0.245),
                    (R * 0.6, 0.29),
                    (0, 0.29),
                ),
                36,
            ),
            np.eye(4),
            c,
            1,
        )
        add(
            lathe(((R + 0.012, 0.0), (R + 0.026, 0.02), (R + 0.026, 0.075), (R + 0.012, 0.09)), 36),
            np.eye(4),
            d.get("faixa", "#1b1b1b"),
            0,
        )
        add(BALL, T(0, 0.0, R * 0.80) @ RX(0.42) @ S(R * 1.55, 0.05, R * 1.0), "#111214", 13)
        add(
            lathe(((0, 0), (0.07, 0.0), (0.06, 0.03), (0, 0.045)), 14),
            T(0, 0.14, R + 0.055) @ RX(1.25),
            "#e8b83a",
            12,
        )
    elif kind == "bombeiro":
        add(
            lathe(
                (
                    (R + 0.17, -0.03),
                    (R + 0.18, -0.01),
                    (R + 0.02, 0.05),
                    (R + 0.0, 0.14),
                    (R * 0.84, 0.27),
                    (R * 0.45, 0.36),
                    (0, 0.385),
                ),
                40,
            ),
            S(1, 1, 1.08),
            c,
            13,
        )
        for a in range(3):
            add(
                tube(
                    tuple(
                        (0, 0.04 + math.sin(q) * 0.36, math.cos(q) * (R + 0.02))
                        for q in np.linspace(0.12, 3.02, 18)
                    ),
                    0.020,
                    7,
                ),
                RY(a * 1.047),
                _shade(c, 0.7),
                13,
            )
        add(box(0.20, 0.22, 0.035, 0.03, 2), T(0, 0.16, R * 1.06) @ RX(-0.28), "#f0bf3a", 13)
    elif kind == "bone":
        add(
            lathe(((R + 0.02, -0.02), (R + 0.02, 0.05), (R * 0.90, 0.17), (R * 0.5, 0.25), (0, 0.27)), 34),
            np.eye(4),
            c,
            1,
        )
        add(BALL, T(0, 0.0, R * 1.05) @ RX(0.12) @ S(R * 1.35, 0.035, R * 1.15), c, 1)
        add(BALL_S, T(0, 0.27, 0) @ S(0.05), c, 1)
    elif kind == "enfermeira":
        add(box(0.36, 0.15, 0.10, 0.03), T(0, 0.10, R * 0.72) @ RX(-0.35), "#ffffff", 1)
        for m in (box(0.09, 0.028, 0.02, 0.005, 1), box(0.028, 0.09, 0.02, 0.005, 1)):
            add(m, T(0, 0.10, R * 0.72 + 0.055) @ RX(-0.35), "#e0263c", 0)
    elif kind == "touca":
        add(
            lathe(((R + 0.02, -0.05), (R + 0.05, 0.0), (R + 0.03, 0.12), (R * 0.7, 0.24), (0, 0.28)), 34),
            np.eye(4),
            c,
            1,
        )
        add(
            lathe(((R + 0.015, -0.07), (R + 0.045, -0.05), (R + 0.02, -0.02)), 34),
            np.eye(4),
            _shade(c, 0.8),
            1,
        )


# ------------------------------------------------------------------------------- corpo
def _clothes(L: Batch, d: dict) -> None:
    shirt, bm = d["blusa"]
    g = d.get("largo", 1.0)
    if d.get("manga") == "longa":
        for a in (pp.AE, pp.AD):
            L.add(box(0.198, 0.27, 0.20, 0.08), T(0, -0.115, 0), shirt, bm, a)
            L.add(box(0.208, 0.05, 0.21, 0.022), T(0, -0.235, 0), _shade(shirt, 0.7), 1, a)
        for b_ in (pp.BE, pp.BD):
            L.add(box(0.215, 0.30, 0.225, 0.09), T(0, -0.20, 0), shirt, bm, b_)
    if d.get("barriga"):
        L.add(BALL, T(0, 0.22, 0.10) @ S(0.62 * g, 0.50, 0.44), shirt, bm, pp.TRONCO)
    if d.get("gravata"):
        L.add(box(0.075, 0.30, 0.025, 0.012, 2), T(0, 0.36, 0.212 * g), d["gravata"], 1, pp.TRONCO)
        L.add(
            box(0.09, 0.07, 0.035, 0.015, 2), T(0, 0.54, 0.205 * g), _shade(d["gravata"], 0.8), 1, pp.TRONCO
        )
        for s in (-1, 1):
            L.add(
                box(0.13, 0.26, 0.022, 0.01, 1),
                T(s * 0.115, 0.44, 0.205 * g) @ RZ(s * 0.38),
                _shade(shirt, 0.7),
                1,
                pp.TRONCO,
            )
    if d.get("botoes"):
        for i in range(4):
            L.add(
                BALL_S, T(0, 0.10 + i * 0.125, 0.208 * g) @ S(0.036, 0.036, 0.022), d["botoes"], 12, pp.TRONCO
            )
    if d.get("refletivo"):
        c = d["refletivo"]
        for y in (0.13, 0.36):
            L.add(box(0.632 * g, 0.055, 0.412 * g, 0.02), T(0, y, 0), c, 13, pp.TRONCO)
        for a in (pp.AE, pp.AD):
            L.add(box(0.212, 0.045, 0.214, 0.02), T(0, -0.15, 0), c, 13, a)
        for a in (pp.PE, pp.PD):
            L.add(box(0.262 * g, 0.05, 0.275 * g, 0.02), T(0, -0.14, 0), c, 13, a)
    for i in range(int(d.get("medalhas", 0))):
        x, y = -0.17 + (i % 3) * 0.085, 0.42 - (i // 3) * 0.12
        L.add(
            box(0.045, 0.06, 0.02, 0.006, 1),
            T(x, y, 0.210 * g),
            ("#2f7f3a", "#e8c23a", "#2f5fb0")[i % 3],
            1,
            pp.TRONCO,
        )
        L.add(
            cylinder(0.028, 0.014, 0.004, 14),
            T(x, y - 0.055, 0.205 * g) @ RX(math.pi / 2),
            "#f0bf3a",
            12,
            pp.TRONCO,
        )
    if d.get("ombreira"):
        for s in (-1, 1):
            L.add(box(0.19, 0.045, 0.17, 0.02), T(s * 0.24 * g, 0.605, 0), d["ombreira"], 12, pp.TRONCO)
    if d.get("numero"):  # recorte do atlas: (u0, v0, u1, v1)
        L.add(_number(d["numero"]), T(0, 0.33, 0.2065 * g) @ S(0.20), "#fff8e6", 1, pp.TRONCO)
        L.add(_number(d["numero"]), T(0, 0.34, -0.2065 * g) @ RY(math.pi) @ S(0.30), "#fff8e6", 1, pp.TRONCO)
    if d.get("listra"):
        L.add(box(0.09, 0.50, 0.404 * g, 0.02, 2), T(-0.19 * g, 0.31, 0), d["listra"], 1, pp.TRONCO)
        L.add(box(0.09, 0.50, 0.404 * g, 0.02, 2), T(0.19 * g, 0.31, 0), d["listra"], 1, pp.TRONCO)
    if d.get("esteto"):
        pts = tuple(
            (
                math.sin(a) * 0.17,
                0.60 - 0.30 * (1 - math.cos(a)) * 0.6,
                0.12 + 0.12 * (1 - math.cos(a)) ** 0.6,
            )
            for a in np.linspace(-2.2, 2.2, 21)
        )
        L.add(tube(pts, 0.014, 7), S(1, 1, g), "#20262c", 0, pp.TRONCO)
        L.add(
            cylinder(0.04, 0.03, 0.008, 16),
            T(0.13, 0.19, 0.225 * g) @ RX(math.pi / 2),
            "#cfd6dd",
            12,
            pp.TRONCO,
        )
    if d.get("corrente"):
        for i in range(19):
            a = -1.45 + i * 0.161
            L.add(
                BALL_S,
                T(math.sin(a) * 0.20, 0.57 - 0.13 * math.cos(a), 0.09 + math.cos(a) * 0.128 * g) @ S(0.034),
                "#f0bf3a",
                12,
                pp.TRONCO,
            )
    if d.get("cracha"):
        L.add(box(0.12, 0.085, 0.015, 0.008, 1), T(0.15, 0.42, 0.21 * g), "#ffffff", 0, pp.TRONCO)
        L.add(box(0.12, 0.022, 0.018, 0.004, 1), T(0.15, 0.448, 0.211 * g), "#2f7fd0", 0, pp.TRONCO)
    if d.get("manta"):
        L.add(
            lathe(((0.44, -0.18), (0.42, 0.1), (0.37, 0.42), (0.27, 0.60), (0.17, 0.68)), 40),
            S(1.02 * g, 1, 0.78),
            d["manta"],
            1,
            pp.TRONCO,
        )


@lru_cache(None)
def _number(text: str):  # noqa: ANN202
    """Número bordado, em traços de caixa (altura 1)."""
    seg = {"1": "cf", "0": "abcdef", "7": "abc", "9": "abcdfg", "5": "acdfg", "8": "abcdefg"}
    pos = {
        "a": (0, 1, 0),
        "g": (0, 0, 0),
        "d": (0, -1, 0),
        "b": (1, 0.5, 1),
        "f": (-1, 0.5, 1),
        "c": (1, -0.5, 1),
        "e": (-1, -0.5, 1),
    }
    out, w = [], 0.72
    for i, ch in enumerate(text):
        ox = (i - (len(text) - 1) / 2) * w
        if ch == "1":
            out.append((box(0.17, 1.0, 0.05, 0.02, 1), T(ox + 0.04, 0, 0), np.ones(3)))
            out.append((box(0.17, 0.30, 0.05, 0.02, 1), T(ox - 0.06, 0.38, 0) @ RZ(-0.8), np.ones(3)))
            continue
        for q in seg[ch]:
            x, y, v = pos[q]
            out.append(
                (
                    box(0.16, 0.55, 0.05, 0.02, 1) if v else box(0.52, 0.16, 0.05, 0.02, 1),
                    T(ox + x * 0.18, y * 0.42, 0),
                    np.ones(3),
                )
            )
    return merge(out)


def build(d: dict, action: str = "parado", low: bool = False) -> Batch:
    """Personagem completo, no mesmo esqueleto dos bonecos 3D."""
    from app.studio_art.brick.acting import hands  # noqa: PLC0415

    kind = d["fruta"]
    f = FRUITS[kind]
    d = {
        "calca": "#30435e", "sapato": "#3a2a20", "cabelo": ("nenhum", "#000000"), "orelhas": "nenhuma", "nariz": "nenhum",
        **d, "pele": d.get("pele") or f.get("pele") or f["cor"], "pele_material": "casca" if f["mat"] == CASCA else "fruta",
        "maos": d.get("maos") or hands(action),
    }  # fmt: skip
    base = pp.build_person(d)
    L = Batch()
    arms = {pp.BE, pp.BD}
    for m, M, c, k, o in base.p:
        if o in FACE:
            continue
        if d.get("manga") == "regata" and o in arms and k == d["blusa"][1]:
            c, k = linear(d["pele"]), pp.SKINS[d["pele_material"]]
        L.p.append((m, M, c, k, o))
    _clothes(L, d)
    F = face(kind, False)
    _add_face(L, d, F)
    if d.get("chapeu"):
        _hat(L, d, F)
    for fn in d.get("extra") or ():
        fn(L)
    return L


def bones(d: dict, base: np.ndarray, pose: dict) -> np.ndarray:
    """Matrizes do esqueleto, com olhos, pálpebras e boca apoiados na superfície da fruta."""
    p = {**pp.REST, **pose}
    B = pp.pose_bones(d, np.eye(4), pose)
    F, C = face(d["fruta"]), B[pp.CABECA] @ S(d.get("cabeca", 1.0))
    B[pp.CABECA] = C
    e, re = float(np.clip(p["pisca"], 0, 1)), F.re
    lx, ly = p["olhar"]
    for s, o, i, fe, sb in ((1, pp.OE, pp.IE, pp.FE, pp.SE), (-1, pp.OD, pp.ID, pp.FD, pp.SD)):
        E = C @ T(s * F.x, F.ey, F.ez) @ RY(s * 0.10)
        B[o] = E
        B[i] = E @ RY(lx * 0.42 - s * 0.10) @ RX(-ly * 0.36)
        a = 0.66 - 1.16 * e - 1.5 * max(0.0, p["olhao"] - 1) + 0.10 * max(0, -p["sobr"])
        B[fe] = E @ RZ(s * p["brava"] * 0.75) @ RX(a)
        y = F.ey + re * (1.42 + 0.42 * p["sobr"] - 0.9 * abs(p["brava"]) * (p["brava"] > 0))
        B[sb] = (
            C
            @ T(s * F.x, y, F.head.front(F.x, min(y, F.head.h * 0.93)) + 0.020)
            @ RZ(s * (0.04 + p["brava"] * 0.95))
            @ RY(s * 0.28)
        )
    b_ = p["boca"]
    M = C @ T(0, F.my, F.mz) @ RX(-F.tilt * 0.8)
    aberta = b_ > 0.07
    off = S(1e-4)
    B[pp.BOCA] = M @ S(p["boca_l"] * (0.86 + 0.14 * b_), 0.16 + 0.95 * b_, 1) if aberta else M @ off
    B[pp.SORRISO] = (
        M @ S(1.0, max(0.25, min(1.3, abs(p["sorri"]))), 1) if not aberta and p["sorri"] > -0.05 else M @ off
    )
    B[pp.TRISTE] = M if not aberta and p["sorri"] <= -0.05 else M @ off
    return base[None] @ B
