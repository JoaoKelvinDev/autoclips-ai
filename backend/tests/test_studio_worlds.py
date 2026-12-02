"""Fase 0.7D (protótipo): mundos ilustrados — Idade Média, castelo por fora."""

from __future__ import annotations

import pytest

from app.studio_art import character_image, prop_image
from app.studio_art.compose import SceneRenderer, SceneSpec
from app.studio_art.worlds import location_for, world_keys

W, H = 270, 480


def test_chaves_dos_mundos():
    assert "medieval/castle" in world_keys()
    assert location_for("medieval/castle", W, H) is not None
    assert location_for("tech", W, H) is None
    assert location_for("medieval/nao-existe", W, H) is None


def test_cenario_anima_com_o_tempo():
    loc = location_for("medieval/castle", W, H)
    a, b = loc.frame(0.0), loc.frame(1.5)
    assert a.size == (W, H) and a.mode == "RGB"
    assert a.tobytes() != b.tobytes()  # nuvens, pássaros, bandeiras e câmera


def test_camera_vai_e_volta():
    loc = location_for("medieval/castle", W, H)
    assert loc.frame(2.0, 1).tobytes() != loc.frame(2.0, -1).tobytes()


def test_cena_usa_o_mundo():
    sc = {
        "layout": "character_prop",
        "on_screen_text": "REI",
        "asset_requirements": ["character:king", "prop:scroll"],
        "theme": "medieval/castle",
    }
    spec = SceneSpec.from_scene(sc, duration=3)
    assert spec.theme == "medieval/castle"
    r = SceneRenderer(spec, W, H)
    assert r.frame(0.1).size == (W, H)
    assert r.frame(1.0).tobytes() != r.frame(2.0).tobytes()


@pytest.mark.parametrize("kind", ["knight", "king", "queen", "peasant", "monk", "wizard"])
def test_figurinos(kind):
    fechada = character_image(kind, 120, mouth_open=False)
    aberta = character_image(kind, 120, mouth_open=True)
    assert fechada.tobytes() != aberta.tobytes()


@pytest.mark.parametrize(
    "key", ["sword", "scroll", "crown", "torch", "money_bag", "chest", "crest_shield", "wagon"]
)
def test_objetos_da_epoca(key):
    assert prop_image(key, 120).getbbox() is not None


@pytest.mark.parametrize("loc", ["castle", "throne", "village", "forest", "battle"])
def test_todas_as_locacoes_medievais_animam(loc):
    location = location_for(f"medieval/{loc}", W, H)
    assert location is not None and location.label
    a, b = location.frame(0.2), location.frame(1.7)
    assert a.size == (W, H) and a.tobytes() != b.tobytes()
