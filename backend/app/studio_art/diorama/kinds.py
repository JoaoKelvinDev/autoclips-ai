"""O que nasce em cada lugar da história. Cada tipo recebe um ``Plot`` e planta os objetos em ondas."""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

# Movimentos (interpretados no shader): (tipo, fase, a, b)
STILL = (0.0, 0.0, 0.0, 0.0)
WANDER, DRIVE, SWAY, IDLE, WALK = 1.0, 2.0, 3.0, 4.0, 5.0
FOREVER = 1e6


@dataclass(slots=True)
class Stage:
    """Instâncias por malha. ``birth``/``death`` em segundos do vídeo."""

    items: dict[str, list[tuple[float, ...]]] = field(default_factory=dict)
    meshes: dict[str, np.ndarray] = field(default_factory=dict)  # feitas na hora, só desta história

    def add(
        self,
        mesh: str,
        x: float,
        z: float,
        *,
        y: float = 0.0,
        yaw: float = 0.0,
        scale: float | tuple[float, float, float] = 1.0,
        birth: float = -10.0,
        death: float = FOREVER,
        motion: tuple[float, float, float, float] = STILL,
    ) -> None:
        s = (scale, scale, scale) if isinstance(scale, (int, float)) else scale
        self.items.setdefault(mesh, []).append((x, y, z, yaw, *s, birth, death, *motion))

    def arrays(self) -> dict[str, np.ndarray]:
        return {k: np.asarray(v, dtype="f4") for k, v in self.items.items()}


@dataclass(slots=True)
class Plot:
    stage: Stage
    cx: float
    cz: float
    w: float  # largura útil
    d: float  # profundidade útil
    start: float
    grow: float  # segundos até tudo ter brotado
    rng: random.Random
    turn: float = 0.0  # giro do lugar inteiro
    early: float | None = None  # quando o principal (prédio, lago) já aparece, antes da cena

    def add(self, mesh: str, x: float, z: float, at: float, **kw) -> None:  # noqa: ANN003
        """``at``: momento do crescimento (0–1)."""
        birth = self.start + self.grow * max(0.0, min(1.0, at))
        if self.early is not None and at <= 0.3:
            birth = min(birth, self.early + at)
        c, s = math.cos(self.turn), math.sin(self.turn)
        yaw = kw.pop("yaw", 0.0) + self.turn
        self.stage.add(mesh, self.cx + c * x + s * z, self.cz - s * x + c * z, birth=birth, yaw=yaw, **kw)

    def rows(self, step: float, margin: float = 0.0) -> list[float]:
        n = max(1, int((self.d - margin) // step))
        return [(i - (n - 1) / 2) * step for i in range(n)]

    def cols(self, step: float, margin: float = 0.0) -> list[float]:
        n = max(1, int((self.w - margin) // step))
        return [(i - (n - 1) / 2) * step for i in range(n)]


def _beds(p: Plot, crop: str, scale: float = 1.0) -> None:
    rows, cols = p.rows(2.3, 1), p.cols(1.35, 2)
    for i, z in enumerate(rows):
        p.add("bed", 0, z, 0.25 * i / len(rows), scale=(p.w - 1.5, 1, 1))
        for j, x in enumerate(cols):
            p.add(
                crop,
                x + p.rng.uniform(-0.1, 0.1),
                z,
                0.3 + 0.6 * (j / len(cols) * 0.7 + i / len(rows) * 0.3),
                y=0.3,
                yaw=p.rng.uniform(0, 6),
                scale=scale * p.rng.uniform(0.85, 1.15),
                motion=(SWAY, p.rng.uniform(0, 6), 0.05, 0),
            )


def _crates(p: Plot, mesh: str, n: int = 4) -> None:
    for i in range(n):
        p.add(mesh, p.w / 2 - 1.6 - (i % 2) * 2.1, p.d / 2 - 1.4 - (i // 2) * 1.6, 0.85 + 0.04 * i, scale=1.5)


def horta(p: Plot) -> None:
    _beds(p, "sprout")


def alface(p: Plot) -> None:
    _beds(p, "lettuce", 1.15)


def morango(p: Plot) -> None:
    _beds(p, "strawberry", 1.1)


def milho(p: Plot) -> None:
    for i, z in enumerate(p.rows(2.0, 1)):
        for x in p.cols(1.3, 1.5):
            p.add(
                "corn",
                x,
                z,
                0.75 * (x / p.w + 0.5) + 0.03 * i,
                yaw=p.rng.uniform(0, 6),
                scale=p.rng.uniform(0.95, 1.2),
                motion=(SWAY, x * 0.4 + z, 0.05, 0),
            )


def _birds(p: Plot, mesh: str, n: int, scale: float) -> None:
    p.add("shed", p.w * 0.18, -p.d / 2 + 2.6, 0.0, scale=1.15)
    for i in range(n):
        x, z = p.rng.uniform(-p.w / 2 + 1.6, p.w / 2 - 1.6), p.rng.uniform(-p.d * 0.12, p.d / 2 - 1.4)
        motion = (WANDER, p.rng.uniform(0, 6.28), p.rng.uniform(0.5, 1.2), 0.12)
        p.add(mesh, x, z, 0.2 + 0.55 * i / n, scale=scale * p.rng.uniform(0.9, 1.15), motion=motion)
    for i in range(6):
        x, z = -p.w / 2 + 1.6 + (i % 2) * 2.1, -p.d / 2 + 2 + (i // 2 % 2) * 2.1
        p.add("egg_tray", x, z, 0.78 + 0.035 * i, y=0.35 * (i // 4), scale=1.15)


def galinhas(p: Plot) -> None:
    _birds(p, "chicken", 26, 1.25)


def codornas(p: Plot) -> None:
    _birds(p, "quail", 44, 0.95)


def maracuja(p: Plot) -> None:
    for i, z in enumerate(p.rows(3.0, 1)):
        for x in p.cols(3.0, 1.5):
            p.add("post", x, z, 0.25 * (x / p.w + 0.5))
        for x in p.cols(1.05, 2):
            at = 0.28 + 0.4 * (x / p.w + 0.5) + 0.02 * i
            p.add("vine", x, z, at, yaw=p.rng.uniform(0, 6), motion=(SWAY, x, 0.02, 0))
        for x in p.cols(2.1, 2):
            fruit = "fruit_purple" if p.rng.random() < 0.3 else "fruit_yellow"
            p.add(fruit, x + p.rng.uniform(-0.4, 0.4), z + 0.5, p.rng.uniform(0.7, 0.98), y=1.05, scale=1.3)


def _orchard(p: Plot, tree: str, crate: str) -> None:
    for i, z in enumerate(p.rows(4.6)):
        for x in p.cols(4.4):
            p.add(
                tree,
                x,
                z,
                0.7 * (x / p.w + 0.5) + 0.04 * i,
                yaw=p.rng.uniform(0, 6),
                scale=p.rng.uniform(0.85, 1.0),
                motion=(SWAY, x + z, 0.015, 0),
            )
    _crates(p, crate, 4)


def laranja(p: Plot) -> None:
    _orchard(p, "orange_tree", "crate_orange")


def maca(p: Plot) -> None:
    _orchard(p, "apple_tree", "crate_red")


def minhocario(p: Plot) -> None:
    for i, z in enumerate(p.rows(2.6, 2)):
        for j, x in enumerate(p.cols(3.7, 0.5)):
            p.add("worm_box", x, z + 0.8, 0.12 * i + 0.1 * j)
    for i in range(8):
        x = -p.w / 2 + 1.5 + (i % 4) * 1.15
        p.add("sack", x, -p.d / 2 + 1, 0.75 + 0.03 * i, y=0.75 * (i // 4), scale=1.1)


def estufa(p: Plot) -> None:
    for i, x in enumerate((-p.w / 4, p.w / 4)):
        for k in (-1, 0, 1):
            p.add("bed", x + k * 2, 0, 0.1 + 0.05 * k, yaw=math.pi / 2, scale=(p.d * 0.66, 1, 1))
            for z in p.rows(1.3, p.d * 0.4):
                p.add("lettuce", x + k * 2, z, 0.45 + 0.35 * p.rng.random(), y=0.3)
        p.add("greenhouse", x, 0, 0.2 + 0.15 * i, scale=(1, 1, p.d * 0.08))


def peixes(p: Plot) -> None:
    for i, x in enumerate((-p.w / 4, p.w / 4)):
        p.add("pond", x, -0.5, 0.05 + 0.15 * i, scale=(p.w / 2 - 1.2, 1.3, p.d - 3.5))
        for _ in range(9):
            fx, fz = x + p.rng.uniform(-p.w / 6, p.w / 6), p.rng.uniform(-p.d / 3.6, p.d / 3.6)
            motion = (WANDER, p.rng.uniform(0, 6), p.rng.uniform(0.6, 1.3), 0.45)
            p.add("fish", fx, fz, p.rng.uniform(0.4, 0.8), y=0.45, scale=1.25, motion=motion)


def leite(p: Plot) -> None:
    p.add("shed", -p.w * 0.16, -p.d / 2 + 2.6, 0.0, scale=1.1)
    p.add("trough", p.w * 0.2, p.d / 2 - 2, 0.2, scale=1.2)
    for i in range(7):
        x = p.rng.uniform(-p.w / 2 + 2.5, p.w / 2 - 2.5)
        motion = (WANDER, i * 1.3, 0.8, 0.02)
        p.add("cow", x, -1.5 + (i % 3) * 3.0, 0.2 + 0.07 * i, scale=1.15, motion=motion)
    for i in range(6):
        x, z = p.w / 2 - 1.2 - (i % 3) * 1.1, -p.d / 2 + 1.4 + (i // 3) * 1.2
        p.add("milk_can", x, z, 0.75 + 0.04 * i, scale=1.25)


def porcos(p: Plot) -> None:
    p.add("shed", p.w * 0.16, -p.d / 2 + 2.6, 0.0, scale=1.1)
    p.add("trough", -p.w * 0.2, p.d / 2 - 2, 0.2, scale=1.2)
    for i in range(12):
        x, z = p.rng.uniform(-p.w / 2 + 2, p.w / 2 - 2), p.rng.uniform(-p.d * 0.1, p.d / 2 - 2.5)
        p.add("pig", x, z, 0.2 + 0.05 * i, scale=1.15, motion=(WANDER, i * 1.1, 0.9, 0.05))


def abelhas(p: Plot) -> None:
    for i, z in enumerate(p.rows(3.6, 2)):
        for j, x in enumerate(p.cols(3.2, 1)):
            p.add("hive", x, z, 0.1 * i + 0.09 * j, scale=1.15)
            for _ in range(3):
                motion = (WANDER, p.rng.uniform(0, 6), 1.4, 0.5)
                at, y = 0.5 + 0.3 * p.rng.random(), p.rng.uniform(1.6, 3)
                p.add("bee", x, z + 0.6, at, y=y, scale=1.6, motion=motion)
    for i in range(8):
        x = p.w / 2 - 1 - (i % 4) * 0.95
        p.add("jar", x, p.d / 2 - 1.2, 0.75 + 0.03 * i, y=0.95 * (i // 4), scale=1.25)


def casa(p: Plot) -> None:
    p.add("house", 0, -1.0, 0.05, scale=1.75)
    for i, x in enumerate((-p.w / 2 + 2, p.w / 2 - 2)):
        p.add("tree", x, -p.d / 2 + 2.5, 0.35 + 0.1 * i)
        p.add("bush", x, p.d / 2 - 2.5, 0.5 + 0.1 * i, scale=1.4)
    p.add("sign", p.w * 0.27, p.d / 2 - 2, 0.75, scale=1.3)


def loja(p: Plot) -> None:
    p.add("shop", 0, -p.d / 2 + 4.6, 0.05, scale=1.7)
    for i in range(6):
        crate = ("crate_red", "crate_orange", "crate_green")[i % 3]
        p.add(crate, -p.w / 2 + 2 + i * (p.w - 4) / 5, p.d / 2 - 2.2, 0.4 + 0.06 * i, scale=1.35)


def feira(p: Plot) -> None:
    for i, z in enumerate((-p.d / 5, p.d / 4.5)):
        for j, x in enumerate(p.cols(4.6)):
            p.add("stall", x, z, 0.15 * i + 0.14 * j, scale=1.2)


def food_truck(p: Plot) -> None:
    p.add("food_truck", 0, -p.d * 0.12, 0.05, scale=2.0)
    for i, x in enumerate((-p.w * 0.3, 0, p.w * 0.3)):
        p.add("trough", x, p.d * 0.3, 0.4 + 0.08 * i, scale=(0.8, 1.4, 1.4))


def solar(p: Plot) -> None:
    for i, z in enumerate(p.rows(3.2, 1)):
        for j, x in enumerate(p.cols(4.0)):
            p.add("solar", x, z, 0.12 * i + 0.1 * j, scale=1.1)


# chave: (nome para a pessoa/IA, cor do chão, construtor)
KINDS: dict[str, tuple[str, str, Callable[[Plot], None]]] = {
    "horta": ("Horta (cheiro-verde, temperos)", "#86D486", horta),
    "alface": ("Folhas (alface, couve, rúcula)", "#8AD69B", alface),
    "morango": ("Morango", "#A9DE84", morango),
    "milho": ("Milho", "#C4DB72", milho),
    "galinhas": ("Galinhas e ovos", "#CBDD78", galinhas),
    "codornas": ("Codornas e ovos", "#C6D96A", codornas),
    "maracuja": ("Maracujá na espaldeira", "#AEE07A", maracuja),
    "laranja": ("Laranja, limão (pomar)", "#A2D96C", laranja),
    "maca": ("Maçã, acerola (pomar)", "#A2D96C", maca),
    "minhocario": ("Minhocário (húmus)", "#BDC07C", minhocario),
    "estufa": ("Estufa", "#9ED8A0", estufa),
    "peixes": ("Tanque de peixes", "#B6DB8A", peixes),
    "leite": ("Vacas leiteiras", "#B4DE72", leite),
    "porcos": ("Porcos", "#CDBE8C", porcos),
    "abelhas": ("Abelhas e mel", "#B9E082", abelhas),
    "casa": ("Casa para alugar", "#A6DC80", casa),
    "loja": ("Loja, mercadinho", "#D8D2C0", loja),
    "feira": ("Barracas de feira", "#DCCFA8", feira),
    "food_truck": ("Food truck, lanches", "#D8D2C0", food_truck),
    "solar": ("Placas de energia solar", "#B9D98C", solar),
}
