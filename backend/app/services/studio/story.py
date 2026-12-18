"""Modo história (Fase 0.7F-3): a história do projeto, guardada em ``script_json["story"]``.

Formato (o mesmo que ``storyboard.build_story_scenes`` recebe)::

    {
      "series": "O que a gente não conta",
      "episode": {"number": 1, "title": "...", "next": "...", "cta": "..."},   # opcional
      "cast": [{"key": "ana", "name": "Ana", "character": "woman", "voice": "edge-francisca"}, ...],
      "narrator_voice": "edge-thalita",
      "beats": [{"id": "c1", "location": "city/home_night", "lines": [
          {"speaker": "ana", "layout": "dialogue", "text": "...", "emotions": {"ana": "worried"},
           "sfx": ["heartbeat"], "on_screen": "..."},
          {"speaker": "narrator", "layout": "phone_message", "text": "...", "message": "...",
           "contact": "Número desconhecido", "clock": "02:47"},
          {"speaker": "narrator", "layout": "prop_focus", "prop": "phone", "text": "..."},
      ]}],
    }

Tudo é validado aqui (``normalize_story``): personagens, vozes, locações, expressões e sons só dos catálogos.
"""

from __future__ import annotations

import json
import logging
import re
import unicodedata

import httpx

from app.core.config import get_settings
from app.core.errors import AppError
from app.providers.gemini_client import generate_text
from app.services.studio import tts
from app.services.studio.catalog import CHARACTERS, PROPS, TONES, WORDS_PER_SECOND
from app.services.studio.storyboard import EMOTION_KEYS, NARRATOR, build_story_scenes
from app.studio_art import looks
from app.studio_art.worlds import LOCATION_LABELS, world_keys

logger = logging.getLogger(__name__)

LINE_LAYOUTS = {
    "dialogue": "Fala (personagens em cena)",
    "phone_message": "Mensagem no celular",
    "prop_focus": "Objeto em destaque",
}
EMOTION_LABELS = {
    "neutral": "Neutro",
    "happy": "Feliz",
    "worried": "Preocupado(a)",
    "sad": "Triste",
    "shocked": "Chocado(a)",
    "angry": "Bravo(a)",
    "suspicious": "Desconfiado(a)",
}
STORY_SFX = {
    "heartbeat": "Coração batendo",
    "stinger": "Impacto (suspense)",
    "buzz": "Celular vibrando",
    "thunder": "Trovão",
}
MAX_CAST = 3
MAX_PLACES = 12
TIMES = {"day": "Dia", "sunset": "Pôr do sol", "night": "Noite"}
WEATHERS = {"clear": "Tempo bom", "rain": "Chuva"}
MAX_BEATS = 12
MAX_LINES = 60
DEFAULT_CAST = [
    {"key": "ana", "name": "Ana", "character": "woman", "voice": "edge-francisca"},
    {"key": "leo", "name": "Léo", "character": "man", "voice": "edge-antonio"},
]
DEFAULT_NARRATOR = "edge-thalita"
_CLOCK = re.compile(r"^\d{1,2}:\d{2}$")
_SENTENCES = re.compile(r"(?<=[.!?…])\s+")


def _bad(message: str) -> AppError:
    return AppError("invalid_story", message, 422)


def _clean(value: object, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit]


def _short(value: object, limit: int) -> str:
    """Texto de tela: corta no fim de uma palavra (com reticências), nunca no meio dela."""
    text = " ".join(str(value or "").split())
    if len(text) <= limit:
        return text
    cut = text[: limit - 1].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return f"{cut}…"


def _slug(name: str, taken: set[str]) -> str:
    base = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    base = re.sub(r"[^a-z0-9]+", "", base)[:12] or "p"
    key, n = base, 2
    while key in taken or key == NARRATOR:
        key, n = f"{base}{n}", n + 1
    return key


def story_options() -> dict:
    """Listas do editor de história (``/animations/options``)."""
    return {
        "line_layouts": [{"value": k, "label": v} for k, v in LINE_LAYOUTS.items()],
        "emotions": [{"value": k, "label": EMOTION_LABELS[k]} for k in EMOTION_KEYS],
        "sfx": [{"value": k, "label": v} for k, v in STORY_SFX.items()],
        "locations": [{"value": k, "label": LOCATION_LABELS.get(k, k)} for k in sorted(world_keys())],
        "times": [{"value": k, "label": v} for k, v in TIMES.items()],
        "weathers": [{"value": k, "label": v} for k, v in WEATHERS.items()],
        "default_cast": DEFAULT_CAST,
        "default_narrator_voice": DEFAULT_NARRATOR,
    }


# --------------------------------------------------------------------------- validação
def normalize_story(raw: dict) -> dict:
    """Valida e limpa a história. Levanta ``AppError`` (422) com a primeira coisa errada."""
    if not isinstance(raw, dict):
        raise _bad("História inválida.")
    locations = world_keys()

    # elenco: chave estável (as falas apontam para ela), nome, personagem e voz
    cast: list[dict] = []
    renamed: dict[str, str] = {}
    taken: set[str] = set()
    for i, c in enumerate(raw.get("cast") or [], start=1):
        name = _clean(c.get("name"), 30)
        if not name:
            raise _bad(f"Personagem {i}: falta o nome.")
        character = c.get("character")
        if character not in CHARACTERS and not looks.valid_key(character):
            raise _bad(f"{name}: desenho de personagem inválido.")
        if c.get("voice") not in tts.VOICES:
            raise _bad(f"{name}: voz inválida.")
        old = str(c.get("key") or "")
        key = old if re.fullmatch(r"[a-z0-9]{1,16}", old) and old not in taken and old != NARRATOR else ""
        key = key or _slug(name, taken)
        taken.add(key)
        renamed[old or key] = key
        entry = {"key": key, "name": name, "character": character, "voice": c["voice"]}
        description = _clean(c.get("description"), 200)
        if description:  # usada para redesenhar o personagem
            entry["description"] = description
        cast.append(entry)
    if not cast:
        raise _bad("A história precisa de pelo menos 1 personagem.")
    if len(cast) > MAX_CAST:
        raise _bad(f"No máximo {MAX_CAST} personagens.")
    keys = {c["key"] for c in cast}

    narrator_voice = raw.get("narrator_voice") or DEFAULT_NARRATOR
    if narrator_voice not in tts.VOICES:
        raise _bad("Voz do narrador inválida.")

    episode = None
    ep = raw.get("episode") or None
    if ep:
        number = ep.get("number")
        try:
            number = int(number) if number not in (None, "") else None
        except (TypeError, ValueError) as exc:
            raise _bad("Número do episódio inválido.") from exc
        if number is not None and not 1 <= number <= 999:
            raise _bad("Número do episódio entre 1 e 999.")
        episode = {
            "number": number,
            "title": _short(ep.get("title"), 60),
            "next": _short(ep.get("next"), 60),
            "cta": _short(ep.get("cta"), 60),
        }
        if _clean(ep.get("credit"), 80):  # vídeo de origem (link de vídeo, Fase H-2)
            episode["credit"] = _clean(ep.get("credit"), 80)
        if not (episode["number"] or episode["title"]):
            episode = None

    places: list[dict] = []
    renamed_places: dict[str, str] = {}
    for pi, pl in enumerate(raw.get("places") or [], start=1):
        name = _clean(pl.get("name"), 40)
        description = _clean(pl.get("description"), 500)
        if not name or not description:
            raise _bad(f"Lugar {pi}: falta o nome ou a descrição.")
        pid = str(pl.get("id") or "")
        if not re.fullmatch(r"[a-z0-9_-]{1,16}", pid) or any(x["id"] == pid for x in places):
            pid = f"l{pi}"
            while any(x["id"] == pid for x in places):
                pid += "x"
        try:
            variant = max(0, min(999, int(pl.get("variant") or 0)))
        except (TypeError, ValueError):
            variant = 0
        places.append({"id": pid, "name": name, "description": description, "variant": variant})
        if str(pl.get("id") or "") != pid and pl.get("id"):
            renamed_places[str(pl["id"])] = pid
    if len(places) > MAX_PLACES:
        raise _bad(f"No máximo {MAX_PLACES} lugares.")
    place_ids = {x["id"] for x in places}

    beats: list[dict] = []
    total_lines = 0
    for bi, b in enumerate(raw.get("beats") or [], start=1):
        location = b.get("location") or "city/home"
        if location not in locations:
            raise _bad(f"Cena {bi}: lugar inválido.")
        place = b.get("place") or None
        place = renamed_places.get(str(place), place) if place else None
        if place is not None and place not in place_ids:
            raise _bad(f"Cena {bi}: o lugar escolhido não existe na lista de lugares.")
        time = b.get("time") or "day"
        weather = b.get("weather") or "clear"
        if time not in TIMES or weather not in WEATHERS:
            raise _bad(f"Cena {bi}: hora ou clima inválido.")
        lines = []
        for li, line in enumerate(b.get("lines") or [], start=1):
            where = f"Cena {bi}, fala {li}"
            speaker = line.get("speaker") or NARRATOR
            speaker = renamed.get(speaker, speaker)
            if speaker != NARRATOR and speaker not in keys:
                raise _bad(f"{where}: quem fala não está no elenco.")
            layout = line.get("layout") or "dialogue"
            if layout not in LINE_LAYOUTS:
                raise _bad(f"{where}: tipo de fala inválido.")
            text = _clean(line.get("text"), 300)
            if not text:
                raise _bad(f"{where}: escreva o texto da fala.")
            out: dict = {"speaker": speaker, "layout": layout, "text": text}
            show = [renamed.get(k, k) for k in line.get("show") or []]
            show = [k for k in dict.fromkeys(show) if k in keys][:2]
            if show:
                out["show"] = show
            emotions = {}
            for k, v in (line.get("emotions") or {}).items():
                k = renamed.get(k, k)
                if k in keys and v in EMOTION_KEYS and v != "neutral":
                    emotions[k] = v
            if emotions:
                out["emotions"] = emotions
            sfx = line.get("sfx") or []
            sfx = [sfx] if isinstance(sfx, str) else sfx
            if any(x not in STORY_SFX for x in sfx):
                raise _bad(f"{where}: efeito sonoro inválido.")
            if sfx:
                out["sfx"] = list(dict.fromkeys(sfx))
            on_screen = _clean(line.get("on_screen"), 40)
            if on_screen:
                out["on_screen"] = on_screen
            if layout == "phone_message":
                out["message"] = _clean(line.get("message"), 140) or text[:140]
                contact = _clean(line.get("contact"), 40)
                if contact:
                    out["contact"] = contact
                clock = _clean(line.get("clock"), 5)
                if clock:
                    if not _CLOCK.match(clock):
                        raise _bad(f"{where}: hora do celular no formato 21:30.")
                    out["clock"] = clock
            if layout == "prop_focus":
                prop = line.get("prop") or "phone"
                if prop not in PROPS:
                    raise _bad(f"{where}: objeto inválido.")
                out["prop"] = prop
            lines.append(out)
        if not lines:
            raise _bad(f"Cena {bi}: sem falas.")
        total_lines += len(lines)
        beat = {"id": f"c{bi}", "location": location, "lines": lines, "time": time, "weather": weather}
        if place:
            beat["place"] = place
        beats.append(beat)
    if not beats:
        raise _bad("A história precisa de pelo menos 1 cena.")
    if len(beats) > MAX_BEATS:
        raise _bad(f"No máximo {MAX_BEATS} cenas.")
    if total_lines > MAX_LINES:
        raise _bad(f"No máximo {MAX_LINES} falas.")
    return {
        "series": _clean(raw.get("series"), 60),
        "episode": episode,
        "cast": cast,
        "narrator_voice": narrator_voice,
        "places": places,
        "beats": beats,
    }


def story_seconds(story: dict) -> float:
    return round(sum(s["duration_seconds"] for s in build_story_scenes(story)), 1)


def validate_story(story: dict) -> list[str]:
    """Problemas que impedem a aprovação."""
    try:
        normalize_story(story)
    except AppError as exc:
        return [exc.message]
    limit = get_settings().animation_max_duration_seconds
    total = story_seconds(story)
    return [f"A história tem ~{total:.0f} s; o limite é {limit} s."] if total > limit else []


def story_warnings(story: dict, *, target_seconds: int) -> list[str]:
    out = []
    total = story_seconds(story)
    if abs(total - target_seconds) > max(10, target_seconds * 0.3):
        out.append(f"A história tem ~{total:.0f} s; a duração alvo é {target_seconds} s.")
    if not any(
        ln.get("speaker") != NARRATOR for b in story.get("beats") or [] for ln in b.get("lines") or []
    ):
        out.append("Ninguém fala além do narrador: escreva falas para os personagens.")
    return out


# --------------------------------------------------------------------------- geração
def template_story(title: str, premise: str | None) -> dict:
    """Sem IA: a premissa do usuário vira a narração da 1ª cena, para ele escrever as falas."""
    text = " ".join((premise or "").split()) or title
    parts = [p for p in _SENTENCES.split(text) if p.strip()][:8] or [title]
    return {
        "series": _clean(title, 60),
        "episode": {"number": 1, "title": _clean(title, 60), "next": "", "cta": "Comenta o que você faria!"},
        "cast": [dict(c) for c in DEFAULT_CAST],
        "narrator_voice": DEFAULT_NARRATOR,
        "beats": [
            {
                "id": "c1",
                "location": "city/home",
                "lines": [{"speaker": NARRATOR, "layout": "dialogue", "text": p[:300]} for p in parts],
            }
        ],
    }


def _schema() -> dict:
    line = {
        "type": "OBJECT",
        "properties": {
            "speaker": {"type": "STRING"},
            "layout": {"type": "STRING", "enum": list(LINE_LAYOUTS)},
            "text": {"type": "STRING"},
            "emotions": {
                "type": "ARRAY",
                "items": {
                    "type": "OBJECT",
                    "properties": {
                        "who": {"type": "STRING"},
                        "emotion": {"type": "STRING", "enum": list(EMOTION_KEYS)},
                    },
                    "required": ["who", "emotion"],
                },
            },
            "show": {"type": "ARRAY", "items": {"type": "STRING"}},
            "message": {"type": "STRING"},
            "contact": {"type": "STRING"},
            "clock": {"type": "STRING"},
            "prop": {"type": "STRING"},
            "sfx": {"type": "ARRAY", "items": {"type": "STRING", "enum": list(STORY_SFX)}},
        },
        "required": ["speaker", "layout", "text"],
    }
    return {
        "type": "OBJECT",
        "properties": {
            "series": {"type": "STRING"},
            "episode_title": {"type": "STRING"},
            "next": {"type": "STRING"},
            "cta": {"type": "STRING"},
            "cast": {
                "type": "ARRAY",
                "items": {
                    "type": "OBJECT",
                    "properties": {
                        "key": {"type": "STRING"},
                        "name": {"type": "STRING"},
                        "gender": {"type": "STRING", "enum": ["f", "m"]},
                        "description": {"type": "STRING"},
                        "look": LOOK_SCHEMA,
                    },
                    "required": ["key", "name", "gender", "description", "look"],
                },
            },
            "places": {
                "type": "ARRAY",
                "items": {
                    "type": "OBJECT",
                    "properties": {
                        "id": {"type": "STRING"},
                        "name": {"type": "STRING"},
                        "description": {"type": "STRING"},
                    },
                    "required": ["id", "name", "description"],
                },
            },
            "beats": {
                "type": "ARRAY",
                "items": {
                    "type": "OBJECT",
                    "properties": {
                        "place": {"type": "STRING"},
                        "time": {"type": "STRING", "enum": list(TIMES)},
                        "weather": {"type": "STRING", "enum": list(WEATHERS)},
                        "location": {"type": "STRING", "enum": sorted(world_keys())},
                        "lines": {"type": "ARRAY", "items": line},
                    },
                    "required": ["place", "time", "weather", "location", "lines"],
                },
            },
        },
        "required": ["series", "episode_title", "cast", "places", "beats"],
    }


VOICE_BY_GENDER = {"f": ["edge-francisca", "edge-thalita"], "m": ["edge-antonio", "edge-antonio-grave"]}
NARRATOR_NAMES = {"narrador", "narradora", "narrator", "narracao", "voz", "locutor", "locutora"}


def _is_narrator(c: dict) -> bool:
    """A IA às vezes põe o narrador no elenco: ele não é personagem (não aparece em cena)."""
    return (
        any(_fold_text(str(c.get(k) or "")) in NARRATOR_NAMES for k in ("key", "name"))
        or str(c.get("key") or "") == NARRATOR
    )


def cast_look(name: str, gender: str, description: str, look: object = None) -> str:
    """Chave ``look:`` do personagem: a aparência dada (IA/editor) ou uma montada pela descrição."""
    if isinstance(look, dict) and look:
        age = looks.explicit_age(description) or look.get("age")
        return looks.encode({**look, "gender": gender, "age": age})
    return looks.encode(looks.look_from_text(name, description, gender))


def _from_gemini(data: dict, episode_number: int, keep: dict | None = None) -> dict:
    """Resposta da IA → formato da história (vozes escolhidas aqui, pelo gênero, sem repetir).

    ``keep``: história atual (ao ampliar). Quem já estava no elenco mantém desenho, voz e a voz do narrador;
    série e episódio também ficam.
    """
    old_cast = {c["key"]: c for c in (keep or {}).get("cast") or []}
    used = {c["voice"] for c in old_cast.values()} | ({keep["narrator_voice"]} if keep else set())
    free = {g: [v for v in vs if v not in used] for g, vs in VOICE_BY_GENDER.items()}
    cast = []
    raw_cast = [c for c in data.get("cast") or [] if isinstance(c, dict)]
    narrator_keys = {str(c.get("key")) for c in raw_cast if _is_narrator(c) and c.get("key") not in old_cast}
    for c in [c for c in raw_cast if str(c.get("key")) not in narrator_keys][:MAX_CAST]:
        if c.get("key") in old_cast:
            cast.append(dict(old_cast[c["key"]]))
            continue
        gender = c.get("gender") if c.get("gender") in free else "f"
        pool = free[gender] or list(VOICE_BY_GENDER[gender])
        voice = pool.pop(0)
        description = _clean(c.get("description"), 200)
        character = cast_look(str(c.get("name") or c.get("key") or ""), gender, description, c.get("look"))
        entry = {"key": c.get("key"), "name": c.get("name"), "character": character, "voice": voice}
        if description:
            entry["description"] = description
        cast.append(entry)
    for key, c in old_cast.items():  # a IA não pode tirar ninguém do elenco que o usuário montou
        if key not in {x["key"] for x in cast} and len(cast) < MAX_CAST:
            cast.append(dict(c))
    # o narrador fica com a voz feminina que sobrou (ou a masculina grave)
    narrator = keep["narrator_voice"] if keep else (free["f"] or free["m"] or [DEFAULT_NARRATOR])[0]
    beats = []
    for b in (data.get("beats") or [])[:MAX_BEATS]:
        lines = []
        for ln in b.get("lines") or []:
            line = {k: v for k, v in ln.items() if k != "emotions" and v not in (None, "", [])}
            if line.get("speaker") in narrator_keys:
                line["speaker"] = NARRATOR
            if line.get("show"):
                line["show"] = [k for k in line["show"] if k not in narrator_keys]
            emotions = ln.get("emotions") or []
            if isinstance(emotions, dict):  # a IA às vezes devolve no formato da história ({quem: expressão})
                emotions = [{"who": k, "emotion": v} for k, v in emotions.items()]
            line["emotions"] = {e.get("who"): e.get("emotion") for e in emotions if isinstance(e, dict)}
            if line.get("layout") == "phone_message" and not line.get("message"):
                line["layout"], line["prop"] = "prop_focus", "phone"  # sem mensagem: o celular em destaque
            if line.get("layout") in ("phone_message", "prop_focus"):
                line["speaker"] = NARRATOR  # quem lê a cena do celular/objeto é sempre o narrador
            if line.get("prop") and line["prop"] not in PROPS:
                line["prop"] = "phone"
            if line.get("clock") and not _CLOCK.match(str(line["clock"])):
                line.pop("clock")
            lines.append(line)
        beats.append(
            {
                "place": b.get("place") or None,
                "time": b.get("time") or "day",
                "weather": b.get("weather") or "clear",
                "location": b.get("location"),
                "lines": lines,
            }
        )
    places = [
        {"id": pl.get("id"), "name": pl.get("name"), "description": pl.get("description")}
        for pl in (data.get("places") or [])[:MAX_PLACES]
        if pl.get("name") and pl.get("description")
    ]
    if keep:  # lugares que já existiam ficam como estavam (descrição e desenho); os novos entram depois
        old_places = {pl["id"]: pl for pl in keep.get("places") or []}
        merged = [dict(pl) for pl in old_places.values()]
        merged += [pl for pl in places if pl["id"] not in old_places]
        places = merged[:MAX_PLACES]
    ids = {pl["id"] for pl in places}
    for b in beats:
        if b["place"] not in ids:
            b["place"] = None
    if keep:
        return {
            "series": keep.get("series") or data.get("series"),
            "episode": keep.get("episode"),
            "cast": cast,
            "narrator_voice": narrator,
            "places": places,
            "beats": beats,
        }
    return {
        "series": data.get("series"),
        "episode": {
            "number": episode_number,
            "title": data.get("episode_title"),
            "next": data.get("next") or "",
            "cta": data.get("cta") or "",
        },
        "cast": cast,
        "narrator_voice": narrator,
        "places": places,
        "beats": beats,
    }


def _catalog_text() -> str:
    places = ", ".join(
        f"{k} ({LOCATION_LABELS.get(k, k)})" for k in sorted(world_keys()) if k.startswith("city/")
    )
    props = ", ".join(k for k, v in PROPS.items() if not v.get("world"))
    return (
        "PERSONAGENS: o narrador NÃO é personagem e NUNCA entra em cast. Para cada personagem, description "
        "diz idade, jeito e aparência em 1 frase, e look monta o desenho de acordo com a história: age (child "
        "até 12 anos, teen 13–17, adult, elder 60+), skin (0 mais clara a 4 mais escura), face, eyes, hair e "
        "hair_color, top e top_color, bottom e bottom_color, shoes_color e até 4 extras (profissão, óculos, "
        "barba etc.). Faça os personagens bem DIFERENTES entre si (cabelo, cores de roupa, pele).\n"
        f"Cenários prontos (campo location, só reserva enquanto o desenho do lugar não fica pronto): {places}.\n"
        f"Objetos (campo prop): {props}.\n"
    )


_RULES = (
    "REGRAS: história ORIGINAL; nada de pessoas reais, celebridades, marcas ou personagens de outras obras; sem violência "
    "explícita nem conteúdo sexual; no máximo 3 personagens; frases curtas e naturais (até 20 palavras), "
    'como gente de verdade fala; a maior parte é diálogo, o narrador (speaker "narrator") só situa e liga '
    "as cenas; comece com um gancho forte e termine com uma revelação ou pergunta que deixe o público "
    "querendo o próximo episódio.\n"
    'Formato: cada beat é uma cena num lugar; speaker é a key de um personagem ou "narrator"; layout '
    '"dialogue" na maioria das falas; "phone_message" quando alguém recebe uma mensagem (message = texto '
    'da mensagem, contact = quem mandou, clock = hora HH:MM) e "prop_focus" para mostrar um objeto '
    'importante (prop); nessas duas o speaker é sempre "narrator" e o text é a narração do momento; '
    "show lista as keys de quem está fisicamente na cena naquela fala (quem não está no lugar NÃO entra; "
    "personagem sozinho = só ele); emotions diz a expressão de cada personagem na fala; sfx só em momentos de tensão (heartbeat, stinger, "
    'buzz, thunder; thunder só em noite de chuva). "next" é a chamada do próximo episódio e "cta" pede '
    "um comentário (os dois com no máximo 45 caracteres).\n"
    "LUGARES: liste em places TODOS os lugares por onde a história passa (id curto como l1, l2; name curto); "
    "description é a descrição visual do lugar para um ilustrador desenhar o FUNDO da cena: o que tem no "
    "lugar (móveis, objetos, plantas, construções), cores, época e clima de estilo, SEM pessoas nem animais, "
    "em 2 a 4 frases; cada beat aponta para o lugar onde acontece (place) e diz a hora (time: day, sunset, "
    "night) e o clima (weather: clear, rain) daquela cena; voltar ao mesmo lugar = mesmo id (o desenho se "
    "repete); location é o cenário pronto mais parecido, usado só como reserva.\n"
)

_LOOK_OPTS = looks.options()
LOOK_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "age": {"type": "STRING", "enum": _LOOK_OPTS["age"]},
        "skin": {"type": "INTEGER"},
        "face": {"type": "STRING", "enum": _LOOK_OPTS["face"]},
        "eyes": {"type": "STRING", "enum": _LOOK_OPTS["eyes"]},
        "hair": {"type": "STRING", "enum": _LOOK_OPTS["hair"]},
        "hair_color": {"type": "STRING", "enum": _LOOK_OPTS["hair_color"]},
        "top": {"type": "STRING", "enum": _LOOK_OPTS["top"]},
        "top_color": {"type": "STRING", "enum": _LOOK_OPTS["color"]},
        "bottom": {"type": "STRING", "enum": _LOOK_OPTS["bottom"]},
        "bottom_color": {"type": "STRING", "enum": _LOOK_OPTS["color"]},
        "shoes_color": {"type": "STRING", "enum": _LOOK_OPTS["color"]},
        "extras": {"type": "ARRAY", "items": {"type": "STRING", "enum": _LOOK_OPTS["extras"]}},
    },
    "required": ["age", "skin", "hair", "hair_color", "top", "top_color", "bottom", "bottom_color"],
}

_ANALYSIS_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "summary": {"type": "STRING"},
        "genre": {"type": "STRING"},
        "mood": {"type": "STRING"},
        "setting": {"type": "STRING"},
        "characters": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "name": {"type": "STRING"},
                    "gender": {"type": "STRING", "enum": ["f", "m"]},
                    "role": {"type": "STRING"},
                    "description": {"type": "STRING"},
                },
                "required": ["name", "gender", "role", "description"],
            },
        },
        "conflict": {"type": "STRING"},
        "missing": {"type": "ARRAY", "items": {"type": "STRING"}},
        "ideas": {"type": "ARRAY", "items": {"type": "STRING"}},
        "scene_plan": {"type": "ARRAY", "items": {"type": "STRING"}},
    },
    "required": ["summary", "characters", "conflict", "missing", "ideas", "scene_plan"],
}


def _ask(
    prompt: str, schema: dict, temperature: float, transport: httpx.BaseTransport | None
) -> tuple[dict, str]:
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": temperature,
            "responseMimeType": "application/json",
            "responseSchema": schema,
        },
    }
    text, model = generate_text(body, transport)
    return json.loads(text), model


def _clean_analysis(data: dict) -> dict:
    def lst(key: str, n: int, size: int = 200) -> list[str]:
        return [_clean(x, size) for x in (data.get(key) or [])[:n] if _clean(x, size)]

    return {
        "summary": _clean(data.get("summary"), 800),
        "genre": _clean(data.get("genre"), 60),
        "mood": _clean(data.get("mood"), 60),
        "setting": _clean(data.get("setting"), 200),
        "characters": [
            {
                "name": _clean(c.get("name"), 30),
                "gender": c.get("gender") if c.get("gender") in ("f", "m") else "f",
                "role": _clean(c.get("role"), 60),
                "description": _clean(c.get("description"), 200),
            }
            for c in (data.get("characters") or [])[:MAX_CAST]
            if _clean(c.get("name"), 30)
        ],
        "conflict": _clean(data.get("conflict"), 300),
        "missing": lst("missing", 6),
        "ideas": lst("ideas", 6),
        "scene_plan": lst("scene_plan", MAX_BEATS),
    }


def analyze_premise(
    *,
    title: str,
    premise: str | None,
    tone: str,
    target_seconds: int,
    transport: httpx.BaseTransport | None = None,
) -> tuple[dict, str]:
    """1ª passada: entender o texto (resumo, personagens, conflito, o que falta) e planejar as cenas."""
    beats = max(4, min(MAX_BEATS, round(target_seconds / 12)))
    prompt = (
        "Você é roteirista de séries curtas animadas (TikTok/Reels) em português do Brasil. Leia o material do "
        "usuário e ANALISE antes de escrever: resuma a história, liste os personagens (no máximo 3, com gênero "
        "f/m, papel e jeito), o conflito central, o que está faltando para a história prender (motivação, "
        "contexto, tensão, reviravolta, gancho final) e ideias para complementar SEM contradizer o que o "
        f"usuário escreveu. Depois planeje {beats} cenas (scene_plan: uma frase por cena, em ordem, dizendo "
        "onde acontece e o que muda), para um episódio de cerca de "
        f"{target_seconds} s. Tom: {TONES.get(tone, tone)}. Nada de pessoas reais ou marcas: se o texto citar, "
        "troque por personagens fictícios.\n"
        f"Título/tema: {title}\n" + (f"Material do usuário:\n{premise[:4000]}\n" if premise else "")
    )
    data, model = _ask(prompt, _ANALYSIS_SCHEMA, 0.7, transport)
    return _clean_analysis(data), model


def _analysis_text(analysis: dict | None) -> str:
    if not analysis:
        return ""
    chars = "; ".join(
        f"{c['name']} ({c['gender']}, {c['role']}): {c['description']}" for c in analysis["characters"]
    )
    return (
        "ANÁLISE DA HISTÓRIA (siga):\n"
        f"Resumo: {analysis['summary']}\nClima: {analysis.get('mood') or '-'}; onde: {analysis.get('setting') or '-'}\n"
        f"Personagens: {chars}\nConflito: {analysis['conflict']}\n"
        f"O que faltava (complete): {'; '.join(analysis['missing'])}\n"
        f"Ideias para complementar: {'; '.join(analysis['ideas'])}\n"
        "Plano de cenas:\n"
        + "\n".join(f"{i}. {x}" for i, x in enumerate(analysis["scene_plan"], start=1))
        + "\n"
    )


def gemini_story(
    *,
    title: str,
    premise: str | None,
    tone: str,
    target_seconds: int,
    episode_number: int = 1,
    analysis: dict | None = None,
    transport: httpx.BaseTransport | None = None,
) -> tuple[dict, str]:
    """2ª passada: o episódio escrito pela IA a partir da análise. Devolve (história validada, modelo)."""
    words = int(target_seconds * WORDS_PER_SECOND * 0.8)
    beats = max(4, min(MAX_BEATS, round(target_seconds / 12)))
    prompt = (
        "Escreva o episódio de uma série curta de ficção, em português do Brasil, para um vídeo vertical "
        "animado em 2D (TikTok/Reels) com diálogo entre personagens.\n"
        f"Duração: cerca de {target_seconds} s: {beats} cenas (beats) e cerca de {words} palavras somando todas "
        "as falas. Desenvolva: mostre a motivação dos personagens, crie tensão crescente, inclua uma reviravolta.\n"
        f"Tom: {TONES.get(tone, tone)}, com emoção.\n"
        + _RULES
        + _catalog_text()
        + _analysis_text(analysis)
        + f"Título/tema: {title}\n"
        + (f"Material do usuário (respeite os fatos dele):\n{premise[:4000]}\n" if premise else "")
    )
    data, model = _ask(prompt, _schema(), 0.9, transport)
    return normalize_story(_from_gemini(data, episode_number)), model


def gemini_look(
    *,
    name: str,
    description: str,
    gender: str,
    avoid: list[str] | None = None,
    transport: httpx.BaseTransport | None = None,
) -> str:
    """“Redesenhar”: nova aparência para um personagem pela descrição (evita repetir as dos outros)."""
    others = "; ".join(json.dumps(looks.describe(looks.decode(k)), ensure_ascii=False) for k in avoid or [])
    prompt = (
        "Monte a aparência de um personagem de desenho animado 2D a partir da descrição. Escolha valores "
        "coerentes com a idade e o jeito dele, com cores bonitas e variadas.\n"
        f"Personagem: {name} ({'mulher/menina' if gender == 'f' else 'homem/menino'}). {description}\n"
        + (f"Faça diferente destes (cabelo, roupa e cores): {others}\n" if others else "")
    )
    data, _ = _ask(prompt, LOOK_SCHEMA, 1.0, transport)
    return looks.encode({**data, "gender": gender, "age": looks.explicit_age(description) or data.get("age")})


def _fold_text(text: str) -> str:
    base = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", "", base).strip()


def kept_ratio(old: dict, new: dict) -> float:
    """Quanto das falas antigas continua na nova versão (texto quase igual)."""
    before = [_fold_text(ln["text"]) for b in old.get("beats") or [] for ln in b.get("lines") or []]
    after = " | ".join(_fold_text(ln["text"]) for b in new.get("beats") or [] for ln in b.get("lines") or [])
    if not before:
        return 1.0
    return sum(1 for t in before if t and t in after) / len(before)


def _story_for_prompt(story: dict) -> str:
    out = {
        "cast": [{"key": c["key"], "name": c["name"], "character": c["character"]} for c in story["cast"]],
        "places": [
            {"id": pl["id"], "name": pl["name"], "description": pl["description"]}
            for pl in story.get("places") or []
        ],
        "beats": [
            {
                "place": b.get("place"),
                "time": b.get("time", "day"),
                "weather": b.get("weather", "clear"),
                "location": b["location"],
                "lines": [{k: v for k, v in ln.items()} for ln in b["lines"]],
            }
            for b in story["beats"]
        ],
    }
    return json.dumps(out, ensure_ascii=False)


def expand_story(
    story: dict,
    *,
    target_seconds: int,
    tone: str,
    analysis: dict | None = None,
    transport: httpx.BaseTransport | None = None,
) -> tuple[dict, str]:
    """Amplia e melhora a história atual, mantendo as falas que já existem (as do usuário)."""
    words = int(target_seconds * WORDS_PER_SECOND * 0.8)
    now = story_seconds(story)
    beats = max(len(story["beats"]) + 1, min(MAX_BEATS, round(target_seconds / 12)))
    prompt = (
        "Melhore e AMPLIE a história abaixo (série curta animada, português do Brasil). Ela tem cerca de "
        f"{now:.0f} s e precisa chegar a cerca de {target_seconds} s ({words} palavras somando as falas, "
        f"{beats} cenas).\n"
        "COMO: mantenha TODAS as falas existentes, na mesma ordem e com o mesmo texto (pode só corrigir "
        "erros de digitação); acrescente cenas e falas antes, entre e depois delas: contexto e motivação, "
        "reações, cenas de ligação, tensão crescente, uma reviravolta e um gancho final mais forte; use lugares "
        "variados quando fizer sentido; mantenha os personagens (mesmas keys) e só crie um novo se precisar "
        f"(no máximo {MAX_CAST} no total). Tom: {TONES.get(tone, tone)}.\n"
        + _RULES
        + _catalog_text()
        + _analysis_text(analysis)
        + f"História atual (JSON):\n{_story_for_prompt(story)[:12000]}\n"
    )
    data, model = _ask(prompt, _schema(), 0.8, transport)
    return restore_lines(story, normalize_story(_from_gemini(data, 0, keep=story))), model


def restore_lines(old: dict, new: dict) -> dict:
    """As falas que já existiam voltam exatamente como eram (mensagem, hora, expressões, sons...).

    A IA só acrescenta: se ela reescrever ou perder um detalhe de uma fala antiga, vale a versão antiga.
    """
    pending = [(_fold_text(ln["text"]), ln) for b in old.get("beats") or [] for ln in b.get("lines") or []]
    for beat in new["beats"]:
        for i, line in enumerate(beat["lines"]):
            folded = _fold_text(line["text"])
            hit = next((k for k, (t, _) in enumerate(pending) if t == folded), None)
            if hit is not None:
                beat["lines"][i] = json.loads(json.dumps(pending.pop(hit)[1]))
    return normalize_story(new)


def write_story(
    *,
    title: str,
    premise: str | None,
    tone: str,
    target_seconds: int,
    episode_number: int = 1,
    transport: httpx.BaseTransport | None = None,
) -> tuple[dict, dict | None, list[str]]:
    """Analisar → escrever → ampliar (se ficou curta). Devolve (história, análise, notas).

    Só a escrita é obrigatória: se a análise ou a ampliação falharem, segue com o que tiver.
    """
    notes: list[str] = []
    analysis = None
    try:
        analysis, _ = analyze_premise(
            title=title, premise=premise, tone=tone, target_seconds=target_seconds, transport=transport
        )
    except Exception as exc:  # noqa: BLE001 - a análise é um bônus
        logger.warning("Análise da história falhou: %s", type(exc).__name__)
        notes.append("A análise da IA não respondeu; a história foi escrita direto.")
    story, model = gemini_story(
        title=title,
        premise=premise,
        tone=tone,
        target_seconds=target_seconds,
        episode_number=episode_number,
        analysis=analysis,
        transport=transport,
    )
    if _too_short(story, target_seconds):  # resposta truncada/preguiçosa: tenta escrever de novo uma vez
        try:
            again, again_model = gemini_story(
                title=title,
                premise=premise,
                tone=tone,
                target_seconds=target_seconds,
                episode_number=episode_number,
                analysis=analysis,
                transport=transport,
            )
            if story_seconds(again) > story_seconds(story):
                story, model = again, again_model
        except Exception as exc:  # noqa: BLE001
            logger.warning("Nova escrita da história falhou: %s", type(exc).__name__)
    notes.insert(0, f"História analisada e escrita com IA ({model}). Revise as falas antes de aprovar.")
    if story_seconds(story) < target_seconds * 0.85:
        try:
            longer, _ = expand_story(
                story, target_seconds=target_seconds, tone=tone, analysis=analysis, transport=transport
            )
            if story_seconds(longer) > story_seconds(story) and kept_ratio(story, longer) >= 0.7:
                story = longer
                notes.append("A IA ampliou a história para chegar perto da duração alvo.")
        except Exception as exc:  # noqa: BLE001
            logger.warning("Ampliação da história falhou: %s", type(exc).__name__)
    if _too_short(story, target_seconds):
        notes.append(
            f"A história ficou curta ({story_seconds(story):.0f} s de {target_seconds} s): a IA respondeu "
            'pela metade. Use "Melhorar com IA" ou gere de novo.'
        )
    return story, analysis, notes


def _too_short(story: dict, target_seconds: int) -> bool:
    return len(story.get("beats") or []) < 3 or story_seconds(story) < target_seconds * 0.5


def next_episode_premise(story: dict) -> str:
    """Resumo do episódio anterior para pedir a continuação."""
    names = {c["key"]: c["name"] for c in story.get("cast") or []}
    lines = [
        f"{names.get(ln['speaker'], 'Narrador')}: {ln['text']}"
        for b in story.get("beats") or []
        for ln in b.get("lines") or []
    ]
    ep = story.get("episode") or {}
    return (
        "Continue a série a partir do episódio anterior, com os mesmos personagens. "
        f"Chamada prometida: {ep.get('next') or 'continuação'}.\nEpisódio anterior:\n"
        + "\n".join(lines)[-2500:]
    )
