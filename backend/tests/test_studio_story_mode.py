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
from app.services.studio.storyboard import build_story_scenes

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


ANALISE = {
    "summary": "Bia desconfia que Rui esconde algo.",
    "genre": "drama",
    "mood": "suspense",
    "setting": "casa da família",
    "characters": [
        {"name": "Bia", "gender": "f", "role": "esposa", "description": "curiosa"},
        {"name": "Rui", "gender": "m", "role": "marido", "description": "nervoso"},
    ],
    "conflict": "Um nome desconhecido no celular.",
    "missing": ["motivação do Rui"],
    "ideas": ["mostrar a Marta só no final"],
    "scene_plan": ["Sala: domingo comum", "Sala: a pergunta", "Praça: o encontro"],
}


def _ampliada(story: dict) -> dict:
    """Resposta da ampliação: as falas atuais + uma cena nova no começo e outra no fim."""
    beats = [
        {
            "location": "city/street",
            "lines": [
                {
                    "speaker": "narrator",
                    "layout": "dialogue",
                    "text": "Tudo começou numa manhã qualquer de sábado.",
                },
                {
                    "speaker": "narrator",
                    "layout": "dialogue",
                    "text": "Ninguém imaginava o que viria depois daquele dia.",
                },
            ],
        }
    ]
    for beat in story["beats"]:
        beats.append(
            {
                "location": beat["location"],
                "lines": [
                    {
                        # como a IA real: perde os detalhes da mensagem do celular
                        **{k: v for k, v in ln.items() if k not in ("message", "contact", "clock")},
                        "emotions": [{"who": k, "emotion": v} for k, v in (ln.get("emotions") or {}).items()],
                    }
                    for ln in beat["lines"]
                ],
            }
        )
    extra = [
        {"speaker": "narrator", "layout": "dialogue", "text": f"E a noite ficou ainda mais longa, parte {i}."}
        for i in range(8)
    ]
    beats.append({"location": "city/home_night", "lines": extra})
    return {
        "series": "outra",
        "episode_title": "outro",
        "cast": [
            {"key": c["key"], "name": c["name"], "character": c["character"], "gender": "f"}
            for c in story["cast"]
        ],
        "beats": beats,
    }


class _FakeGemini:
    """Responde como o Gemini conforme a passada: análise, escrita ou ampliação."""

    def __init__(self) -> None:
        self.prompts: list[str] = []
        self.current: dict | None = None
        self.mangle = False

    def __call__(self, req: httpx.Request) -> httpx.Response:
        prompt = json.loads(req.content)["contents"][0]["parts"][0]["text"]
        self.prompts.append(prompt)
        if "ANALISE antes" in prompt:
            data = ANALISE
        elif "AMPLIE" in prompt:
            current = json.loads(prompt.split("História atual (JSON):\n", 1)[1])
            data = _ampliada(current)
            if self.mangle:  # a IA reescreveu tudo
                for b in data["beats"]:
                    for ln in b["lines"]:
                        ln["text"] = "Fala completamente diferente " + ln["text"][::-1]
        else:
            data = _gemini_story()
        text = json.dumps(data)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})


@pytest.fixture
def gemini(monkeypatch: pytest.MonkeyPatch) -> _FakeGemini:
    monkeypatch.setattr(get_settings(), "script_provider", "gemini")
    monkeypatch.setattr(get_settings(), "gemini_api_key", SecretStr("k"))
    fake = _FakeGemini()
    monkeypatch.setattr(service, "http_transport", httpx.MockTransport(fake))
    return fake


def _texts(story: dict) -> list[str]:
    return [ln["text"] for b in story["beats"] for ln in b["lines"]]


def test_historia_com_gemini_e_proximo_episodio(client: TestClient, gemini: _FakeGemini) -> None:
    p = _create(client)
    p = client.post(f"/api/v1/animations/{p['id']}/script").json()
    script = p["script"]
    story = script["story"]
    assert script["provider"] == "gemini"
    # 1ª passada: análise; 2ª: escrita; 3ª: nova escrita (veio curta demais); 4ª: ampliação
    assert script["analysis"]["conflict"] == "Um nome desconhecido no celular."
    analise, escrita, de_novo, ampliacao = gemini.prompts[:4]
    assert de_novo == escrita
    assert "ANALISE antes" in analise and "Ana perdeu o emprego" in analise
    assert "ORIGINAL" in escrita and "ANÁLISE DA HISTÓRIA" in escrita and "motivação do Rui" in escrita
    assert "AMPLIE" in ampliacao and "Rui, quem é Marta?" in ampliacao
    assert any("ampliou" in n for n in script["notes"])
    assert story["episode"]["number"] == 1 and story["episode"]["title"] == "A mensagem"  # a ampliação mantém
    assert [c["voice"] for c in story["cast"]] == ["edge-francisca", "edge-antonio"]
    assert story["narrator_voice"] == "edge-thalita"
    # Fase V-2: sem look da IA, o personagem é montado pela descrição (gênero mantido)
    assert story["cast"][1]["character"].startswith("look:") and ";g=m;" in story["cast"][1]["character"]
    assert "Rui, quem é Marta?" in _texts(story) and len(story["beats"]) == 3
    rui = next(ln for b in story["beats"] for ln in b["lines"] if ln.get("prop"))
    assert rui["prop"] == "phone" and "clock" not in rui
    assert rui["speaker"] == "narrator"  # objeto/celular: quem narra é o narrador
    bia = next(ln for b in story["beats"] for ln in b["lines"] if ln["text"] == "Rui, quem é Marta?")
    assert bia["emotions"] == {"bia": "suspicious"}

    nxt = client.post(f"/api/v1/animations/{p['id']}/next-episode")
    assert nxt.status_code == 201
    n = nxt.json()
    assert n["id"] != p["id"] and n["objective"] == "story"
    assert n["script"]["story"]["episode"]["number"] == 2
    assert "Episódio anterior" in gemini.prompts[4] and "Rui, quem é Marta?" in gemini.prompts[3]


def test_melhorar_com_ia_mantem_as_falas(client: TestClient, gemini: _FakeGemini) -> None:
    p = _create(client)
    pid = p["id"]
    client.post(f"/api/v1/animations/{pid}/script")
    mine = _story()
    mine["cast"][0]["voice"] = "edge-thalita"  # escolhas do usuário ficam
    mine["narrator_voice"] = "edge-antonio-grave"
    p = client.patch(f"/api/v1/animations/{pid}/story", json={"story": mine}).json()
    before = p["story_seconds"]
    client.post(f"/api/v1/animations/{pid}/script/approve")

    p = client.post(f"/api/v1/animations/{pid}/story/improve").json()
    story = p["script"]["story"]
    assert p["story_seconds"] > before
    texts = _texts(story)
    assert all(t in texts for t in _texts(_story()))  # nenhuma fala do usuário sumiu
    assert texts.index("Você confia em mim?") < texts.index("Eu sabia que você viria.")
    assert story["cast"][0]["voice"] == "edge-thalita" and story["narrator_voice"] == "edge-antonio-grave"
    celular = next(
        ln for b in story["beats"] for ln in b["lines"] if ln["text"] == "O celular do Léo vibrou."
    )
    assert celular == _story()["beats"][0]["lines"][3]  # a fala antiga volta inteira (mensagem, hora, som)
    assert story["series"] == "O que a gente não conta" and story["episode"]["title"] == "O segredo"
    assert p["script_approved_at"] is None and p["scenes"] == []  # melhorar exige nova aprovação
    assert "melhorada com IA" in p["script"]["notes"][0]

    gemini.mangle = True
    res = client.post(f"/api/v1/animations/{pid}/story/improve")
    assert res.status_code == 502 and res.json()["error"]["code"] == "ai_changed_too_much"
    assert _texts(client.get(f"/api/v1/animations/{pid}").json()["script"]["story"]) == texts  # nada mudou


def test_historia_curta_demais_avisa(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """A IA respondeu pela metade (1 cena) e não ampliou: o usuário é avisado (não passa calado)."""
    monkeypatch.setattr(get_settings(), "script_provider", "gemini")
    monkeypatch.setattr(get_settings(), "gemini_api_key", SecretStr("k"))
    calls: list[str] = []

    def curta(req: httpx.Request) -> httpx.Response:
        prompt = json.loads(req.content)["contents"][0]["parts"][0]["text"]
        calls.append(prompt)
        if "ANALISE antes" in prompt:
            data = ANALISE
        elif "AMPLIE" in prompt:
            return httpx.Response(503, json={})
        else:
            data = {**_gemini_story(), "beats": _gemini_story()["beats"][:1]}
        text = json.dumps(data)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})

    monkeypatch.setattr(service, "http_transport", httpx.MockTransport(curta))
    p = _create(client)
    p = client.post(f"/api/v1/animations/{p['id']}/script").json()
    assert sum("Escreva o episódio" in c for c in calls) == 2  # tentou escrever de novo
    assert len(p["script"]["story"]["beats"]) == 1
    assert any("ficou curta" in n for n in p["script"]["notes"])


def test_melhorar_sem_ia_configurada(client: TestClient) -> None:
    p = _create(client)
    client.post(f"/api/v1/animations/{p['id']}/script")
    res = client.post(f"/api/v1/animations/{p['id']}/story/improve")
    assert res.status_code == 409 and res.json()["error"]["code"] == "ai_not_configured"


def test_analise_falha_e_a_escrita_segue(
    client: TestClient, gemini: _FakeGemini, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = gemini.__call__

    def sem_analise(req: httpx.Request) -> httpx.Response:
        if "ANALISE antes" in json.loads(req.content)["contents"][0]["parts"][0]["text"]:
            return httpx.Response(400, json={})
        return real(req)

    monkeypatch.setattr(service, "http_transport", httpx.MockTransport(sem_analise))
    p = _create(client)
    p = client.post(f"/api/v1/animations/{p['id']}/script").json()
    assert p["script"]["provider"] == "gemini" and p["script"]["analysis"] is None
    assert any("análise da IA não respondeu" in n for n in p["script"]["notes"])


def test_duracao_ate_120s(client: TestClient) -> None:
    opts = client.get("/api/v1/animations/options").json()
    assert 120 in opts["durations"] and opts["max_duration_seconds"] == 120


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


def test_textos_de_tela_cortam_no_fim_da_palavra() -> None:
    s = _story()
    s["episode"]["next"] = "No próximo episódio: Seu Jorge tenta gravar sua primeira dancinha"
    ep = st.normalize_story(s)["episode"]
    assert ep["next"] == "No próximo episódio: Seu Jorge tenta gravar sua primeira…"
    assert len(ep["next"]) <= 60


def test_mensagem_sem_texto_vira_celular_em_destaque() -> None:
    data = _gemini_story()
    data["beats"][0]["lines"].append(
        {"speaker": "bia", "layout": "phone_message", "text": "O celular tocou."}
    )
    line = st.normalize_story(st._from_gemini(data, 1))["beats"][0]["lines"][-1]
    assert line["layout"] == "prop_focus" and line["prop"] == "phone" and line["speaker"] == "narrator"


def test_ia_diz_quem_esta_em_cena() -> None:
    data = _gemini_story()
    data["beats"][0]["lines"][0]["show"] = ["bia"]  # a Bia sozinha na rua
    scenes = build_story_scenes(st.normalize_story(st._from_gemini(data, 1)))
    sozinha = scenes[1]  # 0 = abertura do episódio
    assert "name:Bia" in sozinha["asset_requirements"]
    assert any(a.startswith("character:look:") and ";g=f;" in a for a in sozinha["asset_requirements"])
    assert not any(a.startswith("partner:") for a in sozinha["asset_requirements"])
