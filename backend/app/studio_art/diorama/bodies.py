"""Personagens criados na hora: medidas + cores + formas livres (da IA) → malha presa a um esqueleto.

Não há boneco pronto. ``clean_body`` valida o projeto do personagem e ``Body`` monta o corpo. Cada forma
livre é dada em medidas do bloco onde está presa (cabeça, peito, braço...): ``x`` de -1 a 1 (esquerda a
direita), ``y`` de 0 (base) a 1 (topo), ``z`` de -1 (costas) a 1 (frente) e tamanho 1 = o tamanho do bloco.
Assim o chapéu acompanha a cabeça de uma criança ou de um gigante. Frente do personagem = +z.
"""

from __future__ import annotations

import hashlib
import math
import random
import re
from dataclasses import dataclass

import numpy as np

from app.studio_art.diorama.mesh import DARK, SKINS, WHITE, Color, Mesh, rgb, shade

BONES = (
    "root", "hips", "chest", "head", "arm_l", "arm_r", "fore_l", "fore_r", "leg_l", "leg_r", "shin_l",
    "shin_r", "eye_l", "eye_r", "brow_l", "brow_r", "mouth", "corner_l", "corner_r", "tail", "item",
)  # fmt: skip
INDEX = {name: i for i, name in enumerate(BONES)}
RIGS = {
    "pessoa": "anda em duas pernas (gente, robô, monstro, ave, bicho em pé)",
    "bicho": "anda em quatro patas (cachorro, gato, cavalo, vaca, dragão)",
    "flutua": "sem pernas, flutua (fantasma, espírito, nuvem, drone)",
}
SHAPES = {
    "caixa": "bloco",
    "bola": "esfera achatável",
    "cone": "ponta em cima",
    "cilindro": "tubo em pé",
    "saia": "larga embaixo e estreita em cima",
    "cupula": "meia esfera, boa para cabelo e capacete",
}
SPOTS = ("cabeca", "peito", "quadril", "braco", "mao", "perna", "pe", "cauda", "objeto")
EARS = ("humana", "pontuda", "caida", "longa", "nenhuma")
SLEEVES = ("longa", "curta", "nenhuma")
MAX_PARTS = 30
_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
# medida: (mínimo, normal, máximo)
_SIZES = {
    "height": (0.25, 1.7, 3.6),
    "head": (0.6, 1.0, 1.6),
    "build": (0.6, 1.0, 1.9),
    "torso": (0.6, 1.0, 1.6),
    "legs": (0.4, 1.0, 1.7),
    "arms": (0.5, 1.0, 1.6),
    "neck": (0.0, 0.0, 1.5),
    "snout": (0.0, 0.0, 1.2),
    "round": (0.0, 0.3, 1.0),
    "eye_size": (0.6, 1.0, 1.7),
    "energy": (0.6, 1.0, 1.5),
}
_COLORS = {
    "skin": "#C98E5E",
    "top": "#2F6FD0",
    "bottom": "#3B4A63",
    "shoes": "#4A2E1B",
    "hair": "#3A2417",
    "eyes": "#2C3038",
}


# --------------------------------------------------------------------------- validação
def _number(value: object, lo: float, default: float, hi: float) -> float:
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default
    return round(max(lo, min(hi, number)), 3) if math.isfinite(number) else default


def _color(value: object, default: str) -> str:
    return str(value).upper() if _COLOR.match(str(value or "")) else default


def _part(raw: dict) -> dict | None:
    if raw.get("on") not in SPOTS or raw.get("shape") not in SHAPES:
        return None
    part = {"on": raw["on"], "shape": raw["shape"], "color": _color(raw.get("color"), "#B9C3CC")}
    for key, limits in (("x", (-2.5, 0.0, 2.5)), ("y", (-1.5, 0.5, 2.6)), ("z", (-2.6, 0.0, 2.6))):
        part[key] = _number(raw.get(key), *limits)
    for key in ("w", "h", "d"):
        part[key] = _number(raw.get(key), 0.04, 0.4, 2.8)
    for key in ("tilt", "lean"):
        part[key] = _number(raw.get(key), -180, 0, 180)
    if (
        part["on"] in ("peito", "quadril")
        and part["shape"] in ("bola", "cupula", "caixa")
        and part["h"] > 0.3
    ):
        for key in ("w", "d"):  # casco e barriga: volumosos, mas sem engolir o personagem
            part[key] = min(part[key], 1.7)
    part["mirror"] = bool(raw.get("mirror"))
    return _clear_face(part)


def _clear_face(p: dict) -> dict:
    """Cabelo, capuz e capacete não podem tapar os olhos e a boca: recuam até a frente do rosto."""
    low, high = p["y"] - p["h"] / 2, p["y"] + p["h"] / 2
    over = low < 0.62 and high > 0.2 and abs(p["x"]) < 0.45 and p["w"] > 0.6 and p["h"] > 0.3
    if p["on"] == "cabeca" and over and p["z"] + p["d"] > 0.9:
        if p["z"] > 0.6:  # é uma placa na frente do rosto: vira franja, no alto
            return {**p, "y": round(max(p["y"], 0.85 + p["h"] / 2), 3)}
        return {**p, "z": round(0.86 - p["d"], 3)}
    return p


def clean_body(raw: object) -> dict:
    """Projeto do personagem validado e completo. Nunca falha: o que vier errado volta ao normal."""
    raw = raw if isinstance(raw, dict) else {}
    out: dict = {"rig": raw["rig"] if raw.get("rig") in RIGS else "pessoa"}
    out |= {k: _number(raw.get(k), *limits) for k, limits in _SIZES.items()}
    out |= {k: _color(raw.get(k), default) for k, default in _COLORS.items()}
    out["ears"] = raw["ears"] if raw.get("ears") in EARS else "humana"
    out["sleeves"] = raw["sleeves"] if raw.get("sleeves") in SLEEVES else "longa"
    out |= {k: bool(raw.get(k)) for k in ("shorts", "bald", "lashes")}
    if out["rig"] == "bicho":
        out["snout"] = max(out["snout"], 0.25)
        out["ears"] = "pontuda" if out["ears"] == "humana" else out["ears"]
    elif out["ears"] == "humana":
        out["neck"] = min(out["neck"], 0.12)
    given = raw.get("parts") if isinstance(raw.get("parts"), list) else []
    parts = [_part(p) for p in given[:MAX_PARTS] if isinstance(p, dict)]
    out["parts"] = [p for p in parts if p]
    return out


# --------------------------------------------------------------------------- formas
def _ring(half_x: float, half_z: float, cut: float) -> list[tuple[float, float]]:
    """Octógono: retângulo com os cantos cortados (``cut`` em unidades)."""
    cx, cz = min(cut, half_x * 0.6), min(cut, half_z * 0.6)
    a, b = half_x - cx, half_z - cz
    return [
        (half_x, -b), (half_x, b), (a, half_z), (-a, half_z),
        (-half_x, b), (-half_x, -b), (-a, -half_z), (a, -half_z),
    ]  # fmt: skip


def _circle(half_x: float, half_z: float, sides: int = 8) -> list[tuple[float, float]]:
    turn = [2 * math.pi * (i + 0.5) / sides for i in range(sides)]
    return [(half_x * math.cos(a), half_z * math.sin(a)) for a in turn]


def _levels(shape: str, w: float, h: float, d: float, cut: float) -> list[tuple[float, list]]:
    """Anéis de baixo para cima, com o centro da forma na origem."""
    x, y, z = w / 2, h / 2, d / 2
    if shape == "caixa":
        c = min(cut, h * 0.3)
        if c < 0.012:
            return [(-y, _ring(x, z, 1e-4)), (y, _ring(x, z, 1e-4))]
        inner = _ring(max(x - c, x * 0.4), max(z - c, z * 0.4), cut * 0.6)
        return [(-y, inner), (c - y, _ring(x, z, cut)), (y - c, _ring(x, z, cut)), (y, inner)]
    if shape in ("bola", "cupula"):
        start = -math.pi / 2 if shape == "bola" else 0.0
        n, low = (5, -y) if shape == "bola" else (3, -y)
        tall = h if shape == "cupula" else y
        base = low if shape == "cupula" else 0.0
        out = []
        for i in range(n + 1):
            a = start + (math.pi / 2 - start) * i / n
            k = max(0.02, math.cos(a))
            out.append((base + tall * math.sin(a), _circle(x * k, z * k)))
        return out
    top = {"cone": 0.02, "cilindro": 1.0, "saia": 0.55}[shape]
    return [(-y, _circle(x, z)), (y, _circle(x * top, z * top))]


def _turn(axis: str, a: float) -> np.ndarray:
    c, s = math.cos(a), math.sin(a)
    rows = {
        "x": ((1, 0, 0), (0, c, -s), (0, s, c)),
        "y": ((c, 0, s), (0, 1, 0), (-s, 0, c)),
        "z": ((c, -s, 0), (s, c, 0), (0, 0, 1)),
    }[axis]
    return np.array(rows, dtype=float)


@dataclass(slots=True)
class Block:
    """Bloco do corpo, em coordenadas do osso: centro, tamanho e osso(s)."""

    bones: tuple[str, ...]
    x: float
    y: float
    z: float
    w: float
    h: float
    d: float


class Body:
    """Malha e juntas de um personagem validado por ``clean_body``."""

    def __init__(self, spec: dict) -> None:
        self.spec = spec
        self.mesh = Mesh()
        self.rng = random.Random(1)  # noqa: S311 - variação de tom das faces
        self.joints = np.zeros((len(BONES), 3))
        self.colors = {k: rgb(spec[k]) for k in _COLORS}
        self.cut = 0.03 + 0.2 * spec["round"]
        self.blocks: dict[str, Block] = {}
        (self._quadruped if spec["rig"] == "bicho" else self._biped)()
        self._face()
        self._parts()
        # altura real → tamanho na maquete: gigantes e filhotes continuam legíveis na tela
        self.scale = 4.5 * (spec["height"] / 1.7) ** 0.75 / self.top
        self.array = self.mesh.array()
        trunk = self.array[np.isin(self.array[:, 9], [INDEX["chest"], INDEX["hips"], INDEX["head"]])]
        self.girth = 2 * float(np.abs(trunk[:, 0]).max()) * self.scale  # largura real, com asas e casco

    # ------------------------------------------------------------------------- corpo
    def solid(self, bone, shape, at, size, color: Color, turn=None, cut=None) -> None:  # noqa: ANN001, PLR0913
        """Forma convexa no osso: anéis ligados por faces."""
        rings = _levels(shape, *size, self.cut if cut is None else cut)
        turn = np.eye(3) if turn is None else turn
        at = np.asarray(at, dtype=float)
        pts = [[turn @ (x, y, z) + at for x, z in ring] for y, ring in rings]
        limb, n = INDEX[bone], len(pts[0])
        tint = 0.05 if shape in ("bola", "cupula") else 0.0
        for low, high in zip(pts, pts[1:], strict=False):
            for i in range(n):
                j = (i + 1) % n
                c = shade(color, 1 + self.rng.uniform(-tint, tint)) if tint else color
                self.mesh.quad(low[i], low[j], high[j], high[i], c, limb, at)
        for ring in (pts[0], pts[-1]):
            for i in range(1, n - 1):
                self.mesh.tri(ring[0], ring[i], ring[i + 1], color, limb, at)

    def _joint(self, bone: str, x: float, y: float, z: float) -> None:
        self.joints[INDEX[bone]] = (x, y, z)

    def _block(self, name: str, block: Block, color: Color, shape: str = "caixa") -> None:
        self.blocks[name] = block
        for bone in block.bones:
            self.solid(bone, shape, (block.x, block.y, block.z), (block.w, block.h, block.d), color)

    def _limb(self, side: str, length: float, thick: float, colors: tuple, names: tuple) -> None:
        """Braço ou perna em dois segmentos: ``names`` = (de cima, de baixo) no osso."""
        half = length / 2
        upper, lower = f"{names[0]}_{side}", f"{names[1]}_{side}"
        self.solid(upper, "caixa", (0, -half / 2, 0), (thick, half + 0.05, thick * 1.05), colors[0])
        self.solid(lower, "caixa", (0, -half / 2, 0), (thick * 0.92, half + 0.04, thick * 0.97), colors[1])
        self._joint(lower, 0, -half, 0)

    def _biped(self) -> None:
        s, c = self.spec, self.colors
        floats = s["rig"] == "flutua"
        leg = 0.45 if floats else 0.86 * s["legs"]
        wide, deep, tall = 0.84 * s["build"], 0.46 * (0.45 + 0.55 * s["build"]), 0.88 * s["torso"]
        self.leg, self.trunk = leg, tall
        self._joint("hips", 0, leg, 0)
        self._block("quadril", Block(("hips",), 0, 0, 0, wide * 1.02, 0.3, deep * 1.05), c["bottom"])
        self._block("peito", Block(("chest",), 0, tall / 2, 0, wide, tall, deep), c["top"])
        if floats:  # barra do manto afinando, sem pernas
            for i, k in enumerate((0.92, 0.7, 0.42)):
                at = (0.05 * (-1) ** i, -0.18 - 0.2 * i, -0.04 * i)
                self.solid("hips", "caixa", at, (wide * k, 0.26, deep * k), c["bottom"])
        else:
            shin = c["skin"] if s["shorts"] else c["bottom"]
            for side, k in (("l", 1), ("r", -1)):
                self._joint(f"leg_{side}", k * wide * 0.25, 0, 0)
                self._limb(
                    side, leg - 0.1, 0.32 * (0.6 + 0.4 * s["build"]), (c["bottom"], shin), ("leg", "shin")
                )
            self.blocks["perna"] = Block(("leg_l", "leg_r"), 0, -leg / 4, 0, 0.32, leg / 2, 0.34)
            foot = Block(("shin_l", "shin_r"), 0, 0.02 - leg / 2, 0.07, 0.33, 0.2, 0.5)
            self._block("pe", foot, c["shoes"])
        arm, thick = 0.92 * s["arms"], 0.23 * (0.6 + 0.4 * s["build"])
        sleeve = {"longa": (c["top"],) * 2, "curta": (c["top"], c["skin"]), "nenhuma": (c["skin"],) * 2}
        for side, k in (("l", 1), ("r", -1)):
            self._joint(f"arm_{side}", k * (wide / 2 + thick * 0.42), tall - 0.1, 0)
            self._limb(side, arm, thick, sleeve[s["sleeves"]], ("arm", "fore"))
        self.blocks["braco"] = Block(("arm_l", "arm_r"), 0, -arm / 4, 0, thick, arm / 2, thick)
        hand = Block(("fore_l", "fore_r"), 0, -arm / 2 - 0.07, 0, thick * 0.95, 0.2, thick)
        self._block("mao", hand, c["skin"])
        neck = 0.08 + 0.7 * s["neck"]
        self.solid("chest", "caixa", (0, tall + neck / 2 - 0.02, 0), (0.28, neck + 0.08, 0.26), c["skin"])
        self._head((0, tall + neck, 0), 0.8 * s["head"], 0.76 * s["head"], 0.72 * s["head"])
        self._joint("tail", 0, 0, -deep / 2)
        self.blocks["cauda"] = Block(("tail",), 0, 0.35, 0, 0.2, 0.7, 0.2)
        long = any(
            p["on"] == "objeto" and p["h"] > 1.6 for p in s["parts"]
        )  # cajado, lança: ao lado do rosto
        self._joint("item", -(wide / 2 + 0.25) if long else 0, tall * 0.3, deep / 2 + 0.42)
        self.blocks["objeto"] = Block(("item",), 0, 0.3, 0, 0.6, 0.6, 0.6)
        self.top = leg + tall + neck + 0.76 * s["head"]

    def _quadruped(self) -> None:
        s, c = self.spec, self.colors
        leg, long = 0.72 * s["legs"], 1.55 * s["torso"]
        wide, tall = 0.72 * s["build"], 0.7 * (0.4 + 0.6 * s["build"])
        self.leg, self.trunk = leg, tall
        self._joint("chest", 0, leg, 0)
        self._joint("hips", 0, leg, 0)
        body = Block(("chest",), 0, tall / 2 - 0.08, 0, wide, tall, long)
        self._block("peito", body, c["skin"])
        self.blocks["quadril"] = Block(("chest",), 0, body.y, -long / 4, wide, tall, long / 2)
        thick = 0.24 * (0.55 + 0.45 * s["build"])
        for side, k in (("l", 1), ("r", -1)):
            self._joint(f"arm_{side}", k * (wide / 2 - thick * 0.55), 0, long / 2 - thick * 0.8)
            self._joint(f"leg_{side}", k * (wide / 2 - thick * 0.55), 0, thick * 0.8 - long / 2)
            self._limb(side, leg - 0.06, thick, (c["skin"],) * 2, ("arm", "fore"))
            self._limb(side, leg - 0.06, thick, (c["skin"],) * 2, ("leg", "shin"))
        self.blocks["braco"] = Block(("arm_l", "arm_r"), 0, -leg / 4, 0, thick, leg / 2, thick)
        self.blocks["perna"] = Block(("leg_l", "leg_r"), 0, -leg / 4, 0, thick, leg / 2, thick)
        paws = ("fore_l", "fore_r", "shin_l", "shin_r")
        self._block("pe", Block(paws, 0, 0.05 - leg / 2, 0.03, thick * 1.1, 0.14, thick * 1.35), c["shoes"])
        self.blocks["mao"] = self.blocks["pe"]
        up, ahead = 0.25 + 0.95 * s["neck"], long / 2 + 0.1 + 0.3 * s["neck"]
        if s["neck"] > 0.1:
            lean = _turn("x", 0.35)
            at = (0, tall * 0.55 + up * 0.4, long / 2 - 0.02 + 0.12 * s["neck"])
            self.solid("chest", "caixa", at, (wide * 0.5, up + 0.45, wide * 0.58), c["skin"], lean)
        else:
            at = (0, tall * 0.55, long / 2)
            self.solid("chest", "caixa", at, (wide * 0.55, tall * 0.8, 0.45), c["skin"], _turn("x", 0.5))
        size = 0.74 * s["head"]
        self._head((0, tall * 0.5 + up, ahead), size, size * 0.92, size * 0.9)
        self._joint("tail", 0, tall * 0.7, -long / 2)
        self.blocks["cauda"] = Block(("tail",), 0, 0.35, 0, 0.17, 0.7, 0.17)
        if not any(p["on"] == "cauda" for p in s["parts"]):
            self.solid("tail", "caixa", (0, 0.32, 0), (0.15, 0.7, 0.15), c["skin"])
        self._joint("item", 0, 0, ahead + size)
        self.blocks["objeto"] = Block(("item",), 0, 0.3, 0, 0.5, 0.5, 0.5)
        self.top = leg + tall * 0.5 + up + size * 0.92

    def _head(self, at: tuple, w: float, h: float, d: float) -> None:
        s, c = self.spec, self.colors
        self._joint("head", *at)
        self._block("cabeca", Block(("head",), 0, h / 2, 0, w, h, d), c["skin"])
        ears = s["ears"]
        for k in (-1, 1):
            if ears == "humana":
                self.solid("head", "caixa", (k * (w / 2 + 0.03), h * 0.45, 0), (0.1, 0.2, 0.16), c["skin"])
            elif ears == "pontuda":
                at = (k * w * 0.34, h * 1.12, -d * 0.1)
                self.solid("head", "cone", at, (w * 0.34, h * 0.42, d * 0.24), shade(c["skin"], 0.85))
            elif ears == "caida":
                at = (k * (w / 2 + 0.05), h * 0.55, -d * 0.05)
                self.solid("head", "caixa", at, (0.12, h * 0.62, d * 0.4), shade(c["skin"], 0.72))
            elif ears == "longa":
                at = (k * w * 0.22, h * 1.4, -d * 0.1)
                self.solid("head", "caixa", at, (w * 0.2, h * 0.95, d * 0.16), shade(c["skin"], 0.92))
        if s["rig"] == "pessoa" and ears == "humana" and not s["bald"] and not self._long_hair():
            self.solid("head", "caixa", (0, h * 0.9, -d * 0.04), (w * 1.06, h * 0.34, d * 1.08), c["hair"])
            self.solid("head", "caixa", (0, h * 0.5, -d * 0.47), (w * 1.05, h * 0.85, d * 0.2), c["hair"])
            for k in (-1, 1):
                at = (k * w * 0.51, h * 0.68, -d * 0.2)
                self.solid("head", "caixa", at, (w * 0.09, h * 0.5, d * 0.5), c["hair"])

    def _long_hair(self) -> bool:
        """A IA já desenhou o cabelo da nuca? (Se só fez o topo, um chapéu deixaria a pessoa careca.)"""
        hair = self.colors["hair"]
        return any(
            p["on"] == "cabeca"
            and p["z"] < 0
            and p["w"] > 0.8
            and p["h"] > 0.7
            and math.dist(rgb(p["color"]), hair) < 0.3
            for p in self.spec["parts"]
        )

    # ------------------------------------------------------------------------- rosto
    def _face(self) -> None:
        """Olhos, sobrancelhas e boca são ossos: piscam, franzem, sorriem e falam."""
        s, c, b = self.spec, self.colors, self.blocks["cabeca"]
        front, k = b.d / 2, s["eye_size"] * b.w / 0.8
        for side, sign in (("l", 1), ("r", -1)):
            x = sign * b.w * 0.25
            self._joint(f"eye_{side}", x, b.h * 0.52, front)
            self.solid(f"eye_{side}", "caixa", (0, 0, 0.0), (0.17 * k, 0.2 * k, 0.05), WHITE, cut=0.03)
            iris = (0, -0.01 * k, 0.03)
            self.solid(f"eye_{side}", "caixa", iris, (0.12 * k, 0.165 * k, 0.03), c["eyes"], cut=0.01)
            shine = (0.025 * k, 0.04 * k, 0.05)
            self.solid(f"eye_{side}", "caixa", shine, (0.035 * k, 0.045 * k, 0.012), WHITE, cut=0)
            if s["lashes"]:
                lash = (sign * 0.03 * k, 0.1 * k, 0.03)
                self.solid(f"eye_{side}", "caixa", lash, (0.22 * k, 0.045 * k, 0.05), DARK, cut=0)
            self._joint(f"brow_{side}", x, b.h * 0.52 + 0.16 * k, front + 0.02)
            brow = shade(c["hair"], 0.8) if s["rig"] == "pessoa" else shade(c["skin"], 0.6)
            self.solid(f"brow_{side}", "caixa", (0, 0, 0), (0.18 * k, 0.04, 0.05), brow, cut=0)
        y, long = b.h * 0.2, 0.0
        if s["snout"] > 0.05:
            long = 0.55 * s["snout"] * b.d + 0.08
            size = (b.w * 0.56, b.h * 0.4, long * 2)
            self.solid("head", "caixa", (0, b.h * 0.24, front), size, shade(c["skin"], 1.1))
            self.solid("head", "caixa", (0, b.h * 0.4, front + long), (0.16, 0.11, 0.08), DARK)
        else:
            nose = shade(c["skin"], 0.88)
            self.solid("head", "caixa", (0, b.h * 0.36, front + 0.03), (0.11, 0.1, 0.09), nose, cut=0.02)
        lip, wide = rgb("#7A2E28"), 0.24 * b.w / 0.8
        self._joint("mouth", 0, y, front + long + 0.012)
        self.solid("mouth", "caixa", (0, 0, 0), (wide, 0.05, 0.035), lip, cut=0)
        for side, sign in (("l", 1), ("r", -1)):
            self._joint(f"corner_{side}", sign * wide * 0.56, y, front + long + 0.012)
            self.solid(f"corner_{side}", "caixa", (0, 0, 0), (0.07, 0.055, 0.035), lip, cut=0)

    # ------------------------------------------------------------------------- formas livres
    def _parts(self) -> None:
        """Cabelo, roupa, acessórios, chifres, asas... tudo o que a IA inventou para este personagem."""
        for i, p in enumerate(self.spec["parts"]):
            b = self.blocks.get(p["on"])
            if b is None:  # perna em quem flutua
                continue
            size = [max(0.03, p[k] * v) for k, v in (("w", b.w), ("h", b.h), ("d", b.d))]
            y = b.y + (p["y"] - 0.5) * b.h
            two_sided = len(b.bones) > 1
            sides = (1, -1) if p["mirror"] and (two_sided or abs(p["x"]) > 0.02) else (1,)
            for sign in sides:
                x = sign * (b.x + p["x"] * b.w / 2)
                turn = _turn("z", sign * math.radians(p["tilt"])) @ _turn("x", math.radians(p["lean"]))
                at = (x, y, b.z + p["z"] * b.d / 2 + 0.002 * i)  # evita faces coladas piscando
                bones = b.bones if not two_sided else [n for n in b.bones if n.endswith("lr"[sign < 0])]
                for bone in bones:
                    self.solid(bone, p["shape"], at, size, rgb(p["color"]), turn, min(self.cut, 0.08))
        if not any(p["on"] == "objeto" for p in self.spec["parts"]):
            self.solid("item", "caixa", (0, 0.28, 0), (0.62, 0.5, 0.5), rgb("#B9803F"), cut=0.02)
            self.solid("item", "caixa", (0, 0.28, 0), (0.66, 0.1, 0.54), rgb("#8A5A2B"), cut=0)


# --------------------------------------------------------------------------- sem IA
def _seed(text: str) -> random.Random:
    return random.Random(int(hashlib.sha256(text.encode()).hexdigest()[:8], 16))  # noqa: S311


def from_look(look: dict) -> dict:
    """Aparência simples das versões anteriores (camisa, calça, pele, chapéu) → projeto do personagem."""
    age, hat = look.get("age", "adulto"), look.get("hat", "nenhum")
    red = "#E23B33"
    hats = {
        "palha": [
            {"on": "cabeca", "shape": "cilindro", "y": 1.0, "w": 2.0, "h": 0.12, "d": 2.1, "color": "#EBC56A"},
            {"on": "cabeca", "shape": "saia", "y": 1.22, "w": 1.1, "h": 0.42, "d": 1.2, "color": "#EBC56A"},
            {"on": "cabeca", "shape": "cilindro", "y": 1.1, "w": 1.12, "h": 0.12, "d": 1.22, "color": red},
        ],
        "bone": [
            {"on": "cabeca", "shape": "cupula", "y": 1.02, "w": 1.15, "h": 0.36, "d": 1.2, "color": red},
            {"on": "cabeca", "shape": "caixa", "y": 0.9, "z": 1.2, "w": 0.8, "h": 0.08, "d": 0.6, "color": red},
        ],
        "cabelo_longo": [
            {"on": "cabeca", "shape": "cupula", "y": 0.98, "z": -0.05, "w": 1.16, "h": 0.42, "d": 1.2, "color": look.get("hair")},
            {"on": "cabeca", "shape": "caixa", "y": 0.35, "z": -1.0, "w": 1.1, "h": 1.35, "d": 0.3, "color": look.get("hair")},
            {"on": "cabeca", "shape": "caixa", "x": 1.0, "y": 0.4, "z": -0.4, "w": 0.2, "h": 1.1, "d": 0.6, "mirror": True, "color": look.get("hair")},
        ],
        "coroa": [
            {"on": "cabeca", "shape": "cilindro", "y": 1.08, "w": 0.95, "h": 0.2, "d": 0.95, "color": "#FFC62E"},
            {"on": "cabeca", "shape": "cone", "x": 0.5, "y": 1.28, "z": 0.5, "w": 0.2, "h": 0.26, "d": 0.2, "mirror": True, "color": "#FFC62E"},
            {"on": "cabeca", "shape": "cone", "y": 1.32, "z": 0.8, "w": 0.22, "h": 0.32, "d": 0.2, "color": "#FFC62E"},
        ],
        "gorro": [
            {"on": "cabeca", "shape": "cupula", "y": 1.05, "w": 1.14, "h": 0.5, "d": 1.16, "color": red},
            {"on": "cabeca", "shape": "caixa", "y": 0.88, "w": 1.2, "h": 0.16, "d": 1.22, "color": "#FAF7EE"},
            {"on": "cabeca", "shape": "bola", "y": 1.36, "w": 0.3, "h": 0.28, "d": 0.3, "color": "#FAF7EE"},
        ],
        "capacete": [
            {"on": "cabeca", "shape": "bola", "y": 0.55, "z": -0.45, "w": 1.5, "h": 1.45, "d": 1.3, "color": "#FAF7EE"},
            {"on": "peito", "shape": "caixa", "y": 0.55, "z": -1.5, "w": 0.8, "h": 0.9, "d": 0.7, "color": "#B9C3CC"},
        ],
    }  # fmt: skip
    return clean_body(
        {
            "height": {"crianca": 1.15, "idoso": 1.6}.get(age, 1.7),
            "head": 1.18 if age == "crianca" else 1.0,
            "skin": SKINS.get(look.get("skin"), "#C98E5E"),
            "top": look.get("shirt"),
            "bottom": look.get("pants"),
            "hair": "#D8D8D8" if age == "idoso" else look.get("hair"),
            "lashes": hat == "cabelo_longo",
            "parts": hats.get(hat, []),
        }
    )


PETS = {
    "cachorro": {"height": 0.75, "skin": "#A9702F", "ears": "caida", "snout": 0.6, "energy": 1.3},
    "gato": {"height": 0.6, "skin": "#E0913F", "ears": "pontuda", "build": 0.8, "energy": 0.9},
    "cavalo": {"height": 1.7, "skin": "#8A5530", "neck": 0.8, "snout": 1.0, "legs": 1.5, "head": 0.8},
    "vaca": {"height": 1.4, "skin": "#FAF7EE", "snout": 0.7, "build": 1.4, "ears": "caida", "energy": 0.7},
    "porco": {"height": 0.8, "skin": "#F2A0A8", "snout": 0.5, "build": 1.4, "legs": 0.6},
    "galinha": {"height": 0.5, "skin": "#FAF7EE", "rig": "pessoa", "legs": 0.5, "round": 1, "ears": "nenhuma", "top": "#FAF7EE", "bottom": "#FAF7EE", "shoes": "#F28C28", "snout": 0.3},
    "robo": {"height": 1.4, "rig": "pessoa", "skin": "#D9DEE5", "top": "#B9C3CC", "bottom": "#8B96A3", "shoes": "#5B6570", "eyes": "#2F86C5", "ears": "nenhuma", "round": 0.1, "parts": [
        {"on": "cabeca", "shape": "cilindro", "y": 1.15, "w": 0.1, "h": 0.4, "d": 0.1, "color": "#8B96A3"},
        {"on": "cabeca", "shape": "bola", "y": 1.4, "w": 0.24, "h": 0.24, "d": 0.24, "color": "#E23B33"},
        {"on": "peito", "shape": "caixa", "y": 0.55, "z": 1.0, "w": 0.6, "h": 0.4, "d": 0.14, "color": "#FFF0A8"},
    ]},
}  # fmt: skip


def pet(kind: str) -> dict:
    return clean_body({"rig": "bicho", **PETS[kind]})


def improvised(name: str, about: str = "", rig: str = "pessoa") -> dict:
    """Personagem sorteado pelo nome (sempre igual para o mesmo nome), quando a IA não responde."""
    rng = _seed(name + about)
    words = set(re.findall(r"[a-zà-ú]+", f"{name} {about}".lower()))
    kid = bool(words & {"menino", "menina", "criança", "garoto", "garota", "bebê", "filho", "filha"})
    old = bool(words & {"idoso", "idosa", "avô", "avó", "velho", "velha", "senhora"})
    woman = bool(
        words & {"menina", "garota", "mulher", "mãe", "avó", "velha", "senhora", "filha", "ela", "dona"}
    )
    animal = next((k for k in PETS if k in words or (k == "robo" and "robô" in words)), None)
    if animal:
        return {**pet(animal), "energy": round(rng.uniform(0.8, 1.3), 2)}
    if rig != "pessoa":
        color = rng.choice(("#8E6BBF", "#5FA8A0", "#C97B4A", "#7C8FA6"))
        return clean_body({"rig": rig, "skin": color, "top": color, "bottom": color, "ears": "nenhuma"})
    look = {
        "shirt": rng.choice(("#2F6FD0", "#D2504A", "#3FAE49", "#8E4FA8", "#E08A2E", "#2FA3A3")),
        "pants": rng.choice(("#3B4A63", "#5A4632", "#2C3038", "#6B7F4F")),
        "hair": rng.choice(("#3A2417", "#1E1A18", "#8A5A2B", "#C98A3A", "#A6402A")),
        "skin": rng.choice(tuple(SKINS)),
        "hat": "cabelo_longo" if woman else "nenhum",
        "age": "crianca" if kid else "idoso" if old else "adulto",
    }
    body = from_look(look)
    body["build"] = round(rng.uniform(0.85, 1.25), 2)
    body["sleeves"] = rng.choice(("longa", "curta"))
    return body
