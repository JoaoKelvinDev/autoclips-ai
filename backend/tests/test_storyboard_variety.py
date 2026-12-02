"""Fase 0.7C-1: storyboard variado (palavra de tela, personagem e objeto sem repetição)."""

from __future__ import annotations

from app.services.news.text import fold
from app.services.studio.storyboard import (
    build_scenes,
    keyword,
    keyword_candidates,
    pick_character,
    pick_prop,
    validate_scenes,
)


def _script(*blocks: tuple[str, str]) -> dict:
    return {
        "blocks": [
            {"id": f"b{i}", "role": role, "narration": text, "on_screen_text": None, "claims": []}
            for i, (role, text) in enumerate(blocks)
        ]
    }


SENHAS = _script(
    ("hook", "Você sabia que dá para proteger suas contas em dois minutos?"),
    ("context", "Use uma senha diferente em cada site. Ative a verificação em duas etapas."),
    (
        "explanation",
        "A verificação em duas etapas pede um código no celular. Sem a verificação, basta a senha.",
    ),
    ("impact", "Assim, mesmo que vazem sua senha, ninguém entra na sua conta."),
    ("closing", "E você, já ativou a verificação?"),
)


def _story(scenes: list[dict]) -> list[dict]:
    return [s for s in scenes if s["layout"] != "sources_end"]


def test_palavra_de_tela_nao_se_repete():
    words = [
        fold(s["on_screen_text"])
        for s in _story(build_scenes(SENHAS, news_mode=False))
        if s["on_screen_text"]
    ]
    assert len(words) == len(set(words)), words


def test_personagem_e_objeto_nao_repetem_em_sequencia():
    scenes = _story(build_scenes(SENHAS, news_mode=False))
    chars = [next((a for a in s["asset_requirements"] if a.startswith("character:")), None) for s in scenes]
    props = [next(a for a in s["asset_requirements"] if a.startswith("prop:")) for s in scenes]
    for a, b in zip(chars, chars[1:], strict=False):
        assert a is None or b is None or a != b, chars
    for a, b in zip(props, props[1:], strict=False):
        assert a != b, props


def test_tres_cenas_seguidas_de_personagem_viram_objeto_em_destaque():
    script = _script(
        *[("context", f"Frase número {w} sobre o assunto do dia.") for w in ("um", "dois", "três", "quatro")]
    )
    script["blocks"][0]["role"] = "context"
    layouts = [s["layout"] for s in _story(build_scenes(script, news_mode=False))]
    assert "prop_focus" in layouts, layouts
    # nunca mais de 2 cenas seguidas com personagem
    run = 0
    for layout in layouts:
        run = run + 1 if layout in ("character_prop", "title_card") else 0
        assert run <= 2, layouts


def test_prop_focus_so_leva_objeto():
    script = _script(*[("context", f"Mais uma frase {w} para testar.") for w in ("a", "b", "c")])
    for s in build_scenes(script, news_mode=False):
        if s["layout"] == "prop_focus":
            assert all(a.startswith("prop:") for a in s["asset_requirements"])


def test_candidatas_em_ordem():
    cands = keyword_candidates("O Brasil tem 3 milhões de casos de dengue")
    assert cands[0] == "3 MILHÕES" and "BRASIL" in cands


def test_keyword_evita_usadas():
    text = "A verificação em duas etapas protege sua senha."
    first = keyword(text)
    second = keyword(text, avoid={fold(first)})
    assert first and second and first != second


def test_pick_evita_anterior():
    assert pick_character("texto neutro", "context", avoid="presenter") != "presenter"
    assert pick_prop("texto neutro", "lightbulb", avoid="lightbulb") != "lightbulb"
    senha = pick_prop("cuidado com a senha do banco", "lightbulb")
    assert pick_prop("cuidado com a senha do banco", "lightbulb", avoid=senha) != senha


def test_storyboard_continua_valido():
    scenes = build_scenes(SENHAS, news_mode=False)
    assert validate_scenes(scenes, target_seconds=45) == []


def test_objeto_combina_com_a_palavra_da_tela():
    scenes = build_scenes(SENHAS, news_mode=False)
    for s in scenes:
        if s["on_screen_text"] == "CELULAR":
            assert "prop:phone" in s["asset_requirements"]
            break
    else:
        raise AssertionError("cena CELULAR não encontrada")
