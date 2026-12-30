"""Filmagem: transforma o roteiro conferido e os tempos da narração em planos, câmera, atuação e quadros."""

import math
import random

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from app.studio_art.brick import acting, people, spec
from app.studio_art.brick.engine import Engine, bounds, casting, visible
from app.studio_art.brick.mesh import RY, RZ, STAR, Batch, S, T, blade, box, extrude, linear
from app.studio_art.brick.parts import BALL_S, FONTS, add_part
from app.studio_art.brick.world import Giant, World

TAIL = 1.3  # respiro depois da última fala
SKIN_TONES = ("#5b3420", "#7a4a2c", "#9a6238", "#c08654", "#e0ac7c", "#efc49a")
CAPTION_COLORS = ("#7ff0ff", "#ffffff", "#ffb3d9", "#b9ff8a", "#ffc37a", "#d7b8ff")
CLOSE = ("close", "medio", "corpo", "pes", "heroi", "objeto")
_v = lambda *a: np.array(a, float)


# ------------------------------------------------------------------------------ tempos
def plan(script: dict, timing: list[dict]) -> list[dict]:
    """Um plano por trecho de fala. ``timing``: por fala, ``start``, ``end`` e ``words`` [(texto, início, fim)]."""
    shots = []
    for i, (line, tm) in enumerate(zip(script["lines"], timing, strict=True)):
        w = 0
        for j, part in enumerate(line["parts"]):
            start = tm["start"] - 0.05 if j == 0 else tm["words"][min(w, len(tm["words"]) - 1)][1] - 0.04
            shots.append(
                {**line["shots"][j], "start": max(0.0, start), "line": i, "part": j, "who": line["who"]}
            )
            w += len(part.split())
    shots[0]["start"] = 0.0
    out = [shots[0]]
    for s in shots[1:]:  # plano curto demais se junta ao anterior
        if s["start"] - out[-1]["start"] >= 0.55:
            out.append(s)
    total = timing[-1]["end"] + TAIL
    for a, b in zip(out, [*out[1:], {"start": total}], strict=True):
        a["end"] = b["start"]
        a["dur"] = a["end"] - a["start"]
    return out


def climate(look: dict, closed: bool = False) -> dict:
    """Cores escritas pela IA → luz do motor, com brilho mínimo para nada sumir no escuro."""
    n = look["night"]
    sun, zen, hor = (np.array(linear(look[k])) for k in ("sun", "zenith", "horizon"))
    sun = sun / max(sun.max(), 0.05) * (1.05 if n else 3.9)
    zen, hor = zen * (0.9 if n else 0.85), hor * (0.9 if n else 0.8)
    floor = 0.085 if n else 0.42
    if hor.max() < floor:
        hor = hor * floor / max(hor.max(), 1e-3) if hor.max() > 1e-3 else _v(0.6, 0.7, 1.0) * floor
    cap = 0.30 if n else 0.95
    hor, zen = hor * min(1, cap / hor.max()), zen * min(1, cap / max(zen.max(), 1e-3))
    if closed:  # caverna ou sala: sem céu, a luz que rebate nas paredes precisa ser maior e menos tingida
        fill = 0.34 if n else 0.95
        hor, zen = (q * 0.45 + _v(1.0, 0.93, 0.86) * fill * 0.55 for q in (hor, zen))
    a, e = math.radians(look["side"]), math.radians(max(look["height"], 28 if not n else 35))
    return {
        "sol": (math.sin(a) * math.cos(e), math.sin(e), math.cos(a) * math.cos(e)),
        "cor": tuple(sun),
        "zen": tuple(zen),
        "hor": tuple(hor),
        "noite": float(n),
        "expo": (1.25 if n else 0.82) * (1.18 if closed else 1.0),
        "fog": 0.0007 + 0.0105 * look["fog"] ** 1.5,
        "nuvens": look["clouds"],
        "estrelas": float(look["stars"]),
    }


# ------------------------------------------------------------------------------ elenco
def extra(i: int, types: list[dict], seed: int) -> tuple[dict, float, list]:
    """Figurante: varia um tipo criado pela IA ou, sem tipos, um morador qualquer."""
    r = random.Random(seed * 997 + i)
    if types:
        t = types[i % len(types)]
        d = dict(t["look"], semente=i)
        rgb = linear(d["pele"])
        if d["pele_material"] == "pele" and rgb[0] > rgb[1] > rgb[2]:
            d["pele"] = r.choice(SKIN_TONES)
        if r.random() < 0.6:
            d["blusa"] = (r.choice(types)["look"]["blusa"][0], r.choice((d["blusa"][1], 1, 14, 15)))
        if r.random() < 0.5 and d["cabelo"][0] != "nenhum":
            d["cabelo"] = (
                r.choice(("curto", "liso", "cachos", "black", "topete", "coque")),
                r.choice(("#1b120d", "#2d1a10", "#5a3018", "#cfcac4", "#8a4a1c")),
            )
        d["largo"] = r.choice((0.95, 1.0, 1.1, 1.2))
        return d, t["height"] * r.uniform(0.92, 1.08), t["extras"]
    woman, kid = r.random() < 0.5, r.random() < 0.2
    d = {
        "pele": r.choice(SKIN_TONES),
        "blusa": (
            r.choice(
                ("#e2574c", "#f0a03c", "#f4cf5b", "#3f9c7f", "#3f85c4", "#d9739a", "#7f56b0", "#f1ead8")
            ),
            r.choice((1, 1, 14, 15, 16)),
        ),
        "calca": r.choice(("#2d4a72", "#4a3a2c", "#6b6f78", "#31543f")),
        "sapato": r.choice(("#5a3a24", "#d8433b", "#2f6f9f", "#222222")),
        "olhos": r.choice(("#6b3b14", "#3f7a3a", "#2f6f9f")),
        "semente": i,
        "roupa": r.choice(("vestido", "avental", "camiseta"))
        if woman
        else r.choice(("camiseta", "camiseta", "macacao")),
        "cabelo": (
            r.choice(("liso", "coque", "black", "coques"))
            if woman
            else r.choice(("curto", "topete", "black", "cachos")),
            r.choice(("#1b120d", "#2d1a10", "#5a3018", "#cfcac4", "#8a4a1c")),
        ),
        "cabeca": 1.15 if kid else 1.0,
    }
    return d, 0.72 if kid else r.uniform(0.92, 1.08), []


def person_batch(look: dict, extras: list, prop: Batch | None, action: str) -> Batch:
    d = {**look, "maos": acting.hands(action)}
    L = people.build_person(d)
    for p in extras:
        bone, M = people.parts_anchor(p["on"], d.get("cabeca", 1.0))
        add_part(L, M, p, bone)
    if prop is not None:
        for m, M, c, k, _ in prop.p:
            L.p.append((m, M, c, k, people.PROP))
    return L


# --------------------------------------------------------------------------- partículas
_PARTICLES = {  # malha, cores, material, velocidade, balanço, giro, tamanho, quantidade
    "neve": (BALL_S, ("#ffffff",), 0, (0, -0.9, 0), 0.30, 0, (0.05, 0.05, 0.05), 420),
    "chuva": (box(1.0, 1.0, 1.0, 0.1, 1), ("#b9d3ee",), 13, (0.4, -12, 0), 0, 0, (0.012, 0.42, 0.012), 460),
    "brasas": (
        BALL_S,
        ("#ff7a1f", "#ffb347", "#ff4a14"),
        9,
        (0.15, 0.9, 0),
        0.35,
        0,
        (0.028, 0.028, 0.028),
        200,
    ),
    "folhas": (
        blade(1.0, 0.6, 0.2, 4, 3),
        ("#d98a1f", "#b5481a", "#7d9a2c"),
        8,
        (0.5, -0.8, 0.1),
        0.4,
        2.4,
        (0.17, 0.17, 0.17),
        110,
    ),
    "bolhas": (BALL_S, ("#bfefff", "#e6fbff"), 24, (0, 0.75, 0), 0.22, 0, (0.075, 0.075, 0.075), 170),
    "poeira": (BALL_S, ("#ffe9c4",), 20, (0.08, 0.03, 0), 0.25, 0, (0.018, 0.018, 0.018), 260),
    "vagalumes": (BALL_S, ("#d8ff5a", "#fff07a"), 9, (0, 0.05, 0), 0.9, 0, (0.035, 0.035, 0.035), 90),
    "petalas": (
        blade(1.0, 0.7, 0.25, 4, 3),
        ("#ffb3cf", "#ff8ab5", "#ffe0ec"),
        21,
        (0.4, -0.6, 0),
        0.4,
        2.0,
        (0.12, 0.12, 0.12),
        170,
    ),
    "confete": (
        box(1.0, 1.0, 1.0, 0.1, 1),
        ("#ff4d5e", "#ffd24a", "#36b6ff", "#5fd06b", "#ff8ad0"),
        0,
        (0, -1.0, 0),
        0.25,
        5.0,
        (0.045, 0.07, 0.008),
        260,
    ),
    "cinzas": (BALL_S, ("#5c5a5a", "#8a8684"), 0, (0.25, -0.35, 0), 0.35, 1.0, (0.04, 0.02, 0.04), 240),
    "estrelas": (
        extrude(STAR, 0.3),
        ("#ffe27a", "#fff6c9"),
        9,
        (0, -0.12, 0),
        0.2,
        1.2,
        (0.06, 0.06, 0.06),
        110,
    ),
}


class Particles:
    BOX = _v(11, 9, 13)

    def __init__(self, kind: str) -> None:
        mesh, colors, mat, self.v, self.sway, self.spin, size, n = _PARTICLES[kind]
        r = np.random.RandomState(4)
        self.q = r.rand(n, 7)
        self.batch = Batch()
        for i in range(n):
            self.batch.add(
                mesh, S(*(np.array(size) * (0.6 + 0.8 * self.q[i, 5]))), colors[i % len(colors)], mat, i
            )

    def bones(self, t: float, cam: dict) -> np.ndarray:
        d = cam["alvo0"] - cam["olho0"]
        c = cam["olho0"] + d / np.linalg.norm(d) * 6.2
        q = self.q
        p = q[:, :3] * self.BOX + np.array(self.v) * t * (0.7 + 0.6 * q[:, 5:6])
        p[:, 0] += self.sway * np.sin(t * 1.7 + q[:, 3] * 6.28)
        p[:, 2] += self.sway * np.cos(t * 1.3 + q[:, 4] * 6.28)
        p = c + (p - c) % self.BOX - self.BOX / 2
        B = np.tile(np.eye(4), (len(q), 1, 1))
        if self.spin:
            a, b = (
                t * self.spin * (q[:, 3] - 0.3) + q[:, 4] * 6,
                t * self.spin * (q[:, 6] - 0.4) + q[:, 3] * 6,
            )
            ca, sa, cb, sb = np.cos(a), np.sin(a), np.cos(b), np.sin(b)
            B[:, 0, 0], B[:, 0, 1], B[:, 0, 2] = ca, sa * sb, sa * cb
            B[:, 1, 1], B[:, 1, 2] = cb, -sb
            B[:, 2, 0], B[:, 2, 1], B[:, 2, 2] = -sa, ca * sb, ca * cb
        B[:, :3, 3] = p
        return B


# ------------------------------------------------------------------------------- filme
class Film:
    def __init__(
        self,
        script: dict,
        timing: list[dict],
        size: tuple[int, int],
        *,
        fps: int = 30,
        voice=None,
        samples: int = 0,
    ) -> None:  # noqa: ANN001
        self.script, self.size, self.fps, self.samples = script, size, fps, samples
        self.shots = plan(script, timing)
        self.duration = self.shots[-1]["end"]
        self.words = [
            (w, a, b, line["who"])
            for line, tm in zip(script["lines"], timing, strict=True)
            for w, a, b in tm["words"]
        ]
        self.voice = voice or (lambda _t: 0.0)
        self.world = World(script)
        self.giant = Giant(script["giant"], self.world) if script["giant"] else None
        self.cast = {c["id"]: c for c in script["cast"]}
        self.gpu = Engine(*size, self.world.signs.image, samples or 14)
        self.lim = bounds(self.world.batch)
        self.climates = {
            k: climate(v, script["world"]["enclosure"] != "aberto")
            for k, v in script["world"]["looks"].items()
        }
        pale = max(max(linear(script["world"][k]["color"])) for k in ("ground", "land"))
        for c in self.climates.values():  # neve, sal e chão claro não estouram o branco
            c["expo"] *= 1 - 0.34 * max(0.0, pale - 0.45) / 0.55
        if self.giant:
            self.gpu.load("gigante", self.giant.batch)
        self.sky = Batch()
        for i, (d, *_x) in enumerate(self.world.sky):
            for m, M, c, k, _ in d.batch.p:
                self.sky.p.append((m, M, c, k, i))
        if self.sky.p:
            self.gpu.load("ceu", self.sky)
        self.parts: dict[str, Particles] = {}
        self._cap: dict = {}
        ids = list(self.cast)
        self.cap_colors = {c: CAPTION_COLORS[i % len(CAPTION_COLORS)] for i, c in enumerate(ids)} | {
            "narrador": "#ffe72e",
            "gigante": "#ff7a4a",
        }
        if script["narrator_is"]:
            self.cap_colors[script["narrator_is"]] = "#ffe72e"

    # --------------------------------------------------------------- posições
    def _cast(self, s: dict, seed: int) -> list[dict]:
        """Marca cada personagem do plano: lugar, giro, altura, ação."""
        out, n = [], len(s["actors"])
        back = s["cam"] == "costas"
        for i, a in enumerate(s["actors"]):
            c = self.cast[a["who"]]
            if s["cam"] == "close":
                x, z = ((0, 4), (-0.95, 3.0), (0.95, 2.9), (1.8, 2.4))[i]
            else:
                gap = {1: 0, 2: 1.16, 3: 1.12, 4: 1.05}[n]
                x, z = (i - (n - 1) / 2) * gap, 4 - (0.35 if n > 2 and i % 2 else 0)
            moving = a["do"] in ("ponta_do_pe", "corre", "anda", "puxa", "empurra")
            inward = -1 if x > 0 else 1 if x < 0 else (1 if seed % 2 else -1)
            if moving:  # todos para o mesmo lado
                inward = 1 if seed % 2 else -1
            yaw = -x * 0.10
            if back or a["faces"] == "fundo":
                yaw = math.pi - x * 0.08
            elif a["faces"] == "outro" and n > 1:
                yaw = inward * 0.85
            elif a["faces"] == "lado" or (moving and s["cam"] not in ("close", "medio")):
                yaw = inward * 1.2
            elif moving:
                yaw = inward * 0.45
            speaks = s["who"] == a["who"] or (
                s["who"] == "narrador" and self.script["narrator_is"] == a["who"]
            )
            out.append(
                {
                    "c": c,
                    "x": x,
                    "z": z,
                    "yaw": yaw,
                    "do": a["do"],
                    "feel": a["feel"],
                    "prop": a["prop"],
                    "speaks": speaks,
                    "f": (seed * 1.7 + i * 2.3) % 6,
                }
            )
        return out

    def _crowd(self, s: dict, seed: int) -> list[dict]:
        action = acting.CROWDS.get(s["crowd"], "")
        if not action:
            return []
        r, cam = random.Random(seed), s["cam"]
        n, area = {
            "close": (8, (-4, 4, -3.5, 1.4)),
            "medio": (12, (-5, 5, -5, 1.4)),
            "corpo": (16, (-6, 6, -8, 1.2)),
            "heroi": (8, (-5, 5, -5, 1)),
            "pes": (6, (-4, 4, -4, 1)),
            "multidao": (26, (-4.6, 4.6, -1.5, 6.4)),
            "costas": (18, (-7, 7, -12, 1)),
        }.get(cam, (30, (-9, 9, -13, 14)))
        if self.world.closed:
            n = min(n, 20)
        pts, out = [], []
        for _ in range(900):
            if len(pts) >= n:
                break
            p = r.uniform(*area[:2]), r.uniform(*area[2:])
            clear = cam in ("geral", "marco", "gigante") and abs(p[0] + 1) < 1.7 and p[1] > 5
            if not clear and all(math.hypot(p[0] - q[0], p[1] - q[1]) > 1.05 for q in pts):
                pts.append(p)
        for i, (x, z) in enumerate(pts):
            d, k, ex = extra(i, self.script["crowd"], self.script["seed"])
            if action in ("ponta_do_pe", "corre"):
                yaw = r.choice((1.57, -1.57)) + r.uniform(-0.2, 0.2)
            elif cam == "costas":
                yaw = math.pi + r.uniform(-0.3, 0.3)
            elif action in ("comemora", "danca", "fala", "ri") and cam != "multidao":
                yaw = math.atan2(-x, 3.6 - z) + r.uniform(-0.3, 0.3)
            elif action == "puxa":
                yaw = math.pi if self.giant else 1.57
            else:
                yaw = -x * 0.06 + r.uniform(-0.3, 0.3)
            do = r.choice(("ri", "fala")) if action == "fala" and i % 3 == 0 else action
            feel = {
                "susto": "medo",
                "treme": "medo",
                "comemora": "feliz",
                "danca": "feliz",
                "puxa": "bravo",
            }.get(action, r.choice(("calmo", "feliz", "desconfiado")))
            out.append(
                {
                    "look": d,
                    "k": k,
                    "extras": ex,
                    "x": x,
                    "z": z,
                    "yaw": yaw,
                    "do": do,
                    "feel": feel,
                    "f": r.uniform(0, 6),
                }
            )
        return out

    # ----------------------------------------------------------------- câmera
    def _camera(self, s: dict, seed: int, actors: list[dict]):  # noqa: ANN202
        r = random.Random(seed)
        side, name = r.choice((-1, 1)), s["cam"]
        W = self.size[0] / self.size[1]
        g, wd = self.giant, self.world
        hs = [a["c"]["height"] for a in actors] or [1.0]
        h, x0 = hs[0], (actors[0]["x"] if actors else 0)
        spread = (max(a["x"] for a in actors) - min(a["x"] for a in actors)) if actors else 0
        fit = lambda width, fov: width / (2 * math.tan(math.radians(fov) / 2) * W)
        mark = next(
            (
                wd.focus[o["id"]]
                for o in self.script["objects"]
                if o["place"] == "marco" and o["id"] in wd.focus
            ),
            None,
        )
        if g:
            face, gd, hs_g = g.head()
            if s["giant"] == "some":
                face = _v(0, 14, -40)
        else:
            face = mark[0] + _v(0, mark[1] * 0.3, 0) if mark else _v(0, 7, -30)
        lead = actors[0] if actors and name in (*CLOSE, "costas") and name != "objeto" else None
        push = r.choice((1, 1, 1, -1))
        focus, lens, reach, ground = 8.0, 0.02, 14.0, True
        if name == "close":
            big = actors[0]["c"]["look"]["cabeca"]
            d = 3.15 * h * (0.55 + 0.45 * big / 1.0)
            y = 1.70 * h * (1 + 0.02 * (big - 1))
            e0, e1 = (
                _v(x0 + side * 0.5 * h, y + 0.08, 4 + d),
                _v(x0 + side * 0.22 * h, y + 0.04, 4 + d * 0.86),
            )
            a0, a1, f0, f1 = _v(x0, y, 4), _v(x0, y + 0.01, 4), 38, 36
            focus, lens, reach = d - 0.15, 0.028, 7.0
        elif name == "medio":
            f0 = 42
            d = max(4.1 * h, fit(spread + 1.62, f0))
            y = 1.36 * max(hs)
            e0, e1 = _v(side * 0.55, y + 0.25, 4.1 + d * 1.1), _v(side * 0.15, y + 0.15, 4.1 + d * 0.97)
            a0, a1, f1 = _v(0, y - 0.02, 4), _v(0, y + 0.04, 4), 40
            focus, lens, reach = d - 0.2, 0.032, 9.0
        elif name == "corpo":
            f0 = 44
            d = max(3.6 * max(hs), fit(spread + 1.9, f0))
            y = 1.02 * max(hs)
            e0, e1 = _v(side * 1.2, y + 0.55, 4.2 + d * 1.12), _v(side * 0.5, y + 0.4, 4.2 + d)
            a0, a1, f1 = _v(0, y + 0.05, 3.9), _v(0, y + 0.1, 3.9), 42
            focus, lens, reach = d, 0.028, 11.0
        elif name == "pes":
            e0, e1, a0, a1, f0, f1 = (
                _v(side * 0.5, 0.34, 7.1),
                _v(0, 0.30, 6.8),
                _v(side * 0.3, 0.58, 4),
                _v(0, 0.58, 4),
                44,
                44,
            )
            focus, lens, reach = 2.9, 0.025, 9.0
        elif name == "heroi":
            d = max(3.2 * h, fit(spread + 1.7, 50))
            e0, e1, a0, a1, f0, f1 = (
                _v(side * 0.7, 0.42, 4 + d * 1.05),
                _v(side * 0.3, 0.36, 4 + d * 0.92),
                _v(0, 1.42 * h, 4),
                _v(0, 1.52 * h, 4),
                50,
                50,
            )
            focus, lens, reach = d, 0.02, 10.0
        elif name == "costas":
            d = max(3.7, fit(spread + 2.3, 56))
            eye = _v(side * 1.1, 1.25 * max(hs) + 0.35, 4 + d)
            t = face - eye
            pitch = min(math.radians(24), math.atan2(t[1], math.hypot(t[0], t[2])) * 0.62)
            look = lambda k: _v(t[0] / abs(t[2]) * 0.35 * k, math.tan(pitch) * k, -1.0) * 20
            e0, e1 = eye, eye + _v(-side * 0.5, 0.1, -0.5)
            a0, a1, f0, f1 = e0 + look(0.8), e1 + look(1.05), 58, 56
            focus, lens, reach = d + 5, 0.012, 40.0
        elif name == "multidao":
            e0, e1, a0, a1, f0, f1 = (
                _v(side * 0.8, 2.3, 11.8),
                _v(0, 2.0, 10.5),
                _v(0, 1.5, 3),
                _v(0, 1.45, 3),
                47,
                45,
            )
            focus, reach = 6.8, 14.0
        elif name == "aereo":
            if wd.closed:
                e0, e1, a0, a1 = _v(side * 10, 13.5, 20), _v(side * 7, 12, 15), _v(0, 2, -4), _v(0, 3, -9)
            else:
                tall = max(1.0, face[1] / 34)
                e0, e1 = _v(side * 46 * tall, 27, 8 * tall), _v(side * 37 * tall, 32, 2)
                a0 = _v(2, min(20, face[1] * 0.6) if tall == 1 else face[1] * 0.55, -50 if g else -20)
                a1 = a0 + _v(0, 3, -2)
            f0, f1, focus, lens, reach = 54, 51, 75, 0.02, 82.0
        elif name == "objeto" and s["focus"] in wd.focus:
            c, big = wd.focus[s["focus"]]
            out = _v(-c[0] * 0.8 + side * 2, 0, 7 - c[2] * 0.2)
            out /= np.linalg.norm(out)
            d = max(1.5, big / (2 * math.tan(math.radians(42) / 2)) * 1.25 + big * 0.4)
            e0, e1 = (
                c + out * d * 1.12 + _v(0, 0.18 * big + 0.15, 0),
                c + out * d * 0.92 + _v(0, 0.10 * big + 0.1, 0),
            )
            a0, a1, f0, f1 = c, c, 43, 41
            focus, lens, reach = d - big * 0.2, 0.022 * min(1.6, max(0.6, big / 2)), max(8.0, big * 3)
        elif name in ("marco", "objeto"):
            c, big = mark or (_v(0, 6, -28), 12.0)
            d = max(big * 1.55, 14)
            kind = r.randrange(4) if not wd.closed else 0
            if kind == 0:  # de frente, subindo
                e0, e1 = _v(side * 4, 2.1, c[2] + d + 3), _v(side * 2, 2.6, c[2] + d)
                a0, a1, f0, f1 = c + _v(0, -0.1 * big, 0), c + _v(0, 0.08 * big, 0), 54, 50
            elif kind == 1:  # do chão, imponente
                e0, e1 = _v(side * 5, 0.8, c[2] + d * 0.72), _v(side * 3.4, 0.7, c[2] + d * 0.62)
                a0, a1, f0, f1 = c + _v(0, 0.02 * big, 0), c + _v(0, 0.22 * big, 0), 64, 60
            elif kind == 2:  # de lado, no alto
                e0, e1 = _v(side * 9.5, 9.5, c[2] + d * 1.05), _v(side * 7.5, 8.2, c[2] + d * 0.92)
                a0, a1, f0, f1 = c, c + _v(0, 0.05 * big, 0), 52, 48
            else:  # detalhe do topo
                e0, e1 = (
                    _v(side * 3, c[1] + 0.1 * big, c[2] + d * 0.85),
                    _v(side * 1.5, c[1] + 0.3 * big, c[2] + d * 0.68),
                )
                a0, a1, f0, f1 = c + _v(0, 0.16 * big, 0), c + _v(0, 0.26 * big, 0), 44, 38
            focus, reach = max(8.0, big), 34.0
        elif name == "gigante" and g:
            sz = (g.hi[1] - g.lo[1]) * g.k
            mid = _v(
                (face[0] + g.base[0, 3]) / 2, max(face[1] * 0.62, g.base[1, 3] + sz * 0.45), g.base[2, 3]
            )
            d = sz * 1.42 + 8
            e0, e1 = mid + _v(side * 0.42 * d, -0.02 * d, d), mid + _v(side * 0.30 * d, 0.05 * d, d * 0.9)
            e0[1], e1[1] = max(e0[1], 4.5), max(e1[1], 6)
            a0, a1, f0, f1 = mid, mid + _v(0, sz * 0.08, 0), 52, 48
            low = _v(mid[0], g.base[1, 3] + (g.lo[1] + 0.3 * (g.hi[1] - g.lo[1])) * g.k, mid[2] + 0.2 * sz)
            for e in (e0, e1):  # sobe até nenhum morro tapar o corpo
                for _ in range(20):
                    way = [e + (low - e) * q for q in np.linspace(0.05, 0.92, 24)]
                    if all(q[1] > wd.height(q[0], q[2]) + 0.5 for q in way):
                        break
                    e[1] += 3.0
            focus, lens, reach = d, 0.03, max(40.0, sz * 1.4)
        elif name in ("gigante_rosto", "gigante_olho") and g:
            q = (RY(side * 0.30) @ np.array([*gd, 0]))[:3]
            if name == "gigante_rosto":
                d, c = hs_g * 1.95, face
                e0, e1, a0, a1, f0, f1 = (
                    c + q * d + _v(0, -0.08 * d, 0),
                    c + q * d * 0.84 + _v(0, -0.03 * d, 0),
                    c + _v(0, hs_g * 0.02, 0),
                    c,
                    48,
                    45,
                )
                reach = hs_g * 1.7
            else:
                e = max(g.eyes, key=lambda e: (e["size"], e["x"] * side)) if g.eyes else None
                c = (g.base @ np.array([e["x"], e["y"], e["z"], 1.0]))[:3] if e else face
                es = (e["size"] if e else 1.0) * g.k
                e0, e1, a0, a1, f0, f1 = c + q * es * 5.0, c + q * es * 3.1, c - _v(0, 0.1 * es, 0), c, 44, 42
                d, reach = es * 4, es * 5
            focus, lens, ground = d * 0.92, 0.0035 * d, False
        elif name == "vista_gigante" and g:
            e0 = face + gd * hs_g * 0.75 + _v(0, hs_g * 0.25, 0)
            e1 = e0 + _v(0, -hs_g * 0.12, hs_g * 0.15)
            a0, a1 = _v(0, 0, 3), _v(0, 0.6, 4)
            focus, lens, reach = float(np.linalg.norm(e0 - a0)), 0.05, 40.0
            f0, f1 = (math.degrees(2 * math.atan(q / focus)) for q in (10.0, 5.5))
        else:  # geral
            z = 25.5 if not wd.closed else 22
            e0, e1 = _v(-1.5, 1.8, z), _v(-1.1, 2.7, z - 6)
            a0 = _v(0, 4.5, -20)
            up = min(face[1] * 0.62, 27) if g else min(face[1] * 0.8, 9)
            a1 = _v(face[0] * 0.3, up, -62 if g and not wd.closed else -26)
            if wd.closed:
                a0, a1 = _v(0, 3.4, -10), _v(0, min(5.0, up), -14)
            f0 = f1 = 60
            focus, lens, reach = 45, 0.02, 85.0 if not wd.closed else 30.0
        if push < 0 and name in ("medio", "corpo", "multidao", "objeto", "close"):
            e0, e1, f0, f1 = e1, e0, f1, f0
        shake = 0.02 if s["shake"] or s["giant"] in ("ergue", "ruge") else 0.0
        scale = focus * 0.012

        def at(u: float, t: float) -> dict:
            k = acting.ease(u)
            o, a = e0 * (1 - k) + e1 * k, a0 * (1 - k) + a1 * k
            hand = _v(math.sin(t * 1.3) * 0.10, math.sin(t * 1.7 + 1) * 0.08, 0) * scale
            j = shake * (1 + scale * 6) * _v(math.sin(t * 61), math.sin(t * 47 + 1), 0)
            if s["giant"] == "acorda" and name.startswith("gigante"):
                q = t - 0.42 * s["dur"]
                if 0 < q < 0.6:
                    j = j + 0.05 * focus * 0.12 * (0.6 - q) * _v(math.sin(t * 90), math.sin(t * 77), 0)
            o = o + hand + j
            if lead:  # quem corre ou anda leva a câmera junto
                dz = acting.pose(lead["do"], t, lead["f"], lead["feel"], s["dur"]).get("dz", 0.0)
                go = _v(math.sin(lead["yaw"]) * dz, 0, math.cos(lead["yaw"]) * dz)
                o, a = o + go, a + go
            if ground:
                o[1] = max(o[1], 0.22, wd.height(o[0], o[2]) + 0.8)
            return {
                "o": o,
                "a": a + j * 1.3,
                "fov": f0 + (f1 - f0) * k,
                "foco": max(0.6, focus),
                "lente": lens,
                "alc": reach,
            }

        return at

    # ------------------------------------------------------------------ plano
    def open(self, i: int) -> None:
        s = self.shots[i]
        seed = self.script["seed"] * 31 + i * 7
        self.i, self.s = i, s
        self.actors, self.extras = self._cast(s, seed), self._crowd(s, seed)
        self.cam = self._camera(s, seed, self.actors)
        cams = [self._mix(u, u, u * s["dur"], u * s["dur"]) for u in np.linspace(0, 1, 7)]
        C, R = self.lim
        W = self.size[0] / self.size[1]
        self.gpu.load("cv", self.world.batch, visible(C, R, cams, W))
        shade = casting(C, R, cams)
        if self.world.closed:  # paredes e teto deixam a luz entrar
            far = (np.abs(C[:, 0]) > 17) | (C[:, 1] > 14) | (C[:, 2] < -32)
            shade &= ~far
            shade &= R < 25
        self.gpu.load("cs", self.world.batch, shade)
        J, n = Batch(), 0
        for a in self.actors:
            prop = self.world.props.get(a["prop"]) if a["prop"] else None
            for m, M, c, k, o in person_batch(a["c"]["look"], a["c"]["extras"], prop, a["do"]).p:
                J.p.append((m, M, c, k, o + n))
            n += people.NB
        for a in self.extras:
            for m, M, c, k, o in person_batch(a["look"], a["extras"], None, a["do"]).p:
                J.p.append((m, M, c, k, o + n))
            n += people.NB
        self.people = bool(J.p)
        if self.people:
            self.gpu.load("gente", J)
        look = self.script["world"]["looks"][s["look"]]
        kind = look["particles"]
        self.part = None
        if kind != "nenhuma" and not s["cam"].startswith("gigante"):
            self.part = self.parts.setdefault(kind, Particles(kind))
            self.gpu.load("part", self.part.batch)
        self.lights = self._lights(s, look, cams[3])
        big = cams[3]["alcance"] >= 25
        self.names = [
            "cv",
            *(["gigante"] if self.giant and s["giant"] != "some" else []),
            *(["ceu"] if self.sky.p else []),
            *(["gente"] if self.people else []),
            *(["part"] if self.part else []),
        ]
        self.shadows = [
            "cs",
            *(["gigante"] if self.giant and s["giant"] != "some" and big else []),
            *(["gente"] if self.people else []),
        ]

    def _lights(self, s: dict, look: dict, cam: dict) -> list:
        a = cam["alvo0"]
        if s["cam"].startswith("gigante") and self.giant and s["cam"] != "gigante":
            if not look["night"]:
                return []
            f, d, h = self.giant.head()
            k = 0.30 * (h * 0.8) ** 2
            q = np.array(a)
            return [
                (tuple(q + d * h * 0.62 + _v(-0.42 * h, -0.5 * h, 0.1 * h)), (1.0, 0.52, 0.22), k),
                (tuple(q + d * h * 0.7 + _v(0.55 * h, 0.4 * h, 0)), (0.38, 0.52, 1.0), k * 0.8),
            ]
        if not look["night"] and not self.world.closed:
            return []
        near = cam["olho0"] + (a - cam["olho0"]) * min(1.0, 12 / (np.linalg.norm(a - cam["olho0"]) + 1e-6))
        out = sorted(self.world.lights, key=lambda q: np.linalg.norm(np.array(q[0]) - near))[:13]
        if s["cam"] in (*CLOSE, "multidao", "costas"):
            out = [(tuple(_v(1.6, 3.0, 6.7)), (1.0, 0.70, 0.42), 2.9), *out]
        return out

    def _mix(self, u0: float, u1: float, t0: float, t1: float) -> dict:
        a, b = self.cam(u0, t0), self.cam(u1, t1)
        return {
            "olho0": a["o"],
            "olho1": b["o"],
            "alvo0": a["a"],
            "alvo1": b["a"],
            "fov": a["fov"],
            "foco": a["foco"],
            "lente": a["lente"],
            "alcance": a["alc"],
        }

    def _bones(self, t: float) -> np.ndarray:
        s, out = self.s, []
        for a in self.actors:
            p = acting.pose(a["do"], t, a["f"], a["feel"], s["dur"])
            if a["speaks"] and a["do"] not in ("psiu", "sopra"):
                v = self.voice(s["start"] + t)
                p["boca"] = (
                    max(v, 0.0) if a["do"] not in ("grita", "chora", "ri") else max(v, p.get("boca", 0) * 0.7)
                )
                p["sobr"] = p.get("sobr", 0) + 0.4 * v
            elif s["who"] in self.cast and a["do"] == "fala":  # outro está falando: este só gesticula
                p["boca"] = 0.0
            if a["prop"] and p.get("prop") is None:
                x, y, z = p.get("md", (-0.42, 0.72, 0.10))
                p["prop"] = T(x, y - 0.06, z + 0.14)
            dz = p.pop("dz", 0.0)
            x, z = a["x"] + math.sin(a["yaw"]) * dz, a["z"] + math.cos(a["yaw"]) * dz
            out.append(people.pose_bones(a["c"]["look"], people.stand(x, z, a["yaw"], a["c"]["height"]), p))
        for a in self.extras:
            p = acting.pose(a["do"], t, a["f"], a["feel"], s["dur"])
            dz = p.pop("dz", 0.0)
            x, z = a["x"] + math.sin(a["yaw"]) * dz, a["z"] + math.cos(a["yaw"]) * dz
            out.append(people.pose_bones(a["look"], people.stand(x, z, a["yaw"], a["k"]), p))
        return np.concatenate(out)

    def _sky(self, t: float) -> np.ndarray:
        out = []
        for d, M, move, f in self.world.sky:
            c = (d.lo + d.hi) / 2
            y = 0.7 * math.sin(t * 0.9 + f)
            R = (
                RY(t * 0.5 + f)
                if move == "gira"
                else RZ(0.10 * math.sin(t * 1.4 + f)) @ RY(0.18 * math.sin(t * 0.5 + f))
            )
            out.append(T(0, y, 0) @ M @ T(*c) @ R @ T(*(-c)))
        return np.array(out)

    def frame(self, t: float) -> np.ndarray:
        """Quadro (altura, largura, 3) no tempo ``t`` do plano aberto."""
        s, g = self.s, self.gpu
        t1 = t + 0.5 / self.fps
        cam = self._mix(t / s["dur"], t1 / s["dur"], t, t1)
        clock = s["start"] + t
        if self.people:
            g.animate("gente", self._bones(t), self._bones(t1))
        if self.giant and s["giant"] != "some":
            g.animate(
                "gigante",
                self.giant.bones(s["giant"], t, s["dur"], clock),
                self.giant.bones(s["giant"], t1, s["dur"], clock + 0.5 / self.fps),
            )
        if self.sky.p:
            g.animate("ceu", self._sky(clock), self._sky(clock + 0.5 / self.fps))
        if self.part:
            g.animate("part", self.part.bones(clock, cam), self.part.bones(clock + 0.5 / self.fps, cam))
        g.n = self.samples or (22 if s["cam"] in CLOSE else 14)
        return g.frame(clock, cam, self.climates[s["look"]], self.names, self.lights, 0.0, self.shadows)

    # ---------------------------------------------------------------- legenda
    def caption(self, img: np.ndarray, t: float) -> np.ndarray:
        for i, (w, a, b, who) in enumerate(self.words):
            end = min(self.words[i + 1][1], b + 0.35) if i + 1 < len(self.words) else b + 0.12
            if a <= t < end:
                break
        else:
            return img
        W, H = self.size
        key = w.upper().strip(' "“”'), who
        if key not in self._cap:
            size = 104
            font = ImageFont.truetype(str(FONTS / "Poppins-Black.ttf"), size)
            while font.getlength(key[0]) > 860 and size > 40:
                size -= 6
                font = ImageFont.truetype(str(FONTS / "Poppins-Black.ttf"), size)
            im = Image.new("RGBA", (1080, 220))
            d = ImageDraw.Draw(im)
            d.text(
                (545, 118),
                key[0],
                font=font,
                fill=(0, 0, 0, 150),
                anchor="mm",
                stroke_width=15,
                stroke_fill=(0, 0, 0, 150),
            )
            d.text(
                (540, 108),
                key[0],
                font=font,
                fill=self.cap_colors.get(who, "#ffe72e"),
                anchor="mm",
                stroke_width=11,
                stroke_fill="#111111",
            )
            self._cap[key] = im.transform(
                im.size, Image.Transform.AFFINE, (1, 0.17, -19, 0, 1, 0), Image.Resampling.BICUBIC
            )
        k = (1 + 0.22 * max(0.0, 1 - (t - a) / 0.10)) * W / 1080
        im = self._cap[key]
        if abs(k - 1) > 1e-3:
            im = im.resize((int(1080 * k), int(220 * k)), Image.Resampling.BILINEAR)
        base = Image.fromarray(img)
        base.paste(im, (W // 2 - im.width // 2, int(H * 0.725) - im.height // 2), im)
        return np.asarray(base)

    def close(self) -> None:
        self.gpu.c.release()


def giant_views(giant: dict, size: int = 512) -> Image.Image:
    """O gigante sozinho, de frente e de três quartos, para a IA conferir o que projetou."""
    gray = {"material": "calcada", "color": "#8f949c"}
    look = {
        "sun": "#fff0dd",
        "zenith": "#7aa0cf",
        "horizon": "#cfd9e4",
        "height": 42,
        "side": -28,
        "fog": 0.0,
        "clouds": 0.0,
    }
    base = {
        "lines": [{"who": "narrador", "text": "x", "shots": [{"cam": "gigante"}]}],
        "giant": {**giant, "place": "fundo", "turn": 0, "size": 40},
        "world": {"ground": gray, "land": gray, "relief": "plano", "looks": {"claro": look}},
    }
    script = spec.clean(base)
    world = World(script)
    g = Giant(script["giant"], world)
    gpu = Engine(size, size, world.signs.image, 8)
    try:
        gpu.load("chao", world.batch)
        gpu.load("gigante", g.batch)
        B = g.bones("parado", 0.0, 1.0, 0.0)
        gpu.animate("gigante", B, B)
        tall = (g.hi[1] - g.lo[1]) * g.k
        wide = max(tall, (g.hi[0] - g.lo[0]) * g.k, (g.hi[2] - g.lo[2]) * g.k * 0.8)
        aim = _v(g.base[0, 3], g.base[1, 3] + (g.lo[1] + g.hi[1]) / 2 * g.k, g.base[2, 3])
        out = Image.new("RGB", (size * 2, size))
        for i, a in enumerate((0.0, 0.95)):
            eye = aim + _v(math.sin(a), 0.16, math.cos(a)) * wide * 1.75
            cam = {
                "olho0": eye,
                "olho1": eye,
                "alvo0": aim,
                "alvo1": aim,
                "fov": 42,
                "foco": wide * 1.7,
                "lente": 0.001,
                "alcance": wide * 1.2,
            }
            names = ["chao", "gigante"]
            out.paste(
                Image.fromarray(
                    gpu.frame(
                        0.0, cam, climate(script["world"]["looks"]["claro"]), names, (), 0.0, names
                    ).copy()
                ),
                (size * i, 0),
            )
        return out
    finally:
        gpu.c.release()
