"""Hashtags dos posts: poucas e certeiras (assunto + formato + emoção), sem #fyp e parecidas.

O TikTok mostra o vídeo a quem se interessa pelo assunto; as genéricas não dizem nada sobre ele e ocupam
vaga (há relatos de limite de 5 por post). Os grupos abaixo foram escolhidos pelas visualizações públicas
de cada hashtag no TikTok em 31/12/2026.
"""

from __future__ import annotations

import json
import logging
import re

from app.core.config import get_settings
from app.models.animations import AnimationProject
from app.providers.gemini_client import GeminiError, generate_text

logger = logging.getLogger(__name__)

MAX_TAGS = 5
FORMATS = ("#historiaanimada", "#desenhoanimado", "#animacao", "#animacao3d")
EMOTIONS = ("#humorbr", "#plottwist", "#misterio", "#suspense", "#fantasia", "#curiosidades")
GENERIC = {"fyp", "fy", "foryou", "foryoupage", "paravoce", "parati", "viral", "viralizar", "tiktok"}
_BY_MOOD = {"misterio": "#misterio", "tensao": "#suspense", "travesso": "#humorbr", "aventura": "#fantasia"}
AI_TIMEOUT = 8.0


def _plain(tag: object) -> str:
    from app.services.news.text import fold  # noqa: PLC0415

    return re.sub(r"[^a-z0-9]", "", fold(str(tag or "")))


def mix(own: list[str], defaults: list[str]) -> list[str]:
    """Junta as do vídeo com as fixas do usuário, sem repetir e sem passar de ``MAX_TAGS``."""
    fixed = [f"#{t}" for t in dict.fromkeys(_plain(x) for x in defaults) if t][:MAX_TAGS]
    room = MAX_TAGS - len(fixed)
    mine = [f"#{t}" for t in dict.fromkeys(_plain(x) for x in own) if t and t not in GENERIC]
    return [t for t in mine if t not in fixed][:room] + fixed


def _facts(p: AnimationProject) -> dict:
    """O que se sabe da história, em qualquer estilo do Studio."""
    data = p.script_json or {}
    brick = data.get("brick") or data.get("novela") or {}
    scenes = brick.get("scenes") or [{}]
    story = data.get("story") or {}
    text = brick.get("premise") or story.get("premise") or story.get("logline") or p.brief_text or ""
    return {
        "title": p.title or "",
        "about": " ".join(str(text).split())[:600],
        "moods": [m for m in (brick.get("mood") or scenes[0].get("mood"), brick.get("mood_end")) if m],
    }


def local_tags(p: AnimationProject, words: list[str]) -> list[str]:
    """Sem IA: 2 palavras do título, o formato e a emoção da história."""
    moods = [_BY_MOOD[m] for m in _facts(p)["moods"] if m in _BY_MOOD]
    rest = [t for t in ("#animacao", "#fantasia") if t not in moods]
    return [*(f"#{w}" for w in words[:2]), FORMATS[0], *moods, *rest]


def ai_tags(p: AnimationProject, caption: str = "") -> list[str]:
    """Hashtags escolhidas pela IA para esta história; lista vazia quando ela não está disponível."""
    s = get_settings()
    if s.script_provider != "gemini" or not s.gemini_api_key.get_secret_value():
        return []
    facts = _facts(p)
    prompt = (
        "Escolha hashtags do TikTok, em português do Brasil, para uma animação curta.\n"
        "subject: as 2 hashtags do assunto do vídeo que mais gente pesquisa. Use palavras comuns, que "
        "muita gente pesquisa (ex.: vulcao, padaria, fundodomar), nunca expressões inventadas, nomes de "
        "personagens ou o título inteiro. Só o que aparece mesmo no vídeo, sem "
        "entregar o final da história.\n"
        f"format: a que melhor descreve o formato, entre {', '.join(FORMATS)}.\n"
        f"emotions: as 2 que melhor descrevem o que a pessoa sente, entre {', '.join(EMOTIONS)}.\n"
        "Tudo minúsculo, sem acentos e sem espaços.\n\n"
        f"Título: {facts['title']}\nHistória: {facts['about']}\nLegenda: {caption[:300]}"
    )
    text = {"type": "STRING"}
    several = {"type": "ARRAY", "items": text}
    schema = {
        "type": "OBJECT",
        "properties": {"subject": several, "format": text, "emotions": several},
        "required": ["subject", "format", "emotions"],
    }
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.3,
            "responseMimeType": "application/json",
            "responseSchema": schema,
        },
    }
    try:
        data = json.loads(generate_text(body, timeout=AI_TIMEOUT)[0])
        subject = [t for x in data["subject"] if 3 <= len(t := _plain(x)) <= 20][:2]
        fmt = f"#{_plain(data['format'])}"
        emotions = [t for x in data["emotions"] if (t := f"#{_plain(x)}") in EMOTIONS][:2]
    except (GeminiError, ValueError, KeyError, TypeError) as exc:
        logger.warning("Hashtags sem IA (%s)", type(exc).__name__)
        return []
    if not subject:
        return []
    return [
        *(f"#{t}" for t in subject),
        fmt if fmt in FORMATS else FORMATS[0],
        *(emotions or EMOTIONS[:2]),
    ]
