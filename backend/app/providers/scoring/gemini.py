"""Reclassificação semântica opcional com a API do Gemini (spec §7 Etapa 7 e §10.3).

* Só roda com ``SCORING_PROVIDER=gemini`` e ``GEMINI_API_KEY`` preenchida (chave só no backend).
* Envia apenas o texto dos melhores candidatos (não o vídeo). Na camada gratuita da API, o
  Google pode usar os dados para melhorar seus produtos — por isso é desligado por padrão.
* A saída é validada por schema; os limites de tempo continuam vindo da transcrição real.
* Qualquer falha (sem chave, cota, rede, JSON inválido) devolve a classificação heurística.
"""

from __future__ import annotations

import json
import logging

import httpx
from pydantic import BaseModel, Field, ValidationError

from app.core.config import get_settings
from app.providers.gemini_client import GeminiError, generate_text
from app.services.selection import lexicon as lx
from app.services.selection.engine import Scored, diverse_top

logger = logging.getLogger(__name__)

MAX_CANDIDATES = 12
LLM_WEIGHT = 0.6


class LlmScore(BaseModel):
    index: int
    hook: int = Field(ge=0, le=10)
    standalone_context: int = Field(ge=0, le=10)
    completeness: int = Field(ge=0, le=10)
    specificity: int = Field(ge=0, le=10)
    emotional_or_reaction_value: int = Field(ge=0, le=10)
    novelty: int = Field(ge=0, le=10)
    reason: str = Field(max_length=400)
    suggested_title: str = Field(max_length=120)
    # P-2C: legenda e hashtags do post (opcionais: respostas antigas/incompletas continuam válidas)
    caption: str = Field(default="", max_length=400)
    hashtags: list[str] = Field(default_factory=list, max_length=10)
    cover_text: str = Field(default="", max_length=80)  # C-2: texto curto da capa


class LlmResponse(BaseModel):
    clips: list[LlmScore]


_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "clips": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "index": {"type": "INTEGER"},
                    "hook": {"type": "INTEGER"},
                    "standalone_context": {"type": "INTEGER"},
                    "completeness": {"type": "INTEGER"},
                    "specificity": {"type": "INTEGER"},
                    "emotional_or_reaction_value": {"type": "INTEGER"},
                    "novelty": {"type": "INTEGER"},
                    "reason": {"type": "STRING"},
                    "suggested_title": {"type": "STRING"},
                    "caption": {"type": "STRING"},
                    "hashtags": {"type": "ARRAY", "items": {"type": "STRING"}},
                    "cover_text": {"type": "STRING"},
                },
                "required": [
                    "index",
                    "hook",
                    "standalone_context",
                    "completeness",
                    "specificity",
                    "emotional_or_reaction_value",
                    "novelty",
                    "reason",
                    "suggested_title",
                ],
            },
        }
    },
    "required": ["clips"],
}


def _prompt(cands: list[Scored], intent: str) -> str:
    blocks = "\n\n".join(
        f"[{i}] ({c.candidate.duration:.0f}s)\n{c.candidate.text}" for i, c in enumerate(cands)
    )
    return (
        "Você avalia trechos de vídeo para cortes curtos (TikTok/Reels/Shorts). "
        f"Intenção do usuário: {lx.INTENT_LABELS.get(intent, intent)}.\n"
        "Para cada trecho numerado, dê notas inteiras de 0 a 10: hook (a abertura prende a atenção?), "
        "standalone_context (dá para entender sem ver o resto do vídeo?), completeness (a ideia termina?), "
        "specificity (tem informação concreta?), emotional_or_reaction_value e novelty.\n"
        "reason: uma frase curta em português explicando a avaliação.\n"
        "suggested_title: título curto em português usando SOMENTE o que é dito no trecho; não invente "
        "fatos, números, nomes ou promessas. Não use clickbait enganoso.\n"
        "caption: legenda do post no TikTok em português (1 ou 2 frases, até 150 caracteres): gancho fiel "
        "ao trecho, pode terminar com uma pergunta ao público; sem hashtags e sem inventar nada.\n"
        "hashtags: 5 hashtags em português, da mais para a menos importante: 3 do assunto do trecho e 2 do "
        "tema maior (ex.: #financas, #futebol, #humorbr). Palavras comuns, que muita gente pesquisa, nunca "
        "expressões inventadas; sem #fyp, #foryou, #viral, #paravoce; sem acentos nem espaços.\n"
        "cover_text: texto da CAPA do vídeo, de 2 a 5 palavras de impacto em português, fiel ao trecho "
        "(ex.: QUASE CAÍ NO GOLPE); sem hashtags, sem emojis, sem inventar.\n\n"
        f"Trechos:\n\n{blocks}"
    )


def _call(prompt: str, transport: httpx.BaseTransport | None = None) -> tuple[LlmResponse, str]:
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.2,
            "responseMimeType": "application/json",
            "responseSchema": _SCHEMA,
        },
    }
    text, model = generate_text(body, transport)
    return LlmResponse.model_validate(json.loads(text)), model


def make_rescorer(intent: str, transport: httpx.BaseTransport | None = None):  # noqa: ANN201
    """Devolve a função ``rescorer`` usada por ``select_clips`` (ou None se desligado)."""
    s = get_settings()
    if s.scoring_provider != "gemini":
        return None

    def rescore(scored: list[Scored]) -> tuple[list[Scored], list[str]]:
        if not s.gemini_api_key.get_secret_value():
            return scored, ["SCORING_PROVIDER=gemini, mas GEMINI_API_KEY está vazia: usada a seleção local."]
        top = diverse_top(scored, MAX_CANDIDATES)
        try:
            response, model = _call(_prompt(top, intent), transport)
        except GeminiError as exc:
            msg = {
                "quota": "Cota da API do Gemini esgotada: usada a seleção local.",
                "auth": "A chave do Gemini foi recusada: usada a seleção local.",
            }.get(exc.kind, "Gemini indisponível: usada a seleção local.")
            return scored, [msg]
        except (httpx.HTTPError, KeyError, IndexError, ValueError, ValidationError) as exc:
            logger.warning("Resposta do Gemini inválida ou falha de rede: %s", type(exc).__name__)
            return scored, ["Gemini não respondeu como esperado: usada a seleção local."]

        by_index = {r.index: r for r in response.clips if 0 <= r.index < len(top)}
        weights = lx.INTENT_WEIGHTS.get(intent, lx.INTENT_WEIGHTS["balanced"])
        for i, cand in enumerate(top):
            r = by_index.get(i)
            if r is None:
                continue
            llm_signals = {
                "hook": r.hook / 10,
                "standalone": r.standalone_context / 10,
                "completeness": r.completeness / 10,
                "specificity": r.specificity / 10,
                "reaction": (r.emotional_or_reaction_value + r.novelty) / 20,
            }
            used = {k: v for k, v in weights.items() if k in llm_signals and v > 0}
            total = sum(used.values()) or 1
            llm_score = 100 * sum(llm_signals[k] * v for k, v in used.items()) / total
            cand.score = round(LLM_WEIGHT * llm_score + (1 - LLM_WEIGHT) * cand.score, 1)
            cand.provider = "gemini"
            cand.title_override = r.suggested_title.strip() or None
            cand.llm = {
                **llm_signals,
                "reason": r.reason,
                "model": model,
                "caption": " ".join(r.caption.split())[:300],
                "hashtags": r.hashtags[:5],
                "cover_text": " ".join(r.cover_text.split()[:6]),
            }
            cand.positives.insert(0, f"IA (Gemini): {r.reason}")
        scored.sort(key=lambda c: c.score, reverse=True)
        return scored, [f"Trechos reavaliados com IA ({model})."]

    return rescore
