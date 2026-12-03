"""Fase 0.7F-2: sala (dia/noite), celular com mensagem, sons de suspense e telas do episódio."""

from __future__ import annotations

from app.services.studio import render
from app.services.studio.catalog import LAYOUTS
from app.services.studio.render import PreparedScene
from app.services.studio.storyboard import build_story_scenes
from app.studio_art import sound
from app.studio_art.compose import SceneRenderer, SceneSpec
from app.studio_art.worlds import LOCATION_LABELS, location_for, pick_locations, world_keys

W, H = 270, 480

STORY = {
    "series": "O que a gente não conta",
    "episode": {
        "number": 3,
        "title": "As pistas",
        "next": "Parte 4: Terça, 9h",
        "cta": "Comenta: quem mandou?",
    },
    "cast": [
        {"key": "ana", "name": "Ana", "character": "woman", "voice": "edge-francisca"},
        {"key": "leo", "name": "Léo", "character": "man", "voice": "edge-antonio"},
    ],
    "narrator_voice": "edge-thalita",
    "beats": [
        {
            "id": "noite",
            "location": "city/home_night",
            "lines": [
                {"speaker": "ana", "text": "Você confia em mim?", "sfx": "heartbeat"},
                {
                    "speaker": "narrator",
                    "layout": "phone_message",
                    "message": "Banco da praça, terça, 9h. Venha sozinho.",
                    "contact": "Número desconhecido",
                    "clock": "02:47",
                    "text": "No meio da noite, o celular do Léo vibrou.",
                },
            ],
        }
    ],
}


def _assets(scene: dict) -> dict:
    return dict(str(a).split(":", 1) for a in scene["asset_requirements"])


def test_sala_de_dia_e_de_noite_registradas():
    assert {"city/home", "city/home_night"} <= world_keys()
    assert LOCATION_LABELS["city/home_night"] == "Sala (noite, chuva)"
    night = location_for("city/home_night", W, H)
    day = location_for("city/home", W, H)
    assert night.tint is not None and night.post is not None and day.tint is None
    # a noite é bem mais escura que o dia
    assert sum(night.frame(1.0).resize((1, 1)).getpixel((0, 0))) < sum(
        day.frame(1.0).resize((1, 1)).getpixel((0, 0))
    )


def test_relampago_clareia_o_quadro():
    night = location_for("city/home_night", W, H)
    base = night.frame(sound.LIGHTNING_FIRST)
    calmo = sum(night.finish(base.copy(), 1.0).resize((1, 1)).getpixel((0, 0)))
    clarao = sum(night.finish(base.copy(), sound.LIGHTNING_FIRST).resize((1, 1)).getpixel((0, 0)))
    assert clarao > calmo


def test_casa_detectada_pelo_texto():
    assert pick_locations("city", ["Naquela madrugada de chuva, ninguém dormiu."]) == ["city/home_night"]


def test_episodio_ganha_abertura_e_continua():
    scenes = build_story_scenes(STORY)
    assert [s["layout"] for s in scenes] == ["episode_open", "dialogue", "phone_message", "continue_card"]
    abertura = _assets(scenes[0])
    assert abertura["series"] == "O que a gente não conta" and abertura["episode"] == "Episódio 3"
    assert abertura["title"] == "As pistas" and abertura["sfx"] == "stinger"
    assert abertura["voice"] == "edge-thalita" and abertura["location"] == "city/home_night"
    fim = _assets(scenes[-1])
    assert fim["next"] == "Parte 4: Terça, 9h" and fim["cta"] == "Comenta: quem mandou?"
    celular = _assets(scenes[2])
    assert celular["message"] == "Banco da praça, terça, 9h. Venha sozinho." and celular["clock"] == "02:47"
    assert _assets(scenes[1])["sfx"] == "heartbeat"
    assert all(s["layout"] in LAYOUTS for s in scenes)


def test_telas_da_historia_desenham():
    for scene in build_story_scenes(STORY):
        sc = {**scene, "theme": _assets(scene)["location"]}
        frame = SceneRenderer(SceneSpec.from_scene(sc, duration=3.0), W, H).frame(1.0)
        assert frame.size == (W, H)


def test_celular_com_foto():
    sc = {
        "layout": "phone_message",
        "theme": "city/square",
        "asset_requirements": ["message:Agora vamos falar de 2016.", "photo:city/square"],
    }
    spec = SceneSpec.from_scene(sc, duration=3.0)
    assert spec.story == {"message": "Agora vamos falar de 2016.", "photo": "city/square"}
    assert SceneRenderer(spec, W, H).frame(0.3).size == (W, H)


def test_sons_da_historia_entram_na_trilha():
    scenes = build_story_scenes(STORY)
    prepared = [
        PreparedScene(i, {**s, "theme": _assets(s)["location"]}, 6.0, [], None, "x")
        for i, s in enumerate(scenes)
    ]
    events = render.sfx_events(prepared)
    names = [n for _, n in events]
    assert names.count("stinger") == 2  # abertura e “continua”
    assert names.count("heartbeat") >= 6  # repete durante a cena tensa
    assert "buzz" in names  # celular vibrando
    assert "thunder" in names  # sala à noite: trovão depois do relâmpago
    trilha = sound.sfx_track(events, 24.5)
    assert abs(trilha).max() <= 1.0
