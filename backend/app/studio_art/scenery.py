"""Cenários gerados pela história (Fase V-1).

A IA desenha cada lugar da história como SVG (estilo cartoon chapado do app); aqui o desenho é
limpo (só formas básicas, nada de script, imagem externa ou link), validado, separado em camadas
(céu, fundo, frente) para a câmera andar com profundidade e transformado num ``Location`` do mesmo motor
dos mundos ilustrados. Hora do dia e clima entram por cima do desenho (tom da noite, pôr do sol, chuva,
relâmpago), então o mesmo lugar serve de dia e de noite sem redesenhar.

Chave de cenário: ``gen:<arte>:<hora>:<clima>`` (ex.: ``gen:3f9a…:night:rain``).
"""

from __future__ import annotations

import hashlib
import math
import random
import re
import unicodedata
import xml.etree.ElementTree as ET  # noqa: S405 - entrada sem DTD/entidades (recusadas antes do parse)
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw

from app.core.config import get_settings
from app.studio_art.worlds import Layer, Location, _raster

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"
ET.register_namespace("", SVG_NS)
ET.register_namespace("xlink", XLINK_NS)

VIEW_W, VIEW_H = 1080, 1920
TIMES = {"day": "Dia", "sunset": "Pôr do sol", "night": "Noite"}
WEATHERS = {"clear": "Tempo bom", "rain": "Chuva"}
# "rain_in": chove lá fora, mas a cena é num lugar fechado (sem pingos na frente; luz de tempo fechado)
SCENE_WEATHERS = {*WEATHERS, "rain_in"}
_OUTDOOR = (
    "floresta",
    "rua",
    "praca",
    "parque",
    "praia",
    "jardim",
    "quintal",
    "estrada",
    "campo",
    "trilha",
    "bairro",
    "cidade",
    "rio",
    "lago",
    "mar",
    "montanha",
    "calcada",
    "ponto de onibus",
    "fazenda",
    "feira",
)
_INDOOR = (
    "quarto",
    "sala",
    "cozinha",
    "banheiro",
    "escritorio",
    "loja",
    "padaria",
    "lanchonete",
    "restaurante",
    "biblioteca",
    "igreja",
    "hospital",
    "consultorio",
    "apartamento",
    "interior",
    "garagem",
    "porao",
    "sotao",
    "corredor",
    "mercado",
    "supermercado",
    "cafeteria",
    "cafe ",
    "laboratorio",
    "estudio",
    "hotel",
    "farmacia",
    "delegacia",
    "cinema",
    "teatro",
    "museu",
    "elevador",
    "bar ",
    "academia",
    "salao",
    "dentro",
    "casa d",
)


def _fold(text: str) -> str:
    base = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return f" {re.sub(r'[^a-z0-9 ]+', ' ', base)} "


def is_indoor(name: str, description: str = "") -> bool:
    """Lugar fechado? Pelo nome primeiro; se o nome não diz, pela 1ª frase da descrição."""
    for text in (name, (description or "").split(".")[0]):
        t = _fold(text or "")
        if any(f" {w}" in t for w in _OUTDOOR):
            return False
        if any(f" {w}" in t for w in _INDOOR):
            return True
    return False


LAYER_IDS = ("ceu", "fundo", "frente")
PARALLAX = {"ceu": 0.15, "fundo": 0.55, "frente": 1.0}
ZOOM = 1.16  # as camadas ficam maiores que o quadro: sobra para a câmera deslizar sem mostrar a borda
MIN_SHAPES = 12

ALLOWED_TAGS = {
    "svg",
    "g",
    "defs",
    "rect",
    "circle",
    "ellipse",
    "path",
    "polygon",
    "polyline",
    "line",
    "linearGradient",
    "radialGradient",
    "stop",
    "clipPath",
}
SHAPES = {"rect", "circle", "ellipse", "path", "polygon", "polyline", "line"}
_URL = re.compile(r"url\(\s*([^)]*)\)", re.IGNORECASE)


class SceneryError(ValueError):
    """O desenho não serve (cortado, vazio, com conteúdo proibido)."""


def art_key(description: str, variant: int = 0) -> str:
    """Mesma descrição (e mesma variação) → mesmo desenho, reaproveitado entre cenas e episódios."""
    base = " ".join(description.lower().split())
    return hashlib.sha1(f"{base}|{variant}".encode()).hexdigest()[:16]  # noqa: S324 - nome de arquivo


def scenery_dir() -> Path:
    path = get_settings().storage_path / "scenery"
    path.mkdir(parents=True, exist_ok=True)
    return path


def art_path(key: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{16}", key):
        raise SceneryError("chave de cenário inválida")
    return scenery_dir() / f"{key}.svg"


def has_art(key: str) -> bool:
    try:
        return art_path(key).exists()
    except SceneryError:
        return False


def scene_key(art: str, time: str = "day", weather: str = "clear") -> str:
    return f"gen:{art}:{time if time in TIMES else 'day'}:{weather if weather in SCENE_WEATHERS else 'clear'}"


def parse_scene_key(key: str) -> tuple[str, str, str] | None:
    parts = (key or "").split(":")
    if len(parts) != 4 or parts[0] != "gen":
        return None
    _, art, time, weather = parts
    if not re.fullmatch(r"[0-9a-f]{16}", art) or time not in TIMES or weather not in SCENE_WEATHERS:
        return None
    return art, time, weather


# --------------------------------------------------------------------------- limpeza do SVG
def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _safe_value(value: str) -> bool:
    for ref in _URL.findall(value):
        if not ref.strip(" '\"").startswith("#"):
            return False
    return "javascript:" not in value.lower() and "@import" not in value.lower()


def _clean(el: ET.Element) -> None:
    for child in list(el):
        if _local(child.tag) not in ALLOWED_TAGS:
            el.remove(child)
            continue
        _clean(child)
    for name in list(el.attrib):
        local = _local(name).lower()
        value = el.attrib[name]
        if local.startswith("on") or local in ("style", "class") and not _safe_value(value):
            del el.attrib[name]
        elif local == "href" and not value.startswith("#"):
            del el.attrib[name]
        elif not _safe_value(value):
            del el.attrib[name]


def sanitize_svg(text: str) -> str:
    """SVG da IA → SVG seguro e completo, com ``viewBox 0 0 1080 1920``. Levanta ``SceneryError``."""
    m = re.search(r"<svg[\s\S]*</svg>", text or "")
    if not m:
        raise SceneryError("o desenho veio cortado (sem </svg>)")
    raw = m.group(0)
    if re.search(r"<!DOCTYPE|<!ENTITY", raw, re.IGNORECASE):
        raise SceneryError("o desenho tem DTD/entidades")
    if "xmlns=" not in raw.split(">", 1)[0]:
        raw = raw.replace("<svg", f'<svg xmlns="{SVG_NS}"', 1)
    try:
        root = ET.fromstring(raw)  # noqa: S314 - DTD/entidades recusadas acima
    except ET.ParseError as exc:
        raise SceneryError(f"o desenho não é um SVG válido ({exc})") from exc
    if _local(root.tag) != "svg":
        raise SceneryError("a raiz não é <svg>")
    _clean(root)
    shapes = sum(1 for el in root.iter() if _local(el.tag) in SHAPES)
    if shapes < MIN_SHAPES:
        raise SceneryError(f"desenho vazio demais ({shapes} formas)")
    for attr in ("width", "height", "x", "y", "preserveAspectRatio"):
        root.attrib.pop(attr, None)
    root.set("viewBox", f"0 0 {VIEW_W} {VIEW_H}")
    return ET.tostring(root, encoding="unicode")


def split_layers(svg: str) -> dict[str, str]:
    """Separa as camadas ``<g id="ceu|fundo|frente">``. O que estiver fora delas vai para o fundo."""
    root = ET.fromstring(svg)  # noqa: S314 - já limpo
    defs = [el for el in root if _local(el.tag) == "defs"]
    groups: dict[str, list[ET.Element]] = {k: [] for k in LAYER_IDS}
    for el in root:
        if _local(el.tag) == "defs":
            continue
        gid = (el.get("id") or "").lower()
        groups[gid if gid in groups else "fundo"].append(el)
    out = {}
    for key, items in groups.items():
        if not items:
            continue
        layer = ET.Element(root.tag, dict(root.attrib))
        for d in defs:
            layer.append(d)
        for it in items:
            layer.append(it)
        out[key] = ET.tostring(layer, encoding="unicode")
    if "fundo" not in out:
        raise SceneryError("o desenho não tem cenário")
    return out


# --------------------------------------------------------------------------- render
@lru_cache(maxsize=12)
def _layer_images(art: str, width: int, height: int) -> tuple[tuple[str, Image.Image], ...]:
    svg = art_path(art).read_text(encoding="utf-8")
    zw, zh = round(width * ZOOM), round(height * ZOOM)
    out = []
    for key, part in split_layers(svg).items():
        sized = part.replace("<svg ", f'<svg width="{zw}" height="{zh}" preserveAspectRatio="none" ', 1)
        out.append((key, _raster(sized)))
    order = {k: i for i, k in enumerate(LAYER_IDS)}
    return tuple(sorted(out, key=lambda kv: order[kv[0]]))


def _rain_effect(width: int, height: int, seed: int = 7) -> object:
    rng = random.Random(seed)  # noqa: S311 - só para variar o desenho
    drops = [(rng.random(), rng.random(), rng.uniform(0.7, 1.3)) for _ in range(90)]

    def fx(canvas: Image.Image, t: float, _pan: float) -> None:
        draw = ImageDraw.Draw(canvas)
        length = height * 0.035
        for x0, y0, sp in drops:
            y = ((y0 + t * 1.1 * sp) % 1.0) * (height + length) - length
            x = (x0 * width + y * 0.18) % width
            draw.line(
                [(x, y), (x + length * 0.18, y + length)], fill=(170, 190, 225), width=max(1, width // 360)
            )

    return fx


def _lightning(width: int, height: int):  # noqa: ANN202
    white = Image.new("RGB", (width, height), (225, 232, 255))

    def post(canvas: Image.Image, t: float) -> Image.Image:
        phase = (t + 2.2) % 7.0
        level = 0.3 * (1 - phase / 0.12) if phase < 0.12 else 0.0
        if 0.2 < phase < 0.32:
            level = 0.2 * (1 - (phase - 0.2) / 0.12)
        return Image.blend(canvas, white, level) if level > 0 else canvas

    return post


def _stars_effect(width: int, height: int, seed: int = 3) -> object:
    rng = random.Random(seed)  # noqa: S311
    stars = [(rng.random(), rng.random() * 0.35, rng.random() * 6.28) for _ in range(28)]

    def fx(canvas: Image.Image, t: float, _pan: float) -> None:
        draw = ImageDraw.Draw(canvas)
        for x0, y0, ph in stars:
            r = max(1, round(width * 0.0025 * (1 + 0.6 * math.sin(t * 2 + ph))))
            x, y = x0 * width, y0 * height
            draw.ellipse([x - r, y - r, x + r, y + r], fill=(255, 250, 220))

    return fx


def scenery_location(key: str, width: int, height: int) -> Location | None:
    parsed = parse_scene_key(key)
    if parsed is None or not has_art(parsed[0]):
        return None
    art, time, weather = parsed
    try:
        layers = _layer_images(art, width, height)
    except (SceneryError, ET.ParseError, OSError):
        return None
    dx, dy = -round(width * (ZOOM - 1) / 2), -round(height * (ZOOM - 1) / 2)
    loc = Location(
        key=key,
        label="Cenário da história",
        width=width,
        height=height,
        sky=Image.new("RGB", (width, height), (135, 190, 230)),
        layers=[Layer(img, dy, PARALLAX[name], dx) for name, img in layers],
        pan_scale=0.45,
        shade=(40, 38, 52),
    )
    has_sky = any(name == "ceu" for name, _ in layers)
    if time == "night":
        loc.tint = (16, 22, 66, 0.42)
        if has_sky and weather == "clear":
            loc.effects.append((0, _stars_effect(width, height)))
    elif time == "sunset":
        loc.tint = (255, 120, 60, 0.17)
    if weather in ("rain", "rain_in"):
        if weather == "rain":  # lá fora: pingos na frente de tudo; dentro, a chuva só aparece pela janela
            loc.effects.append((len(loc.layers) - 1, _rain_effect(width, height)))
        if loc.tint is None:
            loc.tint = (60, 72, 96, 0.18)
        if time == "night":
            loc.post = _lightning(width, height)
    return loc
