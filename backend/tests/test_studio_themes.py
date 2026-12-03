"""Fase 0.7C-3: cenários por assunto."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.studio import render as studio_render
from app.studio_art.compose import SceneRenderer, SceneSpec
from app.studio_art.themes import DEFAULT_THEME, THEMES, detect_theme, resolve_theme, theme_background
from tests.test_studio_render_api import TEXT, _clean, _storyboard  # noqa: F401 - fixture de limpeza


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


@pytest.mark.parametrize(
    ("text", "theme"),
    [
        ("O Banco Central subiu os juros e a inflação preocupa quem tem dívida.", "money"),
        ("Hospitais do SUS ampliam a vacina contra a dengue.", "health"),
        ("Incêndio deixa feridos; polícia investiga o crime.", "alert"),
        ("A seleção venceu o jogo e o time lidera o campeonato.", "sports"),
        ("O Congresso aprovou a lei e o presidente vai sancionar.", "politics"),
        ("Estudantes fazem a prova do Enem; a escola abre às 13h.", "education"),
        ("Hacker usa WhatsApp para roubar senha.", "tech"),
        ("Hoje o dia está bonito.", DEFAULT_THEME),
    ],
)
def test_detecta_tema(text, theme):
    assert detect_theme(text) == theme


def test_resolve_respeita_escolha_manual():
    assert resolve_theme("sports", "texto sobre juros e inflação") == "sports"
    assert resolve_theme("auto", "texto sobre juros e inflação") == "money"
    assert resolve_theme("inexistente", "nada") == DEFAULT_THEME


def test_cada_tema_tem_fundo_diferente():
    fundos = {theme_background(k, 90, 160).tobytes() for k in THEMES}
    assert len(fundos) == len(THEMES)


def test_cena_usa_o_tema():
    base = {"layout": "prop_focus", "asset_requirements": ["prop:coin"], "on_screen_text": "X"}
    a = SceneRenderer(SceneSpec.from_scene({**base, "theme": "money"}, duration=2), 90, 160).frame(1)
    b = SceneRenderer(SceneSpec.from_scene({**base, "theme": "alert"}, duration=2), 90, 160).frame(1)
    c = SceneSpec.from_scene({**base, "theme": "nao-existe"}, duration=2)
    assert a.tobytes() != b.tobytes() and c.theme == DEFAULT_THEME


def test_tema_entra_no_cache_da_cena():
    scene = {"layout": "prop_focus", "narration_text": "Oi", "asset_requirements": ["prop:coin"]}
    fp = studio_render._fingerprint  # noqa: SLF001
    kw = {"sources": [], "caption_style": "bold", "size": (90, 160), "fps": 15}
    assert fp({**scene, "theme": "money"}, **kw) != fp({**scene, "theme": "alert"}, **kw)


def test_api_de_cenario(client: TestClient) -> None:
    opts = client.get("/api/v1/animations/options").json()
    assert {t["value"] for t in opts["themes"] if t["group"] == "theme"} == set(THEMES)
    assert {t["value"] for t in opts["themes"] if t["group"] == "world"} == {"medieval", "city"}

    p = _storyboard(client)
    pid = p["id"]
    assert p["render"]["theme"] == "auto" and p["render"]["theme_resolved"] in THEMES

    p = client.put(f"/api/v1/animations/{pid}/theme", json={"theme": "sports"}).json()
    assert p["render"]["theme"] == "sports" and p["render"]["theme_resolved"] == "sports"
    assert all(s["render_status"] == "pending" for s in p["scenes"])

    res = client.put(f"/api/v1/animations/{pid}/theme", json={"theme": "praia"})
    assert res.status_code == 422 and res.json()["error"]["code"] == "invalid_theme"

    p = client.put(f"/api/v1/animations/{pid}/theme", json={"theme": "auto"}).json()
    assert p["render"]["theme"] == "auto"
    # a prévia sai com o cenário atual
    prev = client.get(f"/api/v1/animations/{pid}/scenes/{p['scenes'][0]['id']}/preview")
    assert prev.status_code == 200


def test_texto_do_exemplo_vira_tecnologia():
    assert detect_theme(TEXT) == "tech"
