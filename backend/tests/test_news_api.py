from __future__ import annotations

import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.main import app
from app.models.news import NewsArticle, NewsCluster, NewsCoverageSnapshot, NewsRefreshRun, NewsSource
from app.providers.news.base import NewsItem, NewsProviderError, NewsSourcePage
from app.services.news import service
from app.services.news.feeds import FeedConfig

FEEDS = (
    FeedConfig("a", "Veículo A", "https://a.example/rss"),
    FeedConfig("b", "Veículo B", "https://b.example/rss"),
    FeedConfig("c", "Veículo C", "https://c.example/rss"),
)


def _item(pub: str, title: str, url: str, minutes: int, excerpt: str | None = None) -> NewsItem:
    return NewsItem(
        url=url,
        title=title,
        publisher_name=pub,
        excerpt=excerpt,
        published_at=datetime.now(UTC) - timedelta(minutes=minutes),
    )


class FakeRss:
    def __init__(self) -> None:
        self.items: dict[str, list[NewsItem]] = {
            "Veículo A": [
                _item(
                    "Veículo A",
                    "Aneel prorroga prazo para regularizar benefício na conta de luz",
                    "https://a.example/aneel?utm_source=rss",
                    30,
                    "Texto da agência sobre a Aneel",
                ),
                _item(
                    "Veículo A",
                    "Oxford elege slopaganda como a palavra do ano",
                    "https://a.example/oxford",
                    50,
                ),
            ],
            "Veículo B": [
                _item(
                    "Veículo B",
                    "Tarifa Social: Aneel prorroga prazo para regularizar benefício",
                    "https://b.example/aneel",
                    20,
                ),
            ],
            # C republica o mesmo texto de A (mesma manchete + excerto): não é fonte independente.
            "Veículo C": [
                _item(
                    "Veículo C",
                    "Aneel prorroga prazo para regularizar benefício na conta de luz",
                    "https://c.example/aneel-copia",
                    10,
                    "Texto da agência sobre a Aneel",
                ),
            ],
        }
        self.errors: dict[str, NewsProviderError] = {}
        self.calls: list[tuple[str, str | None]] = []

    async def fetch(self, feed: FeedConfig, *, etag: str | None = None, last_modified: str | None = None):  # noqa: ANN201
        self.calls.append((feed.key, etag))
        if feed.publisher in self.errors:
            raise self.errors[feed.publisher]
        return NewsSourcePage(
            items=list(self.items.get(feed.publisher, [])),
            source_name=feed.publisher,
            fetched_at=datetime.now(UTC),
            etag=f'"{feed.key}-v1"',
        )


class FakeGdelt:
    def __init__(self) -> None:
        self.error: NewsProviderError | None = NewsProviderError(
            "rate_limited", "limitado", retry_after_seconds=900
        )

    async def search(self, **kw):  # noqa: ANN003, ANN201
        if self.error:
            raise self.error
        return NewsSourcePage(items=[], source_name="GDELT", fetched_at=datetime.now(UTC))


@pytest.fixture
def fakes(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[FakeRss, FakeGdelt]]:
    rss, gdelt = FakeRss(), FakeGdelt()
    monkeypatch.setattr(service, "rss_provider_factory", lambda: rss)
    monkeypatch.setattr(service, "gdelt_provider_factory", lambda: gdelt)
    monkeypatch.setattr(service, "feeds_factory", lambda: FEEDS)
    settings = get_settings()
    monkeypatch.setattr(settings, "news_rss_enabled", True)
    monkeypatch.setattr(settings, "news_gdelt_enabled", True)
    monkeypatch.setattr(settings, "news_manual_refresh_cooldown_minutes", 3)
    with SessionLocal() as db:
        for model in (NewsCoverageSnapshot, NewsArticle, NewsCluster, NewsRefreshRun, NewsSource):
            db.execute(delete(model))
        db.commit()
    yield rss, gdelt


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


def _refresh_and_wait(client: TestClient) -> dict:
    res = client.post("/api/v1/trends/news/refresh")
    assert res.status_code == 202, res.text
    deadline = time.time() + 5
    while time.time() < deadline:
        body = client.get("/api/v1/trends/news").json()
        if body["run"]["status"] != "running":
            return body
        time.sleep(0.05)
    raise AssertionError("coleta não terminou")


def _expire_cooldown() -> None:
    with SessionLocal() as db:
        for run in db.query(NewsRefreshRun).all():
            run.finished_at = run.finished_at - timedelta(hours=1)
        db.commit()


def test_never_refreshed_state(client: TestClient, fakes) -> None:  # noqa: ANN001
    body = client.get("/api/v1/trends/news").json()
    assert body["run"]["status"] == "never" and body["items"] == []
    keys = {s["key"] for s in body["sources"]}
    assert keys == {"rss:a", "rss:b", "rss:c", "gdelt"}


def test_refresh_groups_dedupes_and_flags_republication(client: TestClient, fakes) -> None:  # noqa: ANN001
    body = _refresh_and_wait(client)
    # GDELT limitado → coleta parcial, RSS segue funcionando.
    assert body["run"]["status"] == "partial"
    assert body["run"]["errors"]["gdelt"]["code"] == "rate_limited"
    gdelt = next(s for s in body["sources"] if s["key"] == "gdelt")
    assert gdelt["status"] == "rate_limited" and gdelt["blocked_until"]

    assert body["total"] == 2
    top = body["items"][0]
    assert "Aneel" in top["canonical_topic"]
    assert top["article_count"] == 3
    assert top["republication_count"] == 1
    assert top["publisher_count"] == 2  # C só republicou A
    assert top["verification_status"] == "multi_source"
    assert top["summary"]["key_claims"][0]["confidence_label"] == "corroborated"
    assert "2 veículos diferentes publicaram 2 matérias" in top["coverage_explanation"]
    urls = {a["canonical_url"] for a in top["articles"]}
    assert "https://a.example/aneel" in urls  # utm removido
    assert sum(a["is_republication"] for a in top["articles"]) == 1
    assert all(a["collected_via"].startswith("RSS") for a in top["articles"])

    single = body["items"][1]
    assert single["verification_status"] == "single_source"
    assert any("apenas um veículo" in u for u in single["summary"]["known_unknowns"])


def test_second_refresh_is_incremental_and_uses_etag(client: TestClient, fakes) -> None:  # noqa: ANN001
    rss, _ = fakes
    _refresh_and_wait(client)
    again = client.post("/api/v1/trends/news/refresh")
    assert again.status_code == 429 and again.json()["error"]["code"] == "refresh_cooldown"

    _expire_cooldown()
    rss.items["Veículo B"].append(
        _item(
            "Veículo B",
            "Aneel prorroga prazo de regularização do benefício na conta de luz",
            "https://b.example/2",
            5,
        )
    )
    body = _refresh_and_wait(client)
    assert body["run"]["articles_new"] == 1  # demais já existiam (dedupe por URL)
    assert ("a", '"a-v1"') in rss.calls  # GET condicional com o ETag salvo
    top = body["items"][0]
    assert top["article_count"] == 4 and top["snapshot_count"] == 2
    # GDELT continua em espera: não foi chamado de novo.
    assert "gdelt" not in body["run"]["errors"]


def test_filters_search_period_min_sources(client: TestClient, fakes) -> None:  # noqa: ANN001
    _refresh_and_wait(client)
    assert client.get("/api/v1/trends/news", params={"q": "OXFORD"}).json()["total"] == 1
    assert client.get("/api/v1/trends/news", params={"q": "conta de luz"}).json()["total"] == 1
    assert client.get("/api/v1/trends/news", params={"min_sources": 2}).json()["total"] == 1
    recent = client.get("/api/v1/trends/news", params={"sort": "recent"}).json()
    assert "Aneel" in recent["items"][0]["canonical_topic"]
    assert client.get("/api/v1/trends/news", params={"period": "1h"}).status_code == 422


def test_detach_article(client: TestClient, fakes) -> None:  # noqa: ANN001
    body = _refresh_and_wait(client)
    top = body["items"][0]
    victim = next(a for a in top["articles"] if a["publisher_name"] == "Veículo B")
    res = client.post(f"/api/v1/trends/news/articles/{victim['id']}/detach")
    assert res.status_code == 200
    new_id = res.json()["new_cluster_id"]
    detail = client.get(f"/api/v1/trends/news/{new_id}").json()
    assert [a["id"] for a in detail["articles"]] == [victim["id"]]
    old = client.get(f"/api/v1/trends/news/{top['id']}").json()
    assert old["publisher_count"] == 1 and old["verification_status"] == "single_source"
    alone = client.post(f"/api/v1/trends/news/articles/{victim['id']}/detach")
    assert alone.status_code == 409
    assert client.get("/api/v1/trends/news/nao-existe").status_code == 404


def test_all_sources_failing_marks_error(client: TestClient, fakes) -> None:  # noqa: ANN001
    rss, _ = fakes
    for pub in ("Veículo A", "Veículo B", "Veículo C"):
        rss.errors[pub] = NewsProviderError("source_unavailable", "fora do ar")
    body = _refresh_and_wait(client)
    assert body["run"]["status"] == "error" and body["items"] == []
    src = next(s for s in body["sources"] if s["key"] == "rss:a")
    assert src["last_error_code"] == "source_unavailable"


def test_no_active_sources(client: TestClient, fakes, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: ANN001
    monkeypatch.setattr(get_settings(), "news_rss_enabled", False)
    monkeypatch.setattr(get_settings(), "news_gdelt_enabled", False)
    res = client.post("/api/v1/trends/news/refresh")
    assert res.status_code == 409 and res.json()["error"]["code"] == "no_active_sources"


def test_retention_removes_old_articles_and_empty_clusters(client: TestClient, fakes, monkeypatch) -> None:  # noqa: ANN001
    _refresh_and_wait(client)
    with SessionLocal() as db:
        for a in db.query(NewsArticle).all():
            if "oxford" in a.canonical_url:
                a.published_at = datetime.now(UTC) - timedelta(days=30)
        db.commit()
    _expire_cooldown()
    _refresh_and_wait(client)
    with SessionLocal() as db:
        # Re-coletado do feed (URL nova não existe mais no banco) → volta como nova; o antigo foi apagado.
        old = db.query(NewsArticle).filter(NewsArticle.canonical_url.like("%oxford%")).all()
        assert all(a.published_at > datetime.now(UTC) - timedelta(days=1) for a in old)


def test_auto_refresh_due(client: TestClient, fakes) -> None:  # noqa: ANN001
    from app.services.news.scheduler import NewsAutoRefresher

    assert NewsAutoRefresher().tick() is False  # nunca coletou: espera alguém abrir a aba
    _refresh_and_wait(client)
    assert NewsAutoRefresher().tick() is False  # dentro do intervalo
    with SessionLocal() as db:
        run = db.query(NewsRefreshRun).one()
        run.finished_at = run.finished_at - timedelta(hours=3)
        db.commit()
    assert NewsAutoRefresher().tick() is True
