"""Fase H-3: cenários prontos do dia a dia (quarto, cozinha, lanchonete, carro, praia, mercado, parque)."""

from __future__ import annotations

import pytest

from app.services.studio import story as st
from app.studio_art.places import PLACES
from app.studio_art.worlds import LOCATION_LABELS, location_for, pick_locations, world_keys

NEW = [f"city/{k}" for k in PLACES]


@pytest.mark.parametrize("key", NEW)
def test_cenario_desenha_e_se_mexe(key: str) -> None:
    loc = location_for(key, 270, 480)
    assert loc is not None and LOCATION_LABELS[key]
    a, b = loc.frame(0.3), loc.frame(1.7)
    assert a.size == (270, 480)
    assert a.tobytes() != b.tobytes()  # cada lugar tem algo animado


def test_registrados_e_oferecidos_a_ia() -> None:
    assert set(NEW) <= world_keys()
    text = st._catalog_text()  # noqa: SLF001
    for key in NEW:
        assert key in text


def test_lugar_dito_no_texto_escolhe_o_cenario() -> None:
    falas = ["Fomos à praia no domingo.", "Depois, na cozinha, o fogão quebrou.", "Paramos na lanchonete."]
    assert pick_locations("city", falas) == ["city/beach", "city/kitchen", "city/diner"]


def test_historia_aceita_os_cenarios_novos() -> None:
    story = st.normalize_story(
        {
            "cast": [{"key": "bia", "name": "Bia", "character": "woman", "voice": "edge-francisca"}],
            "narrator_voice": "edge-thalita",
            "beats": [{"location": key, "lines": [{"speaker": "bia", "text": "Oi!"}]} for key in NEW],
        }
    )
    assert [b["location"] for b in story["beats"]] == NEW
