"""Fase 0.7E-3: mundo Cidade ligado à detecção, ao storyboard, à API e ao render."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.studio.catalog import cast_world, characters_for, props_for
from app.services.studio.storyboard import build_scenes
from app.studio_art.themes import resolve_theme
from app.studio_art.worlds import LOCATION_LABELS, detect_world, pick_locations
from tests.test_studio_render_api import _clean, _storyboard  # noqa: F401 - fixture de limpeza

CITY = (
    "Seis da manhã: a avenida já está parada e o ônibus não chega. "
    "No escritório, a reunião começa com metade da equipe atrasada. "
    "Na escola, os alunos fazem prova enquanto o professor espera quem falta. "
    "No hospital, o plantão não para. E à tarde, a praça do bairro vira o respiro de todo mundo. "
    "E você, como é o seu dia na cidade?"
)


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


def test_cidade_so_com_pistas_fortes_de_lugar():
    assert detect_world(CITY) == "city"
    # Notícia de saúde fala de hospital, mas é um lugar só: continua no fundo “Saúde”.
    saude = "O hospital ampliou a vacina. No hospital, a fila caiu. O hospital do SUS atende 24 horas."
    assert detect_world(saude) is None
    assert resolve_theme("auto", saude) == "health"
    assert resolve_theme("auto", CITY) == "city"
    assert resolve_theme("city", "juros e inflação") == "city"


def test_medieval_vence_a_cidade():
    texto = "Na Idade Média, o rei saía do castelo; o cavaleiro guardava a rua e a praça da vila."
    assert detect_world(texto) == "medieval"


def test_elenco_da_cidade_e_o_moderno():
    assert cast_world("city") is None and cast_world("medieval") == "medieval"
    script = {"blocks": [{"id": "b1", "role": "hook", "narration": CITY, "claims": []}]}
    a = build_scenes(script, news_mode=False, world="city")
    chars = {x.split(":")[1] for s in a for x in s["asset_requirements"] if x.startswith("character:")}
    props = {x.split(":")[1] for s in a for x in s["asset_requirements"] if x.startswith("prop:")}
    assert props <= set(props_for(None))
    # na cidade, a palavra da tela prefere nomes de lugar
    assert {"AVENIDA", "ESCRITÓRIO", "ESCOLA"} & {s["on_screen_text"] for s in a}
    assert chars <= set(characters_for(None))


def test_locacoes_da_cidade_pelo_texto():
    locs = pick_locations(
        "city",
        [
            "Bom dia!",
            "A campanha de vacina chegou ao posto de saúde.",
            "Os alunos voltaram para a sala de aula.",
            "Nada demais.",
        ],
    )
    assert locs[0] == "city/street"
    assert locs[1] == "city/hospital"
    assert locs[2] == "city/school"
    assert locs[3] in {"city/street", "city/office", "city/square"}
    assert set(locs) <= set(LOCATION_LABELS)


def test_api_cidade(client: TestClient) -> None:
    p = _storyboard(client)
    pid = p["id"]
    antes = [s["asset_requirements"] for s in p["scenes"]]

    p = client.put(f"/api/v1/animations/{pid}/theme", json={"theme": "city"}).json()
    assert p["render"]["world"] == "city"
    # moderno → cidade: o elenco é o mesmo, nada de trocar personagens (preserva edições)
    assert [s["asset_requirements"] for s in p["scenes"]] == antes
    assert all(s["location"] in LOCATION_LABELS.values() for s in p["scenes"])
    prev = client.get(f"/api/v1/animations/{pid}/scenes/{p['scenes'][1]['id']}/preview")
    assert prev.status_code == 200

    # cidade → medieval: aí sim o elenco muda
    p = client.put(f"/api/v1/animations/{pid}/theme", json={"theme": "medieval"}).json()
    assert [s["asset_requirements"] for s in p["scenes"]] != antes


def test_lugar_dito_pelo_nome_pode_repetir():
    locs = pick_locations("city", ["Começa na rua.", "A avenida está parada e o ônibus não chega."])
    assert locs == ["city/street", "city/street"]
    # assunto sem nome de lugar não repete (medieval: “batalha” é assunto, não lugar)
    med = pick_locations("medieval", ["A batalha começou.", "Outra batalha, mais guerra."])
    assert med[0] != med[1]
