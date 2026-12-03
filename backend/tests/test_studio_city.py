"""Fase 0.7E (protótipo): mundo Cidade moderna — rua."""

from __future__ import annotations

import pytest

from app.services.studio.catalog import CHARACTERS, PROPS, characters_for, props_for
from app.services.studio.storyboard import pick_character, pick_prop
from app.studio_art import character_image, prop_image
from app.studio_art.compose import SceneRenderer, SceneSpec
from app.studio_art.themes import resolve_theme
from app.studio_art.worlds import LOCATION_LABELS, location_for, public_worlds, world_keys

W, H = 270, 480


def test_rua_existe_e_anima():
    assert "city/street" in world_keys()
    loc = location_for("city/street", W, H)
    assert loc is not None and loc.label == "Rua"
    a, b = loc.frame(0.0), loc.frame(1.5)
    assert a.size == (W, H) and a.tobytes() != b.tobytes()  # carros, nuvens, câmera


def test_semaforo_troca_de_cor():
    loc = location_for("city/street", W, H)
    # verde (0–4 s) x vermelho (5–9 s): mesmo pan não importa, a luz muda o quadro
    assert loc.frame(1.0, 0).tobytes() != loc.frame(6.0, 0).tobytes()


def test_sombra_cinza_na_calcada():
    assert location_for("city/street", W, H).shade != location_for("medieval/village", W, H).shade


def test_cena_na_rua():
    sc = {
        "layout": "character_prop",
        "on_screen_text": "TRÂNSITO",
        "asset_requirements": ["character:worker", "prop:car"],
        "theme": "city/street",
    }
    r = SceneRenderer(SceneSpec.from_scene(sc, duration=3), W, H)
    assert r.frame(1.0).tobytes() != r.frame(2.0).tobytes()


def test_mundo_oculto_fica_fora_do_seletor(monkeypatch):
    from app.studio_art import worlds

    monkeypatch.setitem(worlds.WORLDS, "teste", {"label": "Teste", "hidden": True, "locations": {}})
    assert "teste" not in public_worlds() and "city" in public_worlds()
    assert resolve_theme("teste", "texto") != "teste"


@pytest.mark.parametrize("loc", ["street", "office", "hospital", "school", "square"])
def test_todas_as_locacoes_da_cidade_animam(loc):
    location = location_for(f"city/{loc}", W, H)
    assert location is not None and location.label == LOCATION_LABELS[f"city/{loc}"]
    a, b = location.frame(0.3), location.frame(1.9)
    assert a.size == (W, H) and a.tobytes() != b.tobytes()


@pytest.mark.parametrize("loc", ["office", "hospital", "school"])
def test_interiores_animam_mesmo_sem_camera(loc):
    # relógio, telas e luz de emergência mexem sozinhos, sem depender do deslize da câmera
    location = location_for(f"city/{loc}", W, H)
    assert location.frame(0.3, 0).tobytes() != location.frame(1.9, 0).tobytes()


@pytest.mark.parametrize("kind", ["police", "nurse", "courier"])
def test_figurinos_da_cidade(kind):
    fechada = character_image(kind, 120, mouth_open=False)
    aberta = character_image(kind, 120, mouth_open=True)
    assert fechada.tobytes() != aberta.tobytes()
    assert kind in CHARACTERS and kind in characters_for(None)  # servem fora dos mundos


@pytest.mark.parametrize("key", ["traffic_light", "bus", "building", "briefcase", "street_sign", "coffee"])
def test_objetos_da_cidade(key):
    assert prop_image(key, 120).getbbox() is not None
    assert key in PROPS and key in props_for(None)


def test_palavras_chave_da_cidade():
    assert pick_character("A polícia fez uma patrulha no bairro.", "body") == "police"
    assert pick_character("A enfermeira do plantão atendeu todos.", "body") == "nurse"
    assert pick_character("O entregador de delivery chegou.", "body") == "courier"
    assert pick_prop("A tarifa do ônibus subiu.", "lightbulb") == "bus"
    assert pick_prop("Um café antes do expediente.", "lightbulb") == "coffee"
