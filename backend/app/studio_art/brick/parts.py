"""Peças que a IA combina para projetar objetos, acessórios e gigantes.

Cada peça: forma, material, cor, centro (x, z), altura da base (y), tamanho (w, h, d), giros em graus e repetição.
As formas simples cobrem qualquer coisa; as compostas (janela, porta, telhado, folhagem...) já trazem acabamento.
"""

import math
import random

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from app.core.config import BACKEND_DIR
from app.studio_art.brick.engine import MATERIALS
from app.studio_art.brick.mesh import (
    HEART,
    RX,
    RY,
    RZ,
    STAR,
    Batch,
    S,
    T,
    ball,
    blade,
    box,
    crystal,
    cylinder,
    extrude,
    frame,
    lathe,
    linear,
    merge,
    panel,
    rock,
    tube,
)

FONTS = BACKEND_DIR / "assets" / "fonts"
BALL, BALL_S = ball(6), ball(3)
SHAPES = {
    "caixa": "caixa de cantos arredondados",
    "esfera": "bola ou elipsoide",
    "cilindro": "cilindro em pé",
    "cone": "cone",
    "domo": "meia esfera (cúpula, casco, iglu)",
    "piramide": "pirâmide de 4 lados",
    "capsula": "cilindro de pontas redondas",
    "anel": "argola deitada",
    "arco": "arco em pé (portal, alça, arco-íris)",
    "prisma": "telhado liso de duas águas",
    "estrela": "estrela chata",
    "coracao": "coração chato",
    "cristal": "cristal pontudo",
    "pedra": "pedra irregular",
    "nuvem": "nuvem fofa",
    "tronco": "tronco curvo que afina",
    "engrenagem": "engrenagem em pé",
    "roda": "roda em pé",
    "mola": "espiral em pé",
    "chama": "fogo com luz",
    "telhado": "telhado de telhas de barro",
    "janela": "janela com moldura (acende à noite)",
    "porta": "porta com moldura e maçaneta",
    "toldo": "toldo listrado",
    "placa": "placa com letreiro (use text)",
    "escada": "degraus",
    "folhagem": "copa de árvore ou arbusto",
    "tufo": "capim, alga ou trigo",
    "copa_palmeira": "copa de coqueiro",
    "chapeu_cogumelo": "chapéu de cogumelo com pintas",
    "corda": "corda pendurada",
    "cerca": "cerca de madeira",
    "tentaculo": "tentáculo ou cipó curvo",
}
PART_MATERIALS = {
    k: v
    for k, v in MATERIALS.items()
    if k
    not in (
        "placa",
        "lampada",
        "iris",
        "pele",
        "montanha",
        "calcada",
        "chapa",
        "lua",
        "tabuas",
        "asfalto",
        "fruta",
        "casca",
        "grama",
    )
}
LIGHTS = ("luz", "lava")


def outline_roof(w, d, h, n=0, light=False):
    """Telhado de duas águas com telhas de barro (malha única)."""
    ps = []
    L = math.hypot(d / 2 + 0.35, h)
    a = math.atan2(h, d / 2 + 0.35)
    nc, nl = max(4, int((w + 0.5) / 0.34)), 1 if light else max(3, int(L / 0.62))
    c = random.Random(n)
    tile = lathe(((0.165, 0), (0.20, 0.72)), 5 if light else 8)
    for s in (0, 1):
        A = RY(math.pi * s) @ T(0, h, 0) @ RX(a)
        ps.append((box(w + 0.55, 0.10, L, 0.03, 1), A @ T(0, -0.06, L / 2), np.array([0.45, 0.4, 0.4])))
        for i in range(nc):
            for j in range(nl):
                k = c.uniform(0.65, 1.25)
                M = (
                    A
                    @ T((i - (nc - 1) / 2) * (w + 0.4) / nc, 0.02 + 0.012 * (j % 2), L * j / nl)
                    @ RX(math.pi / 2 + 0.05)
                    @ S(1, L / nl / 0.62, 0.75)
                )
                ps.append((tile, M, np.array([k, k * c.uniform(0.85, 1.05), k])))
    ps.append(
        (
            lathe(((0.2, 0), (0.2, 1.0)), 8),
            T(-(w + 0.6) / 2, h + 0.06, 0) @ RZ(-math.pi / 2) @ S(1, w + 0.6, 1),
            np.array([0.9, 0.85, 0.85]),
        )
    )
    return merge(ps)


_roofs: dict = {}


def roof(w, d, h, seed=0, light=False):
    key = (round(w * 2) / 2, round(d * 2) / 2, round(h * 2) / 2 or 0.5, seed % 3, light)
    if key not in _roofs:
        _roofs[key] = outline_roof(*key)
    return _roofs[key], S(w / key[0], h / key[2], d / key[1])


class Signs:
    """Atlas com os letreiros da história (até 16)."""

    def __init__(self) -> None:
        self.image = Image.new("RGB", (2048, 1280), "#2f5d4d")
        self.used: dict = {}

    def cell(self, text: str, color: str) -> tuple[float, float, float, float]:
        text = " ".join(str(text or "").split())[:46] or "?"
        key = (text, color)
        if key not in self.used:
            n = len(self.used) % 16
            x, y = n % 4 * 512, n // 4 * 320
            self._draw(text, color, x, y)
            self.used[key] = (x / 2048, y / 1280, (x + 512) / 2048, (y + 320) / 1280)
        return self.used[key]

    def _draw(self, text: str, color: str, x: int, y: int) -> None:
        im = Image.new("RGB", (512, 320), color)
        d = ImageDraw.Draw(im)
        dark = sum(v * k for v, k in zip(linear(color), (0.3, 0.6, 0.1), strict=True)) < 0.25
        ink, edge = ("#fff3cf", "#101418") if dark else ("#3a1710", "#fff6e0")
        d.rounded_rectangle((10, 10, 501, 309), 18, outline=ink, width=7)
        words, best = text.upper().split(), None
        for size in range(150, 26, -4):
            font = ImageFont.truetype(str(FONTS / "LuckiestGuy-Regular.ttf"), size)
            lines, cur = [], ""
            for w in words:
                trial = f"{cur} {w}".strip()
                if d.textlength(trial, font=font) <= 440 or not cur:
                    cur = trial
                else:
                    lines.append(cur)
                    cur = w
            lines.append(cur)
            if max(d.textlength(q, font=font) for q in lines) <= 450 and len(lines) * size * 1.02 <= 262:
                best = font, lines, size
                break
        font, lines, size = best or (font, lines, size)
        for i, q in enumerate(lines):
            d.text(
                (256, 166 + (i - (len(lines) - 1) / 2) * size * 1.02),
                q,
                font=font,
                fill=ink,
                anchor="mm",
                stroke_width=3,
                stroke_fill=edge if dark else None,
            )
        self.image.paste(im, (x, y))


def _foliage(L, M, w, h, d, c, mat, bone, r):
    leaf = blade(0.36, 0.24, 0.10, 4, 3)
    big = max(w, h, d)
    L.add(BALL_S, M @ T(0, h / 2, 0) @ S(w * 0.84, h * 0.84, d * 0.84), tuple(v * 0.45 for v in c), mat, bone)
    n = int(min(260, 60 + 26 * (w * h + w * d + h * d) / 3))
    size = min(2.2, max(0.35, big * 0.42)) * (1.25 if n >= 260 else 1)
    for i in range(n):
        y = 1 - 2 * (i + 0.5) / n
        a = i * 2.39996
        q = math.sqrt(1 - y * y)
        v = np.array([math.cos(a) * q, y, math.sin(a) * q])
        up = np.array([r.gauss(0, 1), r.gauss(-0.4, 0.6), r.gauss(0, 1)])
        up = up - v * (up @ v) * 0.75 + v * 0.35
        p = np.array([0, h / 2, 0]) + v * np.array([w, h, d]) * r.uniform(0.40, 0.47)
        L.add(leaf, M @ frame(p, up, v) @ S(size), tuple(k * r.uniform(0.75, 1.5) for k in c), mat, bone)


def _palm(L, M, w, h, c, mat, bone, r):
    f = blade(0.95, 0.13, 0.10, 4, 3)
    R = w / 2
    for i in range(9):
        A = M @ RY(i * 0.698 + r.uniform(-0.2, 0.2))
        fall = r.uniform(0.8, 1.3)
        path = lambda t, fall=fall: (0, h * (0.35 + 0.9 * t - 1.25 * fall * t * t), R * t)
        L.add(tube(tuple(path(t) for t in np.linspace(0, 1, 7)), 0.035, 4, 0.3), A, c, mat, bone)
        for t in np.linspace(0.14, 1, 11):
            for s in (-1, 1):
                L.add(
                    f,
                    A
                    @ T(*path(t))
                    @ frame((0, 0, 0), (s, -0.35, 0.75), (0, 1, 0))
                    @ S((1.25 - 0.7 * t) * R / 2.6),
                    tuple(v * r.uniform(0.8, 1.4) for v in c),
                    mat,
                    bone,
                )


def add_part(
    L: Batch,
    M: np.ndarray,
    p: dict,
    bone: int = 0,
    r: random.Random | None = None,
    signs: Signs | None = None,
    lights: list | None = None,
) -> None:
    """Acrescenta uma peça (já validada por ``spec.clean_part``) e as suas cópias."""
    r = r or random.Random(1)
    w, h, d = p["w"], p["h"], p["d"]
    G = RY(math.radians(p["ry"])) @ RX(math.radians(p["rx"])) @ RZ(math.radians(p["rz"]))
    place = T(p["x"], p["y"] + h / 2, p["z"]) @ G @ T(0, -h / 2, 0)
    copies = [place]
    if p["ring"] and p["n"] > 1:
        copies = [
            T(p["cx"], 0, p["cz"])
            @ RY(i / p["n"] * 2 * math.pi)
            @ T(-p["cx"], 0, -p["cz"])
            @ T(0, 0, p["ring"])
            @ place
            for i in range(p["n"])
        ]
    elif p["n"] > 1:
        copies = [T(*(k * i for k in p["step"])) @ place for i in range(p["n"])]
    if p["mirror"]:
        copies += [S(-1, 1, 1) @ C for C in copies]
    for C in copies:
        _shape(L, M @ C, p, bone, r, signs)
        if lights is not None and (p["material"] in LIGHTS or p["shape"] == "chama") and len(lights) < 400:
            lights.append(
                (
                    tuple((M @ C @ np.array([0, h * 0.6, d * 0.5 + 0.3, 1.0]))[:3]),
                    linear(p["color"] if p["shape"] != "chama" else "#ff9a3c"),
                    min(9.0, 2.5 + 3 * max(w, h)),
                )
            )


def _shape(L, M, p, o, r, signs):
    w, h, d, s = p["w"], p["h"], p["d"], p["shape"]
    c, k = linear(p["color"]), PART_MATERIALS.get(p["material"], 0)
    q = lambda v: round(v, 2) or 0.01
    add = lambda m, A, cc=c, kk=k: L.add(m, M @ A, cc, kk, o)
    shade = lambda f: tuple(v * f for v in c)
    small = max(w, h, d) < 0.5
    if s == "caixa":
        add(box(q(w), q(h), q(d), min(0.14, 0.22 * min(w, h, d)), 2 if small else 3), T(0, h / 2, 0))
    elif s == "esfera":
        add(BALL_S if small else BALL, T(0, h / 2, 0) @ S(w, h, d))
    elif s == "capsula":
        add(box(q(w), q(h), q(d), min(w, d, h) / 2, 4), T(0, h / 2, 0))
    elif s == "cilindro":
        add(cylinder(0.5, 1.0, 0.03, 24), S(w, h, d))
    elif s == "cone":
        add(lathe(((0, 0), (0.47, 0), (0.5, 0.03), (0.04, 0.97), (0, 1.0)), 24), S(w, h, d))
    elif s == "domo":
        add(
            lathe(((0, 0), *((0.5 * math.cos(a), math.sin(a)) for a in np.linspace(0, math.pi / 2, 9))), 28),
            S(w, h, d),
        )
    elif s == "piramide":
        add(crystal(4, 0.98, math.pi / 4), S(w * 1.41, h, d * 1.41))
    elif s == "anel":
        t = min(h / 2, w * 0.24)
        add(
            tube(
                tuple(
                    (math.cos(a) * (w / 2 - t), 0, math.sin(a) * (w / 2 - t))
                    for a in np.linspace(0, 2 * math.pi, 29)
                ),
                t,
                10,
            ),
            T(0, h / 2, 0) @ S(1, 1, d / w),
        )
    elif s == "arco":
        t = min(d / 2, w * 0.2)
        add(
            tube(
                tuple(
                    (math.cos(a) * (w / 2 - t), math.sin(a) * (h - t), 0) for a in np.linspace(0, math.pi, 21)
                ),
                t,
                10,
            ),
            np.eye(4),
        )
    elif s == "prisma":
        add(extrude(((-0.5, -0.33), (0.5, -0.33), (0, 0.67)), 1.0), T(0, h * 0.33, 0) @ S(w, h, d))
    elif s in ("estrela", "coracao"):
        add(extrude(STAR if s == "estrela" else HEART, 1.0), T(0, h / 2, 0) @ S(w, h, d))
    elif s == "cristal":
        add(crystal(6, 0.38, r.random()), S(w, h, d))
    elif s == "pedra":
        add(rock(r.randrange(5)), T(0, h / 2, 0) @ RY(r.uniform(0, 6)) @ S(w, h, d))
    elif s == "nuvem":
        for x, y, z, t in (
            (0, 0.5, 0, 0.8),
            (-0.3, 0.36, 0.05, 0.55),
            (0.3, 0.4, 0.02, 0.6),
            (-0.12, 0.42, 0.2, 0.6),
            (0.14, 0.36, -0.15, 0.6),
            (0.42, 0.28, 0, 0.36),
            (-0.44, 0.26, 0, 0.34),
        ):
            add(BALL, T(x * w, y * h, z * d) @ S(t * w * 0.8, t * h, t * d))
    elif s in ("tronco", "tentaculo"):
        b = r.uniform(0.05, 0.12) if s == "tronco" else 0.32
        f = (
            (lambda t: (math.sin(t * 3) * b, t, 0))
            if s == "tronco"
            else (lambda t: (math.sin(t * 5.2) * b * (0.3 + t), t, math.sin(t * 3.1) * 0.12))
        )
        add(
            tube(tuple(f(t) for t in np.linspace(0, 1, 12)), 0.5, 12, 0.5 if s == "tronco" else 0.12),
            S(w, h, d) if s == "tentaculo" else S(w, h, d),
        )
    elif s == "engrenagem":
        add(cylinder(0.38, 1.0, 0.04, 24), T(0, h / 2, -d / 2) @ RX(math.pi / 2) @ S(w, d, h))
        for i in range(10):
            add(box(0.16, 0.2, 1.0, 0.03, 1), T(0, h / 2, 0) @ S(w, h, d) @ RZ(i * 0.628) @ T(0, 0.41, 0))
        add(cylinder(0.12, 1.15, 0.03, 14), T(0, h / 2, -d * 0.57) @ RX(math.pi / 2) @ S(w, d, h), shade(0.4))
    elif s == "roda":
        A = T(0, h / 2, -d / 2) @ RX(math.pi / 2) @ S(w, d, h)
        add(cylinder(0.5, 1.0, 0.10, 28), A, linear("#1d1d20"), 0)
        add(cylinder(0.31, 1.08, 0.04, 20), T(0, 0, -0.04 * d) @ A, c, 12)
        add(cylinder(0.09, 1.2, 0.03, 12), T(0, 0, -0.1 * d) @ A, shade(0.6), 12)
    elif s == "mola":
        add(
            tube(
                tuple((math.cos(t * 25) * 0.42, t, math.sin(t * 25) * 0.42) for t in np.linspace(0, 1, 70)),
                0.07,
                7,
            ),
            S(w, h, d),
        )
    elif s == "chama":
        for x, y, t, cc in (
            (0, 0, 1.0, "#ff5a14"),
            (0.06, 0.02, 0.72, "#ff9a1f"),
            (0, 0.03, 0.46, "#ffe27a"),
        ):
            add(
                lathe(((0, 0), (0.3, 0.06), (0.44, 0.24), (0.36, 0.48), (0.17, 0.74), (0, 1.0)), 14),
                T(x * w, y * h, 0.12 * d * (1 - t)) @ S(w * t, h * t, d * t),
                linear(cc),
                9,
            )
    elif s == "telhado":
        m, F = roof(w, d, h, r.randrange(3))
        add(m, F, c, 5 if p["material"] in ("telha", "plastico") else k)
        for i in range(4):
            for g in (-1, 1):
                add(
                    box(0.10, round(h / 4 + 0.02, 2), round(d * (1 - i / 4) * 0.96, 2), 0.02, 1),
                    T(g * (w / 2 - 0.07), h * (i + 0.4) / 4, 0),
                    linear("#efe2c8"),
                    6,
                )
    elif s == "janela":
        add(box(q(w), q(h), q(d), 0.04, 2), T(0, h / 2, 0))
        add(box(q(w * 0.78), q(h * 0.8), q(d), 0.02, 1), T(0, h / 2, d * 0.12), (1, 1, 1), 17)
        for A in (S(0.05 * w, 0.8 * h, d * 0.4), S(0.78 * w, 0.045 * h, d * 0.4)):
            add(box(1.0, 1.0, 1.0, 0.1, 1), T(0, h / 2, d * 0.6) @ A)
        add(box(q(w * 1.1), q(h * 0.08), q(d * 2), 0.02, 1), T(0, 0, d * 0.5))
    elif s == "porta":
        add(box(q(w), q(h), q(d), 0.04, 2), T(0, h / 2, 0), linear("#efe2c8"), 6)
        add(box(q(w * 0.8), q(h * 0.92), q(d), 0.03, 1), T(0, h * 0.46, d * 0.25))
        for x in (-1, 1):
            for y in (0.27, 0.66):
                add(
                    box(q(w * 0.28), q(h * 0.27), q(d * 0.4), 0.02, 1),
                    T(x * w * 0.19, h * y, d * 0.75),
                    shade(1.5),
                )
        add(BALL_S, T(w * 0.3, h * 0.45, d * 0.95) @ S(0.09 * w), linear("#e6b23c"), 12)
    elif s == "toldo":
        for i in range(8):
            add(
                box(q(w / 8), 0.05, q(d * 1.1), 0.02, 1),
                T((i - 3.5) * w / 8, h / 2, 0) @ RX(math.atan2(h, d)),
                c if i % 2 else linear("#fbf1de"),
                21,
            )
    elif s == "placa":
        add(box(q(w), q(h), q(d), 0.03, 2), T(0, h / 2, 0), linear("#6d4226"), 4)
        cell = signs.cell(p["text"], p["color"]) if signs else (0, 0, 1, 1)
        add(panel(1.0, 1.0, *cell), T(0, h / 2, d / 2 + 0.012) @ S(w * 0.93, h * 0.9, 1), (1, 1, 1), 18)
    elif s == "escada":
        n = max(2, min(9, round(h / 0.25)))
        for i in range(n):
            add(box(q(w), q(h / n), q(d * (n - i) / n), 0.03, 1), T(0, h * (i + 0.5) / n, -d * i / n / 2))
    elif s == "folhagem":
        _foliage(L, M, w, h, d, c, k if k in (8, 9, 24) else 8, o, r)
    elif s == "tufo":
        for i in range(16):
            a = r.uniform(0, 6.3)
            add(
                blade(1.0, 0.10, 0.16, 6, 3, 0.45),
                T(math.cos(a) * w * r.uniform(0, 0.4), 0, math.sin(a) * d * r.uniform(0, 0.4))
                @ RY(a)
                @ RX(r.uniform(0, 0.4))
                @ S(max(w, 0.3), h * r.uniform(0.6, 1.0), max(w, 0.3)),
                shade(r.uniform(0.7, 1.5)),
                k if k == 9 else 8,
            )
    elif s == "copa_palmeira":
        _palm(L, M, w, h, c, 8, o, r)
    elif s == "chapeu_cogumelo":
        prof = (
            (0, 0.12),
            (0.30, 0.10),
            (0.47, 0.06),
            (0.5, 0.14),
            (0.47, 0.36),
            (0.36, 0.66),
            (0.19, 0.90),
            (0, 1.0),
        )
        add(lathe(prof, 32), S(w, h, d))
        for i in range(13):
            t, a = (0.30, 0.62, 0.84)[i % 3], i * 2.4
            R = float(np.interp(t, (0.14, 0.36, 0.66, 0.90, 1), (0.5, 0.47, 0.36, 0.19, 0)))
            v = np.array([math.cos(a), 0.3 + t, math.sin(a)])
            add(
                BALL_S,
                S(w, h, d)
                @ T(math.cos(a) * R, t, math.sin(a) * R)
                @ frame((0, 0, 0), np.cross(v, (0, 1, 0.3)), v)
                @ S(0.13, 0.13, 0.035),
                linear("#fff6e6"),
            )
    elif s == "corda":
        add(
            tube(tuple((x * w / 2, h * x * x, 0) for x in np.linspace(-1, 1, 15)), max(0.02, d / 2), 7),
            np.eye(4),
            c,
            11 if k == 0 else k,
        )
    elif s == "cerca":
        n = max(2, int(w / 0.45))
        for i in range(n):
            add(
                box(0.14, q(h), 0.07, 0.03, 1),
                T((i - (n - 1) / 2) * w / n, h / 2, 0) @ RZ(r.uniform(-0.05, 0.05)),
                shade(r.uniform(0.8, 1.2)),
                4 if k == 0 else k,
            )
        for y in (0.3, 0.72):
            add(box(q(w), 0.09, 0.05, 0.02, 1), T(0, h * y, -0.05), c, 4 if k == 0 else k)
