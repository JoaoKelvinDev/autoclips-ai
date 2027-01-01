"""Cenários da novela das frutas: cada função monta um lugar em volta de (0, 0, 0), com a câmera vindo de +z."""

import math
import random

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from app.studio_art.brick.engine import MATERIALS
from app.studio_art.brick.mesh import RX, RY, RZ, Batch, S, T, box, cylinder, grid, lathe, linear, tube
from app.studio_art.brick.parts import BALL, BALL_S, FONTS, Signs, add_part

DAY = dict(
    sun="#ffe6bd",
    zenith="#3f86dc",
    horizon="#cfe3f2",
    night=False,
    height=44,
    side=-36,
    fog=0.12,
    clouds=0.45,
    stars=False,
)
GOLD = dict(
    sun="#ffcf8a",
    zenith="#6f8fc4",
    horizon="#f3cfa0",
    night=False,
    height=26,
    side=-48,
    fog=0.2,
    clouds=0.4,
    stars=False,
)
ROOM = dict(
    sun="#ffe0b0",
    zenith="#c9b48c",
    horizon="#e6cfa6",
    night=False,
    height=36,
    side=-58,
    fog=0.0,
    clouds=0,
    stars=False,
)
COLD = dict(
    sun="#e6f0ff",
    zenith="#b9cbdc",
    horizon="#d9e4ee",
    night=False,
    height=46,
    side=-40,
    fog=0.0,
    clouds=0,
    stars=False,
)
NIGHT = dict(
    sun="#9db8ff",
    zenith="#1a2a5a",
    horizon="#2c3a6a",
    night=True,
    height=38,
    side=-52,
    fog=0.05,
    clouds=0.2,
    stars=True,
)


class SharpSigns(Signs):
    """Letreiros nítidos, desenhados já na proporção da placa."""

    aspect = 1.6

    def __init__(self) -> None:
        super().__init__()
        self.image = Image.new("RGB", (4096, 2560), "#2f5d4d")

    def _draw(self, text: str, color: str, x: int, y: int) -> None:
        W, H = round(640 * self.aspect), 640
        im = Image.new("RGB", (W, H), color)
        d = ImageDraw.Draw(im)
        dark = sum(v * k for v, k in zip(linear(color), (0.3, 0.6, 0.1), strict=True)) < 0.25
        ink = "#fff8e2" if dark else "#3a1710"
        d.rounded_rectangle((22, 22, W - 22, H - 22), 36, outline=ink, width=14)
        words, best = text.upper().split(), None
        for n in range(1, len(words) + 1):  # divide em n linhas parecidas
            lines, goal = [""], len(text) / n
            for w in words:
                if lines[-1] and len(lines) < n and len(lines[-1]) + len(w) / 2 > goal:
                    lines.append("")
                lines[-1] = f"{lines[-1]} {w}".strip()
            f = ImageFont.truetype(str(FONTS / "LuckiestGuy-Regular.ttf"), 100)
            size = min(
                (W - 110) / max(d.textlength(q, font=f) for q in lines) * 100, (H - 110) / len(lines) / 1.02
            )
            if best is None or size > best[0]:
                best = size, lines
        size, lines = best
        f = ImageFont.truetype(str(FONTS / "LuckiestGuy-Regular.ttf"), int(size))
        for i, q in enumerate(lines):
            d.text(
                (W / 2, H / 2 + size * 0.06 + (i - (len(lines) - 1) / 2) * size * 1.02),
                q,
                font=f,
                fill=ink,
                anchor="mm",
            )
        self.image.paste(im.resize((1024, 640), Image.Resampling.LANCZOS), (x * 2, y * 2))


class Place:
    """Peças, luzes e clima de uma locação; ``ghost`` = não faz sombra (parede ou teto por onde a luz entra)."""

    def __init__(self, look: dict, closed: bool = False, signs: Signs | None = None) -> None:
        self.batch, self.lights, self.ghost = Batch(), [], []
        self.look, self.closed, self.signs = dict(look), closed, signs or SharpSigns()
        self.particles, self.sound = "nenhuma", None
        self.expo, self.fire = 1.0, []
        self.r = random.Random(11)

    def add(self, m, M, c, k=0, ghost=False):  # noqa: ANN001, ANN201
        self.batch.add(m, M, c, MATERIALS[k] if isinstance(k, str) else k)
        self.ghost.append(ghost)
        return self

    def box(self, x, y, z, w, h, d, c, k="plastico", r=0.04, M=None, ghost=False):  # noqa: ANN001, ANN201, PLR0913
        """Caixa com a base em ``y`` e o centro em (x, z)."""
        q = lambda v: round(max(v, 0.01), 3)
        A = T(x, y + h / 2, z)
        return self.add(
            box(q(w), q(h), q(d), min(r, w / 2, h / 2, d / 2), 2), A if M is None else M @ A, c, k, ghost
        )

    def part(self, shape: str, x, y, z, w, h, d, c, k="plastico", M=None, **more):  # noqa: ANN001, ANN201, PLR0913
        p = dict(
            shape=shape,
            material=k,
            color=c,
            x=x,
            y=y,
            z=z,
            w=w,
            h=h,
            d=d,
            rx=0,
            ry=0,
            rz=0,
            n=1,
            ring=0,
            cx=0,
            cz=0,
            step=(0, 0, 0),
            mirror=False,
            text="",
        )
        p.update(more)
        self.signs.aspect = w / h
        n = len(self.batch.p)
        add_part(self.batch, np.eye(4) if M is None else M, p, 0, self.r, self.signs, None)
        self.ghost += [False] * (len(self.batch.p) - n)
        return self

    def light(self, x, y, z, c, f):  # noqa: ANN001, ANN201
        self.lights.append(((x, y, z), c, f))
        return self

    def floor(self, c, k, size=40.0, y=0.0, x=0.0, z=0.0):  # noqa: ANN001, ANN201, PLR0913
        a = np.linspace(-size / 2, size / 2, 9)
        P = np.stack(np.meshgrid(a, [0.0], a, indexing="ij"), -1)[:, 0]
        return self.add(grid(P, np.tile([0, 1.0, 0], (9, 9, 1))), T(x, y, z), c, k)

    # ------------------------------------------------------------- móveis e detalhes
    def room(
        self,
        w,
        back,
        h,
        wall,
        floor,
        floor_k,
        base="#5b4632",
        front=7.0,
        wall_k="reboco",
        dado=None,
        window=None,
        wy=1.7,
        wh=1.7,
        ww=1.8,
    ):  # noqa: ANN001, ANN201, PLR0913
        """Três paredes, rodapé e teto. ``window`` = z da janela na parede da esquerda (a luz entra por ela)."""
        self.floor(floor, floor_k, 26)
        self.box(0, 0, back - 0.1, w + 0.4, h, 0.2, wall, wall_k, 0.01)
        self.box(0, 0, back + 0.03, w, 0.16, 0.06, base, "madeira", 0.02)
        for s in (-1, 1):
            x, L = s * (w / 2 + 0.1), front - back
            zc = (front + back) / 2
            if s < 0 and window is not None:
                a, b = window - ww / 2, window + ww / 2
                self.box(x, 0, zc, 0.2, wy, L, wall, wall_k, 0.01)
                self.box(x, wy + wh, zc, 0.2, h - wy - wh, L, wall, wall_k, 0.01)
                self.box(x, wy, (back + a) / 2, 0.2, wh, a - back, wall, wall_k, 0.01)
                self.box(x, wy, (b + front) / 2, 0.2, wh, front - b, wall, wall_k, 0.01)
                for y, hh in ((wy - 0.06, 0.09), (wy + wh - 0.03, 0.09), (wy + wh / 2 - 0.02, 0.05)):
                    self.box(x, y, window, 0.26, hh, ww + 0.1, base, "madeira", 0.02)
                for q in (a, window, b):
                    self.box(x, wy, q, 0.24, wh, 0.07, base, "madeira", 0.02)
            else:
                self.box(x, 0, zc, 0.2, h, L, wall, wall_k, 0.01, ghost=s > 0)
            self.box(s * (w / 2 - 0.03), 0, zc, 0.06, 0.16, L, base, "madeira", 0.02)
            if dado:
                self.box(s * (w / 2 - 0.02), 0.16, zc, 0.05, 1.2, L, dado, wall_k, 0.01)
        if dado:
            self.box(0, 0.16, back + 0.02, w, 1.2, 0.05, dado, wall_k, 0.01)
            self.box(0, 1.36, back + 0.04, w, 0.07, 0.08, base, "madeira", 0.02)
        self.box(0, h, (front + back) / 2, w + 0.4, 0.2, front - back, "#d8cfbf", "reboco", 0.01, ghost=True)
        return self

    def picture(self, x, y, z, w, h, c1, c2, frame="#6d4a26"):  # noqa: ANN001, ANN201, PLR0913
        self.box(x, y, z, w, h, 0.06, frame, "madeira", 0.02)
        self.box(x, y + 0.07, z + 0.02, w - 0.14, h - 0.14, 0.05, c1, "tecido", 0.005)
        self.add(BALL, T(x, y + h * 0.48, z + 0.045) @ S(w * 0.36, h * 0.40, 0.03), c2, 37)
        self.box(x, y + 0.08, z + 0.035, w * 0.56, h * 0.20, 0.03, "#2f4a6a", "tecido", 0.01)
        return self

    def bench(self, x, z, w, c="#9a6a3a", yaw=0.0):  # noqa: ANN001, ANN201, PLR0913
        M = T(x, 0, z) @ RY(yaw)
        for q in (-0.14, 0.14):
            self.box(0, 0.50, q, w, 0.07, 0.24, c, "madeira", 0.02, M)
        for q in (-1, 1):
            self.box(q * (w / 2 - 0.2), 0, 0, 0.08, 0.5, 0.42, "#3a4048", "metal", 0.02, M)
        return self

    def sofa(self, x, z, yaw, c, w=1.9, k="tecido"):  # noqa: ANN001, ANN201, PLR0913
        M = T(x, 0, z) @ RY(yaw)
        self.box(0, 0.10, 0, w, 0.36, 0.95, c, k, 0.10, M)
        self.box(0, 0.40, -0.40, w, 0.85, 0.28, c, k, 0.13, M)
        for s in (-1, 1):
            self.box(s * (w / 2 + 0.05), 0.10, 0.02, 0.28, 0.66, 1.0, c, k, 0.12, M)
            self.box(s * w / 4, 0.40, 0.06, w / 2 - 0.04, 0.17, 0.78, c, k, 0.07, M)
        return self

    def lamp(self, x, z, on=True, h=1.9):  # noqa: ANN001, ANN201
        self.add(cylinder(0.18, 0.05, 0.02, 18), T(x, 0, z), "#4a3420", 4)
        self.add(cylinder(0.025, h - 0.3, 0.005, 10), T(x, 0.04, z), "#b98a3a", 12)
        self.add(
            lathe(((0.30, 0), (0.19, 0.42), (0.18, 0.42), (0.29, 0)), 26),
            T(x, h - 0.42, z),
            "#ffd89a",
            9 if on else 1,
        )
        if on:
            self.light(x, h - 0.1, z + 0.25, (1.0, 0.66, 0.34), 2.4)
        return self

    def plant(self, x, z, h=1.3):  # noqa: ANN001, ANN201
        self.add(
            lathe(((0, 0), (0.17, 0), (0.24, 0.40), (0.20, 0.40), (0, 0.36)), 20), T(x, 0, z), "#b9603a", 5
        )
        return self.part("copa_palmeira", x, 0.38, z, h * 1.1, h * 0.75, h, "#3f8a35", "folha")

    def tube_light(self, x, y, z, w=1.5):  # noqa: ANN001, ANN201
        self.box(x, y, z, w, 0.07, 0.22, "#d9dde2", "plastico", 0.02, ghost=True)
        self.box(x, y - 0.05, z, w - 0.08, 0.06, 0.12, "#e9f4ff", "luz", 0.02, ghost=True)
        return self

    def flags(self, z=-4.0, colors=("#2f9f58", "#ffd23a", "#2f63c4"), y=3.4, w=9.0):  # noqa: ANN001, ANN201
        q = lambda t: np.array([(t - 0.5) * w, y - 1.6 * t * (1 - t) * 1.2, z])
        self.add(tube(tuple(tuple(q(t)) for t in np.linspace(0, 1, 16)), 0.014, 5), np.eye(4), "#eeeeee", 0)
        for i in range(int(w / 0.42)):
            p = q((i + 0.5) / int(w / 0.42))
            self.part(
                "piramide",
                p[0],
                p[1] - 0.36,
                z,
                0.26,
                0.34,
                0.03,
                colors[i % len(colors)],
                "bandeira",
                rz=180,
            )
        return self


# ------------------------------------------------------------------------------------- futebol
def vestiario() -> Place:
    p = Place({**COLD, "sun": "#fff0d0", "side": -60, "height": 34}, True)
    p.room(
        6.4,
        -3.4,
        4.3,
        "#7fa39a",
        "#8f9aa0",
        "brilho",
        base="#40545a",
        window=-0.4,
        wy=2.0,
        wh=1.5,
        ww=2.0,
        dado="#2f6f6a",
    )
    for i in range(7):  # armários
        x = -2.7 + i * 0.9
        p.box(x, 0.0, -3.05, 0.84, 2.35, 0.55, ("#2f63b0", "#2a589e")[i % 2], "plastico", 0.03)
        for y in (1.85, 1.95, 2.05):
            p.box(x, y, -2.77, 0.42, 0.03, 0.02, "#16305e", "plastico", 0.005)
        p.box(x + 0.28, 1.15, -2.76, 0.05, 0.18, 0.05, "#cfd6dd", "metal", 0.01)
    for x, c in ((-1.95, "#1d62c9"), (0.95, "#1d62c9"), (2.4, "#f4f4f0")):  # camisas penduradas
        p.box(x, 1.05, -2.68, 0.52, 0.72, 0.10, c, "tecido", 0.05)
    p.bench(-1.6, -1.9, 2.6).bench(1.7, -1.9, 2.4)
    for i in range(3):
        p.add(BALL, T(2.55 - i * 0.1, 0.17, -0.9 + i * 0.42) @ S(0.34), "#f4f4f0", 16)
    p.box(-2.5, 0, 0.9, 0.55, 0.34, 0.9, "#c23a2a", "tecido", 0.12)
    p.tube_light(-0.9, 4.15, -1.2, 1.7).tube_light(1.2, 4.15, 0.8, 1.7)
    p.light(0.4, 3.7, 1.2, (0.85, 0.95, 1.0), 2.4)
    p.sound = "eco"
    return p


def _pitch(p: Place, line="#f4f7ee") -> None:  # noqa: ANN001
    p.floor("#3f7f2a", "grama", 150)
    for i in range(9):  # faixas do gramado
        p.box(0, 0.0, 16 - i * 8, 90, 0.012, 4, "#58a03a", "grama", 0.002)
    for x in (-3.4, 3.4):
        p.box(x, 0.012, -9, 0.12, 0.012, 46, line, "tecido", 0.004)
    p.box(0, 0.012, -20, 40, 0.012, 0.14, line, "tecido", 0.004)


def _goal(p: Place, z: float, w=5.4, h=2.35) -> None:  # noqa: ANN001
    for s in (-1, 1):
        p.add(cylinder(0.06, h, 0.02, 14), T(s * w / 2, 0, z), "#ffffff", 13)
        p.add(
            tube(((s * w / 2, h, z), (s * w / 2, h * 0.9, z - 0.8), (s * w / 2, 0, z - 1.5)), 0.03, 8),
            np.eye(4),
            "#e8ecef",
            13,
        )
    p.add(cylinder(0.06, w + 0.12, 0.02, 14), T(-w / 2 - 0.06, h, z) @ RZ(-math.pi / 2), "#ffffff", 13)
    for i in range(27):  # rede
        x = -w / 2 + w * i / 26
        p.add(tube(((x, h, z), (x, h * 0.9, z - 0.8), (x, 0.02, z - 1.5)), 0.008, 4), np.eye(4), "#f4f6f8", 0)
    for t in np.linspace(0, 1, 13):
        y, zz = (
            (h - 0.1 * h * t / 0.35, z - 0.8 * t / 0.35)
            if t < 0.35
            else (h * 0.9 * (1 - (t - 0.35) / 0.65), z - 0.8 - 0.7 * (t - 0.35) / 0.65)
        )
        p.add(tube(((-w / 2, y, zz), (w / 2, y, zz)), 0.008, 4), np.eye(4), "#f4f6f8", 0)


def campo_treino() -> Place:
    p = Place({**DAY, "side": 40, "height": 48})
    p.floor("#a9743f", "terra", 150)
    for i in range(300):  # tufos de grama no terrão
        x, z = p.r.uniform(-16, 16), p.r.uniform(-24, 5)
        if abs(x) > 1.7:
            p.part("tufo", x, 0, z, 0.35, p.r.uniform(0.12, 0.28), 0.35, "#6f9a3a", "folha")
    _goal(p, -15)
    for i in range(6):  # cones
        p.part("cone", (-1.5, 1.5)[i % 2], 0, -10 + i * 2.1, 0.34, 0.46, 0.34, "#ff6a1f", "plastico")
        p.box((-1.5, 1.5)[i % 2], 0, -10 + i * 2.1, 0.42, 0.04, 0.42, "#ff6a1f", "plastico", 0.01)
    p.box(0, 0, -20, 60, 2.6, 0.25, "#c9b79a", "reboco", 0.02)
    for i, (t, c) in enumerate(
        (("MERCADINHO DA VILA", "#f2c230"), ("VÁRZEA F.C.", "#1d62c9"), ("PASTEL DO ZÉ", "#d8433b"))
    ):
        p.part("placa", -6 + i * 6, 0.6, -19.8, 4.2, 1.5, 0.1, c, "madeira", text=t)
    for i in range(12):  # casario e mangueiras ao fundo
        x = -26 + i * 4.8
        h = p.r.uniform(3.4, 6)
        p.box(
            x,
            0,
            -25,
            4.3,
            h,
            3,
            p.r.choice(("#e9a25a", "#d9705a", "#8fbfb0", "#f0d08a", "#9ab4d6")),
            "reboco",
            0.03,
        )
        p.part("telhado", x, h, -25, 4.4, 1.2, 3.2, "#c0603a", "telha")
        p.part("janela", x, h * 0.45, -23.45, 1.0, 1.1, 0.14, "#f4ead6", "madeira")
    for x, z in ((-9, -17.5), (9.5, -17), (-15, -12), (15, -13)):
        p.part("tronco", x, 0, z, 0.5, 2.6, 0.5, "#6b4a2c", "madeira")
        p.part("folhagem", x, 2.1, z, 4.6, 3.4, 4.2, "#3f7f2c", "folha")
    p.sound = "rua"
    return p


def estadio(night: bool = True) -> Place:
    look = (
        {
            **NIGHT,
            "sun": "#eaf2ff",
            "zenith": "#1c3a78",
            "horizon": "#4a6aa8",
            "side": -30,
            "height": 52,
            "fog": 0.18,
            "stars": False,
        }
        if night
        else DAY
    )
    p = Place(look)
    p.expo = 1.28
    _pitch(p)
    _goal(p, -20, 6.4, 2.6)
    colors = ("#f5861a", "#cf2027", "#a9cf33", "#f7cf2e", "#6d3a9c", "#e23a1f", "#8cc152", "#c6cf45")
    shirt = ("#1d62c9", "#1d62c9", "#f4f4f0", "#2f7fe0", "#ffd23a")
    ball, body = BALL_S, box(0.5, 0.7, 0.36, 0.14, 1)
    for side in range(3):  # arquibancada: fundo e laterais
        M = (T(0, 0, -30), T(-24, 0, -8) @ RY(math.pi / 2), T(24, 0, -8) @ RY(-math.pi / 2))[side]
        n = 46 if side == 0 else 40
        p.box(0, 0, 0.6, 64, 1.3, 0.2, "#1d4fa0", "plastico", 0.02, M)
        for row in range(13):
            y, z = 1.1 + row * 0.62, -0.4 - row * 0.95
            p.box(0, 0, z, 64, y, 0.95, "#8b94a3", "reboco", 0.02, M)
            for i in range(n):
                if p.r.random() < 0.10:
                    continue
                x = (i - n / 2) * 0.98 + p.r.uniform(-0.2, 0.2)
                up = p.r.uniform(-0.05, 0.22)
                p.add(body, M @ T(x, y + 0.42 + up, z), p.r.choice(shirt), 1)
                p.add(ball, M @ T(x, y + 1.02 + up, z) @ S(0.50, 0.54, 0.50), p.r.choice(colors), 37)
                if p.r.random() < 0.35:
                    for s in (-1, 1):
                        p.add(
                            box(0.13, 0.62, 0.13, 0.05, 1),
                            M @ T(x + s * 0.30, y + 1.05 + up, z) @ RZ(-s * 0.25),
                            p.r.choice(colors),
                            37,
                        )
        for i in range(5):
            p.part(
                "placa",
                -24 + i * 12,
                0.15,
                0.78,
                9,
                1.0,
                0.08,
                ("#ffd23a", "#f4f4f0", "#2f9f58")[i % 3],
                "madeira",
                M=M,
                text=("FRUTÃO 2027", "VAI, LARANANA!", "SUCO DA VILA")[i % 3],
            )
    for x, z in ((-21, -29), (21, -29), (-9, -33), (9, -33)):  # refletores
        p.add(cylinder(0.3, 17, 0.05, 12), T(x, 0, z - 8), "#aab2bd", 12)
        p.box(x, 17, z - 8, 5, 2.7, 0.4, "#4a525c", "metal", 0.05)
        for i in range(5):
            for j in range(3):
                p.add(
                    BALL_S, T(x - 1.9 + i * 0.95, 17.5 + j * 0.85, z - 7.7) @ S(0.62, 0.62, 0.2), "#f4faff", 9
                )
    p.light(-3.4, 4.6, 4.2, (0.95, 0.98, 1.0), 6.0).light(4.2, 4.0, 1.5, (1.0, 0.90, 0.72), 5.0).light(
        0, 6, -8, (0.9, 0.95, 1.0), 9.0
    )
    p.particles, p.sound = "confete", "torcida"
    return p


def portao() -> Place:
    p = Place({**GOLD, "side": -40, "height": 34})
    p.floor("#9a9384", "calcada", 80)
    for s in (-1, 1):
        p.box(s * 6.3, 0, -3.5, 7.4, 4.2, 0.5, "#2f63b0", "reboco", 0.03)
        p.box(s * 6.3, 0, -3.22, 7.4, 1.1, 0.12, "#f4f4f0", "reboco", 0.02)
        p.box(s * 2.45, 0, -3.4, 0.7, 5.0, 0.8, "#f4f4f0", "reboco", 0.04)
    p.box(0, 4.6, -3.4, 5.6, 1.5, 0.7, "#1d4fa0", "reboco", 0.05)
    p.part("placa", 0, 4.72, -3.02, 4.7, 1.25, 0.1, "#ffd23a", "madeira", text="ESTÁDIO DAS FRUTAS")
    for i in range(16):  # grade entreaberta
        p.add(cylinder(0.035, 3.9, 0.01, 8), T(-2.0 + i * 0.27, 0.1, -3.5), "#25303c", 12)
    for y in (0.35, 2.0, 3.7):
        p.box(0, y, -3.5, 4.2, 0.09, 0.09, "#25303c", "metal", 0.01)
    p.box(2.35, 0, -1.9, 1.15, 1.05, 0.7, "#d8433b", "plastico", 0.05)
    p.part("placa", 2.35, 0.25, -1.53, 0.95, 0.6, 0.05, "#fff3cf", "madeira", text="SÓ COM INGRESSO")
    for i in range(18):  # estádio lotado ao fundo
        p.box(0, 0, -14 - i * 0.9, 60, 2 + i * 0.55, 0.9, "#7f8a9a", "reboco", 0.02)
    cs = ("#f5861a", "#cf2027", "#a9cf33", "#f7cf2e", "#6d3a9c", "#e23a1f")
    for i in range(420):
        row = p.r.randrange(18)
        p.add(
            BALL_S, T(p.r.uniform(-20, 20), 2.5 + row * 0.55, -14 - row * 0.9) @ S(0.55), p.r.choice(cs), 37
        )
    for x in (-13, 13):
        p.add(cylinder(0.25, 15, 0.05, 10), T(x, 0, -18), "#aab2bd", 12)
        p.box(x, 15, -18, 4, 2.4, 0.4, "#e9f2ff", "luz", 0.05)
    p.flags(-2.6, y=5.0, w=12)
    p.part("folhagem", -5.6, 0, -1.6, 2.2, 1.5, 1.6, "#4a8a32", "folha").part(
        "folhagem", 5.4, 0, -1.8, 2.0, 1.3, 1.6, "#4a8a32", "folha"
    )
    p.sound = "torcida_longe"
    return p


# ------------------------------------------------------------------------------------- casa
def quarto(kind: str = "bola") -> Place:
    p = Place({**NIGHT, "sun": "#a9c4ff", "side": -66, "height": 34, "stars": False}, True)
    wall = {"bola": "#5d7fa8", "fogo": "#8a6a5a", "livro": "#7a6a9a"}[kind]
    p.room(5.6, -2.6, 4.2, wall, "#8a6038", "tabuas", window=-0.6, wy=1.55, wh=1.9, ww=1.9)
    p.box(0.2, 0.0, -1.25, 3.3, 0.42, 1.55, "#6d4526", "madeira", 0.05)  # cama ao comprido
    p.box(0.2, 0.40, -1.25, 3.2, 0.26, 1.45, "#e9e4da", "tecido", 0.10)
    p.box(-1.55, 0.0, -1.25, 0.16, 1.35, 1.65, "#5d3a1e", "madeira", 0.05)
    p.box(-1.08, 0.62, -1.25, 0.75, 0.24, 1.05, "#fbf7ee", "tecido", 0.11)
    p.box(2.35, 0, -1.9, 0.7, 0.72, 0.7, "#6d4526", "madeira", 0.04)
    p.add(lathe(((0.17, 0), (0.10, 0.24), (0.09, 0.24), (0.16, 0)), 22), T(2.35, 0.98, -1.9), "#ffd08a", 9)
    p.add(cylinder(0.03, 0.28, 0.005, 10), T(2.35, 0.72, -1.9), "#b98a3a", 12)
    p.light(2.1, 1.35, -1.2, (1.0, 0.62, 0.30), 2.0).light(-1.2, 3.0, 2.2, (0.45, 0.62, 1.0), 2.6)
    p.expo = 1.45
    if kind == "bola":
        p.part("placa", 0.35, 2.0, -2.55, 1.5, 1.5, 0.05, "#1d62c9", "madeira", text="CRAQUE DA VILA")
        p.add(BALL, T(1.9, 0.18, 0.1) @ S(0.36), "#f4f4f0", 16)
        p.box(-1.0, 1.9, -2.5, 0.8, 1.0, 0.06, "#ffd23a", "tecido", 0.03)
    elif kind == "fogo":
        p.part("placa", 0.35, 2.0, -2.55, 1.7, 1.4, 0.05, "#d8261f", "madeira", text="ESCOLA DE BOMBEIROS")
        p.box(1.6, 1.6, -2.45, 0.6, 0.95, 0.14, "#c9a24a", "tecido", 0.06)
        for y in (1.75, 2.1):
            p.box(1.6, y, -2.37, 0.62, 0.07, 0.03, "#f4f0c0", "brilho", 0.01)
    else:
        p.box(0.3, 1.9, -2.42, 2.6, 0.07, 0.32, "#6d4526", "madeira", 0.02)
        for i in range(17):
            h = p.r.uniform(0.34, 0.5)
            p.box(
                -0.85 + i * 0.14,
                1.97,
                -2.42,
                0.11,
                h,
                0.26,
                p.r.choice(("#c23a2a", "#2f63b0", "#2f8f5a", "#e8b83a", "#7a3a9a")),
                "tecido",
                0.01,
            )
        p.part(
            "placa", 0.3, 2.65, -2.55, 1.9, 1.0, 0.05, "#2f8f7a", "madeira", text="MEDICINA: FALTAM 8 ANOS"
        )
    p.sound = "noite"
    return p


def sala(kind: str = "simples") -> Place:
    p = Place({**ROOM, "side": -62, "height": 32}, True)
    c = {"simples": ("#e0b25a", "#b5653a", "tijolo"), "azul": ("#8fb3b8", "#9a6a42", "tabuas")}[kind]
    p.room(6.0, -2.7, 4.2, c[0], c[1], c[2], window=0.4, wy=1.6, wh=1.8, ww=1.8)
    p.box(0.0, 0.0, 0.2, 3.3, 0.03, 2.3, "#a8443a" if kind == "simples" else "#2f6f7a", "listras", 0.01)
    p.sofa(
        -0.95,
        -1.35,
        0.12,
        "#8a5a3a" if kind == "simples" else "#7a3f4a",
        1.7,
        "xadrez" if kind == "simples" else "tecido",
    )
    p.picture(-1.6, 2.15, -2.62, 0.75, 0.95, "#cfe0d0", "#f7cf2e" if kind == "simples" else "#7a4b28")
    p.picture(-0.55, 2.3, -2.62, 0.6, 0.7, "#f0dcc0", "#f5861a" if kind == "simples" else "#5da03c")
    p.lamp(-2.55, -1.95)
    p.box(1.9, 0, -2.45, 1.05, 2.75, 0.12, "#f4ead6", "madeira", 0.02)  # porta
    p.box(1.9, 0.02, -2.40, 0.85, 2.6, 0.12, "#7a4a28", "madeira", 0.03)
    p.add(BALL_S, T(2.2, 1.2, -2.3) @ S(0.09), "#e8b83a", 12)
    p.box(-2.35, 0, 0.7, 0.75, 0.55, 0.75, "#6d4526", "madeira", 0.04)
    for x, h, q in ((-2.45, 0.32, "#6b3a1a"), (-2.2, 0.26, "#2f7a3a")):
        p.add(
            lathe(((0, 0), (0.06, 0), (0.06, h * 0.6), (0.025, h * 0.8), (0.025, h), (0, h)), 14),
            T(x, 0.55, 0.7),
            q,
            13,
        )
    p.plant(2.55, -1.4, 1.2)
    p.light(-1.8, 2.4, 0.6, (1.0, 0.74, 0.44), 1.6)
    p.sound = "tv"
    return p


# ------------------------------------------------------------------------------------- bombeiros
def _truck(p: Place, x: float, z: float, yaw: float) -> None:
    M = T(x, 0, z) @ RY(yaw)
    red = "#d3211c"
    p.box(0, 0.55, 0.0, 2.3, 1.9, 5.4, red, "brilho", 0.10, M)
    p.box(0, 0.55, 3.35, 2.3, 2.15, 1.7, red, "brilho", 0.16, M)
    p.box(0, 1.55, 4.14, 1.95, 0.85, 0.14, "#1c2a38", "brilho", 0.05, M)
    for s in (-1, 1):
        p.box(s * 1.12, 1.55, 3.45, 0.10, 0.8, 1.0, "#1c2a38", "brilho", 0.04, M)
        p.add(BALL_S, M @ T(s * 0.85, 0.98, 4.22) @ S(0.34, 0.30, 0.14), "#fff2c8", 9)
        for zz in (3.2, -0.6, -1.9):
            p.part("roda", s * 1.08, 0, zz, 1.05, 1.05, 0.36, "#cfd6dd", "metal", M=M, ry=90)
        p.box(s * 1.17, 1.15, 0, 0.03, 0.16, 5.3, "#ffffff", "brilho", 0.01, M)
        p.box(s * 1.17, 0.85, 0, 0.03, 0.10, 5.3, "#ffd23a", "brilho", 0.01, M)
        for i in range(3):
            p.box(s * 1.16, 1.45, 1.7 - i * 1.6, 0.04, 0.75, 1.3, "#aab2bd", "metal", 0.02, M)
    p.box(0, 0.45, 4.25, 2.35, 0.28, 0.24, "#e9edf0", "metal", 0.05, M)
    p.part("placa", 0, 1.10, 4.20, 1.2, 0.36, 0.05, "#d3211c", "madeira", M=M, text="BOMBEIROS")
    for s, c in ((-0.55, "#ff2a1a"), (0.55, "#ff5a2a")):
        p.add(BALL_S, M @ T(s, 2.82, 3.5) @ S(0.42, 0.30, 0.36), c, 9)
    for s in (-0.35, 0.35):  # escada
        p.box(s, 2.55, -0.2, 0.09, 0.12, 5.2, "#e9edf0", "metal", 0.02, M)
    for i in range(11):
        p.box(0, 2.58, -2.6 + i * 0.48, 0.7, 0.06, 0.06, "#e9edf0", "metal", 0.01, M)


def quartel() -> Place:
    p = Place({**COLD, "sun": "#fff0d8", "side": -56, "height": 36}, True)
    p.room(
        8.6,
        -5.2,
        5.0,
        "#d9c9a8",
        "#a9adb0",
        "brilho",
        base="#4a4a4a",
        window=0.6,
        wy=2.2,
        wh=1.7,
        ww=2.4,
        dado="#b5302a",
    )
    _truck(p, 1.9, -2.6, 0.30)
    for i in range(4):  # ganchos com uniforme
        x = -3.7 + i * 0.75
        p.box(x, 1.25, -5.0, 0.56, 1.0, 0.16, "#c9a24a", "tecido", 0.07)
        for y in (1.45, 1.8):
            p.box(x, y, -4.9, 0.58, 0.07, 0.03, "#f4f0c0", "brilho", 0.01)
        p.add(lathe(((0.26, 0), (0.17, 0.05), (0.13, 0.18), (0, 0.22)), 20), T(x, 2.42, -4.95), "#d8261f", 13)
    p.part("placa", -2.4, 3.1, -5.05, 2.6, 0.9, 0.06, "#b5302a", "madeira", text="QUARTEL CENTRAL")
    p.bench(-2.7, -3.9, 2.4)
    p.add(cylinder(0.07, 5, 0.01, 14), T(-0.75, 0, -4.2), "#e8b83a", 12)
    for i in range(2):  # mangueiras enroladas
        for q in range(4):
            p.add(
                tube(
                    tuple(
                        (math.cos(a) * (0.12 + q * 0.075), math.sin(a) * (0.12 + q * 0.075), 0)
                        for a in np.linspace(0, 6.284, 22)
                    ),
                    0.036,
                    7,
                ),
                T(-3.95 + i * 0.05, 0.42, -2.2 + i * 0.95) @ RY(1.2),
                "#e9dcc0",
                1,
            )
    p.tube_light(-1.5, 4.85, -2.5, 1.9).tube_light(1.6, 4.85, 0.6, 1.9)
    p.light(-0.6, 4.0, 1.6, (0.95, 0.97, 1.0), 2.8)
    p.sound = "eco"
    return p


def _predio(p: Place, x: float, z: float, w: float, floors: int, c: str, fire: bool = False) -> None:
    H = floors * 2.7 + 0.5
    p.box(x, 0, z - 2, w, H, 4, c, "tijolo" if fire else "reboco", 0.03)
    p.box(x, H, z - 2, w + 0.3, 0.35, 4.3, "#e6dcc6", "reboco", 0.03)
    n = max(2, int(w / 1.7))
    for f in range(floors):
        p.box(x, f * 2.7 + 0.05, z + 0.04, w + 0.1, 0.14, 0.14, "#e6dcc6", "reboco", 0.02)
        for i in range(n):
            wx = x + (i - (n - 1) / 2) * (w / n)
            if f == 0 and i == n // 2:
                p.part("porta", wx, 0, z + 0.05, 1.2, 2.3, 0.14, "#6d3a22", "madeira")
            else:
                p.part("janela", wx, f * 2.7 + 0.85, z + 0.05, 1.05, 1.35, 0.14, "#f0e6d2", "madeira")


def patio() -> Place:
    """Pátio do quartel, de dia: treino e cerimônia."""
    p = Place({**DAY, "side": -34, "height": 46})
    p.floor("#8d8f92", "asfalto", 120)
    for i in range(3):
        p.box(-1.6 + i * 1.6, 0.0, -4, 0.09, 0.012, 26, "#f4f4ee", "tecido", 0.004)
    p.box(0, 0, -15, 24, 6.2, 5, "#b5302a", "tijolo", 0.05)
    p.box(0, 6.2, -15, 24.5, 0.45, 5.4, "#efe6d2", "reboco", 0.05)
    for i in range(3):
        x = -7 + i * 7
        p.box(x, 0, -12.45, 4.9, 4.2, 0.2, "#efe6d2", "reboco", 0.04)
        p.box(x, 0, -12.36, 4.3, 3.9, 0.2, "#d9dde0" if i != 1 else "#1b1c20", "plastico", 0.03)
        for j in range(8 if i != 1 else 0):
            p.box(x, 0.3 + j * 0.47, -12.24, 4.2, 0.05, 0.04, "#9aa2aa", "plastico", 0.01)
    _truck(p, 0.0, -11.9, 0.0)
    p.part("placa", 0, 4.55, -12.4, 8.5, 1.35, 0.12, "#ffd23a", "madeira", text="CORPO DE BOMBEIROS")
    for x in (-10.5, 10.5):  # torre de treino
        p.box(x, 0, -9.5, 2.6, 9.5, 2.6, "#c9b28a", "madeira", 0.05)
        for f in range(3):
            p.box(x, 1.0 + f * 2.9, -8.15, 1.2, 1.5, 0.10, "#2a2320", "plastico", 0.03)
            p.box(x, 0.4 + f * 2.9, -8.1, 2.8, 0.15, 0.3, "#8a6a3a", "madeira", 0.02)
    for i in range(5):
        p.add(
            tube(
                tuple(
                    (math.cos(a) * 0.45, 0.13 + math.sin(a) * 0.0, math.sin(a) * 0.45)
                    for a in np.linspace(0, 6.284, 24)
                ),
                0.14,
                9,
            ),
            T(3.3, i * 0.25, -5.2),
            "#22242a",
            0,
        )
    for x in (-17, 17, -23, 23):
        p.part("tronco", x, 0, -13, 0.6, 3.6, 0.6, "#6b4a2c", "madeira")
        p.part("folhagem", x, 3, -13, 5.5, 4.4, 5, "#3f7f2c", "folha")
    p.flags(-7.5, ("#d8261f", "#ffd23a", "#ffffff"), 6.4, 18)
    p.sound = "rua"
    return p


def incendio() -> Place:
    p = Place(
        {
            **NIGHT,
            "zenith": "#141a3a",
            "horizon": "#5a2f2a",
            "sun": "#a9b8ff",
            "side": 40,
            "height": 40,
            "fog": 0.35,
        }
    )
    p.expo = 0.92
    p.floor("#5a5c62", "asfalto", 90)
    p.box(0, 0, -4.6, 60, 0.18, 2.6, "#8a8a88", "calcada", 0.03)
    _predio(p, 0, -6, 7.4, 4, "#b5623f", True)
    _predio(p, -8.4, -6.4, 7.6, 3, "#8fa3a8")
    _predio(p, 8.6, -6.4, 7.8, 5, "#c9ab7a")
    for x, y, k in (
        (-1.85, 6.6, 1.15),
        (0.0, 9.1, 1.3),
        (1.85, 8.9, 1.2),
        (-1.85, 9.0, 1.1),
        (1.85, 3.6, 0.9),
    ):  # fogo nas janelas
        for q in range(3):
            p.fire.append(
                (x + (q - 1) * 0.36, y - 0.35 + 0.1 * (q == 1), -5.75, k * (0.95 if q == 1 else 0.7))
            )
        p.light(x, y + 0.6, -4.7, (1.0, 0.42, 0.12), 2.6)
    for i in range(46):  # fumaça
        t = i / 46
        p.add(
            BALL,
            T(p.r.uniform(-2.6, 2.6) + t * 2.5, 11 + t * 11, -6.5 + p.r.uniform(-1, 1)) @ S(1.4 + 2.8 * t),
            "#17151a",
            0,
        )
    _truck(p, -5.0, -3.9, 1.15)
    p.box(0, 5.2, -5.4, 2.1, 0.12, 1.2, "#2b3138", "metal", 0.02)  # sacada
    for i in range(12):
        p.box(-1.0 + i * 0.182, 5.3, -4.84, 0.035, 0.95, 0.035, "#2b3138", "metal", 0.01)
    p.box(0, 6.22, -4.84, 2.1, 0.07, 0.07, "#2b3138", "metal", 0.02)
    p.light(-1.2, 3.0, 0.4, (1.0, 0.16, 0.10), 1.6).light(2.6, 3.0, 5.2, (1.0, 0.62, 0.36), 2.6).light(
        -3.0, 3.4, 5.4, (0.45, 0.56, 1.0), 2.4
    )
    for x in (4.3,):
        p.add(cylinder(0.08, 4.6, 0.02, 10), T(x, 0, -3.8), "#2b3138", 12)
        p.add(BALL, T(x, 4.65, -3.8) @ S(0.5), "#ffd89a", 9)
        p.light(x, 4.2, -3.2, (1.0, 0.72, 0.4), 1.6)
    p.particles, p.sound = "brasas", "fogo"
    return p


def dentro_fogo() -> Place:
    p = Place(
        {
            **NIGHT,
            "zenith": "#5a2a18",
            "horizon": "#7a3318",
            "sun": "#ffb070",
            "side": 38,
            "height": 42,
            "stars": False,
            "fog": 0.0,
        },
        True,
    )
    p.expo = 0.84
    p.room(5.6, -2.8, 4.0, "#6a4a3a", "#6b4326", "tabuas", base="#2a1a12")
    p.box(-1.95, 0, -2.55, 1.2, 2.2, 0.5, "#4a2f1e", "madeira", 0.04)
    p.box(1.6, 1.4, -2.72, 1.4, 1.5, 0.08, "#2a1a12", "madeira", 0.03)
    p.box(1.6, 1.5, -2.70, 1.2, 1.3, 0.08, "#ff8a3a", "luz", 0.02)
    p.box(0.9, 0.0, -1.9, 1.5, 0.12, 0.3, "#2a1a12", "madeira", 0.04, RZ(0.0))
    p.box(
        -0.3, 2.9, -1.2, 4.6, 0.24, 0.3, "#2a1a12", "madeira", 0.05, T(0.4, 0, 0) @ RZ(-0.34) @ T(0, -0.35, 0)
    )
    for x, z, k in (
        (-2.3, -1.6, 1.5),
        (-1.7, -2.2, 1.9),
        (2.2, -1.9, 1.7),
        (2.45, -0.9, 1.2),
        (-2.5, -0.5, 1.0),
        (0.4, -2.45, 1.3),
        (1.2, -2.3, 1.0),
    ):
        for q in range(3):
            p.fire.append((x + (q - 1) * 0.28, 0, z + 0.05 * q, k * (1 if q == 1 else 0.66)))
    for x, z in ((-1.8, -1.2), (2.1, -1.1), (0.3, -1.9)):
        p.light(x, 1.1, z, (1.0, 0.40, 0.10), 2.0)
    p.light(0.6, 2.6, 3.4, (1.0, 0.72, 0.50), 2.6)
    p.particles, p.sound = "brasas", "fogo"
    return p


# ------------------------------------------------------------------------------------- hospital
def corredor(night: bool = False) -> Place:
    p = Place({**(NIGHT if night else COLD), "side": -50, "height": 44, "stars": False}, True)
    p.room(
        5.0,
        -11,
        4.2,
        "#cfe0dc",
        "#b9c6c8",
        "brilho",
        base="#5a7a7a",
        dado="#5fa39a",
        front=8,
        window=-2.5,
        wy=1.6,
        wh=1.7,
        ww=2.2,
    )
    for z in (-7.5, -4.2, -0.8):
        p.box(2.44, 0, z, 0.10, 2.8, 1.45, "#f0f4f4", "plastico", 0.02)
        p.box(2.40, 0.02, z, 0.10, 2.65, 1.2, "#7fb8c4", "plastico", 0.03)
        p.box(2.35, 1.5, z, 0.06, 0.7, 0.35, "#dff2ff", "vidro", 0.02)
        p.box(2.36, 3.0, z, 0.06, 0.30, 0.9, "#2f7fd0", "plastico", 0.02)
    p.box(0, 0, -10.85, 2.6, 2.9, 0.12, "#f0f4f4", "plastico", 0.03)
    for s in (-1, 1):
        p.box(s * 0.62, 0.03, -10.76, 1.15, 2.75, 0.12, "#5fa3b8", "plastico", 0.03)
        p.add(cylinder(0.24, 0.04, 0.01, 22), T(s * 0.62, 1.85, -10.72) @ RX(math.pi / 2), "#e6f6ff", 13)
    p.part("placa", 0, 3.05, -10.8, 2.6, 0.72, 0.06, "#c4312f", "madeira", text="CIRURGIA")
    for i in range(3):  # cadeiras
        p.box(-1.95, 0.42, -6.0 + i * 0.75, 0.6, 0.08, 0.62, "#2f7fa8", "plastico", 0.03)
        p.box(-2.25, 0.5, -6.0 + i * 0.75, 0.08, 0.62, 0.62, "#2f7fa8", "plastico", 0.03)
        p.box(-1.95, 0, -6.0 + i * 0.75, 0.06, 0.42, 0.4, "#9aa4ac", "metal", 0.01)
    p.plant(-1.95, -8.3, 1.3)
    for z in (-8, -4.6, -1.2, 2.2):
        p.tube_light(0, 4.08, z, 1.5)
        p.light(0, 3.6, z, (0.86, 0.95, 1.0), 2.4 if night else 1.5)
    if night:
        p.expo = 0.95
    else:
        p.expo = 0.86
    p.sound = "hospital"
    return p


def balde(p: Place) -> Place:
    p.add(
        lathe(((0, 0), (0.20, 0), (0.26, 0.40), (0.23, 0.40), (0, 0.34)), 22), T(-1.25, 0, 0.35), "#f2b51f", 0
    )
    p.add(cylinder(0.215, 0.02, 0.005, 20), T(-1.25, 0.33, 0.35), "#9fd0e6", 13)
    p.part("prisma", 1.55, 0, -1.6, 0.55, 0.85, 0.35, "#ffd23a", "plastico")
    return p


def auditorio() -> Place:
    p = Place(
        {
            **NIGHT,
            "sun": "#ffe9c4",
            "zenith": "#4a2030",
            "horizon": "#6a3038",
            "side": 16,
            "height": 56,
            "stars": False,
        },
        True,
    )
    p.expo = 1.25
    p.floor("#8a5a34", "tabuas", 40)
    for i in range(26):  # cortina
        p.add(
            cylinder(0.30, 6.4, 0.02, 12),
            T(-6.6 + i * 0.53, 0, -3.6 + 0.10 * (i % 2)) @ S(1, 1, 0.7),
            "#a81f2c",
            1,
        )
    p.box(0, 5.4, -3.2, 14, 1.0, 0.3, "#7a1420", "tecido", 0.08)
    p.part("placa", 0, 3.35, -3.12, 4.6, 1.55, 0.08, "#1f5f8a", "madeira", text="MELHOR CIRURGIÃ DO ANO")
    p.box(1.35, 0, -0.35, 0.95, 1.12, 0.6, "#6d3f20", "madeira", 0.05)
    p.box(1.35, 1.12, -0.33, 1.1, 0.08, 0.75, "#8a5228", "madeira", 0.03)
    p.add(
        tube(((1.35, 1.18, -0.45), (1.35, 1.42, -0.42), (1.33, 1.52, -0.32)), 0.014, 7),
        np.eye(4),
        "#20242a",
        12,
    )
    p.add(BALL_S, T(1.33, 1.54, -0.29) @ S(0.09), "#20242a", 0)
    for s in (-1, 1):
        p.plant(s * 3.3, -2.5, 1.5)
        p.add(cylinder(0.03, 4.8, 0.005, 8), T(s * 4.3, 0, -1.5), "#22262c", 12)
        p.add(BALL, T(s * 4.2, 4.9, -1.3) @ S(0.5, 0.4, 0.4), "#fff2d0", 9)
    p.light(-1.6, 4.4, 2.8, (1.0, 0.90, 0.72), 6.0).light(2.4, 4.2, 2.4, (1.0, 0.82, 0.62), 5.0).light(
        0, 4.6, -1.8, (1.0, 0.66, 0.5), 4.0
    )
    p.particles, p.sound = "confete", "aplauso"
    return p


def mansao() -> Place:
    p = Place(
        {
            **GOLD,
            "sun": "#ffd9a0",
            "zenith": "#c9b08a",
            "horizon": "#ead2a8",
            "side": -60,
            "height": 32,
            "fog": 0,
        },
        True,
    )
    p.room(7.4, -3.4, 5.2, "#3f6a58", "#e6dccb", "brilho", base="#d9b25a", window=0.2, wy=1.0, wh=3.0, ww=2.2)
    for x in (-3.2, -1.2, 1.2, 3.2):
        p.add(cylinder(0.20, 5.0, 0.03, 20), T(x, 0, -3.2), "#f4ecdc", 13)
        p.box(x, 4.85, -3.2, 0.62, 0.22, 0.5, "#d9b25a", "metal", 0.03)
        p.box(x, 0, -3.2, 0.6, 0.24, 0.5, "#d9b25a", "metal", 0.03)
    p.picture(0, 2.35, -3.28, 1.5, 1.9, "#7a2f2f", "#4d7a2b", "#d9b25a")
    p.box(0, 0.0, 0.2, 4.2, 0.03, 2.8, "#8a1f2c", "tecido", 0.01)
    p.sofa(0.0, -1.55, 0.0, "#7a1f2c", 2.3)
    for s in (-1, 1):
        p.box(s * 2.2, 0, -1.5, 0.6, 0.85, 0.6, "#d9b25a", "metal", 0.03)
        p.add(
            lathe(((0, 0), (0.10, 0), (0.17, 0.22), (0.07, 0.42), (0.12, 0.52), (0, 0.5)), 20),
            T(s * 2.2, 0.85, -1.5),
            "#2f5f9a",
            13,
        )
        p.part("tufo", s * 2.2, 1.3, -1.5, 0.4, 0.5, 0.4, "#d9486a", "folha")
    for i in range(10):  # lustre
        a = i * 0.628
        p.add(
            BALL_S, T(math.cos(a) * 0.62, 4.0, math.sin(a) * 0.62 - 0.6) @ S(0.13, 0.20, 0.13), "#ffe2a0", 9
        )
        p.add(cylinder(0.02, 0.62, 0.004, 6), T(0, 4.0, -0.6) @ RY(-a) @ RZ(-math.pi / 2), "#d9b25a", 12)
    p.add(cylinder(0.03, 1.2, 0.005, 8), T(0, 4.0, -0.6), "#d9b25a", 12)
    p.light(0, 3.6, 0.6, (1.0, 0.78, 0.46), 2.4)
    p.sound = "relogio"
    return p


def recepcao() -> Place:
    p = Place({**COLD, "side": -54, "height": 40}, True)
    p.room(6.6, -3.6, 4.3, "#e2ece8", "#c4cfd0", "brilho", base="#5a8a8a", window=0.6, wy=1.4, wh=2.0, ww=2.2)
    p.box(1.0, 0, -1.7, 3.2, 1.12, 0.75, "#f4f6f6", "plastico", 0.05)
    p.box(1.0, 1.12, -1.65, 3.4, 0.08, 0.95, "#5fa3a0", "plastico", 0.03)
    p.box(1.0, 0.35, -1.30, 3.2, 0.24, 0.03, "#5fa3a0", "plastico", 0.01)
    p.box(1.95, 1.2, -1.75, 0.62, 0.44, 0.05, "#20262c", "plastico", 0.02)
    p.part("placa", 0.4, 2.85, -3.52, 3.4, 0.85, 0.06, "#2f8f8a", "madeira", text="HOSPITAL CENTRAL")
    for m in (box(0.62, 0.20, 0.08, 0.02, 1), box(0.20, 0.62, 0.08, 0.02, 1)):
        p.add(m, T(-2.3, 3.2, -3.5), "#e0263c", 13)
    p.plant(-2.75, -2.9, 1.5)
    p.box(-2.0, 0, -3.35, 1.1, 1.9, 0.4, "#b9d0d0", "plastico", 0.04)
    p.tube_light(-1.0, 4.18, -0.8, 1.7).tube_light(1.4, 4.18, 1.0, 1.7)
    p.light(0.4, 3.6, 1.8, (0.95, 0.98, 1.0), 2.0)
    p.expo = 0.86
    p.sound = "hospital"
    return p


def leito() -> Place:
    p = Place({**COLD, "side": -58, "height": 38}, True)
    p.room(
        6.0,
        -2.9,
        4.2,
        "#d5e4e6",
        "#b9c6c8",
        "brilho",
        base="#5a8a8a",
        window=-0.2,
        wy=1.5,
        wh=1.9,
        ww=2.0,
        dado="#8fc0bc",
    )
    M = T(0.35, 0, -1.05)  # cama com a cabeceira à esquerda
    p.box(0, 0.42, 0, 3.2, 0.16, 1.35, "#cfd6da", "metal", 0.04, M)
    p.box(0.05, 0.56, 0, 3.05, 0.22, 1.25, "#f7fafa", "tecido", 0.09, M)
    p.box(-1.60, 0.42, 0, 0.10, 1.05, 1.35, "#e9eef0", "plastico", 0.05, M)
    p.box(1.62, 0.42, 0, 0.10, 0.75, 1.35, "#e9eef0", "plastico", 0.05, M)
    p.box(-1.12, 0.74, 0, 0.72, 0.24, 1.0, "#ffffff", "tecido", 0.11, M)
    for x in (-1.4, 1.4):
        for z in (-0.5, 0.5):
            p.add(cylinder(0.03, 0.44, 0.005, 8), M @ T(x, 0, z), "#aab2b8", 12)
    p.box(2.35, 0, -2.3, 0.62, 1.15, 0.5, "#e9eef0", "plastico", 0.04)  # monitor
    p.box(2.35, 1.15, -2.25, 0.85, 0.62, 0.16, "#20262c", "plastico", 0.04)
    p.box(2.35, 1.21, -2.17, 0.74, 0.50, 0.03, "#0a2a22", "plastico", 0.01)
    pts = tuple(
        (2.02 + 0.66 * t, 1.46 + (0.16 * math.sin(t * 60) if 0.42 < t < 0.56 else 0), -2.14)
        for t in np.linspace(0, 1, 40)
    )
    p.add(tube(pts, 0.011, 5), np.eye(4), "#3aff9a", 9)
    p.add(cylinder(0.02, 2.3, 0.004, 8), T(-2.2, 0, -1.9), "#c4ccd2", 12)
    p.box(-2.2, 1.85, -1.85, 0.24, 0.42, 0.10, "#dff2ff", "brilho", 0.05)
    p.part("placa", 0.6, 2.7, -2.82, 1.4, 0.75, 0.05, "#2f8f8a", "madeira", text="LEITO 07")
    p.light(0.2, 3.4, 2.0, (0.95, 0.98, 1.0), 1.9)
    p.expo = 0.86
    p.sound = "monitor"
    return p


def flame_batch(p: Place) -> Batch:
    """Chamas animadas: três camadas por chama, cada uma no seu osso."""
    L = Batch()
    m = lathe(((0, 0), (0.30, 0.06), (0.44, 0.24), (0.36, 0.48), (0.17, 0.74), (0, 1.0)), 14)
    for i in range(len(p.fire)):
        for j, c in enumerate(("#ff4a10", "#ff8a1f", "#ffd65a")):
            L.add(m, np.eye(4), tuple(v * 0.75 for v in linear(c)), 9, i * 3 + j)
    return L


def flame_bones(p: Place, t: float) -> np.ndarray:
    out = []
    for i, (x, y, z, k) in enumerate(p.fire):
        for j, s in enumerate((1.0, 0.70, 0.42)):
            f = t * (9 + 2 * j) + i * 1.7 + j
            h = k * s * (1 + 0.16 * math.sin(f) + 0.10 * math.sin(f * 2.3))
            out.append(
                T(x, y, z + 0.10 * j * k) @ RZ(0.13 * math.sin(f * 0.8)) @ S(0.62 * k * s, h, 0.55 * k * s)
            )
    return np.array(out)
