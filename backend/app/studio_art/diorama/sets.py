"""Lugares, objetos e paisagem criados na hora: o projeto da IA (formas simples) → malhas no mapa.

Medidas em unidades da maquete: um adulto tem 4,5 de altura. Cada objeto é um conjunto de formas, com ``x`` e
``z`` do centro e ``y`` da base de cada uma; a frente é +z. A IA erra contas, então a geometria é conferida
aqui: peça solta no ar desce até o apoio, objeto que atravessa outro vai para o lado e nada invade a faixa
da frente, onde o elenco atua.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Iterator
from functools import lru_cache

import numpy as np

from app.studio_art.diorama import bodies
from app.studio_art.diorama.kinds import STILL, SWAY, WANDER, Plot, Stage
from app.studio_art.diorama.mesh import Mesh, rgb, shade
from app.studio_art.diorama.worlds import World

SHAPES = {
    "caixa": "bloco (parede, tábua, móvel, tapete)",
    "cilindro": "tubo em pé (tronco, poste, torre, roda deitada)",
    "cone": "ponta redonda em cima",
    "saia": "larga embaixo e mais estreita em cima",
    "bola": "esfera achatável",
    "cupula": "meia esfera",
    "telhado": "duas águas, cumeeira ao longo de x",
    "piramide": "quatro lados até a ponta",
    "folhagem": "massa irregular (copa, arbusto, pedra, nuvem)",
    "janela": "vidro que acende à noite",
    "agua": "lago ou poça de margem irregular, no chão",
}
SPIN, WHEEL, RISE, FLOAT = 7.0, 8.0, 9.0, 10.0  # movimentos do shader
MOVES = {
    "parado": "não se mexe",
    "balanca": "ao vento (árvore, planta, bandeira)",
    "anda": "passeia por perto (bicho, bola)",
    "flutua": "sobe e desce de leve (barco, balão, fantasma)",
    "gira": "gira em pé (letreiro, carrossel, radar)",
    "roda": "gira de frente como roda (pás de moinho, roda gigante, relógio)",
    "sobe": "sobe e some, sem parar (fumaça, vapor, faísca, bolha)",
}
AMOUNTS = {"muito": 5, "medio": 2, "pouco": 1}
WHERE = {"perto": "baixo, espalhado em volta", "fundo": "alto, só atrás dos lugares"}
MAX_OBJECTS, MAX_SCENERY, MAX_PARTS, MAX_COPIES = 12, 7, 26, 40
LAMP, GLASS = "#FFF0A8", "#8FD3F0"  # as duas cores que o shader acende à noite
HALF_W, BACK, FRONT = 9.2, -6.4, 5.0  # área útil do lugar, a partir do centro do ``Plot``


# --------------------------------------------------------------------------- validação
def _parts(raw: object) -> list[dict]:
    out = []
    for p in raw if isinstance(raw, list) else []:
        if not isinstance(p, dict) or p.get("shape") not in SHAPES:
            continue
        part = {"shape": p["shape"], "color": bodies._color(p.get("color"), "#C9B48A")}
        for key in ("x", "z"):
            part[key] = bodies._number(p.get(key), -12, 0, 12)
        part["y"] = bodies._number(p.get("y"), 0, 0, 22)
        for key in ("w", "h", "d"):
            part[key] = bodies._number(p.get(key), 0.06, 1, 18)
        for key in ("turn", "tilt", "lean"):
            part[key] = bodies._number(p.get(key), -180, 0, 180)
        part["glow"] = bool(p.get("glow"))
        out.append(part)
    return out[:MAX_PARTS]


def _named(raw: dict) -> str:
    return " ".join(str(raw.get("name") or "objeto").split())[:40]


def _dicts(raw: object) -> list[dict]:
    return [x for x in raw if isinstance(x, dict)] if isinstance(raw, list) else []


def _soil(value: object, default: str) -> str:
    """Cor de chão que não some à noite: a escura demais clareia sem mudar de tom."""
    color = bodies._color(value, default)
    c = rgb(color)
    light = 0.3 * c[0] + 0.59 * c[1] + 0.11 * c[2]
    if light >= 0.42:
        return color
    k = (0.42 - light) / (1 - light)
    return "#" + "".join(f"{round(255 * (x + (1 - x) * k)):02X}" for x in c)


def clean_set(raw: object) -> dict | None:
    """Projeto de um lugar, validado. ``None`` se não sobrou nenhum objeto que dê para construir."""
    if not isinstance(raw, dict):
        return None
    objects = []
    for o in _dicts(raw.get("objects")):
        parts = _parts(o.get("parts"))
        if not parts:
            continue
        item = {"name": _named(o), "parts": parts, "move": o["move"] if o.get("move") in MOVES else "parado"}
        for key, limits in (
            ("x", (-HALF_W, 0, HALF_W)),
            ("z", (BACK, 0, FRONT)),
            ("y", (0, 0, 16)),
            ("turn", (-180, 0, 180)),
            ("size", (0.3, 1, 3)),
            ("cols", (1, 1, 10)),
            ("rows", (1, 1, 8)),
            ("gap", (0, 0, 9)),
        ):
            item[key] = bodies._number(o.get(key), *limits)
        objects.append(item)
    if not objects:
        return None
    return {"ground": _soil(raw.get("ground"), "#A9C98A"), "objects": objects[:MAX_OBJECTS]}


def clean_scenery(raw: object) -> dict | None:
    """Paisagem em volta dos lugares, validada."""
    if not isinstance(raw, dict):
        return None
    objects = [
        {
            "name": _named(o),
            "parts": parts,
            "move": o["move"] if o.get("move") in ("balanca", "anda", "flutua", "gira") else "parado",
            "amount": o["amount"] if o.get("amount") in AMOUNTS else "medio",
            "where": o["where"] if o.get("where") in WHERE else "perto",
        }
        for o in _dicts(raw.get("objects"))
        if (parts := _parts(o.get("parts")))
    ][:MAX_SCENERY]
    if not any(o["where"] == "perto" for o in objects):
        return None
    colors = {"ground": "#84CC4E", "light": "#A5DE68", "path": "#D8AE6C"}
    out: dict = {k: _soil(raw.get(k), v) for k, v in colors.items()}
    return out | {"sea": bool(raw.get("sea")), "road": bool(raw.get("road")), "objects": objects}


# --------------------------------------------------------------------------- malha
def _rings(p: dict) -> list[tuple[float, list]]:
    x, y, z = p["w"] / 2, p["h"] / 2, p["d"] / 2
    square = [(x, -z), (x, z), (-x, z), (-x, -z)]
    if p["shape"] == "telhado":
        return [(-y, square), (y, [(x, -1e-3), (x, 1e-3), (-x, 1e-3), (-x, -1e-3)])]
    if p["shape"] == "piramide":
        return [(-y, square), (y, [(a * 0.01, b * 0.01) for a, b in square])]
    if p["shape"] in ("caixa", "janela"):
        return bodies._levels("caixa", p["w"], p["h"], p["d"], min(0.1, 0.12 * min(p["w"], p["h"], p["d"])))
    return bodies._levels(p["shape"], p["w"], p["h"], p["d"], 0.1)


def _solid(p: dict, seed: int) -> np.ndarray:
    """Vértices de uma peça já no lugar dela."""
    m, color = Mesh(), rgb(LAMP if p["glow"] else GLASS if p["shape"] == "janela" else p["color"])
    turn = bodies._turn("y", math.radians(p["turn"])) @ bodies._turn("z", math.radians(p["tilt"]))
    turn = turn @ bodies._turn("x", math.radians(p["lean"]))
    middle = np.array((p["x"], p["y"] + p["h"] / 2, p["z"]))
    if p["shape"] == "agua":
        from app.studio_art.diorama.mesh import mesh_array  # noqa: PLC0415

        rows = mesh_array("pond").copy()
        rows[:, :3] = rows[:, :3] * (p["w"], 0.8, p["d"]) + (p["x"], p["y"], p["z"])
        return rows
    if p["shape"] == "folhagem":
        m.rock(0, 0, 0, (p["w"] / 2, p["h"] / 2, p["d"] / 2), color, seed, 0.1, 0.0 if p["glow"] else 0.09)
        rows = m.array()
        rows[:, :3] = rows[:, :3] @ turn.T.astype("f4") + middle.astype("f4")
        rows[:, 3:6] = rows[:, 3:6] @ turn.T.astype("f4")
        return rows
    grow = 1 + 0.0015 * (seed % 9)  # faces coladas não ficam piscando
    pts = [[turn @ (x * grow, y * grow, z * grow) + middle for x, z in ring] for y, ring in _rings(p)]
    n = len(pts[0])
    for low, high in zip(pts, pts[1:], strict=False):
        for i in range(n):
            j = (i + 1) % n
            tone = color if p["glow"] or p["shape"] == "janela" else shade(color, 1 - 0.025 * (i % 3))
            m.quad(low[i], low[j], high[j], high[i], tone, 0, middle)
    for ring in (pts[0], pts[-1]):
        for i in range(1, n - 1):
            m.tri(ring[0], ring[i], ring[i + 1], color, 0, middle)
    return m.array()


def _settle(pieces: list[np.ndarray]) -> None:
    """Peça que não encosta em nada desce até o que estiver embaixo dela (ou até o chão)."""
    boxes = [(r[:, :3].min(0), r[:, :3].max(0)) for r in pieces]
    firm = [i for i, (lo, _) in enumerate(boxes) if lo[1] < 0.15]
    if not firm:
        return
    loose = sorted(set(range(len(boxes))) - set(firm), key=lambda i: boxes[i][0][1])

    def touches(i: int, k: int) -> bool:
        return bool(np.all(boxes[i][0] <= boxes[k][1] + 0.12) and np.all(boxes[k][0] <= boxes[i][1] + 0.12))

    while loose:
        found = next((i for i in loose if any(touches(i, k) for k in firm)), None)
        if found is None:
            found = loose[0]
            lo, hi = boxes[found]
            under = [
                boxes[k][1][1]
                for k in firm
                if boxes[k][1][1] <= lo[1] + 0.1
                and all(boxes[k][0][a] < hi[a] and lo[a] < boxes[k][1][a] for a in (0, 2))
            ]
            fall = lo[1] - max(under, default=0.0)
            pieces[found][:, 1] -= fall
            drop = np.array((0, fall, 0))
            boxes[found] = (lo - drop, hi - drop)
        loose.remove(found)
        firm.append(found)


@lru_cache(maxsize=256)
def _build(blueprint: str, move: str) -> tuple[np.ndarray, tuple, float, bool]:
    """(malha centrada no chão, caixas sólidas, altura do eixo, é só água) de um objeto."""
    parts = json.loads(blueprint)
    pieces = [_solid(p, i) for i, p in enumerate(parts)]
    if move not in ("sobe", "flutua", "roda"):
        _settle(pieces)
    every = np.concatenate(pieces)
    lo, hi = every[:, :3].min(0), every[:, :3].max(0)
    middle = (lo + hi) / 2
    axle = float(middle[1]) if move == "roda" else 0.0
    shift = np.array((middle[0], axle or lo[1], middle[2]), dtype="f4")
    for piece in pieces:
        piece[:, :3] -= shift
    boxes = tuple(
        (*map(float, r[:, :3].min(0)), *map(float, r[:, :3].max(0)))
        for r, p in zip(pieces, parts, strict=True)
        if p["shape"] != "agua"
    )
    return np.concatenate(pieces).astype("f4"), boxes, axle, not boxes


def _mesh(stage: Stage, item: dict) -> tuple[str, np.ndarray, tuple, float, bool]:
    blueprint = json.dumps(item["parts"], sort_keys=True)
    rows, boxes, axle, water = _build(blueprint, item["move"])
    name = f"set:{hashlib.sha256((blueprint + item['move']).encode()).hexdigest()[:16]}"
    stage.meshes[name] = rows
    return name, rows, boxes, axle, water


def _motion(move: str, phase: float, tall: float) -> tuple[float, float, float, float]:
    return {
        "balanca": (SWAY, phase, min(0.03, 0.12 / max(1.0, tall)), 0.0),
        "anda": (WANDER, phase, 1.1, 0.06),
        "flutua": (FLOAT, phase, 0.22, 0.0),
        "gira": (SPIN, phase, 0.8, 0.0),
        "roda": (WHEEL, phase, 1.1, 0.0),
        "sobe": (RISE, phase, 5.0, 0.0),
    }.get(move, STILL)


# --------------------------------------------------------------------------- no lugar
def _turned(box: tuple, x: float, z: float, yaw: float, size: float) -> tuple[float, ...]:
    """Caixa girada em volta de y, em coordenadas do lugar: (x0, z0, x1, z1, base, topo)."""
    c, s = math.cos(yaw), math.sin(yaw)
    corners = [(a * size, b * size) for a in (box[0], box[3]) for b in (box[2], box[5])]
    xs = [x + c * a + s * b for a, b in corners]
    zs = [z - s * a + c * b for a, b in corners]
    return min(xs), min(zs), max(xs), max(zs), box[1] * size, box[4] * size


def _overlap(a: tuple, b: tuple) -> float:
    return max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1]))


def _clamp(value: float, lo: float, hi: float) -> float:
    return (lo + hi) / 2 if lo > hi else max(lo, min(hi, value))


def _free_spot(
    x: float, z: float, half: tuple[float, float], tall: float, solid: list
) -> tuple[float, float]:
    """O ponto mais perto do pedido em que o objeto não atravessa os que já estão lá."""
    solid = [b for b in solid if b[4] < 0.6 * tall and b[5] > 0.2]
    ex, ez = half
    area = max(1e-3, 4 * ex * ez * 0.64)
    best, best_cost = (x, z), 9e9
    steps = [(0.0, 0.0)] + [
        (r * math.cos(k * math.pi / 6), r * math.sin(k * math.pi / 6))
        for r in (0.6, 1.2, 1.9, 2.7, 3.6, 4.7, 6.0, 7.5)
        for k in range(12)
    ]
    for dx, dz in steps:
        px, pz = _clamp(x + dx, ex - HALF_W, HALF_W - ex), _clamp(z + dz, BACK + ez, FRONT - ez)
        me = (px - ex * 0.8, pz - ez * 0.8, px + ex * 0.8, pz + ez * 0.8)
        cost = max((_overlap(me, b) for b in solid), default=0.0) / area
        if cost < 0.1:
            return px, pz
        if cost < best_cost:
            best, best_cost = (px, pz), cost
    return best


def _spots(item: dict, half: tuple[float, float]) -> Iterator[tuple[float, float]]:
    """Fileiras: ``cols`` x ``rows`` cópias centradas no ponto pedido, sem sair do lugar."""
    ex, ez = half
    step_x, step_z = max(item["gap"], 2 * ex * 0.9, 0.5), max(item["gap"], 2 * ez * 0.9, 0.5)
    cols = min(int(item["cols"]), 1 + int((2 * HALF_W - 2 * ex) / step_x + 1e-6))
    rows = min(int(item["rows"]), 1 + int((FRONT - BACK - 2 * ez) / step_z + 1e-6))
    rows = min(max(1, rows), MAX_COPIES // max(1, cols))
    wide, deep = (cols - 1) * step_x / 2, (rows - 1) * step_z / 2
    x = _clamp(item["x"], wide + ex - HALF_W, HALF_W - wide - ex)
    z = _clamp(item["z"], BACK + deep + ez, FRONT - deep - ez)
    for r in range(rows):
        for c in range(max(1, cols)):
            yield x + c * step_x - wide, z + r * step_z - deep


def plant(p: Plot, project: dict) -> None:
    """Constrói o lugar: primeiro o principal, depois os detalhes, que brotam durante a cena."""
    ready = []
    for item in project["objects"]:
        name, rows, boxes, axle, water = _mesh(p.stage, item)
        reach = np.abs(rows[:, :3]).max(0)
        tall = float(rows[:, 1].max())
        yaw = math.radians(item["turn"])
        c, s = abs(math.cos(yaw)), abs(math.sin(yaw))
        size = min(item["size"], 17.6 / (2 * max(c * reach[0] + s * reach[2], 0.1)))
        size = float(min(size, 10.8 / (2 * max(s * reach[0] + c * reach[2], 0.1)), 17.0 / max(tall, 0.1)))
        half = (float(c * reach[0] + s * reach[2]) * size, float(s * reach[0] + c * reach[2]) * size)
        ready.append(
            (
                half[0] * half[1] * (0.05 if water else tall * size),
                item,
                name,
                boxes,
                axle,
                water,
                yaw,
                size,
                half,
                tall * size,
            )
        )
    ready.sort(key=lambda r: (r[1]["move"] == "roda", -r[0]))
    solid: list[tuple] = []
    lakes: list[tuple] = []
    for order, (_, item, name, boxes, axle, water, yaw, size, half, tall) in enumerate(ready):
        loose = water or item["move"] in ("sobe", "roda") or item["y"] > 0.5
        flat = tall < 0.35
        spots = [*_spots(item, half)]
        if item["move"] == "roda":  # pás e ponteiros ficam na frente da torre, nunca dentro dela
            axis = item["y"] + axle * size
            x, z = spots[0]
            wall = [
                b[3] for b in solid if b[0] - 0.5 < x < b[2] + 0.5 and b[4] < axis + 0.5 and axis - 0.5 < b[5]
            ]
            spots = [(x, max([z, *(w + half[1] + 0.1 for w in wall)]))]
        for k, (x, z) in enumerate(spots):
            if not loose and not flat and len(spots) == 1:
                x, z = _free_spot(x, z, half, tall, solid)
            y = item["y"] + axle * size
            if not loose and any(a[0] < x < a[2] and a[1] < z < a[3] for a in lakes):
                y = max(y, 0.12)
            box = (x - half[0], z - half[1], x + half[0], z + half[1])
            if water:
                lakes.append(box)
            elif not loose and item["move"] == "parado":
                solid += [_turned(b, x, z, yaw, size) for b in boxes]
            copies = 3 if item["move"] == "sobe" else 1
            for n in range(copies):
                at = (
                    0.04 * order if order < 3 else 0.2 if item["move"] == "roda" else 0.3 + 0.06 * order
                ) + 0.35 * k / len(spots)
                phase = p.rng.uniform(0, 6) if item["move"] != "sobe" else n / copies
                p.add(
                    name,
                    x,
                    z,
                    min(at, 0.95),
                    y=y,
                    yaw=yaw,
                    scale=size,
                    motion=_motion(item["move"], phase, tall),
                )


def height(project: dict) -> float:
    """Altura do objeto mais alto que não voa: a câmera recua para ele caber."""
    tops = [
        o["size"] * max(p["y"] + p["h"] for p in o["parts"])
        for o in project["objects"]
        if o["move"] not in ("sobe", "flutua")
    ]
    return min(17.0, max(tops, default=0.0))


# --------------------------------------------------------------------------- em volta
def world_of(stage: Stage, scenery: dict) -> World:
    """Paisagem da IA no formato dos ambientes: cores do chão e o que se espalha em volta."""
    low, tall, moves, widths, reach = [], [], {}, [], {}
    for item in scenery["objects"]:
        name, rows, *_ = _mesh(stage, item)
        far = item["where"] == "fundo"
        high, wide = float(rows[:, 1].max()), 2 * float(np.abs(rows[:, (0, 2)]).max())
        fit = min(1.0, (17 if far else 7) / max(high, 0.1), (13 if far else 6.5) / max(wide, 0.1))
        fit = max(fit, 5 / max(high, 0.1)) if far else fit
        if abs(fit - 1) > 1e-3:
            rows = rows.copy()
            rows[:, :3] *= fit
            name = f"{name}:{'f' if far else 'p'}"
            stage.meshes[name] = rows
        n = AMOUNTS[item["amount"]]
        (tall if far else low).extend([name] * n)
        moves[name] = (item["move"], high * fit)
        reach[name] = wide * fit / 2
        if not far:
            widths += [wide * fit] * n
    room = sum(widths) / len(widths)
    space = max(15.0, min(70.0, (1.35 * room + 1.6) ** 2))
    return World(
        "Paisagem criada pela IA",
        scenery["ground"],
        scenery["light"],
        scenery["path"],
        tuple(low),
        tuple(tall),
        round(max(90, min(260, 4600 / space))),
        space,
        2.8 if scenery["road"] else 1.5,
        0.3,
        sea=scenery["sea"],
        reach=reach,
        moves={k: _motion(m, 0.0, h) for k, (m, h) in moves.items() if m != "parado"},
    )
