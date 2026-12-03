"""Fase 0.7D-3: mundos ilustrados ligados ao storyboard, à API e ao render."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.studio.catalog import CHARACTERS, PROPS, WORLD_CASTS, characters_for, props_for
from app.services.studio.storyboard import build_scenes, pick_character, pick_prop, recast_scenes
from app.studio_art import characters as art_characters
from app.studio_art.props import PROPS as ART_PROPS
from app.studio_art.themes import resolve_theme
from app.studio_art.worlds import LOCATION_LABELS, WORLDS, detect_world, pick_locations, world_keys
from tests.test_studio_render_api import _clean, _storyboard  # noqa: F401 - fixture de limpeza

MEDIEVAL = (
    "Na Idade Média, o rei vivia no castelo enquanto os camponeses trabalhavam na vila. "
    "Os cavaleiros juravam lealdade ao reino e partiam para a batalha com espada e armadura. "
    "Nos mosteiros, os monges copiavam manuscritos à mão. E você, sobreviveria nessa época?"
)


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


def test_elenco_do_mundo_tem_desenho():
    for world, cast in WORLD_CASTS.items():
        assert world in WORLDS
        for c in cast["characters"]:
            assert c in CHARACTERS and c in art_characters.STYLE
        for p in cast["props"]:
            assert p in PROPS and p in ART_PROPS
        assert set(cast["neutral_characters"]) <= set(cast["characters"])
        assert set(cast["neutral_props"]) <= set(cast["props"])


def test_moderno_nao_usa_figurino_de_epoca():
    assert "king" not in characters_for(None) and "sword" not in props_for(None)
    assert "hacker" not in characters_for("medieval") and "phone" not in props_for("medieval")


def test_detecta_mundo_so_com_pistas_fortes():
    assert detect_world(MEDIEVAL) == "medieval"
    assert detect_world("O rei do futebol marcou dois gols.") is None
    assert resolve_theme("auto", MEDIEVAL) == "medieval"
    assert resolve_theme("medieval", "juros e inflação") == "medieval"
    assert resolve_theme("auto", "Banco Central sobe os juros.") == "money"


def test_personagem_e_objeto_dentro_do_mundo():
    assert pick_character("O rei mandou cobrar imposto.", "body", world="medieval") == "king"
    assert (
        pick_character("O hacker roubou a senha.", "body", world="medieval")
        in WORLD_CASTS["medieval"]["characters"]
    )
    assert pick_character("Nada a ver.", "body", world="medieval") == "peasant"
    assert pick_character("Será?", "hook", world="medieval") == "wizard"
    assert pick_prop("Ele ergueu a espada.", "scroll", world="medieval") == "sword"
    assert pick_prop("Mandou mensagem no celular.", "scroll", world="medieval") == "scroll"


def test_storyboard_medieval_so_tem_elenco_da_epoca():
    script = {"blocks": [{"id": "b1", "role": "hook", "narration": MEDIEVAL, "claims": []}]}
    scenes = build_scenes(script, news_mode=False, world="medieval")
    cast = WORLD_CASTS["medieval"]
    for s in scenes:
        for a in s["asset_requirements"]:
            kind, _, key = a.partition(":")
            assert key in (cast["characters"] if kind == "character" else cast["props"])


def test_recast_troca_elenco_e_mantem_layout():
    script = {"blocks": [{"id": "b1", "role": "hook", "narration": MEDIEVAL, "claims": []}]}
    modern = build_scenes(script, news_mode=False)
    new = recast_scenes(
        [{**s, "role": "hook" if i == 0 else "body"} for i, s in enumerate(modern)],
        world="medieval",
        news_mode=False,
    )
    assert len(new) == len(modern)
    for old, n in zip(modern, new, strict=True):
        assert len(old["asset_requirements"]) == len(n["asset_requirements"])
        for a in n["asset_requirements"]:
            assert a.split(":")[1] in WORLD_CASTS["medieval"]["characters"] + WORLD_CASTS["medieval"]["props"]


def test_locacoes_pelo_texto_sem_repetir_em_sequencia():
    texts = [
        "Abertura.",
        "A batalha começou e o exército avançou.",
        "Outra batalha, mais guerra.",
        "O rei falou do trono.",
        "Nada.",
        "Nada.",
    ]
    locs = pick_locations("medieval", texts)
    assert locs[0] == "medieval/castle"
    assert locs[1] == "medieval/battle"
    assert locs[2] != locs[1]
    assert locs[3] == "medieval/throne"
    assert all(a != b for a, b in zip(locs, locs[1:], strict=False))
    assert set(locs) <= world_keys() and set(locs) <= set(LOCATION_LABELS)


def test_api_troca_para_mundo_e_volta(client: TestClient) -> None:
    opts = client.get("/api/v1/animations/options").json()
    assert "medieval" in opts["world_casts"]
    assert any(c["value"] == "king" and c["world"] == "medieval" for c in opts["characters"])

    p = _storyboard(client)
    pid = p["id"]
    assert p["render"]["world"] is None and all(s["location"] is None for s in p["scenes"])

    p = client.put(f"/api/v1/animations/{pid}/theme", json={"theme": "medieval"}).json()
    assert p["render"]["theme_resolved"] == "medieval" and p["render"]["world"] == "medieval"
    cast = WORLD_CASTS["medieval"]
    for s in p["scenes"]:
        if s["layout"] != "sources_end":
            assert s["location"] in LOCATION_LABELS.values()
        for a in s["asset_requirements"]:
            assert a.split(":")[1] in cast["characters"] + cast["props"]

    prev = client.get(f"/api/v1/animations/{pid}/scenes/{p['scenes'][0]['id']}/preview")
    assert prev.status_code == 200

    p = client.put(f"/api/v1/animations/{pid}/theme", json={"theme": "tech"}).json()
    assert p["render"]["world"] is None
    for s in p["scenes"]:
        for a in s["asset_requirements"]:
            assert a.split(":")[1] not in ("king", "queen", "knight", "peasant", "monk", "wizard")


def test_api_auto_detecta_mundo_no_storyboard(client: TestClient) -> None:
    p = client.post(
        "/api/v1/animations", json={"input_type": "text", "text": MEDIEVAL, "rights_confirmed": True}
    ).json()
    pid = p["id"]
    assert client.post(f"/api/v1/animations/{pid}/script").status_code == 200
    assert client.post(f"/api/v1/animations/{pid}/script/approve").status_code == 200
    p = client.post(f"/api/v1/animations/{pid}/storyboard").json()
    assert p["render"]["theme"] == "auto" and p["render"]["world"] == "medieval"
    chars = {
        a.split(":")[1] for s in p["scenes"] for a in s["asset_requirements"] if a.startswith("character:")
    }
    assert chars and chars <= set(WORLD_CASTS["medieval"]["characters"])
