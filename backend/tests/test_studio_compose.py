"""Fase 0.7B: narração (Piper, sem rede nos testes) e compositor de cenas."""

from __future__ import annotations

import pytest

from app.media.subtitles import clean_words
from app.services.studio import tts
from app.studio_art.compose import ENTRY_SECONDS, SceneRenderer, SceneSpec, preview_png

W, H = 270, 480  # resolução reduzida: os testes ficam rápidos


def test_voice_url_segue_o_padrao_do_repositorio():
    url = tts.voice_url("pt_BR-faber-medium", ".onnx")
    assert url.endswith("/pt/pt_BR/faber/medium/pt_BR-faber-medium.onnx")


def test_voice_url_invalida():
    with pytest.raises(tts.TTSError):
        tts.voice_url("faber", ".onnx")


def test_word_timings_proporcionais_e_dentro_do_audio():
    text = "Um ataque hacker expôs dados, segundo o g1."
    words = tts.word_timings(text, 4.0)
    assert [w["word"].strip() for w in words] == text.split()
    assert words[0]["start"] > 0
    assert words[-1]["end"] <= 4.0
    assert all(a["end"] <= b["start"] for a, b in zip(words, words[1:], strict=False))
    # palavra longa dura mais que palavra curta
    longa = next(w for w in words if w["word"].strip() == "ataque")
    curta = next(w for w in words if w["word"].strip() == "o")
    assert longa["end"] - longa["start"] > curta["end"] - curta["start"]
    # o legendador não junta palavras (espaço inicial = palavra nova)
    assert len(clean_words(words, 4.0)) == len(text.split())


def test_word_timings_vazio():
    assert tts.word_timings("", 3) == []
    assert tts.word_timings("oi", 0) == []


def test_synthesize_rejeita_texto_vazio(tmp_path):
    with pytest.raises(tts.TTSError):
        tts.synthesize("   ", tmp_path / "x.wav")


def _spec(layout: str, **kw) -> SceneSpec:
    scene = {
        "layout": layout,
        "on_screen_text": kw.pop("text", "MILHÕES"),
        "asset_requirements": kw.pop("assets", ["character:worried", "prop:phone"]),
        "transition": kw.pop("transition", "pop"),
    }
    return SceneSpec.from_scene(scene, duration=3.0, **kw)


def test_from_scene_le_personagem_e_objeto():
    spec = _spec("character_prop")
    assert (spec.character, spec.prop) == ("worried", "phone")


@pytest.mark.parametrize(
    "layout", ["title_card", "character_prop", "big_text", "prop_focus", "checklist", "sources_end"]
)
@pytest.mark.parametrize("transition", ["pop", "slide", "zoom"])
def test_todos_os_layouts_desenham(layout, transition):
    spec = _spec(layout, transition=transition, sources=["g1 — Manchete"])
    r = SceneRenderer(spec, W, H)
    for t in (0.0, 0.1, ENTRY_SECONDS / 2, 1.0, 2.9):
        img = r.frame(t)
        assert img.size == (W, H)
        assert img.mode == "RGB"


def test_entrada_muda_o_quadro_e_depois_estabiliza():
    r = SceneRenderer(_spec("prop_focus", assets=["prop:shield"]), W, H)
    assert r.frame(0.05).tobytes() != r.frame(ENTRY_SECONDS + 0.2).tobytes()


def test_boca_alterna_so_durante_a_fala():
    words = [{"word": " Olá", "start": 0.5, "end": 1.5}]
    r = SceneRenderer(_spec("character_prop", words=words), W, H)
    assert not r.speaking(0.2)
    assert r.speaking(0.6)
    estados = {r.mouth_open(0.5 + k * 0.05) for k in range(15)}
    assert estados == {True, False}
    assert not r.mouth_open(2.0)


def test_cena_sem_personagem_nao_quebra():
    r = SceneRenderer(_spec("big_text", text="80%", assets=["prop:chart_up"]), W, H)
    assert r.frame(1.0).size == (W, H)


def test_preview_png(tmp_path):
    words = [{"word": " Olá", "start": 0.2, "end": 1.4}]
    dest = preview_png(_spec("title_card", words=words), tmp_path / "p.png", width=W, height=H)
    assert dest.exists() and dest.stat().st_size > 1000


def test_todo_item_do_catalogo_tem_desenho():
    from app.services.studio.catalog import CHARACTERS, PROPS
    from app.studio_art.characters import STYLE
    from app.studio_art.props import PROPS as ART_PROPS

    assert set(CHARACTERS) <= set(STYLE)
    assert set(PROPS) <= set(ART_PROPS)
    assert len(CHARACTERS) >= 10 and len(PROPS) >= 42


@pytest.mark.parametrize("kind", ["elder", "student", "doctor", "worker", "business"])
def test_personagens_novos_rasterizam(kind):
    from app.studio_art import character_image

    fechada = character_image(kind, 120, mouth_open=False)
    aberta = character_image(kind, 120, mouth_open=True)
    assert fechada.size == aberta.size and fechada.tobytes() != aberta.tobytes()


@pytest.mark.parametrize(
    "key",
    [
        "money",
        "cart",
        "pill",
        "plane",
        "trophy",
        "clock",
        "email",
        "camera",
        "rocket",
        "heart",
        "fire",
        "key",
        "graduation",
        "syringe",
        "wifi",
    ],
)
def test_objetos_novos_rasterizam(key):
    from app.studio_art import prop_image

    img = prop_image(key, 120)
    assert img.size == (120, 120) and img.getbbox() is not None
