"""Fase 0.7F-1: motor de diálogo do modo história."""

from __future__ import annotations

import pytest

from app.services.studio.storyboard import build_story_scenes
from app.studio_art import character_image
from app.studio_art.characters import EMOTIONS
from app.studio_art.compose import SceneRenderer, SceneSpec

W, H = 270, 480
STORY = {
    "cast": [
        {"key": "ana", "name": "Ana", "character": "woman", "voice": "windows-maria"},
        {"key": "leo", "name": "Léo", "character": "man", "voice": "pt_BR-cadu-medium"},
    ],
    "narrator_voice": "pt_BR-jeff-medium",
    "beats": [
        {
            "id": "b1",
            "location": "city/square",
            "lines": [
                {
                    "speaker": "narrator",
                    "show": ["ana"],
                    "emotions": {"ana": "sad"},
                    "text": "O banco não estava vazio.",
                },
                {"speaker": "leo", "emotions": {"ana": "shocked", "leo": "shocked"}, "text": "Ana?!"},
                {"speaker": "ana", "text": "E você?"},
                {"speaker": "narrator", "layout": "prop_focus", "prop": "phone", "text": "Venha sozinho."},
            ],
        }
    ],
}


@pytest.mark.parametrize("kind", ["woman", "man"])
def test_expressoes_mudam_o_rosto(kind):
    rostos = {character_image(kind, 120, False, e).tobytes() for e in EMOTIONS}
    assert len(rostos) == len(EMOTIONS)


def test_espelhar_personagem():
    a = character_image("man", 120)
    assert character_image("man", 120, flip=True).tobytes() != a.tobytes()


def test_fala_vira_cena_com_voz_locacao_e_lado():
    cenas = build_story_scenes(STORY)
    assert len(cenas) == 4
    narr, leo, ana, celular = (set(c["asset_requirements"]) for c in cenas)
    assert {"character:woman", "speaker:none", "emotion:sad", "voice:pt_BR-jeff-medium"} <= narr
    assert not any(a.startswith("partner:") for a in narr)  # só a Ana em cena
    # Ana sempre à esquerda, Léo à direita; quem fala define o lado
    assert {"character:woman", "partner:man", "speaker:right", "voice:pt_BR-cadu-medium"} <= leo
    assert {"speaker:left", "voice:windows-maria", "partner_name:Léo"} <= ana
    assert {"prop:phone", "location:city/square"} <= celular
    assert all(c["layout"] in ("dialogue", "prop_focus") for c in cenas)


def _render(speaker: str) -> SceneRenderer:
    scene = {
        "layout": "dialogue",
        "theme": "city/square",
        "asset_requirements": [
            "character:woman",
            "partner:man",
            f"speaker:{speaker}",
            "name:Ana",
            "partner_name:Léo",
        ],
    }
    words = [{"start": 0.0, "end": 2.0, "text": "oi"}]
    return SceneRenderer(SceneSpec.from_scene(scene, duration=2, words=words), W, H)


def test_so_quem_fala_mexe_a_boca():
    esquerda, direita, ninguem = _render("left"), _render("right"), _render("none")
    falantes = lambda r: [sp for sp in r.sprites if sp.actor is not None and sp.actor.talking]  # noqa: E731
    assert len(falantes(esquerda)) == 1 and len(falantes(direita)) == 1 and not falantes(ninguem)
    assert falantes(esquerda)[0].cx < W / 2 < falantes(direita)[0].cx
    # plaquinha com nome só para quem fala: 2 sombras + 2 personagens + 1 nome
    assert len(esquerda.sprites) == 5 and len(ninguem.sprites) == 4
