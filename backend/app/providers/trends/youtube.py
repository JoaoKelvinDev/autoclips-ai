"""Conector do YouTube Data API v3 (chave gratuita com quota diária).

Estratégia (spec §22.5):

* ``chart``  → ``videos.list?chart=mostPopular`` por região (e categoria) — 1 unidade.
* ``search`` → ``search.list`` (só IDs) + um ``videos.list`` agrupado para estatísticas
  e metadados — 100 + 1 unidades. Nunca uma chamada por card.

Limitação documentada: desde 2025 o gráfico ``mostPopular`` não equivale à antiga página
"Em alta"; inclui destaques de música, filmes e jogos. A busca por tema amplia a descoberta,
mas não garante cobertura total.

A chave vai no cabeçalho ``X-Goog-Api-Key`` (e não na URL) para não aparecer em logs.
"""

from __future__ import annotations

import logging
import re
from datetime import UTC, datetime

import httpx

from app.providers.trends.base import (
    DiscoveryRequest,
    TrendProviderError,
    TrendSourceCapabilities,
    TrendSourcePage,
    TrendVideo,
    TrendVideoMetrics,
)

logger = logging.getLogger(__name__)

API_BASE = "https://www.googleapis.com/youtube/v3"
VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
_DURATION_RE = re.compile(r"^P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?)?$")

COST_VIDEOS_LIST = 1
COST_SEARCH_LIST = 100

_QUOTA_REASONS = {"quotaExceeded", "dailyLimitExceeded"}
_RATE_REASONS = {"rateLimitExceeded", "userRateLimitExceeded"}
_KEY_REASONS = {"keyInvalid", "keyExpired", "API_KEY_INVALID"}
_CHART_REASONS = {"videoChartNotFound", "invalidVideoCategoryId", "unsupportedRegionCode"}


def canonical_url(video_id: str) -> str:
    if not VIDEO_ID_RE.match(video_id):
        raise ValueError(f"ID de vídeo do YouTube inválido: {video_id!r}")
    return f"https://www.youtube.com/watch?v={video_id}"


def parse_duration(value: str | None) -> float | None:
    """ISO 8601 (PT1H2M3S) → segundos. ``None`` quando ausente ou ao vivo (P0D)."""
    if not value:
        return None
    m = _DURATION_RE.match(value)
    if not m:
        return None
    days, hours, minutes, seconds = m.groups()
    total = int(days or 0) * 86400 + int(hours or 0) * 3600 + int(minutes or 0) * 60 + float(seconds or 0)
    return total or None


def _to_int(value: object) -> int | None:
    if value is None:
        return None
    try:
        return int(str(value))
    except ValueError:
        return None


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)
    except ValueError:
        return None


def _best_thumbnail(thumbs: dict) -> str | None:
    for key in ("high", "medium", "standard", "default", "maxres"):
        url = (thumbs.get(key) or {}).get("url")
        if url:
            return url
    return None


class YouTubeTrendProvider:
    platform = "youtube"
    provider_name = "youtube_data_api"

    def __init__(self, api_key: str, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        if not api_key:
            raise TrendProviderError("missing_credentials", "YOUTUBE_DATA_API_KEY não configurada.")
        self._api_key = api_key
        self._transport = transport

    def get_capabilities(self) -> TrendSourceCapabilities:
        return youtube_capabilities()

    # ------------------------------------------------------------------ HTTP
    async def _get(self, client: httpx.AsyncClient, path: str, params: dict) -> dict:
        try:
            res = await client.get(f"{API_BASE}/{path}", params=params)
        except httpx.TimeoutException as exc:
            raise TrendProviderError("source_timeout", "O YouTube demorou demais para responder.") from exc
        except httpx.HTTPError as exc:
            raise TrendProviderError(
                "source_unavailable", "Não foi possível conectar ao YouTube Data API."
            ) from exc

        if res.status_code == 200:
            return res.json()
        raise self._error_from_response(res)

    @staticmethod
    def _error_from_response(res: httpx.Response) -> TrendProviderError:
        reason = ""
        message = ""
        try:
            err = res.json().get("error", {})
            message = str(err.get("message", ""))
            errors = err.get("errors") or []
            if errors:
                reason = str(errors[0].get("reason", ""))
            for detail in err.get("details") or []:
                reason = reason or str(detail.get("reason", ""))
        except ValueError:
            pass

        retry_after = _to_int(res.headers.get("Retry-After"))
        logger.warning("YouTube API respondeu %s (%s)", res.status_code, reason or "sem motivo")

        if reason in _QUOTA_REASONS:
            return TrendProviderError("quota_exceeded", "A quota diária gratuita do YouTube Data API acabou.")
        if reason in _RATE_REASONS or res.status_code == 429:
            return TrendProviderError(
                "rate_limited",
                "Muitas requisições ao YouTube; tente em instantes.",
                retry_after_seconds=retry_after,
            )
        if reason in _KEY_REASONS or "API key not valid" in message:
            return TrendProviderError("invalid_credentials", "A chave do YouTube Data API é inválida.")
        if reason in {"accessNotConfigured", "SERVICE_DISABLED"}:
            return TrendProviderError(
                "api_not_enabled", "A YouTube Data API v3 não está ativada no projeto do Google Cloud."
            )
        if reason in _CHART_REASONS or (res.status_code in (400, 404) and "chart" in message.lower()):
            return TrendProviderError(
                "category_unavailable",
                "O YouTube não oferece o gráfico desta categoria para a região escolhida.",
            )
        if res.status_code == 403:
            return TrendProviderError("source_forbidden", "O YouTube recusou o acesso com esta chave.")
        return TrendProviderError("source_error", f"Erro do YouTube Data API (HTTP {res.status_code}).")

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            transport=self._transport,
            timeout=httpx.Timeout(15.0),
            headers={"X-Goog-Api-Key": self._api_key, "Accept": "application/json"},
        )

    # ------------------------------------------------------------- normalização
    @staticmethod
    def _normalize(item: dict, rank: int, topic: str | None) -> TrendVideo | None:
        video_id = item.get("id")
        if not isinstance(video_id, str) or not VIDEO_ID_RE.match(video_id):
            return None
        snippet = item.get("snippet") or {}
        if snippet.get("liveBroadcastContent") == "upcoming":
            return None  # estreia agendada: ainda não há conteúdo para cortar
        stats = item.get("statistics") or {}
        details = item.get("contentDetails") or {}
        other: dict = {}
        if snippet.get("liveBroadcastContent") == "live":
            other["live_now"] = True
        if "favoriteCount" in stats:
            other["favorites"] = _to_int(stats.get("favoriteCount"))
        return TrendVideo(
            platform_video_id=video_id,
            canonical_url=canonical_url(video_id),
            title=str(snippet.get("title") or "(sem título)"),
            description=snippet.get("description") or None,
            creator_name=snippet.get("channelTitle") or None,
            creator_id=snippet.get("channelId") or None,
            thumbnail_url=_best_thumbnail(snippet.get("thumbnails") or {}),
            published_at=_parse_datetime(snippet.get("publishedAt")),
            duration_seconds=parse_duration(details.get("duration")),
            category_or_topic=topic,
            source_rank=rank,
            # Campos ausentes (curtidas ocultas, comentários desativados) ficam None.
            metrics=TrendVideoMetrics(
                views=_to_int(stats.get("viewCount")),
                likes=_to_int(stats.get("likeCount")),
                comments=_to_int(stats.get("commentCount")),
                shares=None,  # o YouTube Data API não expõe compartilhamentos
                other=other,
            ),
        )

    async def _videos_by_ids(self, client: httpx.AsyncClient, ids: list[str]) -> list[dict]:
        if not ids:
            return []
        data = await self._get(
            client,
            "videos",
            {"part": "snippet,contentDetails,statistics", "id": ",".join(ids[:50]), "maxResults": 50},
        )
        return data.get("items") or []

    # --------------------------------------------------------------- contrato
    async def get_trending_videos(self, request: DiscoveryRequest) -> TrendSourcePage:
        limit = max(1, min(request.limit, 50))
        fetched_at = datetime.now(UTC)
        async with self._client() as client:
            if request.mode == "chart":
                params: dict = {
                    "part": "snippet,contentDetails,statistics",
                    "chart": "mostPopular",
                    "regionCode": request.region,
                    "maxResults": limit,
                }
                if request.category_id:
                    params["videoCategoryId"] = request.category_id
                if request.cursor:
                    params["pageToken"] = request.cursor
                data = await self._get(client, "videos", params)
                raw_items = data.get("items") or []
                cost = COST_VIDEOS_LIST
                topic = f"Populares do YouTube ({request.region})"
                filters = {
                    "endpoint": "videos.list chart=mostPopular",
                    "region": request.region,
                    "category_id": request.category_id,
                }
            else:
                params = {
                    "part": "id",
                    "type": "video",
                    "q": request.search_text or "",
                    "regionCode": request.region,
                    "order": "viewCount",
                    "maxResults": limit,
                    "safeSearch": "moderate",
                }
                if request.category_id:
                    params["videoCategoryId"] = request.category_id
                if request.published_after:
                    params["publishedAfter"] = request.published_after.astimezone(UTC).strftime(
                        "%Y-%m-%dT%H:%M:%SZ"
                    )
                if request.language:
                    params["relevanceLanguage"] = request.language
                if request.cursor:
                    params["pageToken"] = request.cursor
                data = await self._get(client, "search", params)
                ids = [
                    (i.get("id") or {}).get("videoId")
                    for i in data.get("items") or []
                    if (i.get("id") or {}).get("videoId")
                ]
                by_id = {v.get("id"): v for v in await self._videos_by_ids(client, ids)}
                # Mantém a ordem da busca; vídeos removidos/privados entre as chamadas somem.
                raw_items = [by_id[i] for i in ids if i in by_id]
                cost = COST_SEARCH_LIST + (COST_VIDEOS_LIST if ids else 0)
                topic = f"Busca: {request.search_text}"
                filters = {
                    "endpoint": "search.list order=viewCount + videos.list",
                    "region": request.region,
                    "category_id": request.category_id,
                    "search_text": request.search_text,
                    "published_after": params.get("publishedAfter"),
                    "language": request.language,
                }

        items = [v for rank, raw in enumerate(raw_items, start=1) if (v := self._normalize(raw, rank, topic))]
        # Renumera após descartar estreias agendadas, preservando a ordem da fonte.
        for rank, v in enumerate(items, start=1):
            v.source_rank = rank
        return TrendSourcePage(
            items=items,
            source_name="YouTube Data API v3",
            fetched_at=fetched_at,
            region_applied=request.region,
            filters_applied=filters,
            next_cursor=data.get("nextPageToken"),
            quota_cost=cost,
        )

    async def get_video_metrics(self, platform_video_ids: list[str]) -> list[TrendVideo]:
        ids = [i for i in platform_video_ids if VIDEO_ID_RE.match(i)]
        result: list[TrendVideo] = []
        async with self._client() as client:
            for start in range(0, len(ids), 50):
                for rank, raw in enumerate(await self._videos_by_ids(client, ids[start : start + 50]), 1):
                    if v := self._normalize(raw, rank, None):
                        result.append(v)
        return result


def youtube_capabilities() -> TrendSourceCapabilities:
    return TrendSourceCapabilities(
        platform="youtube",
        automatic=True,
        supports_region=True,
        supports_category=True,
        supports_search=True,
        supports_period_on_chart=False,
        supports_period_on_search=True,
        supports_language_on_search=True,
        metrics=["views", "likes", "comments"],
        notes=[
            "O gráfico 'Populares' (mostPopular) não equivale à antiga página 'Em alta' e inclui "
            "destaques de música, filmes e jogos.",
            "Compartilhamentos não são disponibilizados pelo YouTube Data API.",
            "Curtidas/comentários podem estar ocultos ou desativados pelo criador.",
            "Cada busca por tema consome 100 unidades da quota diária gratuita (gráfico: 1 unidade).",
        ],
    )
