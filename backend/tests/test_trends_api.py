from __future__ import annotations

import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import delete

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.main import app
from app.models.trends import TrendingVideo, TrendMetricSnapshot, TrendQuery, TrendSource
from app.providers.trends.base import (
    DiscoveryRequest,
    TrendProviderError,
    TrendSourcePage,
    TrendVideo,
    TrendVideoMetrics,
)
from app.services.trends import service


class FakeProvider:
    platform = "youtube"
    provider_name = "fake"

    def __init__(self) -> None:
        self.views = {"aaaaaaaaaaa": 1000, "bbbbbbbbbbb": 5000}
        self.requests: list[DiscoveryRequest] = []
        self.error: TrendProviderError | None = None
        self.chart_error: TrendProviderError | None = None

    async def get_trending_videos(self, request: DiscoveryRequest) -> TrendSourcePage:
        self.requests.append(request)
        if self.error:
            raise self.error
        if request.mode == "chart" and self.chart_error:
            raise self.chart_error
        items = [
            TrendVideo(
                platform_video_id=vid,
                canonical_url=f"https://www.youtube.com/watch?v={vid}",
                title=f"Vídeo {vid}",
                source_rank=rank,
                published_at=datetime.now(UTC) - timedelta(hours=5),
                category_or_topic="Populares do YouTube (BR)",
                # Curtidas ausentes no segundo vídeo (ocultas pelo criador).
                metrics=TrendVideoMetrics(
                    views=views, likes=50 if rank == 1 else None, comments=5, shares=None
                ),
            )
            for rank, (vid, views) in enumerate(self.views.items(), start=1)
        ]
        return TrendSourcePage(
            items=items,
            source_name="Fake",
            fetched_at=datetime.now(UTC),
            region_applied=request.region,
            filters_applied={"endpoint": "fake", "region": request.region},
            quota_cost=1 if request.mode == "chart" else 101,
        )

    async def get_video_metrics(self, ids: list[str]) -> list[TrendVideo]:
        return []

    def get_capabilities(self):  # noqa: ANN201
        raise NotImplementedError


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeProvider]:
    provider = FakeProvider()
    monkeypatch.setattr(service, "provider_factory", lambda platform: provider)
    settings = get_settings()
    monkeypatch.setattr(settings, "youtube_data_api_key", SecretStr("fake-key"))
    monkeypatch.setattr(settings, "trend_manual_refresh_cooldown_minutes", 5)
    with SessionLocal() as db:
        for model in (TrendMetricSnapshot, TrendingVideo, TrendQuery, TrendSource):
            db.execute(delete(model))
        db.commit()
    yield provider


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


def _wait(client: TestClient, params: dict) -> dict:
    deadline = time.time() + 5
    while time.time() < deadline:
        body = client.get("/api/v1/trends/videos", params=params).json()
        if body["query"]["status"] != "running":
            return body
        time.sleep(0.05)
    raise AssertionError("refresh não terminou")


def test_sources_without_key_need_credentials(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "youtube_data_api_key", SecretStr(""))
    body = client.get("/api/v1/trends/sources").json()
    by = {s["platform"]: s for s in body["sources"]}
    assert by["youtube"]["status"] == "needs_credentials"
    assert by["tiktok"]["status"] == "restricted" and by["tiktok"]["external_url"]
    assert by["instagram"]["status"] == "restricted"
    res = client.post("/api/v1/trends/refresh", json={"region": "BR"})
    assert res.status_code == 409 and res.json()["error"]["code"] == "missing_credentials"


def test_sources_never_expose_key(client: TestClient, fake: FakeProvider) -> None:
    res = client.get("/api/v1/trends/sources")
    assert "fake-key" not in res.text


def test_never_fetched_query_returns_empty_and_no_fake_items(client: TestClient, fake: FakeProvider) -> None:
    body = client.get("/api/v1/trends/videos", params={"region": "BR"}).json()
    assert body["query"]["status"] == "never"
    assert body["items"] == [] and body["total"] == 0
    assert fake.requests == []  # GET não chama a fonte


def test_refresh_flow_snapshots_and_growth(client: TestClient, fake: FakeProvider) -> None:
    params = {"region": "BR"}
    res = client.post("/api/v1/trends/refresh", json=params)
    assert res.status_code == 202
    body = _wait(client, params)
    assert body["query"]["status"] == "ok" and body["query"]["mode"] == "chart"
    assert body["query"]["is_stale"] is False
    assert body["total"] == 2
    card = {c["platform_video_id"]: c for c in body["items"]}
    # Uma coleta só: sem crescimento, rotulado como popular na fonte.
    assert card["aaaaaaaaaaa"]["views_per_hour"] is None
    assert card["aaaaaaaaaaa"]["badge"] == "Popular na fonte"
    # Curtidas ocultas continuam null, nunca zero.
    assert card["bbbbbbbbbbb"]["metrics"]["likes"] is None
    assert card["bbbbbbbbbbb"]["engagement_rate"] is None
    assert card["aaaaaaaaaaa"]["metrics"]["shares"] is None

    # Cooldown protege a quota.
    again = client.post("/api/v1/trends/refresh", json=params)
    assert again.status_code == 429 and again.json()["error"]["code"] == "refresh_cooldown"

    # Simula que a coleta anterior foi há 1h e coleta de novo com mais visualizações.
    with SessionLocal() as db:
        for snap in db.query(TrendMetricSnapshot).all():
            snap.captured_at = snap.captured_at - timedelta(hours=1)
        q = db.query(TrendQuery).one()
        q.fetched_at = q.fetched_at - timedelta(hours=1)
        db.commit()
    fake.views = {"aaaaaaaaaaa": 1100, "bbbbbbbbbbb": 9000}
    assert client.post("/api/v1/trends/refresh", json=params).status_code == 202
    body = _wait(client, params)
    card = {c["platform_video_id"]: c for c in body["items"]}
    assert card["bbbbbbbbbbb"]["badge"] == "Crescimento observado"
    assert card["bbbbbbbbbbb"]["snapshot_count"] == 2
    assert round(card["bbbbbbbbbbb"]["views_per_hour"]) == 4000

    by_growth = client.get("/api/v1/trends/videos", params={**params, "sort": "growth"}).json()
    assert by_growth["items"][0]["platform_video_id"] == "bbbbbbbbbbb"
    # Sem duplicatas: o mesmo vídeo não vira dois registros.
    with SessionLocal() as db:
        assert db.query(TrendingVideo).count() == 2

    sources = client.get("/api/v1/trends/sources").json()
    yt = next(s for s in sources["sources"] if s["platform"] == "youtube")
    assert yt["status"] == "active" and yt["quota"]["units_used_today"] == 2

    detail = client.get(f"/api/v1/trends/videos/{card['bbbbbbbbbbb']['id']}").json()
    assert len(detail["snapshots"]) == 2
    assert "likes" not in detail["available_metrics"]


def test_search_mode_and_period(client: TestClient, fake: FakeProvider) -> None:
    params = {"region": "BR", "q": "  inteligência   artificial ", "period": "24h", "language": "pt"}
    assert client.post("/api/v1/trends/refresh", json=params).status_code == 202
    body = _wait(client, params)
    assert body["query"]["mode"] == "search"
    req = fake.requests[-1]
    assert req.search_text == "inteligência artificial"
    assert req.language == "pt"
    assert req.published_after is not None
    assert datetime.now(UTC) - req.published_after < timedelta(hours=24, minutes=1)
    assert body["items"][0]["badge"] == "Popularidade observada"


def test_niche_without_category_uses_keyword_search(client: TestClient, fake: FakeProvider) -> None:
    params = {"region": "BR", "niche": "podcast"}
    client.post("/api/v1/trends/refresh", json=params)
    body = _wait(client, params)
    assert body["query"]["mode"] == "search"
    assert fake.requests[-1].search_text == "podcast"


def test_category_chart_unavailable_falls_back_to_search(client: TestClient, fake: FakeProvider) -> None:
    fake.chart_error = TrendProviderError("category_unavailable", "sem gráfico")
    params = {"region": "BR", "niche": "games"}
    client.post("/api/v1/trends/refresh", json=params)
    body = _wait(client, params)
    assert body["query"]["status"] == "ok"
    assert fake.requests[-1].mode == "search" and fake.requests[-1].category_id == "20"
    assert any("palavra-chave" in n for n in body["query"]["notes"])
    assert body["query"]["last_quota_cost"] == 102


def test_quota_exceeded_state(client: TestClient, fake: FakeProvider) -> None:
    fake.error = TrendProviderError("quota_exceeded", "acabou")
    params = {"region": "US"}
    client.post("/api/v1/trends/refresh", json=params)
    body = _wait(client, params)
    assert body["query"]["status"] == "error" and body["query"]["error_code"] == "quota_exceeded"
    yt = next(s for s in client.get("/api/v1/trends/sources").json()["sources"] if s["platform"] == "youtube")
    assert yt["status"] == "quota_exceeded"
    blocked = client.post("/api/v1/trends/refresh", json={"region": "BR"})
    assert blocked.status_code == 429 and blocked.json()["error"]["code"] == "quota_exceeded"


def test_local_quota_budget_blocks_expensive_search(
    client: TestClient, fake: FakeProvider, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "youtube_daily_quota_units", 50)
    res = client.post("/api/v1/trends/refresh", json={"region": "BR", "q": "futebol"})
    assert res.status_code == 429 and res.json()["error"]["code"] == "quota_budget_reached"
    assert fake.requests == []


def test_unsupported_platform_and_validation(client: TestClient, fake: FakeProvider) -> None:
    body = client.get("/api/v1/trends/videos", params={"platform": "tiktok"}).json()
    assert body["query"]["status"] == "source_unavailable" and body["items"] == []
    assert client.get("/api/v1/trends/videos", params={"region": "ZZ"}).status_code == 422
    assert client.get("/api/v1/trends/videos", params={"niche": "xyz"}).status_code == 422
    assert client.get("/api/v1/trends/videos/nao-existe").status_code == 404


def test_auto_refresher_only_refreshes_viewed_chart_queries(client: TestClient, fake: FakeProvider) -> None:
    from app.services.trends.scheduler import TrendAutoRefresher

    params = {"region": "BR"}
    client.post("/api/v1/trends/refresh", json=params)
    _wait(client, params)
    with SessionLocal() as db:
        q = db.query(TrendQuery).one()
        q.fetched_at = q.fetched_at - timedelta(hours=5)
        db.commit()
    assert TrendAutoRefresher().tick() == 1
    _wait(client, params)
    assert len(fake.requests) == 2
