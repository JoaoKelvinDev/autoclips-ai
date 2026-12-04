"""Seleção de trechos. A fixture é a saída real do faster-whisper (modelo small, CPU) para um
podcast de teste em pt-BR com introdução enrolada, pergunta+resposta, trecho dependente de
contexto, história, resumo e despedida."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from pydantic import SecretStr

from app.core.config import get_settings
from app.core.errors import AppError
from app.providers.scoring import gemini
from app.services.clips import validate_settings
from app.services.selection.engine import segment_sentences, select_clips

PODCAST = json.loads(
    (Path(__file__).parent / "fixtures" / "podcast_pt_whisper.json").read_text(encoding="utf-8")
)
OPTS = {"clip_count": 3, "min_seconds": 12, "ideal_seconds": 25, "max_seconds": 45}


def _w(start: float, end: float, word: str, p: float = 0.9) -> dict:
    return {"start": start, "end": end, "word": word, "probability": p}


def test_sentences_split_by_punctuation_and_pause() -> None:
    segs = [
        {
            "start": 0,
            "end": 4,
            "text": "",
            "words": [_w(0, 0.4, " Olá."), _w(0.5, 0.9, " Tudo"), _w(1.0, 1.3, " bem")],
        },
        {"start": 3, "end": 4, "text": "", "words": [_w(2.5, 3.0, " sim"), _w(3.1, 3.5, " claro?")]},
        {"start": 4, "end": 6, "text": "Sem palavras", "words": []},
    ]
    sents = segment_sentences(segs)
    assert [s.text for s in sents] == ["Olá.", "Tudo bem", "sim claro?", "Sem palavras"]
    assert sents[1].pause_after == pytest.approx(1.2)  # pausa longa encerrou "Tudo bem"


def test_real_podcast_picks_the_three_ideas() -> None:
    clips, notes = select_clips(PODCAST, intent="balanced", **OPTS)
    assert notes == []
    assert len(clips) == 3
    texts = [c.text for c in clips]
    assert texts[0].startswith("Você sabia que 80%")
    assert any(t.startswith("Deixa eu te contar") for t in texts)
    assert any(t.startswith("Então, resumindo") for t in texts)
    joined = " ".join(texts).lower()
    # Introdução enrolada, trecho dependente de contexto e despedida ficam de fora.
    assert (
        "vamos começar" not in joined and "voltando ao que eu disse" not in joined and "tchau" not in joined
    )
    story = next(c for c in clips if c.text.startswith("Deixa eu te contar"))
    assert "resumindo" not in story.text.lower()  # não junta dois assuntos
    assert clips[0].title == "Você sabia que 80% das contas invadidas usam senhas repetidas?"
    assert clips[0].positives and "pergunta" in clips[0].reason.lower()

    ordered = sorted(clips, key=lambda c: c.start)
    for a, b in zip(ordered, ordered[1:], strict=False):
        assert a.end <= b.start  # sem sobreposição
    for c in clips:
        assert 12 - 0.5 <= c.end - c.start <= 45 + 0.5
        assert c.words[0]["start"] >= 0 and c.words[-1]["end"] <= c.end - c.start + 1e-6
        assert 0 <= c.score <= 100


def test_intent_changes_ranking() -> None:
    story_first, _ = select_clips(PODCAST, intent="storytelling", **OPTS)
    assert story_first[0].text.startswith("Deixa eu te contar")
    edu, _ = select_clips(PODCAST, intent="educational", **OPTS)
    assert edu[0].text.startswith("Você sabia")
    assert (
        "intent_match" in edu[0].signals and "intent_match" not in select_clips(PODCAST, **OPTS)[0][0].signals
    )


def test_boundaries_do_not_eat_neighbor_words() -> None:
    clips, _ = select_clips(PODCAST, intent="balanced", **OPTS)
    all_words = [w for s in PODCAST for w in s["words"]]
    for c in clips:
        inside = [w for w in all_words if w["start"] >= c.start - 1e-6 and w["end"] <= c.end + 1e-6]
        assert inside, "corte sem palavras"
        for w in all_words:
            partially = w["start"] < c.start < w["end"] or w["start"] < c.end < w["end"]
            assert not partially, f"corte no meio da palavra {w['word']}"


def test_short_speech_fallback_and_empty() -> None:
    segs = [{"start": 0, "end": 8, "text": "", "words": [_w(0, 1, " Dica"), _w(1.1, 8, " rápida.")]}]
    clips, notes = select_clips(segs, **OPTS)
    assert len(clips) == 1 and "menos que a duração mínima" in notes[0]
    tiny = [{"start": 0, "end": 2, "text": "", "words": [_w(0, 2, " Oi.")]}]
    assert select_clips(tiny, **OPTS) == ([], ["A fala é curta demais para gerar cortes."])
    assert select_clips([], **OPTS)[0] == []


def test_validate_settings() -> None:
    ok = validate_settings(
        {"intent": "opinion", "clip_count": 3, "min_seconds": 15, "ideal_seconds": 30, "max_seconds": 45}
    )
    assert ok["intent"] == "opinion"
    with pytest.raises(AppError):
        validate_settings(
            {"intent": "x", "clip_count": 3, "min_seconds": 15, "ideal_seconds": 30, "max_seconds": 45}
        )
    with pytest.raises(AppError):
        validate_settings({"clip_count": 3, "min_seconds": 50, "ideal_seconds": 30, "max_seconds": 60})
    with pytest.raises(AppError):
        validate_settings({"clip_count": 30, "min_seconds": 15, "ideal_seconds": 30, "max_seconds": 45})


# --------------------------------------------------------------- Gemini opcional
@pytest.fixture
def gemini_on(monkeypatch: pytest.MonkeyPatch) -> None:
    s = get_settings()
    monkeypatch.setattr(s, "scoring_provider", "gemini")
    monkeypatch.setattr(s, "gemini_api_key", SecretStr("chave-teste"))


def _gemini_reply(n: int) -> dict:
    clips = [
        {
            "index": i,
            "hook": 2,
            "standalone_context": 3,
            "completeness": 3,
            "specificity": 2,
            "emotional_or_reaction_value": 1,
            "novelty": 1,
            "reason": "Fraco.",
            "suggested_title": f"Título {i}",
        }
        for i in range(n)
    ]
    # O LLM prefere o candidato 1 (a história) com notas altas.
    clips[1].update(
        hook=10,
        standalone_context=10,
        completeness=10,
        specificity=9,
        emotional_or_reaction_value=9,
        novelty=9,
        reason="História completa com golpe real.",
        suggested_title="Quase caí num golpe",
        caption="Eu quase caí nesse golpe.   Você já recebeu essa mensagem?",
        hashtags=["#golpe", "golpedopix", "#seguranca"],
        cover_text="QUASE CAÍ NO GOLPE",
    )
    return {"candidates": [{"content": {"parts": [{"text": json.dumps({"clips": clips})}]}}]}


def test_gemini_disabled_by_default() -> None:
    assert gemini.make_rescorer("balanced") is None


def test_gemini_rescores_and_keeps_real_timestamps(gemini_on) -> None:  # noqa: ANN001
    seen: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        prompt = json.loads(req.content)["contents"][0]["parts"][0]["text"]
        n = prompt.count("\n[")
        return httpx.Response(200, json=_gemini_reply(max(n, 2)))

    rescorer = gemini.make_rescorer("balanced", transport=httpx.MockTransport(handler))
    clips, notes = select_clips(PODCAST, intent="balanced", rescorer=rescorer, **OPTS)
    assert seen and seen[0].headers["x-goog-api-key"] == "chave-teste"
    assert "chave-teste" not in str(seen[0].url)
    assert any("reavaliados com IA" in n for n in notes)
    top = clips[0]
    assert top.provider == "gemini" and top.title == "Quase caí num golpe"
    assert top.positives[0].startswith("IA (Gemini):")
    # P-2C: legenda e hashtags do post vêm junto (espaços normalizados)
    assert top.llm["caption"] == "Eu quase caí nesse golpe. Você já recebeu essa mensagem?"
    assert top.llm["hashtags"] == ["#golpe", "golpedopix", "#seguranca"]
    assert top.llm["cover_text"] == "QUASE CAÍ NO GOLPE"
    prompt = json.loads(seen[0].content)["contents"][0]["parts"][0]["text"]
    assert "caption:" in prompt and "hashtags:" in prompt
    heuristic, _ = select_clips(PODCAST, intent="balanced", **OPTS)
    assert {(round(c.start, 2), round(c.end, 2)) for c in heuristic} >= {
        (round(top.start, 2), round(top.end, 2))
    }


@pytest.mark.parametrize(
    ("response", "message"),
    [
        (httpx.Response(429, json={}), "Cota da API do Gemini esgotada"),
        (httpx.Response(403, json={}), "chave do Gemini foi recusada"),
        (
            httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "não é json"}]}}]}),
            "não respondeu",
        ),
    ],
)
def test_gemini_failures_fall_back_to_heuristic(gemini_on, response: httpx.Response, message: str) -> None:  # noqa: ANN001
    rescorer = gemini.make_rescorer("balanced", transport=httpx.MockTransport(lambda r: response))
    clips, notes = select_clips(PODCAST, intent="balanced", rescorer=rescorer, **OPTS)
    assert any(message in n for n in notes)
    assert len(clips) == 3 and all(c.provider == "heuristic" for c in clips)


def test_gemini_without_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "scoring_provider", "gemini")
    monkeypatch.setattr(get_settings(), "gemini_api_key", SecretStr(""))
    clips, notes = select_clips(PODCAST, rescorer=gemini.make_rescorer("balanced"), **OPTS)
    assert "GEMINI_API_KEY está vazia" in notes[0] and len(clips) == 3
