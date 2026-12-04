"""Roteiro estruturado do Studio (spec §24.3 Etapas B–C).

Estrutura (``script_json``)::

    {"title": str, "provider": "template"|"gemini", "generated_at": iso, "notes": [...],
     "blocks": [{"id", "role", "narration", "on_screen_text", "estimated_seconds",
                 "claims": [{"text", "source_reference_ids", "confidence"}], "uncertainty"}]}

Regras: nenhuma afirmação sem fonte; nada de citação entre aspas que não esteja na fonte; o
roteiro local usa apenas manchetes reais com atribuição ou o texto do próprio usuário.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime

import httpx
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.types import utcnow
from app.providers.gemini_client import generate_text
from app.services.studio.catalog import OBJECTIVES, TONES, WORDS_PER_SECOND

logger = logging.getLogger(__name__)

ROLES = ("hook", "context", "explanation", "impact", "closing")
ROLE_LABELS = {
    "hook": "Gancho",
    "context": "Contexto",
    "explanation": "Explicação",
    "impact": "Por que importa",
    "closing": "Fechamento",
}
_SENTENCE_SPLIT = re.compile(r"(?<=[.!?…])\s+")


@dataclass(slots=True)
class SourceInfo:
    id: str
    kind: str
    title: str
    publisher: str | None
    url: str | None
    published_at: datetime | None
    excerpt: str | None = None
    metadata: dict = field(default_factory=dict)


def estimate_seconds(text: str) -> float:
    words = len(text.split())
    return round(words / WORDS_PER_SECOND, 1) if words else 0.0


def _block(
    bid: int,
    role: str,
    narration: str,
    claims: list[dict],
    *,
    on_screen: str | None = None,
    uncertainty: str | None = None,
) -> dict:
    narration = " ".join(narration.split())
    return {
        "id": f"b{bid}",
        "role": role,
        "narration": narration,
        "on_screen_text": on_screen,
        "estimated_seconds": estimate_seconds(narration),
        "claims": claims,
        "uncertainty": uncertainty,
    }


def _date_pt(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return dt.strftime("%d/%m/%Y")


# --------------------------------------------------------------------------- templates locais
def template_news(title: str, sources: list[SourceInfo], verification: str | None) -> dict:
    if not sources:
        return template_skeleton(title, ["Sem fontes disponíveis para montar o roteiro."])
    from app.services.news.analysis import similarity  # noqa: PLC0415
    from app.services.news.text import tokens  # noqa: PLC0415

    main = sources[0]
    # Outras fontes só entram se trouxerem uma manchete diferente (republicação não acrescenta nada).
    others: list[SourceInfo] = []
    seen = [tokens(main.title)]
    for cand in sources[1:]:
        t = tokens(cand.title)
        if all(similarity(t, x) < 0.7 for x in seen):
            others.append(cand)
            seen.append(t)
        if len(others) == 2:
            break
    blocks = [
        _block(
            1,
            "hook",
            f"Você viu essa? {main.title.rstrip('.')}.",
            [{"text": main.title, "source_reference_ids": [main.id], "confidence": "single_source"}],
            on_screen=None,
        ),
    ]
    ctx_parts, ctx_claims = [], []
    for s in others:
        ctx_parts.append(f"Segundo {s.publisher or 'outro veículo'}: {s.title.rstrip('.')}.")
        ctx_claims.append({"text": s.title, "source_reference_ids": [s.id], "confidence": "single_source"})
    when = _date_pt(main.published_at)
    if when:
        ctx_parts.insert(0, f"A notícia foi publicada por {main.publisher or 'um veículo'} em {when}.")
    if ctx_parts:
        blocks.append(_block(2, "context", " ".join(ctx_parts), ctx_claims))
    n = len({s.publisher for s in sources if s.publisher})
    if verification == "multi_source" and n > 1:
        blocks.append(
            _block(
                3,
                "impact",
                f"O assunto foi noticiado por {n} veículos diferentes.",
                [
                    {
                        "text": f"{n} veículos publicaram sobre o tema",
                        "source_reference_ids": [s.id for s in sources],
                        "confidence": "corroborated",
                    }
                ],
            )
        )
    else:
        blocks.append(
            _block(
                3,
                "impact",
                "Por enquanto, só um veículo publicou essa informação. Ainda não há confirmação independente.",
                [],
                uncertainty="Fonte única: aguardar confirmação de outros veículos.",
            )
        )
    blocks.append(
        _block(4, "closing", "Os links das fontes estão no final do vídeo. E você, o que acha disso?", [])
    )
    return {
        "title": title,
        "blocks": blocks,
        "notes": [
            "Roteiro local feito só com manchetes reais e atribuição aos veículos (sem IA). "
            "Revise e complete com suas palavras antes de aprovar."
        ],
    }


def template_video(title: str, sources: list[SourceInfo]) -> dict:
    v = sources[0]
    creator = v.publisher or "um criador"
    blocks = [
        _block(
            1,
            "hook",
            f"Esse vídeo de {creator} está chamando atenção: {v.title.rstrip('.')}.",
            [{"text": v.title, "source_reference_ids": [v.id], "confidence": "single_source"}],
            on_screen=None,
        ),
    ]
    views = v.metadata.get("views")
    if views:
        blocks.append(
            _block(
                2,
                "context",
                f"Ele já passou de {int(views):,} visualizações.".replace(",", "."),
                [
                    {
                        "text": f"{views} visualizações (dado público da plataforma)",
                        "source_reference_ids": [v.id],
                        "confidence": "single_source",
                    }
                ],
            )
        )
    blocks.append(
        _block(
            3,
            "explanation",
            "",
            [],
            uncertainty="Escreva aqui seu comentário original sobre o vídeo (não reproduza o conteúdo do criador).",
        )
    )
    blocks.append(_block(4, "closing", "O link do vídeo original está no final. Vale a pena conferir!", []))
    return {
        "title": title,
        "blocks": blocks,
        "notes": [
            "Animação comenta o vídeo com conteúdo original: não reutiliza imagem, voz ou personagens do criador. "
            "Complete o bloco de explicação com o seu comentário."
        ],
    }


def template_text(title: str, text: str, source_id: str, target_seconds: int) -> dict:
    sentences = [s.strip() for s in _SENTENCE_SPLIT.split(" ".join(text.split())) if s.strip()]
    if len(sentences) < 2:
        return template_skeleton(
            title,
            [
                "Para gerar o roteiro sem IA, escreva o conteúdo em frases (o tema sozinho não basta). "
                "Ou ative o Gemini (SCRIPT_PROVIDER=gemini) para escrever a partir do tema."
            ],
            seed=text,
        )

    def claims(parts: list[str]) -> list[dict]:
        return [
            {"text": p, "source_reference_ids": [source_id], "confidence": "user_provided"} for p in parts
        ]

    hook, rest = sentences[0], sentences[1:]
    closing = rest.pop() if len(rest) >= 2 else None
    blocks = [_block(1, "hook", hook, claims([hook]), on_screen=None)]
    budget = max(5.0, target_seconds - estimate_seconds(hook) - (estimate_seconds(closing) if closing else 0))
    chunk: list[str] = []
    bid = 2
    used = 0.0
    for s in rest:
        if used + estimate_seconds(s) > budget and chunk:
            break
        chunk.append(s)
        used += estimate_seconds(s)
        if estimate_seconds(" ".join(chunk)) >= 12:
            blocks.append(_block(bid, "explanation", " ".join(chunk), claims(chunk)))
            bid += 1
            chunk = []
    if chunk:
        blocks.append(_block(bid, "explanation", " ".join(chunk), claims(chunk)))
        bid += 1
    if closing:
        blocks.append(_block(bid, "closing", closing, claims([closing])))
    notes = []
    if len(sentences) > len([c for b in blocks for c in b["claims"]]):
        notes.append("O texto era maior que a duração escolhida: algumas frases ficaram de fora.")
    return {"title": title, "blocks": blocks, "notes": notes}


def template_skeleton(title: str, notes: list[str], seed: str | None = None) -> dict:
    blocks = [
        _block(
            1,
            "hook",
            seed or "",
            [],
            uncertainty="Escreva uma abertura que prenda a atenção sem distorcer o fato.",
        ),
        _block(2, "context", "", [], uncertainty="Quem, o quê, quando e onde."),
        _block(3, "explanation", "", [], uncertainty="Explique o assunto."),
        _block(4, "closing", "", [], uncertainty="Feche com a conclusão ou uma pergunta ao público."),
    ]
    return {"title": title, "blocks": blocks, "notes": notes}


# --------------------------------------------------------------------------- Gemini opcional
class _Claim(BaseModel):
    text: str = Field(max_length=400)
    source_ids: list[str] = Field(default_factory=list)


class _Block(BaseModel):
    role: str
    narration: str = Field(max_length=900)
    on_screen_text: str | None = Field(default=None, max_length=40)
    claims: list[_Claim] = Field(default_factory=list)
    uncertainty: str | None = Field(default=None, max_length=300)


class _Script(BaseModel):
    title: str = Field(max_length=150)
    blocks: list[_Block] = Field(min_length=2, max_length=8)


_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "title": {"type": "STRING"},
        "blocks": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "role": {"type": "STRING", "enum": list(ROLES)},
                    "narration": {"type": "STRING"},
                    "on_screen_text": {"type": "STRING"},
                    "claims": {
                        "type": "ARRAY",
                        "items": {
                            "type": "OBJECT",
                            "properties": {
                                "text": {"type": "STRING"},
                                "source_ids": {"type": "ARRAY", "items": {"type": "STRING"}},
                            },
                            "required": ["text", "source_ids"],
                        },
                    },
                    "uncertainty": {"type": "STRING"},
                },
                "required": ["role", "narration", "claims"],
            },
        },
    },
    "required": ["title", "blocks"],
}


def gemini_script(
    *,
    title: str,
    objective: str,
    tone: str,
    target_seconds: int,
    sources: list[SourceInfo],
    user_text: str | None,
    transport: httpx.BaseTransport | None = None,
    topic_only: bool = False,
) -> dict:
    """Roteiro pela IA. ``topic_only``: só o tema (sem fontes reais): conteúdo explicativo de
    conhecimento geral, sem notícia recente nem número exato; as afirmações vão sem fonte (para conferir)."""
    s = get_settings()
    if not s.gemini_api_key.get_secret_value():
        raise RuntimeError("GEMINI_API_KEY vazia")
    src_lines = "\n".join(
        f"[{x.id}] {x.publisher or ''} — {x.title}"
        + (f" ({_date_pt(x.published_at)})" if x.published_at else "")
        + (f"\n    trecho: {x.excerpt[:300]}" if x.excerpt else "")
        for x in sources
    )
    words = int(target_seconds * WORDS_PER_SECOND)
    prompt = (
        "Escreva o roteiro de um vídeo curto animado (TikTok/Reels/Shorts) em português do Brasil.\n"
        f"Objetivo: {OBJECTIVES.get(objective, objective)}. Tom: {TONES.get(tone, tone)}. "
        f"Narração total com cerca de {words} palavras ({target_seconds} s); some a narração de todos os "
        f"blocos e NÃO fique abaixo de {int(words * 0.85)} palavras (desenvolva explicação e impacto).\n"
        "Estrutura: hook (gancho que não distorce o fato), context (quem, o quê, quando, onde), "
        "explanation, impact (por que importa), closing (fechamento/pergunta ao público).\n"
        + (
            "REGRAS (só o tema, sem fontes): escreva um conteúdo explicativo/educativo com conhecimento geral "
            "consolidado e amplamente aceito; NÃO trate como notícia, NÃO cite acontecimentos recentes, "
            "pessoas reais, empresas, estatísticas, porcentagens, valores ou datas específicas; prefira dicas "
            "práticas e explicações; cada afirmação factual vai em claims com source_ids VAZIO (o usuário vai "
            "conferir); se o tema pedir fatos que você não pode garantir, diga isso e preencha uncertainty; "
            "on_screen_text tem no máximo 3 palavras.\n\n"
            if topic_only
            else "REGRAS: use SOMENTE fatos das fontes abaixo; cada afirmação factual vai em claims com os IDs "
            "das fontes que a sustentam; não invente números, nomes, datas ou citações; não use aspas para "
            "frases que não estejam literalmente nas fontes; quando houver dúvida ou fonte única, diga isso na "
            "narração e preencha uncertainty; on_screen_text tem no máximo 3 palavras.\n\n"
        )
        + f"Tema: {title}\n"
        + (f"Texto fornecido pelo usuário:\n{user_text[:3000]}\n\n" if user_text else "")
        + ("" if topic_only else f"Fontes:\n{src_lines}")
    )
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.4,
            "responseMimeType": "application/json",
            "responseSchema": _SCHEMA,
        },
    }
    text, model = generate_text(body, transport)
    parsed = _Script.model_validate(json.loads(text))

    valid_ids = {x.id for x in sources}
    blocks, notes = [], []
    for i, b in enumerate(parsed.blocks, start=1):
        role = b.role if b.role in ROLES else "explanation"
        claims = []
        for c in b.claims:
            ids = [x for x in c.source_ids if x in valid_ids]
            if len(ids) < len(c.source_ids):
                notes.append("A IA citou uma fonte inexistente; a referência foi removida.")
            claims.append(
                {
                    "text": c.text,
                    "source_reference_ids": ids,
                    "confidence": "unverified"
                    if not ids
                    else ("corroborated" if len(ids) > 1 else "single_source"),
                }
            )
        if any(c["confidence"] == "unverified" for c in claims):
            notes.append(f"Bloco {i}: há afirmação sem fonte — confira antes de aprovar.")
        blocks.append(
            _block(i, role, b.narration, claims, on_screen=b.on_screen_text, uncertainty=b.uncertainty)
        )
    if topic_only:
        notes = [n for n in notes if not n.startswith("Bloco ")]
        notes.append("Roteiro a partir só do tema: as afirmações não têm fonte — confira antes de aprovar.")
    return {"title": parsed.title, "blocks": blocks, "notes": sorted(set(notes)), "model": model}


# --------------------------------------------------------------------------- validação
def validate_script(script: dict, *, target_seconds: int) -> list[str]:
    """Problemas que impedem a aprovação (lista vazia = pode aprovar)."""
    problems = []
    blocks = script.get("blocks") or []
    if not blocks:
        problems.append("O roteiro não tem blocos.")
    for b in blocks:
        if not (b.get("narration") or "").strip():
            problems.append(f"Bloco “{ROLE_LABELS.get(b.get('role'), b.get('role'))}” está sem narração.")
    total = sum(estimate_seconds(b.get("narration") or "") for b in blocks)
    if total > get_settings().animation_max_duration_seconds:
        problems.append(f"A narração passa do limite de {get_settings().animation_max_duration_seconds} s.")
    return problems


def script_warnings(script: dict, *, target_seconds: int) -> list[str]:
    total = sum(estimate_seconds(b.get("narration") or "") for b in script.get("blocks") or [])
    out = []
    if total and abs(total - target_seconds) > max(8, target_seconds * 0.25):
        out.append(f"A narração estimada tem {total:.0f} s; a duração alvo é {target_seconds} s.")
    if any(
        c.get("confidence") == "unverified" for b in script.get("blocks") or [] for c in b.get("claims") or []
    ):
        out.append("Há afirmações sem fonte no roteiro.")
    return out


def finalize(script: dict, provider: str, extra_notes: list[str] | None = None) -> dict:
    for b in script["blocks"]:
        b["estimated_seconds"] = estimate_seconds(b.get("narration") or "")
    script["provider"] = provider
    script["generated_at"] = utcnow().isoformat()
    script["notes"] = list(script.get("notes") or []) + list(extra_notes or [])
    return script
