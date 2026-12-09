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
        if c.get("character") not in CHARACTERS:
            raise _bad(f"{name}: desenho de personagem inválido.")
        if c.get("voice") not in tts.VOICES:
            raise _bad(f"{name}: voz inválida.")
        old = str(c.get("key") or "")
        key = old if re.fullmatch(r"[a-z0-9]{1,16}", old) and old not in taken and old != NARRATOR else ""
        key = key or _slug(name, taken)
        taken.add(key)
        renamed[old or key] = key
        cast.append({"key": key, "name": name, "character": c["character"], "voice": c["voice"]})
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
            "title": _clean(ep.get("title"), 60),
            "next": _clean(ep.get("next"), 60),
            "cta": _clean(ep.get("cta"), 60),
        }
        if not (episode["number"] or episode["title"]):
            episode = None

    beats: list[dict] = []
    total_lines = 0
    for bi, b in enumerate(raw.get("beats") or [], start=1):
        location = b.get("location")
        if location not in locations:
            raise _bad(f"Cena {bi}: lugar inválido.")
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
        beats.append({"id": f"c{bi}", "location": location, "lines": lines})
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
                        "character": {"type": "STRING"},
                        "gender": {"type": "STRING", "enum": ["f", "m"]},
                    },
                    "required": ["key", "name", "character", "gender"],
                },
            },
            "beats": {
                "type": "ARRAY",
                "items": {
                    "type": "OBJECT",
                    "properties": {
                        "location": {"type": "STRING", "enum": sorted(world_keys())},
                        "lines": {"type": "ARRAY", "items": line},
                    },
                    "required": ["location", "lines"],
                },
            },
        },
        "required": ["series", "episode_title", "cast", "beats"],
    }


VOICE_BY_GENDER = {"f": ["edge-francisca", "edge-thalita"], "m": ["edge-antonio", "edge-antonio-grave"]}


def _from_gemini(data: dict, episode_number: int) -> dict:
    """Resposta da IA → formato da história (vozes escolhidas aqui, pelo gênero, sem repetir)."""
    free = {g: list(v) for g, v in VOICE_BY_GENDER.items()}
    cast = []
    for c in (data.get("cast") or [])[:MAX_CAST]:
        gender = c.get("gender") if c.get("gender") in free else "f"
        pool = free[gender] or list(VOICE_BY_GENDER[gender])
        voice = pool.pop(0)
        character = (
            c.get("character") if c.get("character") in CHARACTERS else ("woman" if gender == "f" else "man")
        )
        cast.append({"key": c.get("key"), "name": c.get("name"), "character": character, "voice": voice})
    # o narrador fica com a voz feminina que sobrou (ou a masculina grave)
    narrator = (free["f"] or free["m"] or [DEFAULT_NARRATOR])[0]
    beats = []
    for b in (data.get("beats") or [])[:MAX_BEATS]:
        lines = []
        for ln in b.get("lines") or []:
            line = {k: v for k, v in ln.items() if k != "emotions" and v not in (None, "", [])}
            line["emotions"] = {e.get("who"): e.get("emotion") for e in ln.get("emotions") or []}
            if line.get("layout") in ("phone_message", "prop_focus"):
                line["speaker"] = NARRATOR  # quem lê a cena do celular/objeto é sempre o narrador
            if line.get("prop") and line["prop"] not in PROPS:
                line["prop"] = "phone"
            if line.get("clock") and not _CLOCK.match(str(line["clock"])):
                line.pop("clock")
            lines.append(line)
        beats.append({"location": b.get("location"), "lines": lines})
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
        "beats": beats,
    }


def gemini_story(
    *,
    title: str,
    premise: str | None,
    tone: str,
    target_seconds: int,
    episode_number: int = 1,
    transport: httpx.BaseTransport | None = None,
) -> tuple[dict, str]:
    """Episódio escrito pela IA (ficção original). Devolve (história validada, modelo)."""
    words = int(target_seconds * WORDS_PER_SECOND * 0.85)
    chars = ", ".join(f"{k} ({v['label']})" for k, v in CHARACTERS.items() if not v.get("world"))
    places = ", ".join(
        f"{k} ({LOCATION_LABELS.get(k, k)})" for k in sorted(world_keys()) if k.startswith("city/")
    )
    props = ", ".join(k for k, v in PROPS.items() if not v.get("world"))
    prompt = (
        "Escreva o episódio de uma série curta de ficção, em português do Brasil, para um vídeo vertical "
        "animado em 2D (TikTok/Reels) com diálogo entre personagens.\n"
        f"Duração: cerca de {target_seconds} s, com {words} palavras somando todas as falas "
        "(frases curtas e naturais, de no máximo 20 palavras cada).\n"
        f"Tom: {TONES.get(tone, tone)}, com suspense e emoção.\n"
        "REGRAS: história ORIGINAL; nada de pessoas reais, celebridades, marcas ou personagens de outras obras; "
        "sem violência explícita nem conteúdo sexual; 2 personagens principais (no máximo 3); o narrador "
        '(speaker "narrator") situa a cena em poucas frases; a maior parte deve ser diálogo; comece com um '
        "gancho forte e termine com uma revelação ou pergunta que deixe o público querendo o próximo episódio; "
        '"next" é a chamada do próximo episódio (ex.: "Parte 2: o que o Léo escondia") e "cta" pede '
        "um comentário.\n"
        "Formato: 3 a 6 cenas (beats), cada uma num lugar; em cada fala, speaker é a key de um personagem ou "
        '"narrator"; layout "dialogue" na maioria das falas; use "phone_message" quando alguém recebe uma '
        'mensagem (message = texto da mensagem, contact = quem mandou, clock = hora HH:MM) e "prop_focus" '
        'para mostrar um objeto importante (prop); nessas duas o speaker é sempre "narrator" e o text é '
        "a narração do momento; emotions diz a expressão dos personagens na fala; sfx só em "
        "momentos de tensão (heartbeat, stinger, buzz, thunder; thunder só em noite de chuva).\n"
        f"Personagens disponíveis (campo character): {chars}.\n"
        f"Lugares (campo location): {places}.\n"
        f"Objetos (campo prop): {props}.\n"
        f"Título/tema: {title}\n" + (f"Premissa do usuário:\n{premise[:3000]}\n" if premise else "")
    )
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.9,
            "responseMimeType": "application/json",
            "responseSchema": _schema(),
        },
    }
    text, model = generate_text(body, transport)
    story = normalize_story(_from_gemini(json.loads(text), episode_number))
    return story, model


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
