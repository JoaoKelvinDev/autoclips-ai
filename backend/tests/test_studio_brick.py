"""Estilo boneco 3D: conferência do que a IA descreve, cortes, som e uma filmagem de verdade."""

import json

import httpx
import numpy as np
import pytest

from app.services.studio import brick, brick_writer
from app.studio_art.brick import acting, audio, creatures, film, people, spec
from app.studio_art.brick.engine import GraphicsError
from app.studio_art.brick.world import Giant, World

PART = {
    "shape": "caixa",
    "material": "madeira",
    "color": "#c86b4a",
    "x": 0,
    "y": 0,
    "z": 0,
    "w": 4,
    "h": 3,
    "d": 3,
}
BALL = {**PART, "shape": "esfera", "w": 6, "h": 7, "d": 6, "bone": "corpo", "cover": True}


def raw(**extra) -> dict:
    shot = {
        "cam": "medio",
        "look": "claro",
        "crowd": "festa",
        "giant": "acorda",
        "sound": "pop",
        "actors": [{"who": "ze", "do": "fala", "feel": "feliz", "prop": "pao"}],
    }
    return {
        "title": "Teste",
        "mood": "festa",
        "mood_end": "misterio",
        "narrator_is": "ze",
        "narrator_voice": "menino",
        "objects": [
            {"id": "casa", "place": "lados", "count": 1, "parts": [PART]},
            {"id": "torre", "place": "marco", "count": 1, "parts": [PART]},
            {"id": "pao", "place": "mao", "count": 1, "parts": [{**PART, "w": 0.4, "h": 0.3, "d": 0.2}]},
        ],
        "giant": {
            "name": "Bola",
            "size": 40,
            "parts": [BALL],
            "eyes": [{"x": 1, "y": 5, "z": 2.6, "size": 1}],
            "neck": {"x": 0, "y": 4, "z": 0},
            "cover": {"kind": "escamas", "colors": ["#3f9c7f"]},
        },
        "cast": [{"id": "ze", "name": "Zé", "age": "crianca", "voice": "menino"}],
        "lines": [
            {
                "who": "narrador",
                "text": "Aqui o morro | tem dois olhos.",
                "shots": [{**shot, "cam": "gigante"}, shot],
            },
            {"who": "ze", "text": "Ele piscou!", "shots": [shot]},
        ],
        **extra,
    }


def test_conferencia_aceita_lixo() -> None:
    s = spec.clean(
        {
            "lines": [
                {
                    "who": "ninguem",
                    "text": "Oi | você",
                    "shots": [{"cam": "x", "actors": [{"who": "fantasma"}]}],
                }
            ],
            "objects": [{"id": 1, "parts": [{"shape": "nada", "w": "muito", "color": "azul"}]}, "x"],
            "giant": {"parts": []},
            "cast": None,
        }
    )
    assert s["lines"][0]["who"] == "narrador"
    assert len(s["lines"][0]["shots"]) == len(s["lines"][0]["parts"])
    assert s["world"]["looks"]["claro"]
    json.dumps(s)


def test_um_plano_por_trecho() -> None:
    s = spec.clean(raw())
    shots = film.plan(s, brick.estimate(s))
    assert [q["cam"] for q in shots] == ["gigante", "medio", "medio"]
    assert shots[0]["start"] == 0
    assert all(a["end"] == b["start"] for a, b in zip(shots, shots[1:], strict=False))


def test_mundo_e_gigante() -> None:
    s = spec.clean(raw())
    w = World(s)
    assert "pao" in w.props
    assert {"casa", "torre"} <= set(w.focus)
    g = Giant(s["giant"], w)
    assert len(g.batch.p) > 100  # escamas espalhadas
    for state in spec.GIANT_STATES:
        assert np.isfinite(g.bones(state, 0.4, 1.0, 3.0)).all()


@pytest.mark.parametrize("body", sorted(creatures.BODIES))
def test_todo_corpo_combina_com_toda_parte(body: str) -> None:
    lists = [
        list(q)
        for q in (
            creatures.MUZZLES,
            creatures.MOUTHS,
            creatures.HEAD_EARS,
            creatures.ARMS,
            creatures.REARS,
            creatures.BACKS,
        )
    ]
    for i in range(10):
        muzzle, mouth, ears, arms, tail, back = (q[i % len(q)] for q in lists)
        d = {
            "body": body,
            "muzzle": muzzle,
            "mouth": mouth,
            "ears": ears,
            "arms": arms,
            "tail": tail,
            "back": back,
            "eyes": 1 + i % 3,
            "own_parts": [BALL],
            "extras": [{**PART, "at": "topo"}],
            "cover": {"kind": "penas", "colors": ["#aabbcc"]},
        }
        g = spec.clean_giant(d)
        assert len(g["parts"]) > 5
        assert len(g["eyes"]) == 1 + i % 3
    Giant(g, World(spec.clean(raw())))


@pytest.mark.parametrize("action", sorted(acting.ACTIONS))
def test_atuacoes(action: str) -> None:
    look = spec.clean(raw())["cast"][0]["look"]
    for t in (0.0, 0.5, 1.4):
        p = acting.pose(action, t, 0.3, "feliz", 1.5)
        p.pop("dz", None)
        assert np.isfinite(people.pose_bones(look, people.stand(0, 4, 0, 1), p)).all()


def test_cor_por_nome_e_peca_solta() -> None:
    assert spec.color("cinza claro") != spec.color("cinza escuro")
    assert spec.color("xyz", "#123456") == "#123456"
    parts = spec.clean_object({"id": "a", "parts": [PART, {**PART, "w": 1, "h": 1, "d": 1, "y": 3.9}]})[
        "parts"
    ]
    assert parts[1]["y"] < 3.1
    tower = {**PART, "shape": "cilindro", "w": 4, "d": 4, "h": 9}
    sweets = {**PART, "shape": "esfera", "w": 0.4, "h": 0.4, "d": 0.4, "y": 5, "n": 8, "ring": 3}
    assert spec.clean_object({"id": "a", "parts": [tower, sweets]})["parts"][1]["ring"] < 2.2


def test_retoma_do_que_ja_estava_pronto(tmp_path, monkeypatch) -> None:  # noqa: ANN001
    r = raw()
    for name, data in {
        "historia": {**r, "lines": [{"who": "narrador", "text": "Oi, gente boa."}]},
        "planos": {},
        "mundo": r["world"] if "world" in r else {},
        "gigante": r["giant"],
        "elenco": {},
        "objetos_0": r["objects"][:2],
        "objetos_1": r["objects"][2:],
    }.items():
        (tmp_path / f"{name}.json").write_text(json.dumps(data if name != "planos" else []), encoding="utf-8")
    monkeypatch.setattr(brick_writer, "ask", lambda *_a, **_k: pytest.fail("não devia pedir de novo"))
    out = brick_writer.compose("qualquer", store=tmp_path)
    assert out["notes"] == []
    assert out["script"]["giant"]["name"] == "Bola"


def test_som_sem_estouro() -> None:
    s = spec.clean(raw())
    shots = film.plan(s, brick.estimate(s))
    d = shots[-1]["end"]
    x = audio.mixdown(np.zeros(int(d * audio.SR)), shots, s["mood"], s["mood_end"], d)
    assert len(x) == int(d * audio.SR)
    assert 0.1 < np.abs(x).max() <= 0.9


def test_texto_falado_vem_sempre_da_historia() -> None:
    story = [
        {"who": "narrador", "text": "Aqui o morro tem dois olhos."},
        {"who": "ze", "text": "Ele piscou!"},
    ]
    board = [
        {"text": "aqui o morro | tem dois olhos", "shots": [{"cam": "geral"}, {"cam": "close"}]},
        {"text": "Outra coisa", "shots": [{"cam": "medio"}]},
    ]
    out = brick_writer._same_words(story, board)
    assert out[0]["text"].count("|") == 1
    assert out[1]["text"] == "Ele piscou!"


def test_ia_cria_tudo_e_falha_parcial_nao_derruba(monkeypatch) -> None:  # noqa: ANN001
    monkeypatch.setattr(brick_writer.time, "sleep", lambda _s: None)
    r = raw()
    story = {
        **r,
        "premise": "p",
        "style": "e",
        "setting": "s",
        "lines": [{"who": q["who"], "text": q["text"].replace(" |", "")} for q in r["lines"]],
        "giant": {"name": "Bola", "about": "redonda", "place": "atras"},
    }

    def answer(req: httpx.Request) -> httpx.Response:
        said = json.loads(req.content)["contents"][0]["parts"][0]["text"]
        if "roteirista" in said:
            data = story
        elif "diretor de animação" in said:
            data = {"lines": r["lines"]}
        elif "modelador" in said:
            data = {"objects": r["objects"]}
        elif "escultor" in said:
            return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "{quebrado"}]}}]})
        else:
            data = {}
        return httpx.Response(
            200, json={"candidates": [{"content": {"parts": [{"text": json.dumps(data)}]}}]}
        )

    from app.providers import gemini_client  # noqa: PLC0415

    class Key:
        def get_secret_value(self) -> str:
            return "x"

    real = gemini_client.get_settings()
    monkeypatch.setattr(
        gemini_client, "get_settings", lambda: real.model_copy(update={"gemini_api_key": Key()})
    )
    out = brick_writer.compose("um morro com olhos", transport=httpx.MockTransport(answer))
    assert out["script"]["giant"] is None
    assert any("gigante" in n for n in out["notes"])
    assert len(out["script"]["objects"]) == 3
    assert len(out["script"]["lines"][0]["parts"]) == 2


def test_filma_um_quadro(tmp_path) -> None:  # noqa: ANN001
    try:
        path = brick.sheet(raw(), tmp_path / "folha.jpg", cols=3, size=(108, 192), samples=2)
    except GraphicsError:
        pytest.skip("sem placa de vídeo com OpenGL 3.3")
    from PIL import Image  # noqa: PLC0415

    im = np.asarray(Image.open(path))
    assert im.shape == (192, 324, 3)
    assert im.std() > 15
