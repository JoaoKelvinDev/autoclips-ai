"""Monta o mundo da história a partir da descrição: terreno, objetos projetados pela IA, fundo e gigante.

A área de ação fica em volta de (0, 0, 4), com a câmera olhando para -z. Atrás vêm o marco e o gigante.
"""

import math
import random

import numpy as np

from app.studio_art.brick.engine import MATERIALS, bounds
from app.studio_art.brick.mesh import (
    RX,
    RY,
    RZ,
    Batch,
    S,
    T,
    blade,
    box,
    crystal,
    frame,
    grid,
    lathe,
    linear,
    rock,
    tube,
)
from app.studio_art.brick.parts import BALL, BALL_S, Signs, add_part

MARK_Z = -25.0
MAX_TRIANGLES = 3_200_000
COLORS = ["#e2574c", "#f0a03c", "#f4cf5b", "#4fa88b", "#4a8fc7", "#d9739a", "#8fbf5a"]


def _wave(x: float, z: float) -> float:
    a = lambda k, p: math.sin(x * k + p) * math.cos(z * k * 0.9 + p * 1.7)
    return 0.5 + 0.25 * a(0.045, 1.0) + 0.16 * a(0.11, 4.0) + 0.09 * a(0.23, 2.0)


def relief(kind: str, x: float, z: float) -> float:
    """Altura do terreno; a área de ação é sempre plana."""
    r = math.hypot(x, z * 0.92)
    s = min(max((r - 34) / 75, 0), 1)
    s = s * s * (3 - 2 * s) * (1 - 0.85 * min(max((z - 10) / 60, 0), 1))
    w = _wave(x, z)
    if kind == "plano":
        return s * 1.5 * w
    if kind == "montanhas":
        return s * 62 * (0.25 + w) * (0.7 + 0.3 * abs(math.sin(x * 0.09 + z * 0.07)))
    if kind == "dunas":
        return s * 15 * (0.6 + 0.5 * math.sin(x * 0.07 + z * 0.04 + 2 * w)) + s * 3 * w
    if kind == "ilha":
        k = min(max((r - 35) / 9, 0), 1)
        return -13 * k * k * (3 - 2 * k)
    if kind == "cratera":
        return 26 * math.exp(-(((r - 82) / 20) ** 2)) * (0.6 + 0.6 * w)
    if kind == "degraus":
        return round(s * 34 * (0.35 + w) / 3.2) * 3.2
    return s * 34 * (0.45 + w)


class Design:
    """Objeto projetado pela IA, já em peças, com a caixa que ele ocupa."""

    def __init__(self, spec: dict, signs: Signs, tint: str | None = None, seed: int = 0) -> None:
        self.batch, self.lights = Batch(), []
        r = random.Random(seed)
        parts = spec["parts"]
        base = max(parts, key=lambda p: p["w"] * p["h"] * max(p["d"], 0.3))["color"]
        for p in parts:
            swap = (
                {**p, "color": tint} if tint and p["color"] == base else p
            )  # a cor principal varia de cópia para cópia
            add_part(self.batch, np.eye(4), swap, 0, r, signs, self.lights)
        C, R = bounds(self.batch)
        P = []
        for m, M, *_ in self.batch.p:
            q = m[:, :3]
            a, z = q.min(0), q.max(0)
            k = np.array([[x, y, w] for x in (a[0], z[0]) for y in (a[1], z[1]) for w in (a[2], z[2])])
            P.append(k @ M[:3, :3].T + M[:3, 3])
        P = np.concatenate(P)
        self.lo, self.hi = P.min(0), P.max(0)
        self.size = self.hi - self.lo
        self.triangles = sum(len(p[0]) for p in self.batch.p) / 3

    def fit(self, w: float, h: float, d: float) -> float:
        """Escala para caber (nunca aumenta mais de 4x nem deixa minúsculo)."""
        return min(w / max(self.size[0], 0.05), h / max(self.size[1], 0.05), d / max(self.size[2], 0.05), 4.0)

    def at(self, x: float, z: float, yaw: float, k: float, y: float = 0.0) -> np.ndarray:
        """Centro da base em (x, z); peças abaixo do chão são erguidas."""
        c = (self.lo + self.hi) / 2
        return T(x, y, z) @ RY(yaw) @ S(k) @ T(-c[0], -min(self.lo[1], 0) if self.lo[1] < -0.05 else 0, -c[2])


class World:
    def __init__(self, script: dict) -> None:
        self.script, self.w = script, script["world"]
        self.signs = Signs()
        self.batch = Batch()
        self.lights: list = []
        self.sky: list = []  # objetos que se mexem: (Design, matriz, movimento, fase)
        self.props: dict[str, tuple[Batch, float]] = {}
        self.focus: dict[str, tuple[np.ndarray, float]] = {}  # onde a câmera mira em cada objeto
        self.r = random.Random(script["seed"])
        self.triangles = 0.0
        self.closed = self.w["enclosure"] != "aberto"
        self.taken: list = []
        self._ground()
        if self.closed:
            self._enclosure()
        else:
            self._backdrop()
        self._objects()
        self._garlands()

    # ------------------------------------------------------------------- terreno
    def _ground(self) -> None:
        g, land = self.w["ground"], self.w["land"]
        kind = self.w["relief"]
        mats = {"brilho": 13}
        gm, lm = (mats.get(x["material"], MATERIALS.get(x["material"], 3)) for x in (g, land))
        if g["material"] == "agua":  # ninguém anda sobre a água: vira tábuas de píer
            gm = MATERIALS["tabuas"]
        island = kind == "ilha" and not self.closed
        n = 132
        xs, zs = np.linspace(-190, 190, n), np.linspace(-210, 110, n)
        H = (
            np.array([[relief(kind, x, z) - 0.02 for z in zs] for x in xs])
            if not self.closed
            else np.full((n, n), -0.02)
        )
        X, Z = np.meshgrid(xs, zs, indexing="ij")
        gx, gz = np.gradient(H, xs, zs)
        N = np.stack([-gx, np.ones_like(H), -gz], -1)
        N /= np.linalg.norm(N, axis=-1, keepdims=True)
        self.batch.add(
            grid(np.stack([X, H, Z], -1), N),
            np.eye(4),
            g["color"] if island else land["color"],
            (23 if gm in (3, 33, 35, 36) else gm) if island else lm,
        )
        if island:
            a = np.linspace(-400, 400, 21)
            P = np.stack(np.meshgrid(a, [0.0], a, indexing="ij"), -1)[:, 0]
            self.batch.add(grid(P, np.tile([0, 1.0, 0], (21, 21, 1))), T(0, -8.5, 0), land["color"], lm)
        a, b = np.linspace(-31, 31, 9), np.linspace(-33, 40, 9)
        P = np.stack(np.meshgrid(a, [0.0], b, indexing="ij"), -1)[:, 0]
        self.batch.add(grid(P, np.tile([0, 1.0, 0], (9, 9, 1))), T(0, 0.015, 0), g["color"], gm)

    def height(self, x: float, z: float) -> float:
        return 0.0 if self.closed else relief(self.w["relief"], x, z)

    def _enclosure(self) -> None:
        c, m = self.w["wall"]["color"], MATERIALS.get(self.w["wall"]["material"], 6)
        if self.w["enclosure"] == "sala":
            for x, z, w, d in ((0, -34, 40, 1), (-19.5, 2, 1, 76), (19.5, 2, 1, 76)):
                self.batch.add(box(w, 17, d, 0.1, 1), T(x, 8.5, z), c, m)
                self.batch.add(
                    box(w + 0.3, 0.9, d + 0.3, 0.1, 1), T(x, 0.45, z), tuple(v * 0.5 for v in linear(c)), 4
                )
            for z in range(-30, 32, 9):
                self.batch.add(box(39, 0.7, 0.8, 0.1, 1), T(0, 16.4, z), tuple(v * 0.5 for v in linear(c)), 4)
                self.batch.add(box(7, 0.12, 0.7, 0.05, 1), T(0, 15.9, z), "#fff0cf", 20)
                self.lights.append(((0, 11.0, z), (1.0, 0.82, 0.55), 24.0))
            self.batch.add(box(40, 0.5, 76, 0.1, 1), T(0, 17.2, 2), tuple(v * 0.7 for v in linear(c)), 6)
            return
        for i in range(150):  # caverna: anel de pedras, teto e estalactites
            a, y = self.r.uniform(0, 6.283), self.r.uniform(-1, 21)
            k = 27 * math.cos(math.asin(min(0.93, max(0, y) / 23)))
            s = self.r.uniform(9, 15)
            self.batch.add(
                rock(i % 5),
                T(math.cos(a) * (k + 4), y, math.sin(a) * (k + 11) - 3) @ RY(a) @ S(s, s * 0.9, s * 0.8),
                c,
                m if m != 6 else 23,
            )
        for i in range(70):
            self.batch.add(
                rock(i % 5), T(self.r.uniform(-24, 24), 22.5, self.r.uniform(-34, 34)) @ S(12, 5, 12), c, 23
            )
        cone = lathe(((0, 0), (0.12, 0.3), (0.3, 0.75), (0.5, 1.0)), 9)
        for i in range(110):
            h = self.r.uniform(1.5, 6)
            self.batch.add(
                cone,
                T(self.r.uniform(-20, 20), 20.8 - h, self.r.uniform(-30, 12)) @ S(h * 0.3, h, h * 0.3),
                c,
                23,
            )

    def _backdrop(self) -> None:
        kind, c = self.w["backdrop"]["kind"], self.w["backdrop"]["color"]
        r, L = self.r, self.batch
        if kind == "nenhum":
            return
        spots = (
            (-120, -150, 34, 88),
            (-78, -178, 26, 70),
            (118, -150, 36, 96),
            (80, -182, 24, 74),
            (-165, -90, 30, 62),
            (165, -95, 30, 66),
        )
        for i, (x, z, w, h) in enumerate(spots):
            if kind in ("montanha", "gelo", "vulcao"):
                sharp = {"montanha": 2.2, "gelo": 1.1, "vulcao": 0.7}[kind]
                prof = tuple(
                    (
                        w
                        * (1 - (0.45 if kind != "vulcao" else 0.80) * t**sharp)
                        * (1 + 0.05 * math.sin(t * 23)),
                        h * t * (0.7 if kind == "vulcao" else 1),
                    )
                    for t in np.linspace(0, 1, 26)
                )
                m = lathe((*prof, (0, prof[-1][1] * (1.04 if kind != "vulcao" else 0.9))), 60).copy()
                a = np.arctan2(m[:, 2], m[:, 0])
                f = 1 + 0.10 * np.sin(a * 5 + x) + 0.06 * np.sin(a * 13 + z) + 0.035 * np.sin(a * 29)
                m[:, 0] *= f
                m[:, 2] *= f
                L.add(m, T(x, -4, z), c, 7 if kind == "montanha" else 24 if kind == "gelo" else 27)
                if kind == "vulcao":
                    for _ in range(9):
                        L.add(
                            BALL,
                            T(x + r.uniform(-9, 9), h * 0.7 + r.uniform(0, 34), z) @ S(r.uniform(10, 22)),
                            "#5a4a48",
                            0,
                        )
            elif kind == "predios":
                for _ in range(7):
                    bw, bh, bx, bz = (
                        r.uniform(9, 17),
                        r.uniform(30, 92),
                        x + r.uniform(-34, 34),
                        z + r.uniform(-18, 22),
                    )
                    L.add(box(1, 1, 1, 0.01, 1), T(bx, bh / 2 - 3, bz) @ S(bw, bh, bw), c, 6)
                    for fy in range(3, int(bh) - 4, 5):
                        for fx in (-0.3, 0, 0.3):
                            L.add(
                                box(1, 1, 1, 0.02, 1),
                                T(bx + fx * bw, fy, bz + bw / 2 + 0.1) @ S(bw * 0.2, 2.7, 0.3),
                                "#ffffff",
                                17,
                            )
            elif kind == "cristal":
                for _ in range(6):
                    L.add(
                        crystal(6, 0.38, r.random()),
                        T(x + r.uniform(-20, 20), -4, z + r.uniform(-12, 12))
                        @ RZ(r.uniform(-0.35, 0.35))
                        @ S(r.uniform(9, 17), h * r.uniform(0.4, 1), r.uniform(9, 17)),
                        c,
                        24,
                    )
            elif kind in ("cogumelo", "arvore"):
                part = dict(
                    ry=0,
                    rx=0,
                    rz=0,
                    n=1,
                    ring=0,
                    cx=0,
                    cz=0,
                    step=(0, 0, 0),
                    mirror=False,
                    text="",
                    x=0,
                    y=0,
                    z=0,
                )
                add_part(
                    L,
                    T(x, -3, z),
                    {
                        **part,
                        "shape": "tronco",
                        "material": "madeira",
                        "color": "#e9d9bd" if kind == "cogumelo" else "#5f4128",
                        "w": w * 0.45,
                        "h": h * 0.8,
                        "d": w * 0.45,
                    },
                    0,
                    r,
                )
                top = (
                    {"shape": "chapeu_cogumelo", "material": "brilho"}
                    if kind == "cogumelo"
                    else {"shape": "folhagem", "material": "folha"}
                )
                add_part(
                    L,
                    T(x, h * 0.62, z),
                    {**part, **top, "color": c, "w": w * 2.1, "h": h * 0.45, "d": w * 2.1},
                    0,
                    r,
                )
            elif kind == "torre":
                for q in range(3):
                    tx, tz, th = x + (q - 1) * w * 0.6, z + r.uniform(-8, 8), h * r.uniform(0.6, 1)
                    L.add(
                        lathe(((0, 0), (0.5, 0), (0.46, 0.86), (0.6, 0.88), (0.6, 1.0), (0, 1.0)), 22),
                        T(tx, -4, tz) @ S(15, th, 15),
                        c,
                        28,
                    )
                    L.add(
                        lathe(((0, 0), (0.62, 0), (0, 1.0)), 22),
                        T(tx, th - 4, tz) @ S(16, th * 0.4, 16),
                        "#8c2f3a",
                        5,
                    )
        if kind == "planeta":
            for x, y, z, s, k in ((-75, 92, -190, 54, 23), (92, 128, -210, 26, 24), (60, 60, -240, 11, 23)):
                L.add(BALL, T(x, y, z) @ S(s), c if s > 30 else COLORS[int(s) % 7], k)
            L.add(
                tube(
                    tuple((math.cos(a) * 47, 0, math.sin(a) * 47) for a in np.linspace(0, 6.284, 64)), 4.5, 8
                ),
                T(-75, 92, -190) @ RZ(0.35) @ RX(0.25) @ S(1, 0.12, 1),
                "#e8cfa0",
                23,
            )

    # -------------------------------------------------------------------- objetos
    def _designs(self, o: dict) -> list[Design]:
        tints = o["palette"][:5] or [None]
        return [Design(o, self.signs, t, i) for i, t in enumerate(tints)]

    def _put(self, d: Design, M: np.ndarray) -> bool:
        if self.triangles + d.triangles > MAX_TRIANGLES:
            return False
        self.triangles += d.triangles
        self.batch.join(d.batch, M)
        k = np.linalg.norm(M[:3, 0])
        for p, c, f in d.lights:
            if len(self.lights) < 260:
                self.lights.append((tuple((M @ np.array([*p, 1.0]))[:3]), c, min(14.0, f * max(1.0, k))))
        return True

    def _aim(self, o: dict, d: Design, M: np.ndarray) -> None:
        if o["id"] not in self.focus:
            c = (d.lo + d.hi) / 2
            self.focus[o["id"]] = (
                (M @ np.array([*c, 1.0]))[:3],
                float(max(d.size[1], d.size[0] * 1.45) * np.linalg.norm(M[:3, 0])),
            )

    def _objects(self) -> None:
        r = self.r
        by: dict[str, list] = {}
        for o in self.script["objects"]:
            by.setdefault(o["place"], []).append((o, self._designs(o)))
        for o, ds in by.get("mao", []):
            d = ds[0]
            k = min(0.62 / max(d.size), 1.6)
            c = (d.lo + d.hi) / 2
            b = Batch().join(d.batch, S(k) @ T(-c[0], -c[1], -c[2]))
            self.props[o["id"]] = b
        for o, ds in by.get("marco", [])[:1]:
            d = ds[0]
            k = d.fit(17, 17 if not self.closed else 13, 13)
            M = d.at(0, MARK_Z - d.size[2] * k / 2 + 2, 0, k)
            self._put(d, M)
            self._aim(o, d, M)
            self.taken.append((0, MARK_Z - 3, d.size[0] * k / 2 + 1.5))
        self._rows(by.get("lados", []), by.get("fundo", []))
        # em volta da área central
        ring = [(x * s, z) for z in (-15, -8, -1, 6, 13, 20) for x in (10.4,) for s in (-1, 1)]
        r.shuffle(ring)
        ring.sort(key=lambda p: p[1] > 9)  # primeiro os que aparecem
        i = 0
        for o, ds in by.get("praca", []):
            for q in range(min(o["count"], 8)):
                if i >= len(ring):
                    break
                x, z = ring[i]
                i += 1
                d = ds[q % len(ds)]
                k = d.fit(5.2, 8.5, 5.2) if max(d.size[0], d.size[2]) > 5.2 or d.size[1] > 8.5 else 1.0
                M = d.at(
                    x + math.copysign(r.uniform(0, 1.1), x),
                    z + r.uniform(-1, 1),
                    -math.copysign(math.pi / 2 - 0.5, x),
                    k,
                )
                self._put(d, M)
                self._aim(o, d, M)
        # perto dos personagens
        for q, (o, ds) in enumerate(by.get("palco", [])[:4]):
            d = ds[0]
            k = d.fit(3.6, 3.4, 2.6) if d.size[0] > 3.6 or d.size[1] > 3.4 or d.size[2] > 2.6 else 1.0
            half = d.size[0] * k / 2
            x, z = ((-1.75 - half, 2.7), (1.75 + half, 2.6), (-2.6 - half, 0.2), (2.6 + half, 0.1))[q]
            M = d.at(x, z, -math.copysign(0.32, x), k)
            self._put(d, M)
            self._aim(o, d, M)
        if self.closed:
            return
        self._scatter(by.get("espalhado", []))
        for o, ds in by.get("horizonte", []):
            for q in range(min(o["count"], 6)):
                x, z = ((-96, -140), (100, -138), (-60, -170), (64, -172), (-140, -80), (142, -84))[q]
                d = ds[q % len(ds)]
                k = r.uniform(42, 74) / max(d.size[1], d.size[0] * 0.8, 0.5)
                self._put(d, d.at(x, z, math.atan2(-x, -z + 10) * 0.6, k, self.height(x, z) - 1.5))
        for o, ds in by.get("ceu", []):
            for q in range(min(o["count"], 14)):
                a = r.choice((-1, 1)) * r.uniform(
                    0.42 if self.script["giant"] else 0.05, 1.1
                )  # não tapa o rosto do gigante
                R = r.uniform(24, 62)
                d = ds[q % len(ds)]
                k = min(1.0, 9 / max(d.size)) * r.uniform(0.8, 1.5) * (1 + R / 60)
                M = d.at(math.sin(a) * R, -math.cos(a) * R + 6, r.uniform(-0.6, 0.6), k, r.uniform(11, 32))
                self.triangles += d.triangles
                self.sky.append((d, M, o["moves"] if o["moves"] != "parado" else "flutua", r.uniform(0, 6)))

    def _rows(self, sides: list, back: list) -> None:
        r = self.r
        limit = 8.5 if not self.closed else 6.0
        deck = [(o, d) for o, ds in sides for d in ds]
        for s in (-1, 1):
            z, i = -21.0, (0 if s < 0 else len(deck) // 2)
            while deck and z < 25:
                o, d = deck[i % len(deck)]
                i += 1
                k = (
                    d.fit(limit, 12.5, 7.5)
                    if d.size[0] > limit or d.size[1] > 12.5 or d.size[2] > 7.5
                    else max(1.0, min(3.4 / d.size[0], 5 / d.size[1], 3.0))
                )
                w = d.size[0] * k
                M = d.at(
                    s * ((13.7 if not self.closed else 12.5) + d.size[2] * k / 2),
                    z + w / 2,
                    -s * math.pi / 2,
                    k * r.uniform(0.96, 1.03),
                )
                self._put(d, M)
                self._aim(o, d, M)
                z += w + r.uniform(0.25, 1.1)
        deck = [(o, d) for o, ds in (back or sides) for d in ds]
        for s in (-1, 1):
            x, i = (self.taken[0][2] if self.taken else 1.0) + 0.5, r.randrange(9)
            while deck and x < 31:
                o, d = deck[i % len(deck)]
                i += 1
                k = (
                    d.fit(limit, 12, 7)
                    if d.size[0] > limit or d.size[1] > 12 or d.size[2] > 7
                    else max(1.0, min(3.4 / d.size[0], 5 / d.size[1], 3.0))
                )
                w = d.size[0] * k
                M = d.at(s * (x + w / 2), -29.5, 0, k)
                self._put(d, M)
                self._aim(o, d, M)
                x += w + 0.5

    def _scatter(self, items: list) -> None:
        r = self.r
        deck = [(o, d) for o, ds in items for d in ds for _ in range(max(1, o["count"] // (8 * len(ds))))]
        if not deck:
            return
        total = min(420, sum(o["count"] for o, _ in items) * 2)
        giant = bool(self.script["giant"])
        floating = self.w["relief"] == "ilha"
        for _ in range(total):
            a, R = r.uniform(-0.35, 3.5) + math.pi, r.uniform(37, 104)
            x, z = math.cos(a) * R, math.sin(a) * R * 0.9
            if giant and abs(x) < 21 and z < -36:
                continue
            o, d = r.choice(deck)
            k = (d.fit(9, 11, 9) if max(d.size) > 9 else max(1.0, 2.4 / max(d.size))) * r.uniform(0.8, 1.35)
            if self.triangles > MAX_TRIANGLES * 0.85:
                break
            y = -8.6 if floating else self.height(x, z) - 0.35
            self._put(d, d.at(x, z, math.atan2(-x, -z) + r.uniform(-0.4, 0.4), k, y))

    def _garlands(self) -> None:
        kind, r, L = self.w["garlands"], self.r, self.batch
        if kind == "nenhum":
            return
        flag = np.array(
            [[-0.17, 0, 0], [0.17, 0, 0], [0.17, -0.46, 0], [0, -0.33, 0], [-0.17, -0.46, 0]], float
        )
        flag = np.concatenate([flag, np.tile([0, 0, 1.0], (5, 1)), np.ones((5, 3))], 1)[
            [0, 3, 1, 1, 3, 2, 0, 4, 3]
        ].astype("f4")
        leaf = blade(0.42, 0.22, 0.08, 4, 3)
        X = 13.4 if not self.closed else 12
        for i, z in enumerate((-16, -11.5, -7, -2.5, 2, 6.5, 11, 15.5)):
            a, b = (
                np.array([-X, 6.5 + 0.4 * (i % 2), z]),
                np.array([X, 6.7 - 0.5 * (i % 3), z + (1.5 if i % 2 else -1.5)]),
            )
            sag = 1.5 if kind != "cipos" else 2.0
            q = lambda t, a=a, b=b, sag=sag: a + (b - a) * t - np.array([0, sag * 4 * t * (1 - t), 0])
            thick = {"cipos": 0.07, "cabos": 0.055, "teias": 0.012}.get(kind, 0.016)
            L.add(
                tube(tuple(tuple(q(t)) for t in np.linspace(0, 1, 18)), thick, 5),
                np.eye(4),
                {"cipos": "#4d6a2a", "teias": "#dfe3ea"}.get(kind, "#20242a"),
                8 if kind == "cipos" else 0,
            )
            flags = kind == "bandeirinhas" or (kind == "luzes_e_bandeirinhas" and i % 2 == 0)
            lights = kind == "luzes" or (kind == "luzes_e_bandeirinhas" and i % 2)
            n = int(27 / (0.55 if flags else 0.85))
            for j in range(1, n):
                p = q(j / n)
                if flags:
                    L.add(
                        flag,
                        T(*p) @ RZ(r.uniform(-0.1, 0.1)) @ RX(r.uniform(-0.3, 0.3)),
                        r.choice(
                            ["#ff4d5e", "#ffc93d", "#2fa8e0", "#45c06b", "#ff7ac0", "#ff8a2b", "#fbf3df"]
                        ),
                        21,
                    )
                elif lights:
                    L.add(BALL_S, T(*p) @ T(0, -0.13, 0) @ S(0.13, 0.17, 0.13), "#ffe2a0", 20)
                elif kind == "cipos":
                    for _ in range(3):
                        L.add(
                            leaf,
                            T(*p)
                            @ frame((0, 0, 0), (r.uniform(-1, 1), -1.2, r.uniform(-1, 1)), (0, 0.2, 1))
                            @ S(r.uniform(0.8, 1.6)),
                            tuple(v * r.uniform(0.7, 1.5) for v in linear("#4f8f35")),
                            8,
                        )
            if lights:
                self.lights.append((tuple(q(0.5) - np.array([0, 0.5, 0])), (1.0, 0.55, 0.22), 6.0))


# ----------------------------------------------------------------------------- gigante
GBONES = ("corpo", "cabeca", "boca", "braco_e", "braco_d", "cauda")
GB = {b: i for i, b in enumerate(GBONES)}
GLASS = 60.0  # distância do gigante atrás do marco


class Giant:
    """Gigante projetado em medidas de 0 a 10; o motor amplia, cobre de penas/escamas e anima."""

    def __init__(self, spec: dict, world: World) -> None:
        self.spec, self.batch = spec, Batch()
        self.eyes = spec["eyes"]
        r = random.Random(3)
        round_ = ("esfera", "capsula", "domo", "nuvem", "pedra")
        self.blobs = []
        for p in spec["parts"]:
            for s in (1, -1) if p["mirror"] else (1,):
                if p["shape"] in round_ and not p["ring"] and p["n"] == 1:
                    self.blobs.append(
                        (
                            GB[p["bone"]],
                            np.array([s * p["x"], p["y"] + p["h"] / 2, p["z"]]),
                            np.array([p["w"], p["h"], p["d"]]) / 2,
                            p,
                        )
                    )
        kind, colors = spec["cover"]["kind"], spec["cover"]["colors"]
        pivots = self._pivots()
        for p in spec["parts"]:
            b = GB[p["bone"]]
            q = {**p, "material": "pele" if p["material"] == "pele" else p["material"]}
            add_part(self.batch, T(*(-pivots[b])), q, b, r, world.signs, None)
        if kind != "nenhuma" and self.blobs:
            chosen = [i for i, x in enumerate(self.blobs) if x[3]["cover"]] or [
                max(range(len(self.blobs)), key=lambda i: self.blobs[i][2].prod())
            ]
            top = max(self.blobs[i][1][1] + self.blobs[i][2][1] for i in chosen)
            low = min(self.blobs[i][1][1] - self.blobs[i][2][1] for i in chosen)
            for i in chosen:
                self._cover(i, kind, colors, low, top, pivots, r)
        self._eyes(r)
        P = np.concatenate(
            [
                m[:, :3][::7] @ M[:3, :3].T + M[:3, 3] + pivots[o if o < len(GBONES) else 1]
                for m, M, _c, _k, o in self.batch.p
                if o < len(GBONES)
            ]
        )
        self.lo, self.hi = P.min(0), P.max(0)
        tall = max(self.hi[1] - self.lo[1], (self.hi[0] - self.lo[0]) * 0.62, 1)
        size, place = spec["size"], spec["place"]
        if world.closed:
            size = min(size, 15)
        k = size / tall
        depth = (self.hi[2] - self.lo[2]) / 2 * k
        z, y = (
            -46 - depth * 0.8,
            min(world.height(x, -46 - depth * q) for x in (-12, 0, 12) for q in (0.2, 1, 1.8)) - 0.5,
        )
        if world.closed:
            z, y = -17 - depth * 0.5, 0
        elif place == "horizonte":
            z, k = -120, k * 1.75
        elif place == "ceu":
            z, y = -52, 24
        elif place == "enterrado":
            y -= size * 0.32
        self.k = k
        y -= self.lo[1] * k
        c = (self.lo + self.hi) / 2
        self.base = T(-c[0] * k * 0.5, y, z) @ RY(math.radians(spec["turn"])) @ S(k)
        self.pivots = pivots
        head = [b for b in self.blobs if b[0] == GB["cabeca"]] or self.blobs[-1:]
        if self.eyes:
            e = np.mean([[q["x"], q["y"], q["z"]] for q in self.eyes], axis=0)
        else:
            e = head[0][1] + [0, 0, head[0][2][2]] if head else np.array([0, self.hi[1] * 0.8, self.hi[2]])
        self.face = e
        self.head_size = float(max((2 * h[2].max() for h in head), default=3)) * k

    def _pivots(self) -> np.ndarray:
        out = np.zeros((len(GBONES), 3))
        out[GB["cabeca"]] = self.spec["neck"]
        for name in ("boca", "braco_e", "braco_d", "cauda"):
            ps = [p for p in self.spec["parts"] if p["bone"] == name]
            if not ps:
                continue
            c = np.mean([[p["x"], p["y"] + p["h"] / 2, p["z"]] for p in ps], axis=0)
            if name == "boca" and self.spec["grows"]:  # abre a partir do sorriso
                c[1] = max(p["y"] + p["h"] for p in ps)
            elif name == "boca":  # dobradiça atrás
                c[2] = min(p["z"] - p["d"] / 2 for p in ps)
            elif name.startswith("braco"):  # ombro
                c[1] = max(p["y"] + p["h"] for p in ps) - 0.2
                c[0] *= 0.75
            else:
                c[2] = max(p["z"] + p["d"] / 2 for p in ps)
            out[GB[name]] = c
        return out

    def _inside(self, p: np.ndarray, skip: int) -> bool:
        return any(
            i != skip and (((p - c) / (r * 0.97)) ** 2).sum() < 1
            for i, (_b, c, r, _p) in enumerate(self.blobs)
        )

    def _cover(
        self, i: int, kind: str, colors: list, low: float, top: float, pivots: np.ndarray, r: random.Random
    ) -> None:
        bone, C, R, part = self.blobs[i]
        E, core = R, np.zeros(3)
        if part["shape"] == "capsula":  # caixa de cantos bem redondos: faces retas entre as pontas
            E = np.full(3, R.min())
            core = R - E
        big = float(R.mean())
        unit = (
            {
                "penas": 0.34,
                "folhas": 0.30,
                "pelos": 0.34,
                "escamas": 0.20,
                "telhas": 0.26,
                "cristais": 0.30,
                "espinhos": 0.42,
            }[kind]
            * (1.4 + big * 0.75)
            * 0.62
        )
        leaf = {
            "penas": blade(1.0, 0.5, 0.10, 6, 5, 0.7),
            "folhas": blade(1.0, 0.52, 0.14, 5, 3),
            "pelos": blade(1.0, 0.20, 0.16, 5, 3, 0.5),
            "escamas": blade(1.0, 0.92, 0.10, 5, 5, 0.55),
            "telhas": blade(1.0, 0.95, 0.04, 4, 3, 0.4),
            "cristais": crystal(6, 0.45),
            "espinhos": lathe(((0, 0), (0.13, 0.02), (0.09, 0.4), (0, 1.0)), 7),
        }[kind]
        mat = {
            "penas": 10,
            "folhas": 8,
            "pelos": 26,
            "escamas": 13,
            "telhas": 23,
            "cristais": 24,
            "espinhos": 0,
        }[kind]
        lift = {"penas": 0.22, "folhas": 0.45, "pelos": 0.42, "escamas": 0.16, "telhas": 0.12}.get(kind, 0)
        gap = (
            unit
            * {
                "penas": 0.42,
                "folhas": 0.55,
                "pelos": 0.34,
                "escamas": 0.52,
                "telhas": 0.62,
                "cristais": 0.9,
                "espinhos": 0.8,
            }[kind]
        )
        rows = max(5, min(30, int(math.pi * big / gap)))
        eyes = [np.array([e["x"], e["y"], e["z"]]) for e in self.eyes]
        for a in range(rows):
            th = 0.10 + (math.pi - 0.25) * a / (rows - 1)
            n = max(4, min(64, int(2 * math.pi * big * math.sin(th) / gap)))
            for j in range(n):
                f = (j + 0.5 * (a % 2) + r.uniform(-0.14, 0.14)) / n * 2 * math.pi
                v = np.array([math.sin(th) * math.sin(f), math.cos(th), math.sin(th) * math.cos(f)])
                p = C + v * E * 0.985
                p += core * np.clip(v * 2.2, -1.0, 1.0)
                if self._inside(p, i) or any(
                    np.linalg.norm(p - e) < q["size"] * 0.78 for e, q in zip(eyes, self.eyes, strict=True)
                ):
                    continue
                nn = v / E
                nn = np.where((core > 0) & (np.abs(v) < 0.45), 0.0, nn)
                nn /= np.linalg.norm(nn)
                down = np.array([0, -1.0, 0]) if abs(nn[1]) < 0.97 else np.array([0, -0.2, 1.0])
                down = down - nn * (down @ nn)
                down /= np.linalg.norm(down) + 1e-9
                t = (top - p[1]) / max(top - low, 0.1) + r.uniform(-0.07, 0.07)
                c = linear(colors[min(len(colors) - 1, max(0, int(t * len(colors))))])
                g = r.uniform(0.72, 1.28)
                if kind in ("cristais", "espinhos"):
                    if r.random() < 0.35:
                        continue
                    M = frame(
                        p - nn * unit * 0.1, nn + 0.25 * np.array([r.gauss(0, 1) for _ in range(3)]), down
                    )
                else:
                    M = frame(p, down + nn * lift + np.cross(nn, down) * r.uniform(-0.16, 0.16), nn)
                s = unit * r.uniform(0.85, 1.2)
                self.batch.add(
                    leaf,
                    T(*(-pivots[bone])) @ M @ (S(s * 0.42, s, s * 0.42) if kind == "cristais" else S(s)),
                    tuple(q * g for q in c),
                    mat,
                    bone,
                )

    def _eyes(self, r: random.Random) -> None:
        for i, e in enumerate(self.eyes):
            s, o = e["size"], len(GBONES) + 2 * i
            M = T(*(np.array([e["x"], e["y"], e["z"]]) - self.spec["neck"]))
            b = GB["cabeca"]
            self.batch.add(BALL, M @ S(1.16 * s, 1.2 * s, 0.5 * s), "#2a0f0a", 0, b)
            self.batch.add(BALL, M @ T(0, 0, 0.06 * s) @ S(1.02 * s, 1.07 * s, 0.54 * s), "#fff4dc", 13, b)
            self.batch.add(BALL, S(0.72 * s, 0.75 * s, 0.18 * s), "#2a1008", 13, o + 1)
            self.batch.add(BALL, T(0, 0, 0.03 * s) @ S(0.65 * s, 0.68 * s, 0.18 * s), e["iris"], 22, o + 1)
            self.batch.add(
                BALL,
                T(0, 0, 0.085 * s)
                @ S((0.13 if e["slit"] else 0.29) * s, (0.52 if e["slit"] else 0.36) * s, 0.14 * s),
                "#060303",
                13,
                o + 1,
            )
            self.batch.add(
                BALL_S, T(0.14 * s, 0.17 * s, 0.15 * s) @ S(0.14 * s, 0.15 * s, 0.05 * s), "#ffffff", 9, o + 1
            )
            self.batch.add(
                BALL_S,
                T(-0.12 * s, -0.15 * s, 0.15 * s) @ S(0.07 * s, 0.07 * s, 0.05 * s),
                "#ffffff",
                9,
                o + 1,
            )
            self.batch.add(BALL, T(0, -0.62 * s, -0.03 * s) @ S(1.24 * s, 1.32 * s, 0.80 * s), e["lid"], 2, o)
            dark = tuple(v * 0.5 for v in linear(e["lid"]))
            for k in range(3):
                self.batch.add(
                    tube(
                        tuple(
                            (
                                math.sin(a) * (0.46 - 0.03 * abs(k - 1)) * s,
                                (-0.37 - 0.23 * k - 0.07 * math.cos(a)) * s,
                                (0.375 * math.cos(a) - 0.02) * s,
                            )
                            for a in np.linspace(-1.25, 1.25, 12)
                        ),
                        0.02 * s,
                        5,
                    ),
                    np.eye(4),
                    dark,
                    2,
                    o,
                )
            for k in range(11):
                a = (k - 5) / 5
                self.batch.add(
                    tube(
                        tuple(
                            (
                                a * (0.46 + 0.15 * t) * s,
                                (-1.20 - 0.2 * t + 0.08 * t * t + 0.08 * a * a) * s,
                                (0.15 - 0.12 * a * a + 0.34 * t) * s,
                            )
                            for t in np.linspace(0, 1, 6)
                        ),
                        0.024 * s,
                        5,
                        0.2,
                    ),
                    np.eye(4),
                    "#140a08",
                    11,
                    o,
                )

    def matrix(self, state: str, t: float, dur: float) -> np.ndarray:
        if state == "some":
            return T(0, -500, 0) @ self.base
        M = self.base
        if state == "ergue":
            u = min(1.0, t / max(0.6, dur * 0.8))
            M = T(0, -(1 - u * u * (3 - 2 * u)) * (self.hi[1] - self.lo[1]) * self.k * 0.55, 0) @ M
        if state in ("treme", "ergue", "ruge"):
            M = T(0.10 * math.sin(t * 47), 0.07 * math.sin(t * 61), 0) @ M
        if self.spec["place"] == "ceu":
            M = T(1.2 * math.sin(t * 0.7), 1.5 * math.sin(t * 1.1), 0) @ M
        return M

    def bones(self, state: str, t: float, dur: float, clock: float) -> np.ndarray:
        """Matrizes do mundo no tempo ``t`` do plano (``clock`` = tempo do vídeo, para respirar sem pulos)."""
        n = len(GBONES)
        B = np.tile(np.eye(4), (n + 2 * max(1, len(self.eyes)), 1, 1))
        G = self.matrix(state, t, dur)
        a = math.sin(clock * 1.9)
        wake = 0.42 * dur
        opened = {
            "dorme": 0.0,
            "triste": 0.42,
            "pisca": 1.0 if abs(t - dur * 0.5) > 0.12 else abs(t - dur * 0.5) / 0.12,
        }.get(state, 1.0)
        if state == "acorda":
            opened = min(max((t - wake) / 0.12, 0.0), 1.0)
        nod, turn, jaw, arm = -0.02 * a, 0.03 * math.sin(clock * 0.7), 0.03 + 0.02 * a, 0.04 * a
        look = (0.25 * math.sin(clock * 0.9), -0.25)
        if state == "dorme":
            nod, turn = 0.16 + 0.03 * a, 0.05
        elif state == "acorda":
            nod = 0.16 * (1 - opened)
            look = (0.0, -0.2 if t < wake + 0.5 else -0.9)
        elif state == "olha_baixo":
            u = min(1.0, t / 0.7)
            nod, look = 0.30 * u * u * (3 - 2 * u), (-0.2, -0.85)
        elif state == "ruge":
            u = min(1.0, max(0.0, (t - 0.12) / 0.2))
            jaw, nod, arm = 0.62 * u + 0.03 * math.sin(t * 40) * u, -0.20 * u, 0.9 * u
        elif state == "fala":
            jaw = 0.08 + 0.22 * abs(math.sin(t * 8))
        elif state == "ergue":
            arm, nod = 0.5, -0.12
        elif state == "triste":
            nod = 0.20
        C = S(1 + 0.010 * a, 1 + 0.018 * a, 1 + 0.013 * a)
        pv = self.pivots
        at = lambda b: T(*pv[GB[b]])
        B[0] = G @ C
        H = G @ T(0, 0.05 * a, 0) @ at("cabeca") @ RY(turn) @ RX(nod)
        B[1] = H
        B[2] = H
        if self.spec["grows"]:
            q = min(1.0, max(0.02, (jaw - 0.06) / 0.34))
            B[2] = H @ T(*(pv[2] - pv[1])) @ S(0.5 + 0.5 * q, q, 0.2 + 0.8 * q)
        elif any(p["bone"] == "boca" for p in self.spec["parts"]):
            B[2] = H @ T(*(pv[2] - pv[1])) @ RX(jaw)
        B[3] = G @ C @ at("braco_e") @ RZ(arm) @ RX(-arm * 0.8)
        B[4] = G @ C @ at("braco_d") @ RZ(-arm) @ RX(-arm * 0.8)
        B[5] = G @ C @ at("cauda") @ RY(0.22 * math.sin(clock * 1.3)) @ RX(0.06 * a)
        for i, e in enumerate(self.eyes):
            s = e["size"]
            p = np.array([e["x"], e["y"], e["z"]]) - pv[1]
            B[n + 2 * i] = (
                H
                @ T(p[0], p[1] + 0.64 * s, p[2] + 0.10 * s)
                @ RX(-0.5 * opened)
                @ S(1 - 0.1 * opened, max(1 - 0.78 * opened, 0.22), 1 - 0.12 * opened)
            )
            B[n + 2 * i + 1] = (
                H
                @ T(p[0] + look[0] * 0.10 * s, p[1] + look[1] * 0.10 * s, p[2] + 0.235 * s)
                @ S(1.0 if opened > 0.12 else 1e-4)
            )
        return B

    def head(self) -> tuple[np.ndarray, np.ndarray, float]:
        """Centro do rosto, direção para onde olha e tamanho (para a câmera)."""
        p = (self.base @ np.array([*self.face, 1.0]))[:3]
        d = (self.base @ np.array([0, 0, 1.0, 0]))[:3]
        return p, d / np.linalg.norm(d), self.head_size
