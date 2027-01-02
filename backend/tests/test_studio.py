from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, datetime

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import delete

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.ratelimit import create_limiter
from app.main import app
from app.models.animations import AnimationProject, AnimationScene, GeneratedAsset, SourceReference
from app.models.news import NewsArticle, NewsCluster, NewsSource
from app.models.trends import TrendingVideo, TrendSource
from app.services.studio import service
from app.services.studio.storyboard import keyword

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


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


def _cluster(
    titles: list[tuple[str, str, str]], topic: str | None = None, verification: str = "multi_source"
) -> str:
    """titles = [(publisher, title, content_hash)]"""
    with SessionLocal() as db:
        src = db.query(NewsSource).filter_by(source_key="rss:teste").one_or_none()
        if src is None:
            src = NewsSource(
                source_key="rss:teste",
                provider_name="publisher_rss",
                source_kind="rss",
                publisher_name="Teste",
                base_url="https://x",
                status="active",
                configuration_json={},
            )
            db.add(src)
            db.flush()
        cluster = NewsCluster(
            canonical_topic=topic or titles[0][1],
            first_seen_at=NOW,
            last_seen_at=NOW,
            verification_status=verification,
            source_count=len(titles),
        )
        db.add(cluster)
        db.flush()
        for i, (pub, title, h) in enumerate(titles):
            db.add(
                NewsArticle(
                    source_id=src.id,
                    canonical_url=f"https://{pub.lower().replace(' ', '')}.com/{cluster.id}/{i}",
                    title=title,
                    publisher_name=pub,
                    published_at=NOW,
                    discovered_at=NOW,
                    content_hash=h,
                    cluster_id=cluster.id,
                )
            )
        db.commit()
        return cluster.id


AIDS = [
    ("Agência Brasil", "Aids: em 40 anos, Brasil registra queda em infecções, casos e mortes", "h1"),
    ("UOL", "Aids: em 40 anos, Brasil registra queda em infecções, casos e mortes", "h2"),  # mesma manchete
    (
        "Portal Cópia",
        "Aids: em 40 anos, Brasil registra queda em infecções, casos e mortes",
        "h1",
    ),  # republicação
    ("Folha de S.Paulo", "Brasil registra primeira queda de HIV, Aids e mortes em 40 anos", "h3"),
    ("Poder360", "Brasil tem queda simultânea em casos de HIV, aids e mortes pela doença", "h4"),
]


def test_news_flow_script_approval_storyboard(client: TestClient) -> None:
    cid = _cluster(AIDS)
    assert (
        client.post(
            "/api/v1/animations", json={"input_type": "news_cluster", "news_cluster_id": cid}
        ).status_code
        == 422
    )
    res = client.post(
        "/api/v1/animations",
        json={
            "input_type": "news_cluster",
            "news_cluster_id": cid,
            "rights_confirmed": True,
            "target_duration_seconds": 30,
        },
    )
    assert res.status_code == 201, res.text
    p = res.json()
    pubs = [s["publisher"] for s in p["sources"]]
    assert "Portal Cópia" not in pubs  # republicação não vira fonte
    assert len(pubs) == len(set(pubs)) == 4
    assert all(s["excerpt"] is None for s in p["sources"])  # só manchete, nada do texto do veículo
    assert p["status"] == "draft" and p["sensitive"] is True  # "mortes"

    pid = p["id"]
    assert client.post(f"/api/v1/animations/{pid}/storyboard").status_code == 409  # sem roteiro
    p = client.post(f"/api/v1/animations/{pid}/script").json()
    assert p["status"] == "script_ready" and p["script"]["provider"] == "template"
    blocks = p["script"]["blocks"]
    assert [b["role"] for b in blocks] == ["hook", "context", "impact", "closing"]
    assert AIDS[0][1] in blocks[0]["narration"]
    assert blocks[1]["narration"].count("Aids: em 40 anos") == 0  # não repete a mesma manchete
    source_ids = {s["id"] for s in p["sources"]}
    for b in blocks:
        for c in b["claims"]:
            assert set(c["source_reference_ids"]) <= source_ids and c["source_reference_ids"]
    assert "4 veículos diferentes" in blocks[2]["narration"]

    assert (
        client.post(f"/api/v1/animations/{pid}/storyboard").json()["error"]["code"] == "script_not_approved"
    )
    assert client.post(f"/api/v1/animations/{pid}/script/approve").status_code == 200
    p = client.post(f"/api/v1/animations/{pid}/storyboard").json()
    assert p["status"] == "storyboard_ready" and p["scene_problems"] == []
    scenes = p["scenes"]
    assert scenes[0]["layout"] == "title_card" and scenes[-1]["layout"] == "sources_end"
    screens = [s["on_screen_text"] for s in scenes]
    assert "40 ANOS" in screens and "E VOCÊ?" in screens
    assert not any(t and ("AGÊNCIA" in t or "360" in t or "01" == t) for t in screens)
    for s in scenes[:-1]:
        assert len(s["narration_text"].split()) / 2.6 <= s["duration_seconds"] + 0.3

    # Editar uma cena: personagem/objeto/layout validados; volta a precisar de render.
    sid = scenes[1]["id"]
    bad = client.patch(f"/api/v1/animations/{pid}/scenes/{sid}", json={"prop": "unicornio"})
    assert bad.status_code == 422
    p = client.patch(
        f"/api/v1/animations/{pid}/scenes/{sid}",
        json={"character": "happy", "prop": "hospital", "on_screen_text": "QUEDA", "duration_seconds": 5},
    ).json()
    edited = next(s for s in p["scenes"] if s["id"] == sid)
    assert "character:happy" in edited["asset_requirements"] and edited["on_screen_text"] == "QUEDA"

    # Editar o roteiro desfaz a aprovação e o storyboard.
    blocks[1]["claims"][0]["source_reference_ids"].append("id-inventado")
    p = client.patch(f"/api/v1/animations/{pid}/script", json={"blocks": blocks}).json()
    assert p["script_approved_at"] is None and p["scenes"] == []
    assert "id-inventado" not in json.dumps(p["script"])

    cost = client.post(f"/api/v1/animations/{pid}/estimate-cost").json()
    assert cost["total_estimated_usd"] == 0 and cost["paid_generation_enabled"] is False
    assert client.get("/api/v1/animations").json()["total"] == 1
    assert client.delete(f"/api/v1/animations/{pid}").status_code == 204
    with SessionLocal() as db:
        assert db.query(SourceReference).count() == 0


def test_single_source_is_flagged(client: TestClient) -> None:
    cid = _cluster(
        [("g1", "Aneel prorroga prazo para regularizar benefício", "x1")], verification="single_source"
    )
    p = client.post(f"/api/v1/trends/news/{cid}/create-animation").json()
    p = client.post(f"/api/v1/animations/{p['id']}/script").json()
    impact = next(b for b in p["script"]["blocks"] if b["role"] == "impact")
    assert "confirmação independente" in impact["narration"] and impact["uncertainty"]
    assert p["sensitive"] is False


def test_text_and_topic_inputs(client: TestClient) -> None:
    text = (
        "Você sabia que dá para proteger suas contas em dois minutos? Use uma senha diferente em cada site. "
        "Ative a verificação em duas etapas. Assim, mesmo que vazem sua senha, ninguém entra. Fica a dica!"
    )
    p = client.post(
        "/api/v1/animations", json={"input_type": "text", "text": text, "rights_confirmed": True}
    ).json()
    p = client.post(f"/api/v1/animations/{p['id']}/script").json()
    blocks = p["script"]["blocks"]
    assert (
        blocks[0]["role"] == "hook"
        and blocks[-1]["role"] == "closing"
        and blocks[-1]["narration"] == "Fica a dica!"
    )
    assert all(c["confidence"] == "user_provided" for b in blocks for c in b["claims"])
    assert p["script_problems"] == []

    topic = client.post(
        "/api/v1/animations", json={"input_type": "topic", "text": "Golpe do Pix", "rights_confirmed": True}
    ).json()
    topic = client.post(f"/api/v1/animations/{topic['id']}/script").json()
    assert topic["script_problems"]  # esqueleto vazio: precisa escrever antes de aprovar
    assert client.post(f"/api/v1/animations/{topic['id']}/script/approve").status_code == 422


def test_style_and_duration_validation(client: TestClient) -> None:
    base = {"input_type": "text", "text": "Uma frase. Outra frase.", "rights_confirmed": True}
    assert (
        client.post("/api/v1/animations", json={**base, "visual_style": "stylized_3d"}).json()["error"][
            "code"
        ]
        == "style_unavailable"
    )
    assert client.post("/api/v1/animations", json={**base, "target_duration_seconds": 200}).status_code == 422
    opts = client.get("/api/v1/animations/options").json()
    assert {s["value"] for s in opts["styles"] if s["available"]} == {
        "cartoon_2d",
        "motion_graphics",
        "maquete_3d",
        "boneco_3d",
        "frutas_reais",
    }
    assert opts["paid_generation_enabled"] is False


def test_trending_video_input(client: TestClient) -> None:
    with SessionLocal() as db:
        src = db.query(TrendSource).filter_by(platform="youtube").one_or_none()
        if src is None:
            src = TrendSource(platform="youtube", provider_name="t", status="active", configuration_json={})
            db.add(src)
            db.flush()
        v = TrendingVideo(
            source_id=src.id,
            platform_video_id="abcdefghijk",
            canonical_url="https://www.youtube.com/watch?v=abcdefghijk",
            title="Como montar um PC gamer barato",
            creator_name="Canal Tech",
            available_metrics_json={"views": 1234567},
        )
        db.add(v)
        db.commit()
        vid = v.id
    p = client.post(
        "/api/v1/animations",
        json={"input_type": "trending_video", "trending_video_id": vid, "rights_confirmed": True},
    ).json()
    p = client.post(f"/api/v1/animations/{p['id']}/script").json()
    narr = " ".join(b["narration"] for b in p["script"]["blocks"])
    assert "Canal Tech" in narr and "1.234.567 visualizações" in narr
    assert p["script_problems"]  # bloco de comentário original precisa ser escrito


def test_url_input_reads_only_metadata(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    page = (
        '<html><head><title>Ignorado</title><meta property="og:title" content="Nova regra do Pix começa hoje">'
        '<meta property="og:description" content="Banco Central muda limite noturno."><meta property="og:site_name" '
        'content="Portal X"></head><body>TEXTO INTEGRAL QUE NÃO PODE SER COPIADO</body></html>'
    )

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/pdf":
            return httpx.Response(200, content=b"%PDF", headers={"Content-Type": "application/pdf"})
        return httpx.Response(200, text=page, headers={"Content-Type": "text/html; charset=utf-8"})

    monkeypatch.setattr(service, "http_transport", httpx.MockTransport(handler))
    monkeypatch.setattr(service, "url_validator", lambda u: u)
    p = client.post(
        "/api/v1/animations", json={"input_type": "url", "url": "https://x.com/pix", "rights_confirmed": True}
    ).json()
    assert (
        p["sources"][0]["title"] == "Nova regra do Pix começa hoje"
        and p["sources"][0]["publisher"] == "Portal X"
    )
    p = client.post(f"/api/v1/animations/{p['id']}/script").json()
    narr = " ".join(b["narration"] for b in p["script"]["blocks"])
    assert "Segundo Portal X" in narr and "TEXTO INTEGRAL" not in narr
    res = client.post(
        "/api/v1/animations", json={"input_type": "url", "url": "https://x.com/pdf", "rights_confirmed": True}
    )
    assert res.status_code == 422 and res.json()["error"]["code"] == "not_html"


def test_url_blocks_internal_addresses(client: TestClient) -> None:
    res = client.post(
        "/api/v1/animations",
        json={"input_type": "url", "url": "http://127.0.0.1/admin", "rights_confirmed": True},
    )
    assert res.status_code == 422 and res.json()["error"]["code"] == "blocked_destination"


def _gemini_reply(source_ids: list[str]) -> dict:
    script = {
        "title": "Aids em queda no Brasil",
        "blocks": [
            {
                "role": "hook",
                "narration": "O Brasil registrou queda nos casos de Aids.",
                "on_screen_text": "AIDS",
                "claims": [{"text": "queda nos casos", "source_ids": [source_ids[0], source_ids[1]]}],
            },
            {
                "role": "closing",
                "narration": "E você, sabia disso?",
                "claims": [{"text": "afirmação inventada", "source_ids": ["S99"]}],
            },
        ],
    }
    return {"candidates": [{"content": {"parts": [{"text": json.dumps(script)}]}}]}


def test_gemini_script_validates_sources(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "script_provider", "gemini")
    monkeypatch.setattr(get_settings(), "gemini_api_key", SecretStr("k"))
    cid = _cluster(AIDS)
    p = client.post(
        "/api/v1/animations",
        json={"input_type": "news_cluster", "news_cluster_id": cid, "rights_confirmed": True},
    ).json()
    ids = [s["id"] for s in p["sources"]]
    calls: list[httpx.Request] = []

    def ok(req: httpx.Request) -> httpx.Response:
        calls.append(req)
        return httpx.Response(200, json=_gemini_reply(ids))

    monkeypatch.setattr(service, "http_transport", httpx.MockTransport(ok))
    p = client.post(f"/api/v1/animations/{p['id']}/script").json()
    assert p["script"]["provider"] == "gemini" and p["script"]["title"] == "Aids em queda no Brasil"
    hook, closing = p["script"]["blocks"]
    assert hook["claims"][0]["confidence"] == "corroborated"
    assert (
        closing["claims"][0]["source_reference_ids"] == []
        and closing["claims"][0]["confidence"] == "unverified"
    )
    assert any("fonte inexistente" in n for n in p["script"]["notes"])
    assert "Há afirmações sem fonte no roteiro." in p["script_warnings"]
    prompt = json.loads(calls[0].content)["contents"][0]["parts"][0]["text"]
    assert ids[0] in prompt and "não invente" in prompt

    monkeypatch.setattr(
        service, "http_transport", httpx.MockTransport(lambda r: httpx.Response(429, json={}))
    )
    p = client.post(f"/api/v1/animations/{p['id']}/script").json()
    assert p["script"]["provider"] == "template" and any("roteiro local" in n for n in p["script"]["notes"])


def test_keyword_rules() -> None:
    assert keyword("Você sabia que 80% das contas usam senhas repetidas?") == "80%"
    assert keyword("A notícia foi publicada por Agência Brasil em 01/12/2026.", ("Agência Brasil",)) is None
    kw = keyword("Segundo Poder360: Brasil tem queda simultânea", ("Poder360",))
    assert kw == "SIMULTÂNEA" and "360" not in kw  # nome do veículo nunca vira texto de tela
    assert keyword("O Brasil tem 3 milhões de casos") == "3 MILHÕES"
