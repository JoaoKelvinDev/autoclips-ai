"""Fase V-2: personagens montados pela descrição da história."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import delete

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.errors import AppError
from app.core.ratelimit import create_limiter
from app.main import app
from app.models.animations import AnimationProject, AnimationScene, GeneratedAsset, SourceReference
from app.services.studio import cast as cast_service
from app.services.studio import scenery as sc
from app.services.studio import story as st
from app.studio_art import character_image, looks
from app.studio_art.characters import character_svg

LIA = looks.encode(
    {
        "age": "child",
        "gender": "f",
        "hair": "ponytail",
        "hair_color": "brown",
        "top": "hoodie",
        "extras": ["freckles"],
    }
)


@pytest.fixture(autouse=True)
def _clean() -> Iterator[None]:
    create_limiter.reset()
    with SessionLocal() as db:
        for model in (GeneratedAsset, AnimationScene, SourceReference, AnimationProject):
            db.execute(delete(model))
        db.commit()
    yield


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def _sem_fila(monkeypatch: pytest.MonkeyPatch) -> None:
    class _Q:
        backend_name = "fila"

        def enqueue(self, *_a: object) -> None:
            pass

    monkeypatch.setattr(sc, "get_dispatcher", lambda: _Q())


# --------------------------------------------------------------------------- looks
def test_look_ida_e_volta() -> None:
    lk = looks.decode(LIA)
    assert lk["a"] == "child" and lk["g"] == "f" and lk["h"] == "ponytail" and lk["x"] == ("freckles",)
    assert looks.encode(lk) == LIA
    assert looks.valid_key(LIA)
    assert not looks.valid_key("look:a=dragao")  # vira outro look ao normalizar
    assert not looks.valid_key("woman")


def test_look_corrige_valores_ruins() -> None:
    lk = looks.normalize(
        {
            "age": "bebe",
            "skin": "99",
            "hair": "moicano",
            "top_color": "roxo-neon",
            "extras": ["beard", "asas", "beard"],
        }
    )
    assert lk["a"] == "adult" and lk["s"] == len(looks.SKINS) - 1
    assert lk["h"] == "long"  # padrão para "f"
    assert lk["tc"] == looks.DEFAULT["tc"] and lk["x"] == ("beard",)
    crianca = looks.normalize({"age": "child", "gender": "m", "extras": ["beard", "glasses"]})
    assert crianca["x"] == ("glasses",)  # criança não tem barba


@pytest.mark.parametrize(
    ("texto", "idade"),
    [
        ("uma menina de 12 anos", "child"),
        ("garoto curioso", "child"),
        ("adolescente de 15 anos", "teen"),
        ("avó carinhosa", "elder"),
        ("vizinho de 35 anos", "adult"),
        ("vizinho", "adult"),
    ],
)
def test_idade_pela_descricao(texto: str, idade: str) -> None:
    assert looks.guess_age(texto) == idade


def test_look_sorteado_e_estavel_e_variado() -> None:
    a = looks.random_look("Lia", gender="f", age="child")
    assert a == looks.random_look("Lia", gender="f", age="child")
    todos = {looks.encode(looks.random_look(f"p{i}", gender="m")) for i in range(12)}
    assert len(todos) == 12
    fixo = looks.random_look("x", gender="m", base={"hair": "bald", "top_color": "red"})
    assert fixo["h"] == "bald" and fixo["tc"] == looks.COLORS["red"]


def _altura(img) -> int:  # noqa: ANN001
    box = img.getbbox()
    return box[3] - box[1]


def test_desenho_do_look() -> None:
    svg = character_svg(LIA, emotion="happy")
    assert svg.startswith("<svg") and "scale(0.74)" in svg
    adulto = looks.encode({"age": "adult", "gender": "f"})
    crianca = character_image(LIA, 150)
    grande = character_image(adulto, 150)
    assert crianca.size == grande.size  # mesmo quadro, pé no mesmo lugar
    assert _altura(crianca) < _altura(grande) * 0.85
    assert character_image(LIA, 150, True) != crianca  # boca aberta muda o desenho
    for key in looks.HAIRS:  # todo cabelo e toda peça de roupa desenham sem erro
        character_image(looks.encode({"hair": key, "age": "elder"}), 60)
    for top in looks.TOPS:
        character_image(looks.encode({"top": top, "extras": ["cap", "headphones", "scarf", "tie"]}), 60)


# --------------------------------------------------------------------------- história
def _gemini() -> dict:
    return {
        "series": "Cartas",
        "episode_title": "A cabana",
        "cast": [
            {"key": "narrador", "name": "Narrador", "gender": "f", "description": "voz"},
            {
                "key": "lia",
                "name": "Lia",
                "gender": "f",
                "description": "menina de 12 anos",
                "look": {
                    "age": "child",
                    "hair": "ponytail",
                    "skin": 3,
                    "top": "hoodie",
                    "top_color": "green",
                },
            },
            {"key": "theo", "name": "Theo", "gender": "m", "description": "vizinho de 40 anos"},
        ],
        "beats": [
            {
                "location": "city/home",
                "lines": [
                    {
                        "speaker": "narrador",
                        "layout": "dialogue",
                        "text": "Era tarde.",
                        "show": ["narrador", "lia"],
                    },
                    {"speaker": "lia", "layout": "dialogue", "text": "Que caixa é essa?"},
                ],
            }
        ],
    }


def test_idade_em_numero_vence_a_ia() -> None:
    data = _gemini()
    data["cast"][1]["look"]["age"] = "teen"  # a IA errou: "12 anos" é criança
    lia = st.normalize_story(st._from_gemini(data, 1))["cast"][0]
    assert lia["character"].startswith("look:a=child;")
    assert looks.explicit_age("homem de uns 40 anos") == "adult" and looks.explicit_age("vizinho") is None


def test_narrador_nao_entra_no_elenco() -> None:
    story = st.normalize_story(st._from_gemini(_gemini(), 1))
    assert [c["key"] for c in story["cast"]] == ["lia", "theo"]
    first = story["beats"][0]["lines"][0]
    assert first["speaker"] == "narrator" and first["show"] == ["lia"]
    lia, theo = story["cast"]
    assert lia["character"].startswith("look:a=child;g=f;s=3;") and ";h=ponytail;" in lia["character"]
    assert lia["description"] == "menina de 12 anos"
    assert theo["character"].startswith("look:a=adult;g=m;")  # sem look: montado pela descrição


def test_elenco_recusa_look_invalido() -> None:
    story = st.normalize_story(st._from_gemini(_gemini(), 1))
    story["cast"][0]["character"] = "look:qualquer-coisa"
    with pytest.raises(AppError):
        st.normalize_story(story)


# --------------------------------------------------------------------------- API
def _project(client: TestClient) -> str:
    p = client.post(
        "/api/v1/animations",
        json={
            "input_type": "text",
            "text": "Lia acha cartas.",
            "objective": "story",
            "rights_confirmed": True,
        },
    ).json()
    client.post(f"/api/v1/animations/{p['id']}/script")
    story = st.normalize_story(st._from_gemini(_gemini(), 1))
    client.patch(f"/api/v1/animations/{p['id']}/story", json={"story": story})
    return p["id"]


def test_fluxo_do_elenco(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    pid = _project(client)
    p = client.get(f"/api/v1/animations/{pid}").json()
    assert [c["key"] for c in p["cast"]] == ["lia", "theo"]
    assert p["cast"][0]["custom"] and p["cast"][0]["look"]["age"] == "child"
    assert "hair" in client.get("/api/v1/animations/options").json()["looks"]

    res = client.get(f"/api/v1/animations/{pid}/cast/lia/preview?emotion=shocked")
    assert res.status_code == 200 and res.headers["content-type"] == "image/png"
    assert client.get(f"/api/v1/animations/{pid}/cast/ninguem/preview").status_code == 404

    client.post(f"/api/v1/animations/{pid}/script/approve")
    client.post(f"/api/v1/animations/{pid}/storyboard")
    antes = client.get(f"/api/v1/animations/{pid}").json()
    velho = antes["script"]["story"]["cast"][0]["character"]

    # editor: muda só o cabelo; as cenas recebem o desenho novo, sem pedir nova aprovação
    p = client.patch(f"/api/v1/animations/{pid}/cast/lia", json={"look": {"hair": "afro"}}).json()
    novo = p["script"]["story"]["cast"][0]["character"]
    assert ";h=afro;" in novo and novo.startswith("look:a=child;")
    assert p["script_approved_at"] is not None and p["status"] == antes["status"]
    reqs = [r for s in p["scenes"] for r in s["asset_requirements"]]
    assert f"character:{novo}" in reqs and f"character:{velho}" not in reqs

    # redesenhar sem IA: sorteio, mantém idade e gênero, sempre diferente
    p = client.patch(f"/api/v1/animations/{pid}/cast/lia", json={"redraw": True}).json()
    outro = p["script"]["story"]["cast"][0]["character"]
    assert outro != novo and outro.startswith("look:a=child;g=f;")

    # redesenhar com IA
    monkeypatch.setattr(get_settings(), "gemini_api_key", SecretStr("k"))
    pedido: dict = {}

    def gemini_look(**kw: object) -> str:
        pedido.update(kw)
        return looks.encode({"age": "child", "gender": "f", "hair": "bun"})

    monkeypatch.setattr(st, "gemini_look", gemini_look)
    p = client.patch(
        f"/api/v1/animations/{pid}/cast/lia", json={"redraw": True, "description": "menina ruiva de 12 anos"}
    ).json()
    assert ";h=bun;" in p["script"]["story"]["cast"][0]["character"]
    assert pedido["description"] == "menina ruiva de 12 anos" and pedido["gender"] == "f"
    assert p["cast"][0]["description"] == "menina ruiva de 12 anos"


def test_personagem_pronto_ganha_look_no_editor(client: TestClient) -> None:
    pid = _project(client)
    with SessionLocal() as db:
        p = db.get(AnimationProject, pid)
        story = dict(p.script_json["story"])
        story["cast"] = [{**story["cast"][1], "character": "man"}]
        p.script_json = {**p.script_json, "story": story}
        db.commit()
    p = client.patch(f"/api/v1/animations/{pid}/cast/theo", json={"look": {"hair": "bald"}}).json()
    assert p["script"]["story"]["cast"][0]["character"].startswith("look:a=adult;g=m;")
    assert cast_service.member_gender({"character": "man", "voice": "edge-antonio"}) == "m"
