"""Fase 0.7F-3: modo história integrado (gerar, editar, aprovar, storyboard, próximo episódio)."""

from __future__ import annotations

import json
from collections.abc import Iterator

import httpx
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
from app.services.studio import jobs, service
from app.services.studio import story as st

PREMISSA = (
    "Ana perdeu o emprego e não contou ao marido. Léo vendeu o carro escondido. "
    "Uma mensagem anônima marca um encontro na praça."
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


def _story() -> dict:
    return {
        "series": "O que a gente não conta",
        "episode": {"number": 1, "title": "O segredo", "next": "Parte 2: a praça", "cta": "Comenta!"},
        "cast": [
            {"key": "ana", "name": "Ana", "character": "woman", "voice": "edge-francisca"},
            {"key": "leo", "name": "Léo", "character": "man", "voice": "edge-antonio"},
        ],
        "narrator_voice": "edge-thalita",
        "beats": [
            {
                "location": "city/home_night",
                "lines": [
                    {"speaker": "narrator", "text": "Naquela noite, ninguém dormiu."},
                    {"speaker": "ana", "text": "Você confia em mim?", "emotions": {"ana": "worried"}},
                    {"speaker": "leo", "text": "Claro. Por quê?", "emotions": {"leo": "suspicious"}},
                    {
                        "speaker": "narrator",
                        "layout": "phone_message",
                        "text": "O celular do Léo vibrou.",
                        "message": "Banco da praça. Venha sozinho.",
                        "contact": "Desconhecido",
                        "clock": "02:47",
                        "sfx": ["buzz"],
                    },
                ],
            },
            {
                "location": "city/square",
                "lines": [{"speaker": "ana", "text": "Eu sabia que você viria.", "sfx": ["stinger"]}],
            },
        ],
    }


def _create(client: TestClient) -> dict:
    res = client.post(
        "/api/v1/animations",
        json={
            "input_type": "text",
            "text": PREMISSA,
            "title": "O que a gente não conta",
            "objective": "story",
            "target_duration_seconds": 60,
            "rights_confirmed": True,
        },
    )
    assert res.status_code == 201
    return res.json()


def test_normalize_valida_catalogos() -> None:
    clean = st.normalize_story(_story())
    assert [b["id"] for b in clean["beats"]] == ["c1", "c2"]
    assert clean["beats"][0]["lines"][3]["clock"] == "02:47"
    for broken, msg in (
        ({"voice": "nao-existe"}, "voz"),
        ({"character": "dragao"}, "desenho"),
        ({"name": "  "}, "nome"),
    ):
        s = _story()
        s["cast"][0].update(broken)
        with pytest.raises(AppError, match=msg):
            st.normalize_story(s)
    s = _story()
    s["beats"][0]["location"] = "lua/cratera"
    with pytest.raises(AppError, match="lugar"):
        st.normalize_story(s)
    s = _story()
    s["beats"][0]["lines"][1]["speaker"] = "zeca"
    with pytest.raises(AppError, match="elenco"):
        st.normalize_story(s)
    s = _story()
    s["beats"][0]["lines"][3]["clock"] = "meia-noite"
    with pytest.raises(AppError, match="hora"):
        st.normalize_story(s)


def test_renomear_personagem_mantem_as_falas() -> None:
    s = _story()
    s["cast"][1]["key"] = "Léo Silva!"  # chave inválida: vira um slug e as falas acompanham
    for b in s["beats"]:
        for ln in b["lines"]:
            if ln["speaker"] == "leo":
                ln["speaker"] = "Léo Silva!"
    clean = st.normalize_story(s)
    key = clean["cast"][1]["key"]
    assert key == "leo"
    assert clean["beats"][0]["lines"][2]["speaker"] == "leo"


def test_fluxo_completo_sem_ia(client: TestClient) -> None:
    p = _create(client)
    pid = p["id"]
    p = client.post(f"/api/v1/animations/{pid}/script").json()
    script = p["script"]
    assert script["kind"] == "story" and script["provider"] == "template"
    narr = script["story"]["beats"][0]["lines"]
    assert [ln["speaker"] for ln in narr] == ["narrator"] * 3  # a premissa virou narração
    assert any("Ninguém fala" in w for w in p["script_warnings"])

    # o roteiro em blocos não serve para história
    res = client.patch(
        f"/api/v1/animations/{pid}/script", json={"blocks": [{"role": "hook", "narration": "x"}]}
    )
    assert res.json()["error"]["code"] == "is_story"

    res = client.patch(f"/api/v1/animations/{pid}/story", json={"story": {**_story(), "cast": []}})
    assert res.status_code == 422 and res.json()["error"]["code"] == "invalid_story"

    p = client.patch(f"/api/v1/animations/{pid}/story", json={"story": _story()}).json()
    assert p["script_problems"] == [] and p["story_seconds"] > 10
    assert p["script_approved_at"] is None
    p = client.post(f"/api/v1/animations/{pid}/script/approve").json()
    assert p["script_approved_at"]
    p = client.post(f"/api/v1/animations/{pid}/storyboard").json()
    layouts = [s["layout"] for s in p["scenes"]]
    assert layouts == [
        "episode_open",
        "dialogue",
        "dialogue",
        "dialogue",
        "phone_message",
        "dialogue",
        "continue_card",
    ]
    assert p["scene_problems"] == []
    # cada cena mostra o próprio lugar; a voz é a do personagem que fala
    assert p["scenes"][1]["location"] == "Sala (noite, chuva)" and p["scenes"][5]["location"] == "Praça"
    with SessionLocal() as db:
        proj = service.get_project(db, pid)
        voices = [d["voice"] for d in jobs.scene_dicts(proj)]
        assert voices[2] == "edge-francisca" and voices[3] == "edge-antonio" and voices[1] == "edge-thalita"
        # trocar o cenário não refaz o elenco da história
        before = [s.asset_requirements_json for s in sorted(proj.scenes, key=lambda x: x.scene_index)]
    client.put(f"/api/v1/animations/{pid}/theme", json={"theme": "medieval"})
    with SessionLocal() as db:
        proj = service.get_project(db, pid)
        assert [s.asset_requirements_json for s in sorted(proj.scenes, key=lambda x: x.scene_index)] == before

    # editar de novo desfaz aprovação e storyboard
    p = client.patch(f"/api/v1/animations/{pid}/story", json={"story": _story(), "title": "Novo"}).json()
    assert p["script_approved_at"] is None and p["scenes"] == [] and p["script"]["title"] == "Novo"


def test_opcoes_do_editor(client: TestClient) -> None:
    opts = client.get("/api/v1/animations/options").json()["story"]
    assert {x["value"] for x in opts["line_layouts"]} == {"dialogue", "phone_message", "prop_focus"}
    assert {"city/home_night", "city/square"} <= {x["value"] for x in opts["locations"]}
    assert {x["value"] for x in opts["sfx"]} == {"heartbeat", "stinger", "buzz", "thunder"}


def _gemini_story() -> dict:
    return {
        "series": "Segredos de família",
        "episode_title": "A mensagem",
        "next": "Parte 2: quem mandou?",
        "cta": "Comenta quem você acha!",
        "cast": [
            {"key": "bia", "name": "Bia", "character": "woman", "gender": "f"},
            {"key": "rui", "name": "Rui", "character": "inexistente", "gender": "m"},
        ],
        "beats": [
            {
                "location": "city/home",
                "lines": [
                    {"speaker": "narrator", "layout": "dialogue", "text": "Era um domingo comum."},
                    {
                        "speaker": "bia",
                        "layout": "dialogue",
                        "text": "Rui, quem é Marta?",
                        "emotions": [{"who": "bia", "emotion": "suspicious"}],
                    },
                    {
                        "speaker": "rui",
                        "layout": "prop_focus",
                        "prop": "objeto-que-nao-existe",
                        "text": "Ele escondeu o celular.",
                        "clock": "tarde",
                    },
                ],
            }
        ],
    }


def test_historia_com_gemini_e_proximo_episodio(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "script_provider", "gemini")
    monkeypatch.setattr(get_settings(), "gemini_api_key", SecretStr("k"))
    prompts: list[str] = []

    def ok(req: httpx.Request) -> httpx.Response:
        prompts.append(json.loads(req.content)["contents"][0]["parts"][0]["text"])
        text = json.dumps(_gemini_story())
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})

    monkeypatch.setattr(service, "http_transport", httpx.MockTransport(ok))
    p = _create(client)
    p = client.post(f"/api/v1/animations/{p['id']}/script").json()
    story = p["script"]["story"]
    assert p["script"]["provider"] == "gemini"
    assert story["episode"]["number"] == 1 and story["episode"]["title"] == "A mensagem"
    assert [c["voice"] for c in story["cast"]] == ["edge-francisca", "edge-antonio"]
    assert story["narrator_voice"] == "edge-thalita"
    assert story["cast"][1]["character"] == "man"  # desenho fora do catálogo → padrão pelo gênero
    rui = story["beats"][0]["lines"][2]
    assert rui["prop"] == "phone" and "clock" not in rui
    assert rui["speaker"] == "narrator"  # objeto/celular: quem narra é o narrador
    assert story["beats"][0]["lines"][1]["emotions"] == {"bia": "suspicious"}
    assert "ORIGINAL" in prompts[0] and "Ana perdeu o emprego" in prompts[0]

    nxt = client.post(f"/api/v1/animations/{p['id']}/next-episode")
    assert nxt.status_code == 201
    n = nxt.json()
    assert n["id"] != p["id"] and n["objective"] == "story"
    assert n["script"]["story"]["episode"]["number"] == 2
    assert "Episódio anterior" in prompts[1] and "Rui, quem é Marta?" in prompts[1]


def test_proximo_episodio_sem_ia_mantem_elenco(client: TestClient) -> None:
    p = _create(client)
    pid = p["id"]
    client.post(f"/api/v1/animations/{pid}/script")
    client.patch(f"/api/v1/animations/{pid}/story", json={"story": _story()})
    n = client.post(f"/api/v1/animations/{pid}/next-episode").json()
    story = n["script"]["story"]
    assert story["episode"]["number"] == 2 and story["series"] == "O que a gente não conta"
    assert [c["name"] for c in story["cast"]] == ["Ana", "Léo"]
    assert n["title"] == "O que a gente não conta — Episódio 2"
