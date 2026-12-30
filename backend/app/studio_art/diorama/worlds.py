"""Ambientes da maquete: o mundo aberto da história, a hora do dia e o clima."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

from app.studio_art.diorama.kinds import IDLE, STILL, SWAY, Stage

FALL = 6.0  # movimento "chuva/neve" (shader)
FALL_BOX, FALL_TOP = 90.0, 46.0  # mesmos números do shader


@dataclass(frozen=True, slots=True)
class World:
    label: str
    ground: str
    field: str
    path: str
    low: tuple[str, ...]  # espalhado em volta (repetir = mais comum)
    tall: tuple[str, ...] = ()  # só atrás e dos lados: na frente taparia a câmera
    count: int = 170
    space: float = 22.0  # distância mínima entre as peças, ao quadrado
    trail: float = 1.5  # meia largura da trilha (na cidade, é uma rua)
    tint: float = 0.0  # quanto o chão dos lugares puxa para a cor deste mundo
    sea: bool = False  # mar atrás de tudo
    castle: bool = False
    reach: dict[str, float] = field(default_factory=dict)  # malha criada pela IA → meia largura
    moves: dict[str, tuple] = field(default_factory=dict)  # malha criada pela IA → movimento


WORLDS: dict[str, World] = {
    "sitio": World(
        "Sítio, roça, fazenda", "#84CC4E", "#A5DE68", "#D8AE6C",
        ("tree", "tree", "tree2", "bush"),
    ),
    "cidade": World(
        "Cidade, bairro, rua", "#BFC4BC", "#D3D6CD", "#6B7079",
        ("tree", "tree2", "lamp", "bush"), ("building_a", "building_b", "building_c", "building_d"),
        150, 62.0, 2.8,
    ),
    "praia": World(
        "Praia, litoral", "#F1D99C", "#F7E6B6", "#E2C88E",
        ("palm", "palm", "palm", "umbrella", "stone", "bush"), (), 110, 40.0, 1.5, 0.5, sea=True,
    ),
    "sertao": World(
        "Sertão, deserto, seca", "#DBA864", "#E6BC80", "#C99556",
        ("cactus", "cactus", "dry_tree", "stone", "dry_tree"), (), 130, 34.0, 1.5, 0.55,
    ),
    "floresta": World(
        "Floresta, mata fechada", "#5DA648", "#8CCB62", "#B9955C",
        ("pine", "tree", "pine", "tree2", "bush", "mushroom", "stone"), (), 300, 13.0,
    ),
    "neve": World(
        "Neve, montanha gelada", "#E6EEF6", "#F6FAFE", "#CFDAE5",
        ("snow_pine", "snow_pine", "snow_pine", "snow_pine", "stone", "snowman"), (), 170, 24.0, 1.5, 0.8,
    ),
    "reino": World(
        "Reino medieval, conto de fadas", "#83C257", "#A8DB78", "#C7B289",
        ("tree", "tree2", "pine", "bush", "stone"), ("cottage",), 170, 26.0, 1.7, castle=True,
    ),
    "espaco": World(
        "Espaço, lua, outro planeta", "#8C88A6", "#A6A2BF", "#74708C",
        ("crater", "stone"), ("dome", "rocket"), 100, 48.0, 1.5, 0.75,
    ),
}  # fmt: skip

# hora: (nome, luz do ambiente, sol, quanto as janelas acendem)
TIMES: dict[str, tuple[str, tuple, tuple, float]] = {
    "dia": ("Dia", (1.0, 1.0, 1.0), (1.0, 1.0, 1.0), 0.0),
    "entardecer": ("Fim de tarde", (0.94, 0.82, 0.84), (1.15, 0.80, 0.54), 0.6),
    "noite": ("Noite", (0.74, 0.78, 1.02), (0.42, 0.50, 0.72), 1.0),
}
WEATHERS: dict[str, str] = {"limpo": "Tempo bom", "chuva": "Chuva", "neve": "Neve caindo"}
_PLANTS = ("tree", "tree2", "bush", "palm", "pine", "snow_pine")
_UPRIGHT = ("lamp", "umbrella", "snowman")


def light(time: str, weather: str) -> tuple[float, ...]:
    """(ambiente RGB, sol RGB, brilho das janelas): 7 números, fáceis de misturar entre as cenas."""
    _, ambient, sun, glow = TIMES[time]
    if weather == "chuva":
        r, g, b = ambient
        ambient, sun, glow = (r * 0.8, g * 0.86, b * 0.95), tuple(c * 0.35 for c in sun), max(glow, 0.45)
    elif weather == "neve":
        sun = tuple(c * 0.7 for c in sun)
    return (*ambient, *sun, glow)


DAY = light("dia", "limpo")


def surroundings(
    stage: Stage,
    w: World,
    rng: random.Random,
    places: list[tuple[float, float]],
    spots: list[tuple[float, float]],
) -> None:
    """A natureza (ou a cidade) em volta e também entre os lugares; trilha e cenas ficam livres."""
    points = [*places, *spots]
    xs, zs = zip(*points, strict=True)
    left, right, near = min(xs) - 62, max(xs) + 62, max(zs) + 36
    far, middle = min(zs) - 12, (min(xs) + max(xs)) / 2
    back, placed = far - 62, []
    if w.sea:  # o mar fica atrás de tudo
        shore = far - 5
        back = shore + 3
        for color, z, y in (("#FFFFFF", 60, -0.02), ("#7FD3EC", 61, 0.0), ("#35A7DB", 66, 0.02)):
            stage.add(f"slab:{color}", middle, shore - z, y=y, scale=(900, 0.05, 123))
        for i in range(6):
            x, z = middle - 62 + 25 * i + rng.uniform(-6, 6), shore - 16 - rng.uniform(0, 34)
            stage.add("boat", x, z, yaw=rng.uniform(0, 6), scale=1.5, motion=(IDLE, i, 0, 0))
    elif w.castle:
        x0, z0 = middle + rng.uniform(-14, 14), far - 18
        stage.add("castle", x0, z0, scale=2.4)
        placed += [(x0 + dx, z0 + dz) for dx in range(-12, 13, 4) for dz in range(-8, 13, 4)]
    area = (right - left) * (near - back)
    count = round(w.count * min(1.8, area / 18000))
    for _ in range(count * 6):
        x, z = rng.uniform(left, right), rng.uniform(back, near)
        clear = min((math.hypot(x - a, (z - b) * 1.15) for a, b in places), default=99.0)
        if clear < 11.5:
            continue
        tall = bool(w.tall) and clear > 17 and z < near - 40 and rng.random() < 0.7
        mesh = rng.choice(w.tall if tall else w.low)
        half = 1.25 * w.reach.get(mesh, 0.0)  # casa e prédio criados pela IA precisam de mais folga
        room = max(8.0 if tall else 4.0, 3.2 + half)
        if clear < 9.5 + half or any((x - a) ** 2 + (z - b) ** 2 < room**2 for a, b in spots):
            continue
        gap = 90.0 if tall else w.space
        if any((x - a) ** 2 + (z - b) ** 2 < gap for a, b in placed):
            continue
        placed.append((x, z))
        scale = rng.uniform(1.3, 1.8) if tall else rng.uniform(0.85, 1.45)
        if tall:
            yaw = rng.choice((0.0, 0.0, math.pi / 2, -math.pi / 2)) + rng.uniform(-0.2, 0.2)
        else:
            yaw = 0.0 if mesh in _UPRIGHT else rng.uniform(0, 6)
        if mesh in w.reach:  # já vem na medida certa
            scale = rng.uniform(0.85, 1.15)
        motion = (SWAY, x + z, 0.012, 0) if mesh in _PLANTS else STILL
        if mesh in w.moves:
            motion = (w.moves[mesh][0], x + z, *w.moves[mesh][2:])
        stage.add(mesh, x, z, yaw=yaw, scale=scale, motion=motion)
        if len(placed) >= count:
            break


def falling(stage: Stage, weather: str, start: float, end: float, rng: random.Random) -> None:
    """Chuva ou neve entre ``start`` e ``end``; as gotas acompanham a câmera (shader)."""
    if weather == "limpo":
        return
    mesh, n, speed = ("drop", 6000, 42.0) if weather == "chuva" else ("flake", 3500, 5.0)
    for _ in range(n):
        x, y, z = rng.uniform(0, FALL_BOX), rng.uniform(0, FALL_TOP), rng.uniform(0, FALL_BOX)
        motion = (FALL, rng.uniform(0, 6.28), speed * rng.uniform(0.85, 1.15), 0.0)
        birth = start + rng.uniform(0, 0.6) if start > 0 else -10.0
        stage.add(mesh, x, z, y=y, birth=birth, death=end, motion=motion)
