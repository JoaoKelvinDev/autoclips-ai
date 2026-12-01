from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import httpx
import pytest

from app.providers.trends.base import DiscoveryRequest, TrendProviderError
from app.providers.trends.youtube import YouTubeTrendProvider, canonical_url, parse_duration

KEY = "chave-de-teste-123"


def _video(vid: str, *, likes: str | None = "10", live: str = "none") -> dict:
    stats = {"viewCount": "1000", "commentCount": "3"}
    if likes is not None:
        stats["likeCount"] = likes
    return {
        "id": vid,
        "snippet": {
            "title": f"Vídeo {vid}",
            "channelTitle": "Canal",
            "channelId": "UC123",
            "publishedAt": "2026-11-30T10:00:00Z",
            "liveBroadcastContent": live,
            "thumbnails": {"medium": {"url": f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg"}},
        },
        "contentDetails": {"duration": "PT4M13S"},
        "statistics": stats,
    }


def _run(handler, request: DiscoveryRequest):  # noqa: ANN001, ANN202
    provider = YouTubeTrendProvider(KEY, transport=httpx.MockTransport(handler))
    return asyncio.run(provider.get_trending_videos(request))


def test_parse_duration_and_canonical_url() -> None:
    assert parse_duration("PT1H2M3S") == 3723
    assert parse_duration("P0D") is None
    assert parse_duration(None) is None
    assert canonical_url("dQw4w9WgXcQ") == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    with pytest.raises(ValueError):
        canonical_url("../../etc")


def test_chart_normalizes_and_keeps_missing_metrics_null() -> None:
    seen: list[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(
            200,
            json={
                "items": [
                    _video("aaaaaaaaaaa", likes=None),
                    _video("bbbbbbbbbbb", live="upcoming"),
                    _video("ccccccccccc"),
                ]
            },
        )

    page = _run(handler, DiscoveryRequest(region="BR", mode="chart", limit=10, category_id="28"))
    req = seen[0]
    # A chave vai no cabeçalho, nunca na URL (que pode parar em logs).
    assert req.headers["X-Goog-Api-Key"] == KEY
    assert KEY not in str(req.url)
    assert req.url.params["chart"] == "mostPopular"
    assert req.url.params["regionCode"] == "BR"
    assert req.url.params["videoCategoryId"] == "28"
    assert [v.platform_video_id for v in page.items] == ["aaaaaaaaaaa", "ccccccccccc"]  # estreia descartada
    assert [v.source_rank for v in page.items] == [1, 2]
    first = page.items[0]
    assert first.metrics.likes is None and first.metrics.shares is None
    assert first.metrics.views == 1000
    assert first.duration_seconds == 253
    assert page.quota_cost == 1


def test_search_batches_ids_into_single_videos_call() -> None:
    calls: list[str] = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append(req.url.path)
        if req.url.path.endswith("/search"):
            assert req.url.params["q"] == "inteligência artificial"
            assert req.url.params["relevanceLanguage"] == "pt"
            assert "publishedAfter" in req.url.params
            return httpx.Response(
                200,
                json={"items": [{"id": {"videoId": "bbbbbbbbbbb"}}, {"id": {"videoId": "aaaaaaaaaaa"}}]},
            )
        assert req.url.params["id"] == "bbbbbbbbbbb,aaaaaaaaaaa"
        return httpx.Response(200, json={"items": [_video("aaaaaaaaaaa"), _video("bbbbbbbbbbb")]})

    page = _run(
        handler,
        DiscoveryRequest(
            region="BR",
            mode="search",
            limit=10,
            search_text="inteligência artificial",
            language="pt",
            published_after=datetime(2026, 11, 24, tzinfo=UTC),
        ),
    )
    assert len(calls) == 2
    assert [v.platform_video_id for v in page.items] == ["bbbbbbbbbbb", "aaaaaaaaaaa"]  # ordem da busca
    assert page.quota_cost == 101


@pytest.mark.parametrize(
    ("status", "reason", "code"),
    [
        (403, "quotaExceeded", "quota_exceeded"),
        (400, "keyInvalid", "invalid_credentials"),
        (403, "accessNotConfigured", "api_not_enabled"),
        (404, "videoChartNotFound", "category_unavailable"),
        (500, "backendError", "source_error"),
    ],
)
def test_error_mapping(status: int, reason: str, code: str) -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json={"error": {"message": "x", "errors": [{"reason": reason}]}})

    with pytest.raises(TrendProviderError) as exc:
        _run(handler, DiscoveryRequest(region="BR", mode="chart", limit=5))
    assert exc.value.code == code
    assert KEY not in exc.value.message


def test_network_failure_is_reported_as_unavailable() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("sem rede")

    with pytest.raises(TrendProviderError) as exc:
        _run(handler, DiscoveryRequest(region="BR", mode="chart", limit=5))
    assert exc.value.code == "source_unavailable"


def test_requires_key() -> None:
    with pytest.raises(TrendProviderError) as exc:
        YouTubeTrendProvider("")
    assert exc.value.code == "missing_credentials"
