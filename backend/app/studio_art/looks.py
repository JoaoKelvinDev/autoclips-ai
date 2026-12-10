"""Personagens montáveis pela descrição (Fase V-2).

Um "look" descreve a aparência de um personagem (idade, gênero, pele, rosto, cabelo, roupa e acessórios).
Ele viaja como texto compacto no lugar da chave do personagem: ``look:a=child;g=f;s=2;h=ponytail;...``.
Assim cabe no ``asset_requirements`` das cenas, no cache dos quadros e no fingerprint do render sem
mudar o banco. ``characters.character_svg`` desenha qualquer chave ``look:``.
"""

from __future__ import annotations

import hashlib
import random
import re

PREFIX = "look:"

AGES = ("child", "teen", "adult", "elder")
GENDERS = ("f", "m")
SKINS = ("#FDDBB4", "#F4C8A0", "#E0A872", "#B87A4B", "#7A4E2D")
FACES = ("round", "oval", "wide")
EYES = ("round", "big", "sleepy", "dots")
HAIRS = ("short", "buzz", "curly", "spiky", "long", "ponytail", "bun", "pigtails", "afro", "bald")
TOPS = ("tshirt", "hoodie", "jacket", "sweater", "dress", "suit", "shirt")
BOTTOMS = ("pants", "shorts", "skirt")
# acessórios novos (desenhados aqui) + os que já existiam no characters.py (profissões e figurinos)
EXTRAS = (
    "glasses",
    "beard",
    "mustache",
    "stubble",
    "freckles",
    "blush",
    "earrings",
    "bow",
    "cap",
    "headphones",
    "backpack",
    "scarf",
    "necklace",
    "coat",
    "stethoscope",
    "scrubs",
    "badge",
    "duty_belt",
    "police_cap",
    "apron",
    "vest",
    "hardhat",
    "tie",
)
MAX_EXTRAS = 4

HAIR_COLORS = {
    "black": "#1B1B1B",
    "dark_brown": "#2B1D14",
    "brown": "#6F4518",
    "light_brown": "#A0703C",
    "blonde": "#E9C46A",
    "red": "#B5452B",
    "gray": "#9AA0A6",
    "white": "#E6E6E6",
}
COLORS = {
    "red": "#E63946",
    "coral": "#F28482",
    "orange": "#F77F00",
    "yellow": "#FFB703",
    "green": "#2A9D8F",
    "mint": "#06D6A0",
    "blue": "#3A86FF",
    "navy": "#1D3557",
    "purple": "#7B2CBF",
    "pink": "#FF8FAB",
    "brown": "#7F5539",
    "gray": "#8D99AE",
    "black": "#2B2D42",
    "white": "#F8F9FA",
    "denim": "#3D5A80",
    "khaki": "#B5A47A",
}

_HEX = re.compile(r"#[0-9A-Fa-f]{6}")

DEFAULT = {
    "a": "adult",
    "g": "f",
    "s": 1,
    "f": "round",
    "e": "round",
    "h": "short",
    "hc": "#6F4518",
    "t": "tshirt",
    "tc": "#3A86FF",
    "b": "pants",
    "bc": "#3D405B",
    "sh": "#EF476F",
    "x": (),
}


def _color(value: object, table: dict[str, str], fallback: str) -> str:
    v = str(value or "").strip()
    if v in table:
        return table[v]
    if _HEX.fullmatch(v):
        return v.upper()
    if _HEX.fullmatch("#" + v):
        return ("#" + v).upper()
    return fallback


def normalize(raw: dict | None) -> dict:
    """Qualquer dicionário (da IA, do editor ou já compacto) → look válido, com os padrões no que faltar.

    Aceita os nomes longos (age, gender, skin, face, eyes, hair, hair_color, top, top_color, bottom,
    bottom_color, shoes_color, extras) e os curtos do formato compacto.
    """
    r = dict(raw or {})

    def pick(long: str, short: str) -> object:
        return r.get(long, r.get(short))

    look = dict(DEFAULT)
    age = pick("age", "a")
    look["a"] = age if age in AGES else DEFAULT["a"]
    gender = pick("gender", "g")
    look["g"] = gender if gender in GENDERS else DEFAULT["g"]
    try:
        skin = int(pick("skin", "s"))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        skin = DEFAULT["s"]
    look["s"] = min(max(skin, 0), len(SKINS) - 1)
    face = pick("face", "f")
    look["f"] = face if face in FACES else DEFAULT["f"]
    eyes = pick("eyes", "e")
    look["e"] = eyes if eyes in EYES else DEFAULT["e"]
    hair = pick("hair", "h")
    look["h"] = hair if hair in HAIRS else ("long" if look["g"] == "f" else "short")
    old = look["a"] == "elder"
    look["hc"] = _color(pick("hair_color", "hc"), HAIR_COLORS, "#9AA0A6" if old else DEFAULT["hc"])
    top = pick("top", "t")
    look["t"] = top if top in TOPS else DEFAULT["t"]
    look["tc"] = _color(pick("top_color", "tc"), COLORS, DEFAULT["tc"])
    bottom = pick("bottom", "b")
    look["b"] = bottom if bottom in BOTTOMS else DEFAULT["b"]
    look["bc"] = _color(pick("bottom_color", "bc"), COLORS, DEFAULT["bc"])
    look["sh"] = _color(pick("shoes_color", "sh"), COLORS, DEFAULT["sh"])
    extras = pick("extras", "x") or ()
    if isinstance(extras, str):
        extras = [e for e in re.split(r"[+,\s]+", extras) if e]
    clean: list[str] = []
    for e in extras:  # type: ignore[union-attr]
        e = str(e).strip()
        if e in EXTRAS and e not in clean:
            clean.append(e)
    if look["a"] in ("child", "teen"):  # criança não tem barba nem bigode
        clean = [e for e in clean if e not in ("beard", "mustache", "stubble")]
    look["x"] = tuple(clean[:MAX_EXTRAS])
    return look


def encode(look: dict) -> str:
    lk = normalize(look)
    parts = [f"{k}={lk[k]}" for k in ("a", "g", "s", "f", "e", "h", "hc", "t", "tc", "b", "bc", "sh")]
    if lk["x"]:
        parts.append("x=" + "+".join(lk["x"]))
    return PREFIX + ";".join(parts)


def is_look(key: object) -> bool:
    return isinstance(key, str) and key.startswith(PREFIX)


def decode(key: str) -> dict:
    body = key[len(PREFIX) :] if key.startswith(PREFIX) else key
    raw: dict[str, object] = {}
    for part in body.split(";"):
        k, _, v = part.partition("=")
        if k:
            raw[k.strip()] = v.strip()
    return normalize(raw)


def valid_key(key: object) -> bool:
    """Chave ``look:`` que se decodifica sem perder nada (o que veio do editor/da IA continua igual)."""
    if not is_look(key):
        return False
    try:
        return encode(decode(key)) == key  # type: ignore[arg-type]
    except Exception:  # noqa: BLE001
        return False


def describe(look: dict) -> dict:
    """Look → nomes legíveis (para o editor e para a IA). Cores voltam pelo nome quando existe."""
    lk = normalize(look)
    hair_names = {v: k for k, v in HAIR_COLORS.items()}
    color_names = {v: k for k, v in COLORS.items()}
    return {
        "age": lk["a"],
        "gender": lk["g"],
        "skin": lk["s"],
        "face": lk["f"],
        "eyes": lk["e"],
        "hair": lk["h"],
        "hair_color": hair_names.get(lk["hc"], lk["hc"]),
        "top": lk["t"],
        "top_color": color_names.get(lk["tc"], lk["tc"]),
        "bottom": lk["b"],
        "bottom_color": color_names.get(lk["bc"], lk["bc"]),
        "shoes_color": color_names.get(lk["sh"], lk["sh"]),
        "extras": list(lk["x"]),
    }


def options() -> dict:
    """Valores aceitos (para o editor da tela e o esquema da IA)."""
    return {
        "age": list(AGES),
        "gender": list(GENDERS),
        "skin": list(range(len(SKINS))),
        "skin_colors": list(SKINS),
        "face": list(FACES),
        "eyes": list(EYES),
        "hair": list(HAIRS),
        "hair_color": list(HAIR_COLORS),
        "hair_colors": HAIR_COLORS,
        "top": list(TOPS),
        "bottom": list(BOTTOMS),
        "color": list(COLORS),
        "colors": COLORS,
        "extras": list(EXTRAS),
    }


# --- looks sem IA ------------------------------------------------------------------------------------

_AGE_WORDS = {
    "child": ("criança", "menina", "menino", "anos de idade", "filha", "filho", "neta", "neto", "garot"),
    "teen": ("adolescente", "jovem", "estudante", "colegial", "teen"),
    "elder": ("idos", "velh", "avó", "avô", "vovó", "vovô", "aposentad", "senhora", "senhor "),
}


def explicit_age(text: str) -> str | None:
    """Idade dita em número ("12 anos") → faixa; ``None`` se o texto não diz. Vence a escolha da IA."""
    m = re.search(r"(\d{1,2})\s*anos", (text or "").lower())
    if not m:
        return None
    n = int(m.group(1))
    return "child" if n <= 12 else "teen" if n <= 17 else "elder" if n >= 60 else "adult"


def guess_age(text: str) -> str:
    t = (text or "").lower()
    m = re.search(r"(\d{1,2})\s*anos", t)
    if m:
        n = int(m.group(1))
        return "child" if n <= 12 else "teen" if n <= 17 else "elder" if n >= 60 else "adult"
    for age in ("elder", "child", "teen"):
        if any(w in t for w in _AGE_WORDS[age]):
            return age
    return "adult"


def random_look(seed: str, *, gender: str = "f", age: str = "adult", base: dict | None = None) -> dict:
    """Look variado e coerente, sempre o mesmo para a mesma ``seed`` (nome do personagem, por exemplo).

    ``base``: campos que ficam fixos (o resto é sorteado).
    """
    rnd = random.Random(int(hashlib.sha256(seed.encode()).hexdigest()[:12], 16))  # noqa: S311 (desenho, não segurança)
    g = gender if gender in GENDERS else "f"
    a = age if age in AGES else "adult"
    if g == "f":
        hairs = ["long", "ponytail", "bun", "curly", "afro"] + (["pigtails"] if a == "child" else [])
    else:
        hairs = ["short", "buzz", "curly", "spiky", "afro"] + (["bald"] if a in ("adult", "elder") else [])
    if a == "elder":
        hair_color = rnd.choice(["gray", "white"])
    else:
        hair_color = rnd.choice(["black", "dark_brown", "brown", "light_brown", "blonde", "red"])
    tops = ["tshirt", "hoodie", "sweater", "jacket"] + (["dress"] if g == "f" else ["shirt"])
    bottoms = ["pants"] + (["shorts"] if a == "child" else []) + (["skirt"] if g == "f" else [])
    extras: list[str] = []
    if a == "elder" and rnd.random() < 0.6:
        extras.append("glasses")
    if g == "m" and a in ("adult", "elder") and rnd.random() < 0.4:
        extras.append(rnd.choice(["beard", "mustache", "stubble"]))
    if a == "child" and rnd.random() < 0.5:
        extras.append(rnd.choice(["freckles", "blush", "backpack"]))
    if g == "f" and a != "child" and rnd.random() < 0.4:
        extras.append("earrings")
    look = {
        "age": a,
        "gender": g,
        "skin": rnd.randrange(len(SKINS)),
        "face": rnd.choice(FACES),
        "eyes": rnd.choice(EYES),
        "hair": rnd.choice(hairs),
        "hair_color": hair_color,
        "top": rnd.choice(tops),
        "top_color": rnd.choice(list(COLORS)),
        "bottom": rnd.choice(bottoms),
        "bottom_color": rnd.choice(["denim", "navy", "black", "gray", "khaki", "brown"]),
        "shoes_color": rnd.choice(["red", "white", "black", "blue", "yellow", "brown"]),
        "extras": extras,
    }
    if look["top"] == "dress":
        look["bottom"] = "skirt"
    if base:  # só os campos dados (nomes longos) ficam fixos
        look.update({k: v for k, v in base.items() if v not in (None, "", [])})
    return normalize(look)


def look_from_text(seed: str, description: str, gender: str = "f") -> dict:
    """Sem IA: idade pela descrição; o resto é sorteado pela ``seed``."""
    return random_look(seed, gender=gender, age=guess_age(description))
