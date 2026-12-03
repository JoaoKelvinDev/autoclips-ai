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
    "queen": {
        "shirt": "#7B2CBF",
        "pose": "down",
        "brows": "happy",
        "mouth": "smile",
        "hair": "#6F4518",
        "extra": ("long_hair", "gown", "tiara"),
    },
    "peasant": {
        "shirt": "#A47148",
        "pose": "chest",
        "brows": "neutral",
        "mouth": "smile",
        "extra": ("apron", "strawhat"),
    },
    "monk": {
        "shirt": "#7F5539",
        "pose": "down",
        "brows": "neutral",
        "mouth": "flat",
        "hair": "none",
        "extra": ("monk_robe", "tonsure"),
    },
    "wizard": {
        "shirt": "#3A0CA3",
        "pose": "up",
        "brows": "raised",
        "mouth": "grin",
        "hair": "#F8F9FA",
        "extra": ("wizard_robe", "long_beard", "wizard_hat"),
    },
    # Fase 0.7E (cidade)
    "police": {
        "shirt": "#1D3557",
        "pose": "down",
        "brows": "neutral",
        "mouth": "smile",
        "extra": ("badge", "duty_belt", "police_cap"),
    },
    "nurse": {
        "shirt": "#48CAE4",
        "pose": "point",
        "brows": "happy",
        "mouth": "smile",
        "hair": "#6F4518",
        "extra": ("long_hair", "scrubs", "scrub_cap"),
    },
    "courier": {
        "shirt": "#E63946",
        "pose": "up",
        "brows": "happy",
        "mouth": "grin",
        "extra": ("delivery_box", "courier_cap"),
    },
    # Fase 0.7F (modo história): pessoas comuns, protagonistas de histórias.
    "woman": {
        "shirt": "#F28482",
        "pose": "down",
        "brows": "neutral",
        "mouth": "smile",
        "hair": "#6F4518",
        "extra": ("long_hair", "earrings"),
    },
    "man": {
        "shirt": "#3D5A80",
        "pose": "down",
        "brows": "neutral",
        "mouth": "smile",
        "hair": "#2B1D14",
        "extra": ("jacket", "stubble"),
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


# Expressões por fala (modo história): (sobrancelhas, boca). "neutral" mantém o rosto do personagem.
EMOTIONS = {
    "neutral": None,
    "happy": ("happy", "grin"),
    "worried": ("sad", "worried"),
    "sad": ("sad", "frown"),
    "shocked": ("shocked", "o"),
    "angry": ("angry", "frown"),
    "suspicious": ("suspicious", "flat"),
}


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
        "frown": f'<path d="M128 178 Q150 160 172 178" {_s(fill="none", stroke_width=7)}/>',
        "o": f'<ellipse cx="150" cy="172" rx="12" ry="15" {_s(fill="#7A1F2B", stroke_width=6)}/>',
    }[kind]


def _brows(kind: str) -> str:
    return {
        "neutral": f'<path d="M108 96 L134 92 M166 92 L192 96" {_s(fill="none", stroke_width=7)}/>',
        "worried": f'<path d="M108 92 L134 100 M166 100 L192 92" {_s(fill="none", stroke_width=7)}/>',
        "happy": f'<path d="M108 98 Q121 86 134 96 M166 96 Q179 86 192 98" {_s(fill="none", stroke_width=7)}/>',
        "raised": f'<path d="M108 98 L134 96 M166 86 L192 92" {_s(fill="none", stroke_width=7)}/>',
        "sad": f'<path d="M108 100 L134 90 M166 90 L192 100" {_s(fill="none", stroke_width=7)}/>',
        "shocked": f'<path d="M106 88 Q121 74 136 86 M164 86 Q179 74 194 88" {_s(fill="none", stroke_width=7)}/>',
        "angry": f'<path d="M106 90 L136 104 M164 104 L194 90" {_s(fill="none", stroke_width=9)}/>',
        "suspicious": f'<path d="M106 106 L136 104 M164 86 L194 94" {_s(fill="none", stroke_width=8)}/>',
        "none": "",
    }[kind]


def _eyes() -> str:
    eyes = ""
    for cx in (124, 176):
        eyes += f'<ellipse cx="{cx}" cy="124" rx="13" ry="15" {_s(fill="#FFFFFF", stroke_width=6)}/>'
        eyes += f'<circle cx="{cx + 2}" cy="127" r="6" fill="{OUT}"/>'
    return eyes


def _skirt(color: str, trim: str | None = None) -> str:
    """Saia/túnica longa por cima das pernas (os sapatos aparecem embaixo)."""
    out = f'<path d="M90 300 L62 468 Q150 482 238 468 L210 300 Z" {_s(fill=color)}/>'
    if trim:
        out += f'<path d="M66 452 Q150 466 234 452" {_s(fill="none", stroke=trim, stroke_width=10)}/>'
    return out


def _torso_extras(extras: tuple[str, ...]) -> str:
    out = ""
    if "gown" in extras:  # vestido longo com barra dourada
        out += _skirt("#7B2CBF", "#FFD23F")
        out += f'<path d="M108 206 Q150 236 192 206" {_s(fill="none", stroke="#FFD23F", stroke_width=8)}/>'
    if "apron" in extras:  # avental do camponês
        out += f'<path d="M108 262 H192 V368 Q150 384 108 368 Z" {_s(fill="#F1E3C6", stroke_width=6)}/>'
        out += f'<rect x="132" y="300" width="36" height="30" rx="6" {_s(fill="#E9C46A", stroke_width=5)}/>'
    if "monk_robe" in extras:  # hábito com capuz caído e cordão
        out += _skirt("#7F5539")
        out += f'<path d="M96 210 Q150 256 204 210 Q206 190 150 198 Q94 190 96 210 Z" {_s(fill="#6C584C", stroke_width=6)}/>'
        out += f'<path d="M90 302 H210 M150 302 L140 370 M150 302 L162 362" {_s(fill="none", stroke="#E9C46A", stroke_width=8)}/>'
    if "wizard_robe" in extras:  # manto azul com estrelas
        out += _skirt("#3A0CA3", "#FFD23F")
        out += "".join(
            f'<path d="M{x} {y - 10} L{x + 3} {y - 3} L{x + 10} {y} L{x + 3} {y + 3} L{x} {y + 10} L{x - 3} {y + 3} '
            f'L{x - 10} {y} L{x - 3} {y - 3} Z" fill="#FFD23F"/>'
            for x, y in ((112, 250), (186, 280), (104, 360), (196, 400), (146, 430))
        )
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
    if "badge" in extras:  # distintivo dourado no peito e bolso
        out += f'<path d="M180 236 L188 252 L206 254 L193 266 L196 284 L180 275 L164 284 L167 266 L154 254 L172 252 Z" {_s(fill="#FFD23F", stroke_width=5)}/>'
        out += f'<rect x="100" y="246" width="40" height="30" rx="6" {_s(fill="#14213D", stroke_width=5)}/>'
        out += f'<path d="M118 202 L150 232 L182 202" {_s(fill="none", stroke="#8ECAE6", stroke_width=8)}/>'
    if "duty_belt" in extras:
        out += f'<rect x="80" y="330" width="140" height="22" rx="8" {_s(fill="#1B1B1B", stroke_width=5)}/>'
        out += f'<rect x="140" y="328" width="22" height="26" rx="4" {_s(fill="#ADB5BD", stroke_width=5)}/>'
    if "scrubs" in extras:  # gola em V do pijama cirúrgico e bolso com caneta
        out += f'<path d="M120 202 L150 250 L180 202" {_s(fill="#90E0EF", stroke_width=6)}/>'
        out += f'<rect x="164" y="270" width="36" height="34" rx="6" {_s(fill="#90E0EF", stroke_width=5)}/>'
        out += f'<path d="M174 256 V284" {_s(fill="none", stroke="#E63946", stroke_width=7)}/>'
    if "delivery_box" in extras:  # alças da bag térmica
        out += f'<path d="M104 210 Q96 270 108 330 M196 210 Q204 270 192 330" {_s(fill="none", stroke="#1B1B1B", stroke_width=14)}/>'
    if "jacket" in extras:  # jaqueta aberta (cor de "shirt") com camiseta branca e bolso do recibo
        out += f'<path d="M124 202 L140 370 H160 L176 202 Q150 214 124 202 Z" {_s(fill="#F8F9FA", stroke_width=6)}/>'
        out += f'<path d="M124 202 L112 250 L132 262 M176 202 L188 250 L168 262" {_s(fill="none", stroke_width=6)}/>'
        out += f'<rect x="178" y="292" width="32" height="24" rx="4" {_s(fill="#2E4A6B", stroke_width=5)}/>'
    if "backpack" in extras:  # alças da mochila
        out += f'<path d="M104 210 Q96 270 108 330 M196 210 Q204 270 192 330" {_s(fill="none", stroke="#264653", stroke_width=14)}/>'
    return out


def _back_extras(extras: tuple[str, ...]) -> str:
    out = ""
    if "long_hair" in extras:  # cabelo comprido caindo atrás dos ombros
        out += f'<path d="M70 130 Q60 40 150 38 Q240 40 230 130 Q244 250 214 300 H86 Q56 250 70 130 Z" {_s(fill="#6F4518")}/>'
    if "robe" in extras:  # capa vermelha atrás do corpo
        out += f'<path d="M84 210 Q60 340 70 470 H230 Q240 340 216 210 Z" {_s(fill="#9D0208")}/>'
    if "backpack" in extras:
        out += f'<rect x="62" y="220" width="176" height="130" rx="34" {_s(fill="#2A9D8F")}/>'
    if "delivery_box" in extras:  # bag térmica quadrada de entregador nas costas
        out += f'<rect x="40" y="150" width="220" height="200" rx="18" {_s(fill="#FFB703")}/>'
        out += f'<path d="M40 210 H260" {_s(fill="none", stroke_width=8)}/>'
    return out


def _head_extras(extras: tuple[str, ...]) -> str:
    out = ""
    if "long_beard" in extras:  # barba longa de mago
        out += f'<path d="M84 146 Q88 300 150 330 Q212 300 216 146 Q196 198 150 196 Q104 198 84 146 Z" {_s(fill="#F8F9FA", stroke_width=6)}/>'
    if "tiara" in extras:
        out += f'<path d="M108 74 L122 50 L136 66 L150 40 L164 66 L178 50 L192 74 Z" {_s(fill="#FFD23F", stroke_width=6)}/>'
        out += '<circle cx="150" cy="62" r="6" fill="#E63946"/>'
    if "strawhat" in extras:  # chapéu de palha de aba larga
        out += f'<ellipse cx="150" cy="84" rx="124" ry="24" {_s(fill="#E9C46A")}/>'
        out += f'<path d="M96 84 Q98 30 150 28 Q202 30 204 84 Z" {_s(fill="#E9C46A")}/>'
        out += f'<path d="M98 70 Q150 80 202 70" {_s(fill="none", stroke="#BC6C25", stroke_width=10)}/>'
    if "tonsure" in extras:  # coroa de cabelo do monge (topo careca)
        out += (
            f'<path d="M74 136 Q70 92 98 70 L114 98 Q94 110 92 136 Z" {_s(fill="#6F4518", stroke_width=6)}/>'
        )
        out += f'<path d="M226 136 Q230 92 202 70 L186 98 Q206 110 208 136 Z" {_s(fill="#6F4518", stroke_width=6)}/>'
    if "wizard_hat" in extras:  # chapéu pontudo com estrela
        out += f'<path d="M70 92 Q118 76 150 4 Q182 76 230 92 Z" {_s(fill="#3A0CA3")}/>'
        out += f'<ellipse cx="150" cy="94" rx="104" ry="16" {_s(fill="#3A0CA3")}/>'
        out += (
            '<path d="M150 34 L156 50 L172 52 L159 62 L163 78 L150 68 L137 78 L141 62 L128 52 L144 50 Z" '
            'fill="#FFD23F"/>'
        )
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

    if "earrings" in extras:
        out += f'<circle cx="72" cy="160" r="7" {_s(fill="#FFD23F", stroke_width=4)}/>'
        out += f'<circle cx="228" cy="160" r="7" {_s(fill="#FFD23F", stroke_width=4)}/>'
    if "stubble" in extras:  # barba por fazer
        out += "".join(
            f'<circle cx="{x}" cy="{y}" r="2.6" fill="#6B4F3A"/>'
            for x, y in (
                (112, 176),
                (122, 188),
                (136, 196),
                (150, 199),
                (164, 196),
                (178, 188),
                (188, 176),
                (130, 184),
                (170, 184),
            )
        )
    if "glasses" in extras:
        out += f'<circle cx="124" cy="124" r="22" {_s(fill="none", stroke_width=6)}/>'
        out += f'<circle cx="176" cy="124" r="22" {_s(fill="none", stroke_width=6)}/>'
        out += f'<path d="M146 122 L154 122 M102 120 L80 112 M198 120 L220 112" {_s(fill="none", stroke_width=6)}/>'
    if "mustache" in extras:
        out += f'<path d="M122 158 Q136 146 150 156 Q164 146 178 158 Q164 166 150 160 Q136 166 122 158 Z" {_s(fill="#E6E6E6", stroke_width=5)}/>'
    if "police_cap" in extras:  # quepe com aba e emblema
        out += f'<path d="M78 88 Q76 34 150 30 Q224 34 222 88 Z" {_s(fill="#14213D")}/>'
        out += f'<path d="M70 90 H230 Q232 106 214 108 H86 Q68 106 70 90 Z" {_s(fill="#1B1B1B", stroke_width=6)}/>'
        out += f'<path d="M150 46 L160 60 L150 76 L140 60 Z" {_s(fill="#FFD23F", stroke_width=5)}/>'
    if "scrub_cap" in extras:  # touca cirúrgica com cruz
        out += f'<path d="M72 112 Q70 38 150 36 Q230 38 228 112 Q190 92 150 94 Q110 92 72 112 Z" {_s(fill="#48CAE4")}/>'
        out += '<path d="M144 50 h12 v12 h12 v12 h-12 v12 h-12 v-12 h-12 v-12 h12 Z" fill="#E63946"/>'
    if "courier_cap" in extras:  # boné com aba para o lado da frente
        out += f'<path d="M76 104 Q74 40 150 38 Q226 40 224 104 Z" {_s(fill="#E63946")}/>'
        out += f'<path d="M180 98 Q250 92 262 110 Q230 118 178 112 Z" {_s(fill="#E63946", stroke_width=6)}/>'
        out += '<circle cx="150" cy="40" r="8" fill="#FFB703"/>'
    if "hardhat" in extras:
        out += f'<path d="M70 104 Q74 36 150 34 Q226 36 230 104 Z" {_s(fill="#FFD23F")}/>'
        out += f'<rect x="56" y="96" width="188" height="22" rx="11" {_s(fill="#FFD23F")}/>'
        out += f'<path d="M150 40 L150 96" {_s(fill="none", stroke_width=6)}/>'
    return out


def character_svg(
    kind: str, *, mouth_open: bool = False, width: int | None = None, emotion: str | None = None
) -> str:
    st = STYLE.get(kind, STYLE["presenter"])
    face = EMOTIONS.get(emotion or "neutral")
    if face:
        st = {**st, "brows": face[0], "mouth": face[1]}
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
            + (
                ""
                if hair == "none"
                else f'<path d="M74 118 Q78 46 150 46 Q222 46 226 118 Q200 84 150 88 Q100 84 74 118 Z" {_s(fill=hair)}/>'
            )
            + f'<circle cx="72" cy="136" r="14" {_s(fill=SKIN, stroke_width=6)}/>'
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
