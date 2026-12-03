"""Personagens próprios do Studio (SVG), estilo cartoon 2D chapado com contorno escuro grosso.

Desenhos originais do AutoClips (não copiam personagens de terceiros). Cada personagem tem a boca
fechada e aberta, para o compositor alternar enquanto a narração toca ("falando").
viewBox 300×520; o pé fica em y≈487 (o compositor apoia o personagem no "chão").
"""

from __future__ import annotations

OUT = "#1B1B1B"
SKIN = "#F4C8A0"
HAIR = "#4A3428"
PANTS = "#3D405B"
SHOES = "#EF476F"
W = 8  # espessura do contorno

STYLE = {
    "presenter": {"shirt": "#3A86FF", "pose": "point", "brows": "neutral", "mouth": "smile"},
    "worried": {"shirt": "#8D99AE", "pose": "chest", "brows": "worried", "mouth": "worried"},
    "happy": {"shirt": "#06D6A0", "pose": "up", "brows": "happy", "mouth": "grin"},
    "hacker": {"shirt": "#2B2D42", "pose": "down", "brows": "none", "mouth": "flat"},
    "thinking": {"shirt": "#FFB703", "pose": "chin", "brows": "raised", "mouth": "flat"},
}


def _s(**attrs: object) -> str:
    base = {"stroke": OUT, "stroke-width": W, "stroke-linejoin": "round", "stroke-linecap": "round"}
    base.update({k.replace("_", "-"): v for k, v in attrs.items()})
    return " ".join(f'{k}="{v}"' for k, v in base.items())


def _arm(x: float, y: float, angle: float, color: str, length: float = 128) -> str:
    """Braço que gira no ombro (x, y); mão na ponta."""
    return (
        f'<g transform="rotate({angle} {x} {y})">'
        f'<rect x="{x - 18}" y="{y - 8}" width="36" height="{length}" rx="18" {_s(fill=color)}/>'
        f'<circle cx="{x}" cy="{y + length}" r="19" {_s(fill=SKIN)}/>'
        "</g>"
    )


def _mouth(kind: str, open_: bool) -> str:
    if open_:
        return (
            f'<ellipse cx="150" cy="168" rx="20" ry="16" {_s(fill="#7A1F2B", stroke_width=6)}/>'
            '<ellipse cx="150" cy="176" rx="11" ry="6" fill="#EF476F"/>'
        )
    return {
        "smile": f'<path d="M126 162 Q150 186 174 162" {_s(fill="none", stroke_width=7)}/>',
        "grin": f'<path d="M122 158 Q150 196 178 158 Z" {_s(fill="#FFFFFF", stroke_width=7)}/>',
        "worried": f'<path d="M128 176 Q139 166 150 176 Q161 186 172 176" {_s(fill="none", stroke_width=7)}/>',
        "flat": f'<path d="M132 172 L168 170" {_s(fill="none", stroke_width=7)}/>',
    }[kind]


def _brows(kind: str) -> str:
    return {
        "neutral": f'<path d="M108 96 L134 92 M166 92 L192 96" {_s(fill="none", stroke_width=7)}/>',
        "worried": f'<path d="M108 92 L134 100 M166 100 L192 92" {_s(fill="none", stroke_width=7)}/>',
        "happy": f'<path d="M108 98 Q121 86 134 96 M166 96 Q179 86 192 98" {_s(fill="none", stroke_width=7)}/>',
        "raised": f'<path d="M108 98 L134 96 M166 86 L192 92" {_s(fill="none", stroke_width=7)}/>',
        "none": "",
    }[kind]


def _eyes() -> str:
    eyes = ""
    for cx in (124, 176):
        eyes += f'<ellipse cx="{cx}" cy="124" rx="13" ry="15" {_s(fill="#FFFFFF", stroke_width=6)}/>'
        eyes += f'<circle cx="{cx + 2}" cy="127" r="6" fill="{OUT}"/>'
    return eyes


def character_svg(kind: str, *, mouth_open: bool = False, width: int | None = None) -> str:
    st = STYLE.get(kind, STYLE["presenter"])
    shirt = st["shirt"]
    pose = st["pose"]
    arms_back = {
        "point": _arm(88, 222, 22, shirt),
        "chest": _arm(88, 222, -34, shirt),
        "up": _arm(88, 222, 152, shirt),
        "down": _arm(88, 222, 14, shirt),
        "chin": _arm(88, 222, 18, shirt),
    }[pose]
    arms_front = {
        "point": _arm(212, 222, -150, shirt),
        "chest": _arm(212, 222, 34, shirt),
        "up": _arm(212, 222, -152, shirt),
        "down": _arm(212, 222, -14, shirt),
        "chin": _arm(212, 222, 148, shirt, length=110),
    }[pose]
    legs = (
        f'<rect x="104" y="350" width="38" height="112" rx="14" {_s(fill=PANTS)}/>'
        f'<rect x="158" y="350" width="38" height="112" rx="14" {_s(fill=PANTS)}/>'
        f'<rect x="88" y="450" width="60" height="34" rx="16" {_s(fill=SHOES)}/>'
        f'<rect x="152" y="450" width="60" height="34" rx="16" {_s(fill=SHOES)}/>'
    )
    torso = f'<rect x="80" y="200" width="140" height="170" rx="46" {_s(fill=shirt)}/>'
    if kind == "hacker":
        head = (
            f'<circle cx="150" cy="128" r="92" {_s(fill=shirt)}/>'  # capuz
            f'<circle cx="150" cy="134" r="70" {_s(fill=SKIN)}/>'
            f'<rect x="76" y="104" width="148" height="42" rx="20" fill="{OUT}"/>'  # máscara
            '<ellipse cx="124" cy="125" rx="13" ry="12" fill="#FFFFFF"/><circle cx="126" cy="126" r="6" fill="#1B1B1B"/>'
            '<ellipse cx="176" cy="125" rx="13" ry="12" fill="#FFFFFF"/><circle cx="178" cy="126" r="6" fill="#1B1B1B"/>'
            f'<path d="M150 210 L150 300" {_s(fill="none", stroke_width=6)}/>'  # zíper do moletom
        )
    else:
        head = (
            f'<circle cx="150" cy="128" r="78" {_s(fill=SKIN)}/>'
            f'<path d="M74 118 Q78 46 150 46 Q222 46 226 118 Q200 84 150 88 Q100 84 74 118 Z" {_s(fill=HAIR)}/>'
            f'<circle cx="72" cy="136" r="14" {_s(fill=SKIN, stroke_width=6)}/>'
            f'<circle cx="228" cy="136" r="14" {_s(fill=SKIN, stroke_width=6)}/>'
            + _eyes()
            + _brows(st["brows"])
        )
    mouth = _mouth(st["mouth"], mouth_open)
    w = width or 300
    h = round(w * 520 / 300)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 520" width="{w}" height="{h}">'
        f"{arms_back}{legs}{torso}{head}{mouth}{arms_front}</svg>"
    )
