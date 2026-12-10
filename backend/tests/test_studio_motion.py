"""Fase V-3: personagens vivos (piscar, gestos, reações, entrar/sair andando) e câmera."""

from __future__ import annotations

from app.services.studio.storyboard import add_continuity, build_story_scenes
from app.studio_art import character_image, looks
from app.studio_art.compose import WALK_SECONDS, SceneRenderer, SceneSpec, _Actor

W, H = 270, 480
LIA = looks.encode({"age": "child", "gender": "f", "hair": "ponytail"})


def test_piscar_e_gesto_mudam_o_desenho() -> None:
    for kind in (LIA, "woman", "man"):
        aberto = character_image(kind, 120)
        assert character_image(kind, 120, blink=True).tobytes() != aberto.tobytes()
        assert character_image(kind, 120, pose="explain").tobytes() != aberto.tobytes()


def test_ator_pisca_de_vez_em_quando_e_gesticula_falando() -> None:
    a = _Actor(LIA, 120, "neutral", False, True, seed=0.0)
    piscadas = sum(
        a.image(i / 30, False, False) is character_image(LIA, 120, False, "neutral", False, True, None)
        for i in range(300)
    )
    assert 2 <= piscadas <= 20  # ~4 piscadas em 10 s, cada uma com ~4 quadros
    calado = {id(a.image(i / 10, False, False)) for i in range(30)}
    falando = {id(a.image(i / 10, False, True)) for i in range(30)}
    assert len(falando) > len(calado)  # falando, alterna a pose
    bravo = _Actor(LIA, 120, "angry", False, True, seed=0.0)
    assert len({id(bravo.image(i / 10, False, True)) for i in range(30)}) <= 2  # bravo não gesticula


def test_entra_e_sai_andando_e_reage() -> None:
    a = _Actor(LIA, 120, "neutral", False, False, seed=0, side="left", enter=True, exit=True)
    assert a.offset(0, 4, W)[0] < -W * 0.5  # começa fora da tela, à esquerda
    assert abs(a.offset(WALK_SECONDS + 0.8, 4, W)[0]) < 1  # chegou
    assert a.offset(3.99, 4, W)[0] < -W * 0.5  # saiu pela esquerda
    b = _Actor(LIA, 120, "shocked", False, False, seed=0, side="right")
    assert b.offset(0.35, 4, W)[1] < -5  # pulinho de susto
    triste = _Actor(LIA, 120, "sad", False, False, seed=0)
    assert triste.offset(2, 4, W)[1] > 0  # murcha


def _scene(speaker: str, emotion: str = "neutral") -> SceneRenderer:
    reqs = ["character:woman", "partner:man", f"speaker:{speaker}", "name:Ana", "partner_name:Léo"]
    reqs += [f"emotion:{emotion}", f"partner_emotion:{emotion}"]
    spec = SceneSpec.from_scene(
        {"layout": "dialogue", "theme": "city/square", "asset_requirements": reqs},
        duration=3,
        words=[{"start": 0.0, "end": 2.5, "text": "oi"}],
    )
    return SceneRenderer(spec, W, H)


def test_camera_aproxima_de_quem_fala() -> None:
    r = _scene("right")
    assert r.focus is not None and r.focus[0] > W / 2
    assert r.zoom(0) == 1.0 and 1.04 < r.zoom(3) <= 1.07
    assert _scene("right", "shocked").zoom(1.0) > r.zoom(1.0) + 0.05  # susto: punch-in
    assert _scene("none").zoom(3) == 1.0  # narrador: câmera parada
    assert r.frame(2.0).size == (W, H)


def test_continuidade_entre_falas() -> None:
    story = {
        "cast": [
            {"key": "ana", "name": "Ana", "character": "woman", "voice": "edge-francisca"},
            {"key": "leo", "name": "Léo", "character": "man", "voice": "edge-antonio"},
        ],
        "narrator_voice": "edge-thalita",
        "beats": [
            {
                "id": "c1",
                "location": "city/home",
                "lines": [
                    {"speaker": "ana", "text": "Cheguei.", "show": ["ana"]},
                    {"speaker": "leo", "text": "Oi, Ana.", "show": ["ana", "leo"]},
                    {"speaker": "ana", "text": "Precisamos conversar.", "show": ["ana", "leo"]},
                    {"speaker": "narrator", "text": "Ele saiu sem dizer nada.", "show": ["ana"]},
                ],
            },
            {"id": "c2", "location": "city/street", "lines": [{"speaker": "leo", "text": "Ufa."}]},
        ],
    }
    cenas = build_story_scenes(story)
    motion = [
        [r for r in c["asset_requirements"] if r.split(":")[0] in ("enter", "exit", "stay", "move")]
        for c in cenas
    ]
    assert motion[0] == []  # 1ª fala: entrada normal
    assert motion[1] == [
        "enter:right",
        "move:left=center",
    ]  # o Léo chega; a Ana anda do centro para a esquerda
    assert motion[2] == ["stay:left+right", "exit:right"]  # os dois ficam; na próxima o Léo não está
    assert motion[3] == ["move:left=left"]  # a Ana volta a ficar sozinha: anda para o centro
    assert motion[4] == []  # outro lugar: sem continuidade
    assert add_continuity([]) == []


def test_quem_muda_de_lugar_anda_ate_la() -> None:
    reqs = [
        "character:woman",
        "partner:man",
        "speaker:right",
        "name:Ana",
        "partner_name:Léo",
        "move:left=center",
    ]
    spec = SceneSpec.from_scene(
        {"layout": "dialogue", "theme": "city/square", "asset_requirements": reqs}, duration=3
    )
    r = SceneRenderer(spec, W, H)
    ana = next(sp for sp in r.sprites if sp.actor is not None and sp.actor.side == "left")
    assert ana.entry == "none" and abs(ana.actor.move_dx - W * 0.23) < 1  # vem do centro (0,5) para 0,27
    assert ana.actor.offset(0, 3, W)[0] > W * 0.2 and abs(ana.actor.offset(1, 3, W)[0]) < 1
