"""Novela das frutas: roteiros coerentes com elenco, vozes, cenários e duração de vídeo curto."""

import numpy as np
import pytest

from app.studio_art.brick import fruit, fruit_film, fruit_sets
from app.studio_art.brick.fruit_stories import STORIES


@pytest.mark.parametrize("name", STORIES)
def test_story_is_consistent(name):
    story = STORIES[name]()
    for d in story["cast"].values():
        assert d["fruta"] in fruit.FRUITS
        assert d.get("voz") is None or d["voz"] in story["voices"]
    for q in story["shots"]:
        assert hasattr(fruit_sets, q["set"].split(":")[0])
        assert q["set"] in story["ambience"]
        on_screen = [a["who"] for a in q["actors"]]
        assert all(w in story["cast"] for w in on_screen if isinstance(w, str))
        if q.get("say"):  # quem fala está em cena e tem voz
            assert q["say"][0] in on_screen
            assert story["cast"][q["say"][0]]["voz"] in story["voices"]
        else:
            assert q["dur"] > 0
    assert story["shots"][-1]["card"] == "CONTINUA..."


@pytest.mark.parametrize("name", STORIES)
def test_plan_has_no_gaps(name):
    story = STORIES[name]()
    shots = fruit_film.plan(story, fruit_film._guess(story))
    assert all(a["end"] == pytest.approx(b["start"]) for a, b in zip(shots, shots[1:], strict=False))
    assert 45 < shots[-1]["end"] < 90


def test_every_action_gives_finite_bones():
    d = {"fruta": "laranja", "blusa": ("#1d62c9", 1)}
    for do in (
        "sentado",
        "caminha",
        "chuta",
        "deitado",
        "mopa",
        "peito",
        "estende",
        "tosse",
        "aplaude",
        "grita",
        "oferece",
    ):
        a = {"do": do, "f": 0.3, "feel": "calmo"}
        p = fruit_film.pose(a, 0.5, 2.0, True, 0.6)
        assert np.isfinite(fruit.bones(d, np.eye(4), p)).all(), do
