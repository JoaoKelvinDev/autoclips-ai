"""Lugares das histórias (escola, hospital, praça, castelo, foguete...), no mesmo formato de ``kinds.py``."""

from __future__ import annotations

import math

from app.studio_art.diorama.kinds import KINDS, SWAY, WANDER, Plot, casa


def _corners(p: Plot, mesh: str, at: float = 0.5, scale: float = 1.0) -> None:
    for i, (sx, sz) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
        p.add(mesh, sx * (p.w / 2 - 1.8), sz * (p.d / 2 - 1.8), at + 0.08 * i, scale=scale)


def predio(p: Plot) -> None:
    p.add("building_b", -p.w * 0.27, -p.d * 0.16, 0.05, scale=1.45)
    p.add("building_a", p.w * 0.2, -p.d * 0.2, 0.25, scale=1.5)
    p.add("car_red", -p.w * 0.12, p.d * 0.36, 0.6, yaw=math.pi / 2, scale=1.3)
    p.add("lamp", p.w * 0.42, p.d * 0.36, 0.7, scale=1.3)
    p.add("bush", p.w * 0.05, p.d * 0.3, 0.75, scale=1.4)


def escola(p: Plot) -> None:
    p.add("school", -1.0, -p.d * 0.2, 0.05, scale=1.4)
    for i in range(5):
        p.add("bush", -p.w / 2 + 2 + i * (p.w - 4) / 4, p.d * 0.22, 0.45 + 0.05 * i)
    p.add("bench", -p.w * 0.3, p.d * 0.4, 0.7, scale=1.2)
    p.add("ball", p.w * 0.25, p.d * 0.4, 0.85, scale=1.4)


def hospital(p: Plot) -> None:
    p.add("hospital", 0, -p.d * 0.18, 0.05, scale=1.5)
    p.add("car_white", p.w * 0.3, p.d * 0.34, 0.55, yaw=-math.pi / 2, scale=1.4)
    p.add("lamp", -p.w * 0.42, p.d * 0.3, 0.7, scale=1.3)
    p.add("bench", -p.w * 0.2, p.d * 0.38, 0.75, scale=1.2)


def igreja(p: Plot) -> None:
    p.add("church", 0, -p.d * 0.14, 0.05, scale=1.25)
    _corners(p, "bush", 0.45, 1.5)
    for i, x in enumerate((-p.w * 0.26, p.w * 0.26)):
        p.add("bench", x, p.d * 0.32, 0.7 + 0.08 * i, scale=1.2)


def praca(p: Plot) -> None:
    p.add("fountain", 0, -0.5, 0.05, scale=1.35)
    _corners(p, "tree", 0.25)
    for i, x in enumerate((-p.w * 0.27, p.w * 0.27)):
        p.add("bench", x, p.d * 0.05, 0.55 + 0.08 * i, yaw=-math.copysign(math.pi / 2, x), scale=1.3)
        p.add("lamp", x, -p.d * 0.36, 0.7 + 0.08 * i, scale=1.2)


def rio(p: Plot) -> None:
    p.add("pond", 0, -p.d * 0.14, 0.05, scale=(p.w - 0.4, 1.0, p.d * 0.6))
    p.add("pier", p.w * 0.24, p.d * 0.16, 0.3, scale=(1, 1, 0.7))
    p.add("boat", -p.w * 0.12, -p.d * 0.14, 0.45, y=0.3, yaw=1.9, scale=1.15)
    for i in range(5):
        motion = (WANDER, i * 1.4, 1.2, 0.45)
        p.add("fish", -p.w * 0.3 + i * 2.2, -p.d * 0.2, 0.6 + 0.05 * i, y=0.35, scale=1.2, motion=motion)
    for i in range(4):
        p.add("stone", -p.w / 2 + 1.5 + i * 1.9, p.d * 0.28, 0.5 + 0.05 * i, yaw=i * 1.3, scale=0.9)


def mata(p: Plot) -> None:
    for i, z in enumerate(p.rows(3.2)):
        for x in p.cols(3.3):
            jx, jz = p.rng.uniform(-0.7, 0.7), p.rng.uniform(-0.6, 0.6)
            mesh = p.rng.choice(("pine", "tree", "tree2"))
            at, scale = 0.6 * (x / p.w + 0.5) + 0.05 * i, p.rng.uniform(0.95, 1.35)
            motion = (SWAY, x + z, 0.015, 0)
            p.add(mesh, x + jx, z + jz, at, yaw=p.rng.uniform(0, 6), scale=scale, motion=motion)
    for i in range(5):
        p.add("mushroom", -p.w / 2 + 2 + i * 3.4, p.d / 2 - 0.6, 0.75 + 0.04 * i, scale=1.2)


def castelo(p: Plot) -> None:
    p.add("castle", 0, -p.d * 0.12, 0.05, scale=1.35)
    for i, x in enumerate((-p.w * 0.38, p.w * 0.38)):
        p.add("tree", x, p.d * 0.3, 0.5 + 0.1 * i, scale=1.1)


def caverna(p: Plot) -> None:
    p.add("cave", 0, -p.d * 0.16, 0.05, scale=1.35)
    for i in range(6):
        x = (-1) ** i * (p.w * 0.2 + i * 0.9)
        p.add("stone", x, p.d * (0.22 + 0.04 * (i % 3)), 0.4 + 0.05 * i, yaw=i, scale=1.1)
    p.add("chest", p.w * 0.12, p.d * 0.34, 0.85, yaw=-0.4, scale=1.4)


def fabrica(p: Plot) -> None:
    p.add("factory", -0.5, -p.d * 0.1, 0.05, scale=1.4)
    for i in range(4):
        p.add("crate_orange", -p.w * 0.35 + i * 2.2, p.d * 0.4, 0.55 + 0.06 * i, scale=1.4)
    p.add("truck", p.w * 0.32, p.d * 0.36, 0.8, yaw=-math.pi / 2, scale=1.35)


def oficina(p: Plot) -> None:
    p.add("garage", 0, -p.d * 0.16, 0.05, scale=1.6)
    p.add("car_blue", -p.w * 0.17, p.d * 0.12, 0.45, scale=1.4)
    p.add("car_white", p.w * 0.36, p.d * 0.3, 0.65, yaw=-0.5, scale=1.4)


def futebol(p: Plot) -> None:
    white = "slab:#FFFFFF"
    for x in (-p.w / 2 + 0.8, 0, p.w / 2 - 0.8):
        p.add(white, x, 0, 0.05, y=0.06, scale=(0.18, 0.03, p.d - 1.2))
    for z in (-p.d / 2 + 0.6, p.d / 2 - 0.6):
        p.add(white, 0, z, 0.1, y=0.06, scale=(p.w - 1.4, 0.03, 0.18))
    for i, s in enumerate((-1, 1)):
        p.add("goal", s * (p.w / 2 - 1.2), 0, 0.3 + 0.1 * i, yaw=-s * math.pi / 2, scale=1.35)
    p.add("ball", 1.2, 0.8, 0.6, scale=1.5, motion=(WANDER, 0.3, 1.6, 0.4))


def foguete(p: Plot) -> None:
    p.add("slab:#7B8290", 0, -0.5, 0.0, y=0.05, scale=(8, 0.3, 8))
    p.add("rocket", 0, -0.5, 0.15, y=0.35, scale=1.55)
    p.add("dome", -p.w * 0.36, -p.d * 0.2, 0.45, scale=0.8)
    p.add("rover", p.w * 0.34, p.d * 0.2, 0.65, yaw=-0.7, scale=1.4)


def acampamento(p: Plot) -> None:
    p.add("tent", -p.w * 0.24, -p.d * 0.14, 0.05, yaw=0.35, scale=1.6)
    p.add("tent", p.w * 0.27, -p.d * 0.2, 0.2, yaw=-0.4, scale=1.4)
    p.add("campfire", 0.4, p.d * 0.16, 0.45, scale=1.5)
    for i, x in enumerate((-p.w * 0.42, 0.5, p.w * 0.43)):
        p.add("pine", x, -p.d * 0.42, 0.6 + 0.07 * i, scale=1.3)


def porto(p: Plot) -> None:
    p.add("pond", 0, -p.d * 0.08, 0.02, scale=(p.w - 0.4, 1.0, p.d * 0.74))
    p.add("pier", 0, 0, 0.2, scale=(1.2, 1, 1))
    for i, (x, z, yaw) in enumerate(((-0.27, -0.15, 0.4), (0.28, -0.22, -0.3), (0.3, 0.14, 2.4))):
        p.add("boat", p.w * x, p.d * z, 0.4 + 0.12 * i, y=0.3, yaw=yaw, scale=1.2)


def farol(p: Plot) -> None:
    p.add("lighthouse", p.w * 0.12, -p.d * 0.16, 0.05, scale=1.3)
    p.add("cottage", -p.w * 0.26, -p.d * 0.12, 0.35, scale=1.2)
    for i in range(6):
        p.add("stone", p.w * (0.02 + 0.075 * i), p.d * 0.22, 0.5 + 0.05 * i, yaw=i, scale=1.2)


def vila(p: Plot) -> None:
    for i, (x, z, yaw) in enumerate(((-0.3, -0.22, 0.2), (0.04, -0.28, 0), (0.33, -0.18, -0.25))):
        p.add("cottage", p.w * x, p.d * z, 0.05 + 0.15 * i, yaw=yaw, scale=1.3)
    p.add("tree", -p.w * 0.42, p.d * 0.22, 0.55)
    for i in range(3):
        motion = (WANDER, i * 2.0, 1.0, 0.1)
        p.add("chicken", p.w * (-0.1 + 0.15 * i), p.d * 0.24, 0.65 + 0.07 * i, scale=1.1, motion=motion)


def restaurante(p: Plot) -> None:
    p.add("shop", 0, -p.d / 2 + 3.6, 0.05, scale=1.5)
    for i, (x, z) in enumerate(((-0.3, 0.12), (0, 0.16), (0.3, 0.12), (-0.16, 0.38), (0.16, 0.38))):
        p.add("table", p.w * x, p.d * z, 0.4 + 0.08 * i, scale=1.25)


def cavalos(p: Plot) -> None:
    p.add("shed", -p.w * 0.14, -p.d / 2 + 2.6, 0.0, scale=1.1)
    for i in range(5):
        x, z = p.rng.uniform(-p.w / 2 + 2.5, p.w / 2 - 2.5), -0.5 + (i % 3) * 2.4
        p.add("horse", x, z, 0.2 + 0.09 * i, scale=1.2, motion=(WANDER, i * 1.4, 1.0, 0.04))


def animais(p: Plot) -> None:
    p.add("shop", 0, -p.d / 2 + 3.8, 0.05, scale=1.5)
    for i in range(9):
        x, z = p.rng.uniform(-p.w / 2 + 1.8, p.w / 2 - 1.8), p.rng.uniform(p.d * 0.05, p.d / 2 - 1)
        motion = (WANDER, i * 1.2, 0.8, 0.08)
        p.add("cat" if i % 3 == 0 else "dog", x, z, 0.3 + 0.06 * i, scale=1.3, motion=motion)


KINDS.update(
    {
        "casa": ("Casa (moradia ou para alugar)", "#A6DC80", casa),
        "predio": ("Prédios, apartamento, escritório", "#C9CCC6", predio),
        "escola": ("Escola, curso, faculdade", "#B9DE8E", escola),
        "hospital": ("Hospital, clínica, posto de saúde", "#C9D8D2", hospital),
        "igreja": ("Igreja, capela", "#B4DE86", igreja),
        "praca": ("Praça, parque", "#A9DE84", praca),
        "rio": ("Rio, lago, açude", "#C2DB8A", rio),
        "mata": ("Mata, floresta", "#6FB455", mata),
        "castelo": ("Castelo, palácio", "#A5D874", castelo),
        "caverna": ("Caverna, mina, gruta", "#A9A08C", caverna),
        "fabrica": ("Fábrica, indústria", "#C4C2B6", fabrica),
        "oficina": ("Oficina mecânica, garagem", "#BFC3C7", oficina),
        "futebol": ("Campo de futebol", "#5DBB4E", futebol),
        "foguete": ("Foguete, base espacial", "#A19DB8", foguete),
        "acampamento": ("Acampamento com fogueira", "#93CC68", acampamento),
        "porto": ("Porto, cais com barcos", "#E3CF98", porto),
        "farol": ("Farol, costa", "#D9CFA0", farol),
        "vila": ("Vila, casinhas simples", "#AEDB7E", vila),
        "restaurante": ("Restaurante, bar, café", "#DCCFB4", restaurante),
        "cavalos": ("Cavalos, haras", "#B4DE72", cavalos),
        "animais": ("Pet shop, abrigo de cães e gatos", "#C6DDA0", animais),
    }
)
