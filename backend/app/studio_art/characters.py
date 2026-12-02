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
    # Fase 0.7C: personagens com acessórios (cabelo, óculos, chapéu, roupa).
    "elder": {
        "shirt": "#9B5DE5",
        "pose": "down",
        "brows": "neutral",
        "mouth": "smile",
        "hair": "#E6E6E6",
        "extra": ("glasses", "mustache"),
    },
    "student": {
        "shirt": "#FF6B6B",
        "pose": "up",
        "brows": "happy",
        "mouth": "grin",
        "extra": ("backpack",),
    },
    "doctor": {
        "shirt": "#FFFFFF",
        "pose": "point",
        "brows": "neutral",
        "mouth": "smile",
        "hair": "#2B1D14",
        "extra": ("coat", "stethoscope"),
    },
    "worker": {
        "shirt": "#F77F00",
        "pose": "chest",
        "brows": "neutral",
        "mouth": "smile",
        "extra": ("vest", "hardhat"),
    },
    # Fase 0.7D (mundos): figurinos da Idade Média.
    "knight": {
        "shirt": "#ADB5BD",
        "pose": "chest",
        "brows": "neutral",
        "mouth": "smile",
        "extra": ("armor", "helmet"),
    },
    "king": {
        "shirt": "#9D0208",
        "pose": "point",
        "brows": "raised",
        "mouth": "smile",
        "hair": "#8D99AE",
        "extra": ("robe", "crown", "beard"),
    },
    "business": {
        "shirt": "#1D3557",
        "pose": "point",
        "brows": "raised",
        "mouth": "smile",
        "hair": "#1B1B1B",
        "extra": ("suit",),
    },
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


def _torso_extras(extras: tuple[str, ...]) -> str:
    out = ""
    if "armor" in extras:  # peitoral de metal com faixa (tabardo)
        out += f'<path d="M96 214 Q150 196 204 214 L196 300 Q150 318 104 300 Z" {_s(fill="#DEE2E6", stroke_width=6)}/>'
        out += f'<path d="M128 206 H172 V368 H128 Z" {_s(fill="#1D4E89", stroke_width=6)}/>'
        out += f'<path d="M150 236 L162 258 L150 280 L138 258 Z" {_s(fill="#FFD23F", stroke_width=5)}/>'
        out += f'<rect x="84" y="330" width="132" height="20" rx="8" {_s(fill="#6C584C", stroke_width=6)}/>'
    if "robe" in extras:  # manto real com gola de arminho
        out += f'<path d="M90 214 Q150 250 210 214 L214 240 Q150 280 86 240 Z" {_s(fill="#FFFFFF", stroke_width=6)}/>'
        out += "".join(
            f'<circle cx="{x}" cy="{y}" r="4" fill="{OUT}"/>' for x, y in ((112, 236), (150, 252), (188, 236))
        )
        out += f'<path d="M150 262 V368" {_s(fill="none", stroke="#FFD23F", stroke_width=10)}/>'

    if "coat" in extras:  # jaleco aberto com camisa por baixo
        out += f'<path d="M122 204 L150 290 L178 204 Z" {_s(fill="#06D6A0", stroke_width=6)}/>'
        out += f'<path d="M122 204 L150 290 M178 204 L150 290" {_s(fill="none", stroke_width=6)}/>'
        out += f'<rect x="168" y="300" width="30" height="34" rx="6" {_s(fill="#FFFFFF", stroke_width=5)}/>'
    if "stethoscope" in extras:
        out += f'<path d="M112 206 Q104 280 140 300 Q170 312 176 270" {_s(fill="none", stroke="#3D405B", stroke_width=7)}/>'
        out += f'<circle cx="176" cy="262" r="11" {_s(fill="#8D99AE", stroke_width=5)}/>'
    if "vest" in extras:  # colete com faixas refletivas
        out += (
            f'<rect x="80" y="262" width="140" height="18" fill="#F1FAEE" stroke="{OUT}" stroke-width="5"/>'
        )
        out += (
            f'<rect x="80" y="306" width="140" height="18" fill="#F1FAEE" stroke="{OUT}" stroke-width="5"/>'
        )
        out += f'<path d="M150 204 L150 368" {_s(fill="none", stroke_width=6)}/>'
    if "suit" in extras:  # terno com camisa branca e gravata
        out += f'<path d="M118 202 L150 262 L182 202 Z" {_s(fill="#FFFFFF", stroke_width=6)}/>'
        out += f'<path d="M150 214 L140 230 L150 300 L160 230 Z" {_s(fill="#E63946", stroke_width=5)}/>'
        out += f'<path d="M118 202 L140 270 M182 202 L160 270" {_s(fill="none", stroke_width=6)}/>'
    if "backpack" in extras:  # alças da mochila
        out += f'<path d="M104 210 Q96 270 108 330 M196 210 Q204 270 192 330" {_s(fill="none", stroke="#264653", stroke_width=14)}/>'
    return out


def _back_extras(extras: tuple[str, ...]) -> str:
    if "robe" in extras:  # capa vermelha atrás do corpo
        return f'<path d="M84 210 Q60 340 70 470 H230 Q240 340 216 210 Z" {_s(fill="#9D0208")}/>'
    if "backpack" in extras:
        return f'<rect x="62" y="220" width="176" height="130" rx="34" {_s(fill="#2A9D8F")}/>'
    return ""


def _head_extras(extras: tuple[str, ...]) -> str:
    out = ""
    if "beard" in extras:
        out += f'<path d="M86 146 Q92 236 150 240 Q208 236 214 146 Q196 196 150 194 Q104 196 86 146 Z" {_s(fill="#8D99AE", stroke_width=6)}/>'
    if "crown" in extras:
        out += f'<path d="M92 72 L100 20 L126 52 L150 12 L174 52 L200 20 L208 72 Z" {_s(fill="#FFD23F")}/>'
        out += f'<rect x="88" y="64" width="124" height="22" rx="6" {_s(fill="#FFD23F")}/>'
        out += "".join(
            f'<circle cx="{x}" cy="75" r="6" fill="{c}"/>'
            for x, c in ((118, "#E63946"), (150, "#3A86FF"), (182, "#06D6A0"))
        )
    if "helmet" in extras:  # elmo aberto (o rosto aparece para falar) com pluma
        out += f'<path d="M62 132 Q62 38 150 36 Q238 38 238 132 L214 132 Q210 76 150 74 Q90 76 86 132 Z" {_s(fill="#ADB5BD")}/>'
        out += f'<path d="M150 36 V74" {_s(fill="none", stroke_width=6)}/>'
        out += f'<path d="M150 38 Q170 -6 214 6 Q190 18 182 40 Z" {_s(fill="#E63946", stroke_width=6)}/>'

    if "glasses" in extras:
        out += f'<circle cx="124" cy="124" r="22" {_s(fill="none", stroke_width=6)}/>'
        out += f'<circle cx="176" cy="124" r="22" {_s(fill="none", stroke_width=6)}/>'
        out += f'<path d="M146 122 L154 122 M102 120 L80 112 M198 120 L220 112" {_s(fill="none", stroke_width=6)}/>'
    if "mustache" in extras:
        out += f'<path d="M122 158 Q136 146 150 156 Q164 146 178 158 Q164 166 150 160 Q136 166 122 158 Z" {_s(fill="#E6E6E6", stroke_width=5)}/>'
    if "hardhat" in extras:
        out += f'<path d="M70 104 Q74 36 150 34 Q226 36 230 104 Z" {_s(fill="#FFD23F")}/>'
        out += f'<rect x="56" y="96" width="188" height="22" rx="11" {_s(fill="#FFD23F")}/>'
        out += f'<path d="M150 40 L150 96" {_s(fill="none", stroke_width=6)}/>'
    return out


def character_svg(kind: str, *, mouth_open: bool = False, width: int | None = None) -> str:
    st = STYLE.get(kind, STYLE["presenter"])
    shirt = st["shirt"]
    pose = st["pose"]
    extras: tuple[str, ...] = st.get("extra", ())  # type: ignore[assignment]
    hair = st.get("hair", HAIR)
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
    torso = f'<rect x="80" y="200" width="140" height="170" rx="46" {_s(fill=shirt)}/>' + _torso_extras(
        extras
    )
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
            f'<path d="M74 118 Q78 46 150 46 Q222 46 226 118 Q200 84 150 88 Q100 84 74 118 Z" {_s(fill=hair)}/>'
            f'<circle cx="72" cy="136" r="14" {_s(fill=SKIN, stroke_width=6)}/>'
            f'<circle cx="228" cy="136" r="14" {_s(fill=SKIN, stroke_width=6)}/>'
            + _eyes()
            + _brows(st["brows"])
            + _head_extras(extras)
        )
    mouth = _mouth(st["mouth"], mouth_open)
    w = width or 300
    h = round(w * 520 / 300)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 520" width="{w}" height="{h}">'
        f"{_back_extras(extras)}{arms_back}{legs}{torso}{head}{mouth}{arms_front}</svg>"
    )
