"""Descrição do vídeo (a IA escreve, a gente confere): nada fora do vocabulário ou do tamanho chega ao motor."""

import re

from app.services.news.text import fold
from app.studio_art.brick import acting, creatures
from app.studio_art.brick.engine import MATERIALS
from app.studio_art.brick.parts import PART_MATERIALS, SHAPES

HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
GROUNDS = {
    "calcada": "pedras de calçada",
    "grama": "grama",
    "terra": "terra batida",
    "areia": "areia com ondulações",
    "neve": "neve",
    "lua": "crateras",
    "tabuas": "tábuas de madeira",
    "chapa": "placas de metal",
    "asfalto": "asfalto",
    "tijolo": "tijolinho",
    "agua": "água",
    "lava": "lava rachada",
    "gelo": "gelo",
    "tecido": "tapete ou tecido",
    "pelo": "pelo de bicho",
    "brilho": "piso polido",
}
RELIEFS = {
    "plano": "sem morros",
    "colinas": "morros redondos",
    "montanhas": "serra alta",
    "dunas": "dunas",
    "ilha": "ilha: em volta desce para o mar, o vazio ou as nuvens",
    "cratera": "borda de cratera em volta",
    "degraus": "terraços",
}
BACKDROPS = {
    "nenhum": "",
    "montanha": "paredões de pedra",
    "vulcao": "vulcões",
    "predios": "prédios",
    "cristal": "cristais gigantes",
    "gelo": "icebergs",
    "cogumelo": "cogumelos gigantes",
    "torre": "torres de castelo",
    "arvore": "árvores gigantes",
    "planeta": "planetas no céu",
}
PLACES = {
    "marco": "1 construção principal no fundo do centro",
    "lados": "enfileirado dos dois lados, como uma rua",
    "fundo": "fila atrás, ao lado do marco",
    "praca": "em volta da área central",
    "palco": "junto dos personagens (mesa, carro, cama...)",
    "espalhado": "muitas cópias pelo terreno ao longe",
    "horizonte": "poucos e enormes, bem longe",
    "ceu": "flutuando no alto",
    "mao": "objeto que um personagem segura",
}
PARTICLES = (
    "nenhuma",
    "neve",
    "chuva",
    "brasas",
    "folhas",
    "bolhas",
    "poeira",
    "vagalumes",
    "petalas",
    "confete",
    "cinzas",
    "estrelas",
)
GARLANDS = ("nenhum", "luzes", "bandeirinhas", "luzes_e_bandeirinhas", "cipos", "cabos", "teias")
ENCLOSURES = ("aberto", "caverna", "sala")
GIANT_PLACES = {
    "fundo": "em pé ou deitado atrás de tudo",
    "enterrado": "só a parte de cima aparece",
    "ceu": "flutuando no céu",
    "horizonte": "bem longe, colossal",
}
GIANT_STATES = {
    "parado": "acordado, respirando",
    "dorme": "olhos fechados",
    "acorda": "abre os olhos de repente",
    "olha_baixo": "encara a câmera lá embaixo",
    "ergue": "se levanta do chão",
    "ruge": "abre a boca com força",
    "fala": "mexe a boca",
    "treme": "treme inteiro",
    "triste": "olhos quase fechados",
    "pisca": "pisca devagar",
    "some": "ainda não aparece",
}
BONES = ("corpo", "cabeca", "boca", "braco_e", "braco_d", "cauda")
COVERS = {
    "nenhuma": "",
    "penas": "penas",
    "escamas": "escamas",
    "pelos": "tufos de pelo",
    "folhas": "folhas",
    "cristais": "cristais",
    "espinhos": "espinhos",
    "telhas": "placas sobrepostas",
}
CAMS = {
    "geral": "praça inteira, com o marco e o gigante",
    "aereo": "de cima, como drone",
    "corpo": "personagens de corpo inteiro",
    "medio": "da cintura para cima",
    "close": "rosto do 1º personagem",
    "pes": "pés no chão",
    "costas": "atrás dos personagens, olhando para o fundo",
    "heroi": "de baixo para cima",
    "multidao": "o povo",
    "marco": "o marco",
    "objeto": "detalhe de um objeto (focus)",
    "gigante": "gigante inteiro",
    "gigante_rosto": "rosto do gigante",
    "gigante_olho": "olho do gigante",
    "vista_gigante": "de cima, pelos olhos do gigante",
}
OUTFITS = ("camiseta", "macacao", "vestido", "avental", "traje", "armadura", "jaleco")
HAIRS = ("nenhum", "curto", "liso", "coque", "coques", "cachos", "black", "topete")
HATS = (
    "nenhum",
    "palha",
    "bone",
    "festa",
    "coroa",
    "cartola",
    "gorro",
    "capacete",
    "mago",
    "cowboy",
    "astronauta",
)
EARS = ("humana", "elfo", "gato", "coelho", "urso", "antena", "robo", "chifre", "nenhuma")
NOSES = ("humano", "focinho", "bico", "tromba", "nenhum")
TAILS = ("nenhuma", "longa", "peluda", "reptil")
SKIN_KINDS = ("pele", "pelo", "metal", "escama", "gelo", "pedra", "plastico")
FABRICS = {"liso": 1, "xadrez": 14, "listras": 15, "bolinhas": 16}
AGES = ("crianca", "adulto", "idoso")
VOICES = {
    "menina": {"label": "Menina", "name": "pt-BR-ThalitaMultilingualNeural", "pitch": "+38Hz", "rate": 12},
    "menino": {"label": "Menino", "name": "pt-BR-FranciscaNeural", "pitch": "+46Hz", "rate": 12},
    "mulher": {"label": "Mulher", "name": "pt-BR-FranciscaNeural", "pitch": "+0Hz", "rate": 10},
    "homem": {"label": "Homem", "name": "pt-BR-AntonioNeural", "pitch": "+0Hz", "rate": 12},
    "idosa": {"label": "Idosa", "name": "pt-BR-ThalitaMultilingualNeural", "pitch": "-14Hz", "rate": -4},
    "idoso": {"label": "Idoso", "name": "pt-BR-AntonioNeural", "pitch": "-14Hz", "rate": -4},
    "grave": {"label": "Monstro ou gigante", "name": "pt-BR-AntonioNeural", "pitch": "-34Hz", "rate": -16},
    "fininha": {"label": "Bichinho ou ET", "name": "pt-BR-FranciscaNeural", "pitch": "+72Hz", "rate": 16},
}
MOODS = ("travesso", "misterio", "aventura", "festa", "tensao", "emocao", "espacial", "sertao")
SOUNDS = (
    "nenhum",
    "impacto",
    "tremor",
    "brilho",
    "sino",
    "corneta",
    "trovao",
    "vento",
    "agua",
    "bipe",
    "explosao",
    "ronco",
    "rugido",
    "porta",
    "pop",
    "risada_magica",
    "coracao",
    "queda",
    "martelo",
    "motor",
)
MAX_SHOTS = 48
NAMED = {
    "preto": (22, 24, 34), "preta": (22, 24, 34), "branco": (240, 242, 245), "branca": (240, 242, 245), "cinza": (150, 153, 162),
    "prata": (190, 196, 206), "vermelho": (217, 59, 59), "vermelha": (217, 59, 59), "laranja": (240, 138, 40), "amarelo": (250, 205, 60),
    "amarela": (250, 205, 60), "dourado": (240, 185, 70), "dourada": (240, 185, 70), "bege": (225, 205, 165), "creme": (245, 230, 200),
    "marrom": (120, 80, 50), "verde": (75, 165, 85), "turquesa": (60, 190, 185), "ciano": (80, 210, 230), "azul": (60, 125, 215),
    "roxo": (120, 70, 190), "roxa": (120, 70, 190), "lilas": (185, 150, 230), "violeta": (130, 80, 210), "rosa": (245, 130, 175),
    "magenta": (220, 60, 160), "pink": (240, 80, 150), "vinho": (120, 30, 50),
}  # fmt: skip


def num(v: object, lo: float, default: float, hi: float) -> float:
    try:
        x = float(v)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default
    return min(max(x, lo), hi) if x == x else default


def pick(v: object, options, default: str) -> str:  # noqa: ANN001
    v = re.sub(r"[^a-z0-9]+", "_", fold(str(v or ""))).strip("_")
    return v if v in options else default


def color(v: object, default: str = "#c9853f") -> str:
    v = str(v or "").strip()
    if HEX.match(v):
        return v
    words = re.findall(r"[a-z]+", fold(v))  # às vezes a IA escreve o nome da cor
    base = next((NAMED[w] for w in words if w in NAMED), None)
    if base is None:
        return default
    k = 0.55 if {"escuro", "escura", "profundo", "profunda"} & set(words) else 1.0
    light = 0.5 if {"claro", "clara", "pastel", "palido", "gelo"} & set(words) else 0.0
    return "#" + "".join(f"{round((c + (255 - c) * light) * k):02x}" for c in base)


def soft(c: str, least: float) -> str:
    """Limita a saturação: uma luz azul pura deixaria tudo azul."""
    rgb = [int(c[i : i + 2], 16) for i in (1, 3, 5)]
    floor = max(rgb) * least
    return "#" + "".join(
        f"{round(floor + (v - min(rgb)) * (max(rgb) - floor) / max(1, max(rgb) - min(rgb))) if min(rgb) < floor else v:02x}"
        for v in rgb
    )


def lift(c: str, least: float) -> str:
    """Clareia cores quase pretas sem mudar o tom: chão e parede escuros somem no vídeo."""
    rgb = [int(c[i : i + 2], 16) for i in (1, 3, 5)]
    top = max(rgb)
    if top >= least * 255:
        return c
    if top < 8:
        rgb, top = [8, 8, 8], 8
    return "#" + "".join(f"{round(v * least * 255 / top):02x}" for v in rgb)


def text(v: object, limit: int) -> str:
    return " ".join(str(v or "").split())[:limit].strip()


def slug(v: object) -> str:
    return re.sub(r"[^a-z0-9]+", "_", fold(str(v or ""))).strip("_")[:28]


def _dicts(v: object, limit: int) -> list[dict]:
    return [x for x in v if isinstance(x, dict)][:limit] if isinstance(v, list) else []


def clean_part(p: dict, limit: float = 30.0) -> dict | None:
    """Peça pronta para ``parts.add_part``; ``None`` se a forma não existe."""
    shape = pick(p.get("shape"), SHAPES, "")
    if not shape:
        return None
    w, h, d = (num(p.get(k), 0.015, 1.0, limit) for k in ("w", "h", "d"))
    if shape in ("esfera", "capsula", "folhagem", "nuvem") and d < 0.2 * min(w, h):
        d = min(w, h) * 0.6
    if shape in ("roda", "engrenagem"):
        d = min(d, w * 0.7)
    ring = num(p.get("ring"), 0, 0, limit)
    material = pick(p.get("material"), PART_MATERIALS, "plastico")
    return {
        "shape": shape,
        "material": material,
        "color": color(p.get("color")),
        "x": num(p.get("x"), -limit, 0, limit),
        "y": num(p.get("y"), -limit / 2, 0, limit),
        "z": num(p.get("z"), -limit, 0, limit),
        "w": w,
        "h": h,
        "d": d,
        "rx": num(p.get("rx"), -360, 0, 360),
        "ry": num(p.get("ry"), -360, 0, 360),
        "rz": num(p.get("rz"), -360, 0, 360),
        "n": int(num(p.get("n"), 1, 1, 40)),
        "ring": ring,
        "cx": num(p.get("x"), -limit, 0, limit) if ring else 0.0,
        "cz": num(p.get("z"), -limit, 0, limit) if ring else 0.0,
        "step": tuple(num(p.get(k), -limit, 0, limit) for k in ("dx", "dy", "dz")),
        "mirror": bool(p.get("mirror")),
        "text": text(p.get("text"), 46),
        "bone": pick(p.get("bone"), BONES, "corpo"),
        "cover": bool(p.get("cover")),
        "on": pick(p.get("on"), ("cabeca", "tronco", "costas"), "cabeca"),
    }


def _parts(raw: object, limit: int, size: float = 30.0) -> list[dict]:
    return [q for q in (clean_part(p, size) for p in _dicts(raw, limit)) if q]


def _box(p: dict) -> tuple[list[float], list[float]]:
    """Caixa que a peça ocupa, com as repetições (giros contam pela metade: é só para achar vãos)."""
    size = [p["w"], p["h"], p["d"]]
    if any(abs(p[k]) % 180 > 20 for k in ("rx", "ry", "rz")):
        m = (min(size) + max(size)) / 2
        size = [max(q, m) for q in size]
    c = [p["x"], p["y"] + p["h"] / 2, p["z"]]
    lo, hi = [], []
    for i in range(3):
        grow = p["ring"] if i != 1 else 0.0
        end = p["step"][i] * (p["n"] - 1) if not p["ring"] else 0.0
        lo.append(c[i] - size[i] / 2 - grow + min(0.0, end))
        hi.append(c[i] + size[i] / 2 + grow + max(0.0, end))
    return lo, hi


def settle(parts: list[dict], reach: float, root: dict | None = None) -> list[dict]:
    """Encosta na escultura as peças que a IA deixou soltas no ar (vãos de até ``reach``)."""
    if len(parts) < 2 and not root:
        return parts
    round_ = ("cilindro", "capsula", "cone", "esfera", "domo", "tronco")
    for p in parts:  # enfeite em roda no alto de uma torre fica na parede dela, não girando no ar
        if not p["ring"] or p["y"] < 0.4:
            continue
        core = [
            q
            for q in parts
            if q["shape"] in round_
            and not q["ring"]
            and q["n"] == 1
            and abs(q["x"] - p["x"]) + abs(q["z"] - p["z"]) < 0.3
            and q["y"] < p["y"] + p["h"] / 2 < q["y"] + q["h"]
        ]
        wide = max((min(q["w"], q["d"]) / 2 for q in core), default=0.0)
        if wide and p["ring"] - min(p["w"], p["d"]) / 2 > wide:
            p["ring"] = wide + min(p["w"], p["d"]) * 0.15
    first = max(range(len(parts)), key=lambda i: parts[i]["w"] * parts[i]["h"] * parts[i]["d"])
    done, left = [_box(root or parts[first])], [i for i in range(len(parts)) if root or i != first]

    def gaps(i: int, b: tuple) -> list[float]:
        lo, hi = _box(parts[i])
        return [
            b[0][k] - hi[k] if hi[k] < b[0][k] else b[1][k] - lo[k] if lo[k] > b[1][k] else 0.0
            for k in range(3)
        ]

    while left:
        dist, i, g = min(
            ((sum(abs(q) for q in g), i, g) for i in left for b in done for g in [gaps(i, b)]),
            key=lambda q: q[:2],
        )
        if 0.02 < dist <= reach:
            p = parts[i]
            for k, name in enumerate("xyz"):
                if g[k]:
                    p[name] += g[k] + (0.12 if g[k] > 0 else -0.12) * min(1.0, min(p["w"], p["h"], p["d"]))
            p["cx"], p["cz"] = (p["x"], p["z"]) if p["ring"] else (0.0, 0.0)
        left.remove(i)
        done.append(_box(parts[i]))
    return parts


def clean_look(v: dict, night: bool) -> dict:
    d = (
        dict(sun="#9db4ff", zenith="#0b1230", horizon="#2a2350")
        if night
        else dict(sun="#ffe3b0", zenith="#2f74d6", horizon="#bfdcf2")
    )
    return {
        "sun": soft(color(v.get("sun"), d["sun"]), 0.68),
        "zenith": color(v.get("zenith"), d["zenith"]),
        "horizon": color(v.get("horizon"), d["horizon"]),
        "night": night,
        "height": num(v.get("height"), 12, 38, 80),
        "side": num(v.get("side"), -80, -35, 80),
        "fog": num(v.get("fog"), 0, 0.25, 1),
        "clouds": num(v.get("clouds"), 0, 0.4, 1),
        "stars": bool(v.get("stars", night)),
        "particles": pick(v.get("particles"), PARTICLES, "nenhuma"),
    }


def clean_world(v: dict) -> dict:
    ground = v.get("ground") if isinstance(v.get("ground"), dict) else {}
    land = v.get("land") if isinstance(v.get("land"), dict) else {}
    back = v.get("backdrop") if isinstance(v.get("backdrop"), dict) else {}
    looks = v.get("looks") if isinstance(v.get("looks"), dict) else {}
    least = 0.36 if pick(v.get("enclosure"), ENCLOSURES, "aberto") == "aberto" else 0.6
    return {
        "ground": {
            "material": pick(ground.get("material"), GROUNDS, "calcada"),
            "color": lift(soft(color(ground.get("color"), "#b48a5e"), 0.38), least),
        },
        "land": {
            "material": pick(land.get("material"), GROUNDS, "grama"),
            "color": lift(soft(color(land.get("color"), "#5d7a2c"), 0.32), 0.3),
        },
        "relief": pick(v.get("relief"), RELIEFS, "colinas"),
        "enclosure": pick(v.get("enclosure"), ENCLOSURES, "aberto"),
        "wall": {
            "material": pick(
                ((v.get("wall") or {}) if isinstance(v.get("wall"), dict) else {}).get("material"),
                MATERIALS,
                "reboco",
            ),
            "color": lift(
                soft(
                    color(
                        ((v.get("wall") or {}) if isinstance(v.get("wall"), dict) else {}).get("color"),
                        "#a98e6d",
                    ),
                    0.34,
                ),
                0.62,
            ),
        },
        "backdrop": {
            "kind": pick(back.get("kind"), BACKDROPS, "nenhum"),
            "color": color(back.get("color"), "#b98d66"),
        },
        "garlands": pick(v.get("garlands"), GARLANDS, "nenhum"),
        "looks": {
            "claro": clean_look(looks.get("claro") if isinstance(looks.get("claro"), dict) else {}, False),
            "escuro": clean_look(looks.get("escuro") if isinstance(looks.get("escuro"), dict) else {}, True),
        },
    }


def clean_object(v: dict) -> dict | None:
    parts = _parts(v.get("parts"), 60)
    if not parts:
        return None
    return {
        "id": slug(v.get("id") or v.get("name")) or "objeto",
        "name": text(v.get("name"), 60),
        "place": pick(v.get("place"), PLACES, "praca"),
        "count": int(num(v.get("count"), 1, 4, 260)),
        "palette": [c for c in (color(c, "") for c in (v.get("palette") or []) if isinstance(c, str)) if c][
            :8
        ],
        "moves": pick(v.get("moves"), ("parado", "flutua", "gira", "balanca"), "parado"),
        "parts": settle(parts, 1.5),
    }


def _face(eyes: list[dict], parts: list[dict]) -> None:
    """Põe cada olho na superfície da cabeça, virado para a frente (a IA erra a profundidade)."""
    heads = [p for p in parts if p["bone"] == "cabeca" and p["n"] == 1 and not p["ring"]]
    if not heads:
        return
    volume = lambda p: p["w"] * p["h"] * p["d"]
    main = max(heads, key=volume)
    for e in eyes:
        dx, dy = (
            (e["x"] - main["x"]) / (main["w"] / 2),
            (e["y"] - main["y"] - main["h"] / 2) / (main["h"] / 2),
        )
        far = (dx * dx + dy * dy) ** 0.5
        if far > 0.78:
            e["x"] -= dx * (1 - 0.78 / far) * main["w"] / 2
            e["y"] -= dy * (1 - 0.78 / far) * main["h"] / 2
        front = []
        for p in heads:
            for x in (p["x"], -p["x"]) if p["mirror"] else (p["x"],):
                q = ((e["x"] - x) / (p["w"] / 2)) ** 2 + ((e["y"] - p["y"] - p["h"] / 2) / (p["h"] / 2)) ** 2
                if q < 1 and volume(p) > 0.05 * volume(main):
                    front.append(p["z"] + p["d"] / 2 * (1 - q) ** 0.5)
        if front and abs(e["z"] - max(front)) > 0.12 * e["size"]:
            e["z"] = max(front) - 0.04 * e["size"]


def clean_creature(v: dict) -> dict:
    """Escolhas da IA para o gigante → ficha completa para ``creatures.build``."""
    own = settle(_parts(v.get("own_parts"), 40, 14.0), 3.0)
    body = pick(v.get("body"), creatures.BODIES, "mamifero")
    if body == "objeto" and not own:
        body = "bolo"
    fins = body == "peixe"
    main = color(v.get("color"), "#8a5a3a")
    belly = color(v.get("belly"), "#f0dcb8")
    extras = []
    for p in _dicts(v.get("extras"), 14):
        if q := clean_part(p, 8.0):
            if q["material"] == "vidro" and q["w"] > 3:  # bolha opaca esconderia a cabeça
                continue
            extras.append({**q, "at": pick(p.get("at"), creatures.ANCHORS, "topo")})
    for at, (w, h, d) in {
        "topo": (3, 0.6, 3),
        "testa": (3, 1, 0.6),
        "pescoco": (3, 1, 0.8),
        "peito": (3, 2, 0.8),
        "costas": (3, 0.6, 3),
    }.items():
        pinned = [q for q in extras if q["at"] == at]
        if pinned:  # o ponto de apoio é uma base invisível: chapéu não flutua acima da cabeça
            settle(pinned, 8.0, clean_part({"shape": "caixa", "y": -h / 2, "w": w, "h": h, "d": d}))
    return {
        "body": body,
        "own_parts": own,
        "extras": extras,
        "material": pick(v.get("material"), PART_MATERIALS, "plastico"),
        "color": main,
        "belly": belly if belly != main else "#f0dcb8",
        "accent": color(v.get("accent"), "#f2a52a"),
        "dark": color(v.get("dark"), "#3a2620"),
        "cheeks": color(v.get("cheeks"), "") or None,
        "iris": color(v.get("iris"), "#ffb01f"),
        "slit": bool(v.get("slit")),
        "eyes": int(num(v.get("eyes"), 1, 2, 3)),
        "eye_size": num(v.get("eye_size"), 0.75, 1, 1.4),
        "head_size": num(v.get("head_size"), 0.85, 1, 1.25),
        "body_width": num(v.get("body_width"), 0.8, 1, 1.25),
        "muzzle": pick(v.get("muzzle"), creatures.MUZZLES, "nenhum"),
        "mouth": pick(v.get("mouth"), creatures.MOUTHS, "sorriso"),
        "ears": pick(v.get("ears"), creatures.HEAD_EARS, "nenhuma"),
        "arms": pick(v.get("arms"), creatures.ARMS, "nadadeiras" if fins else "patas"),
        "tail": pick(v.get("tail"), creatures.REARS, "nenhuma"),
        "back": pick(v.get("back"), creatures.BACKS, "nenhum"),
    }


def clean_giant(v: object) -> dict | None:
    if not isinstance(v, dict):
        return None
    made = bool(v.get("body"))  # anatomia pronta; sem ``body``, vale o projeto peça por peça
    if made:
        v = {**v, **creatures.build(clean_creature(v))}
    if not (parts := _parts(v.get("parts"), 260 if made else 90, 24.0)):
        return None
    eyes = [
        {
            "x": num(e.get("x"), -8, 0, 8),
            "y": num(e.get("y"), -2, 7, 16),
            "z": num(e.get("z"), -8, 1, 10),
            "size": num(e.get("size"), 0.15, 0.8, 3),
            "iris": color(e.get("iris"), "#ff9d10"),
            "lid": color(e.get("lid"), "#ee9a3a"),
            "slit": bool(e.get("slit")),
        }
        for e in _dicts(v.get("eyes"), 6)
    ]
    if not made:
        settle(parts, 3.0)
        _face(eyes, parts)
    cover = v.get("cover") if isinstance(v.get("cover"), dict) else {}
    pivot = v.get("neck") if isinstance(v.get("neck"), dict) else {}
    head = [p for p in parts if p["bone"] == "cabeca"]
    hy = min((p["y"] for p in head), default=6.0)
    return {
        "id": "gigante",
        "name": text(v.get("name"), 60),
        "place": pick(v.get("place"), GIANT_PLACES, "fundo"),
        "size": num(v.get("size"), 14, 46, 80),
        "turn": num(v.get("turn"), -50, 18, 50),
        "parts": parts,
        "eyes": eyes,
        "grows": made and bool(v.get("grows")),
        "neck": [num(pivot.get(k), -10, dflt, 16) for k, dflt in (("x", 0), ("y", hy), ("z", 0))],
        "cover": {
            "kind": pick(cover.get("kind"), COVERS, "nenhuma"),
            "colors": [color(c) for c in (cover.get("colors") or []) if isinstance(c, str) and HEX.match(c)][
                :6
            ]
            or ["#c9853f"],
        },
    }


def _hides_face(p: dict) -> bool:
    """Enfeite na frente dos olhos, ou bolha de vidro (que o motor desenha opaca) em volta da cabeça."""
    if p["on"] != "cabeca" or p["shape"] in ("anel", "arco"):
        return False
    lo, hi = _box(p)
    over = lo[1] < 0.40 and hi[1] > 0.26 and hi[2] > 0.24
    return (over and lo[0] < 0.16 and hi[0] > 0.16 and p["w"] > 0.12) or (
        p["w"] > 0.6 and p["h"] > 0.45 and lo[1] < 0.35
    )


def clean_person(v: dict, i: int) -> dict:
    eyes = color(v.get("eyes"), "#7a4316")
    age = pick(v.get("age"), AGES, "adulto")
    fabric = pick(v.get("fabric"), FABRICS, "liso")
    skin = pick(v.get("skin_kind"), SKIN_KINDS, "pele")
    hair = pick(v.get("hair"), HAIRS, "curto" if skin == "pele" else "nenhum")
    none = lambda k, opts: None if (q := pick(v.get(k), opts, "nenhum")) == "nenhum" else q
    opt = lambda k: v[k] if HEX.match(str(v.get(k) or "")) else None
    look = {
        "pele": color(v.get("skin"), "#a4673c"),
        "pele_material": skin,
        "blusa": (color(v.get("shirt"), "#2f9fd8"), FABRICS[fabric]),
        "calca": color(v.get("pants"), "#30435e"),
        "roupa": pick(v.get("outfit"), OUTFITS, "camiseta"),
        "bermuda": bool(v.get("shorts")),
        "sapato": color(v.get("shoes"), "#5a3a24"),
        "cabelo": (hair, color(v.get("hair_color"), "#1d110b")),
        "olhos": eyes if sum(int(eyes[i : i + 2], 16) for i in (1, 3, 5)) < 560 else "#4a7fa8",
        "orelhas": pick(v.get("ears"), EARS, "humana"),
        "nariz": pick(v.get("nose"), NOSES, "humano"),
        "cauda": pick(v.get("tail"), TAILS, "nenhuma"),
        "chapeu": none("hat", HATS),
        "cor_chapeu": color(v.get("hat_color"), "#c9402f"),
        "barba": bool(v.get("beard")),
        "bigode": bool(v.get("mustache")),
        "oculos": opt("glasses"),
        "capa": opt("cape"),
        "cinto": opt("belt"),
        "cachecol": opt("scarf"),
        "luvas": opt("gloves"),
        "colar": opt("necklace"),
        "flor": opt("flower"),
        "brinco": bool(v.get("earrings")),
        "laco": color(v.get("bow"), "#ff5470"),
        "largo": num(v.get("width"), 0.85, 1.0, 1.35),
        "cabeca": 1.17 if age == "crianca" else 1.0,
        "olhao": 1.12 if age == "crianca" else 1.0,
        "semente": i + 2,
    }
    height = num(v.get("height"), 0.5, {"crianca": 0.74, "adulto": 1.0, "idoso": 0.95}[age], 1.35)
    key = slug(v.get("id") or v.get("name")) or f"p{i}"
    return {
        "id": key,
        "name": text(v.get("name"), 30) or key,
        "voice": pick(
            v.get("voice"), VOICES, {"crianca": "menina", "adulto": "homem", "idoso": "idoso"}[age]
        ),
        "height": height,
        "look": look,
        "extras": [p for p in _parts(v.get("extras"), 24, 3.0) if not _hides_face(p)],
    }


def clean_shot(s: dict, ids: list[str], objects: list[str], props: list[str]) -> dict:
    out, used = [], set()
    for a in _dicts(s.get("actors"), 6):
        who = slug(a.get("who"))
        if who in ids and who not in used and len(out) < 4:
            used.add(who)
            prop = slug(a.get("prop"))
            out.append(
                {
                    "who": who,
                    "do": pick(a.get("do"), acting.ACTIONS, "parado"),
                    "feel": pick(a.get("feel"), acting.FEELS, "calmo"),
                    "prop": prop if prop in props else None,
                    "faces": pick(a.get("faces"), ("camera", "outro", "fundo", "lado"), "camera"),
                }
            )
    cam = pick(s.get("cam"), CAMS, "medio")
    focus = slug(s.get("focus"))
    if cam in ("medio", "close", "corpo", "pes", "heroi", "costas") and not out:
        cam = "geral"
    if cam == "objeto" and focus not in objects:
        cam = "marco"
    return {
        "cam": cam,
        "look": pick(s.get("look"), ("claro", "escuro"), "claro"),
        "actors": out,
        "crowd": pick(s.get("crowd"), acting.CROWDS, "nenhuma"),
        "giant": pick(s.get("giant"), GIANT_STATES, "parado"),
        "focus": focus if focus in objects else None,
        "sound": pick(s.get("sound"), SOUNDS, "nenhum"),
        "shake": bool(s.get("shake")),
    }


def clean(raw: dict) -> dict:
    """Roteiro completo e conferido. Levanta ``ValueError`` se não houver falas."""
    cast = [clean_person(c, i) for i, c in enumerate(_dicts(raw.get("cast"), 6))] or [
        clean_person({"name": "Bia", "age": "crianca", "hair": "coques"}, 0)
    ]
    ids = [c["id"] for c in cast]
    objects = [o for o in (clean_object(o) for o in _dicts(raw.get("objects"), 14)) if o]
    seen: set[str] = set()
    for o in objects:
        while o["id"] in seen:
            o["id"] += "_b"
        seen.add(o["id"])
    props = [o["id"] for o in objects if o["place"] == "mao"]
    spots = [o["id"] for o in objects if o["place"] in ("palco", "praca", "marco", "lados")]
    giant = clean_giant(raw.get("giant"))
    lines, shots = [], 0
    for q in _dicts(raw.get("lines"), 40):
        said = [w for w in (text(w, 260) for w in str(q.get("text") or "").split("|")) if w]
        if not said or shots >= MAX_SHOTS:
            continue
        given = _dicts(q.get("shots"), 4) or [{}]
        ready = [clean_shot(given[min(i, len(given) - 1)], ids, spots, props) for i in range(len(said))]
        if len(given) > len(said):  # mais planos que barras: usa só os primeiros
            ready = [clean_shot(g, ids, spots, props) for g in given[: len(said)]]
        if giant is None:
            ready = [
                {
                    **r,
                    "cam": "marco"
                    if r["cam"].startswith("gigante")
                    else "aereo"
                    if r["cam"] == "vista_gigante"
                    else r["cam"],
                }
                for r in ready
            ]
        who = slug(q.get("who"))
        lines.append(
            {
                "who": who if who in ids or (who == "gigante" and giant) else "narrador",
                "parts": said,
                "shots": ready,
                "pause": num(q.get("pause"), 0, 0, 2.5),
            }
        )
        shots += len(ready)
    if not lines:
        raise ValueError("O roteiro não tem falas.")
    crowd = raw.get("crowd") if isinstance(raw.get("crowd"), dict) else {}
    me = slug(raw.get("narrator_is"))
    return {
        "title": text(raw.get("title"), 120),
        "mood": pick(raw.get("mood"), MOODS, "travesso"),
        "mood_end": pick(raw.get("mood_end"), MOODS, "misterio"),
        "narrator_is": me if me in ids else None,
        "narrator_voice": pick(raw.get("narrator_voice"), VOICES, "menina"),
        "world": clean_world(raw.get("world") if isinstance(raw.get("world"), dict) else {}),
        "objects": objects,
        "giant": giant,
        "cast": cast,
        "crowd": [clean_person(c, 20 + i) for i, c in enumerate(_dicts(crowd.get("types"), 6))],
        "lines": lines,
        "seed": int(num(raw.get("seed"), 1, 7, 9999)),
    }
