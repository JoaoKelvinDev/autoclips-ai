"""Contratos HTTP do Radar de Tendências. Métricas ausentes são ``null``, nunca zero."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Platform = Literal["youtube", "tiktok", "instagram"]
Period = Literal["24h", "7d", "30d"]
Sort = Literal["trend", "growth", "engagement", "views", "recent"]
Language = Literal["pt", "en", "es"]


class Option(BaseModel):
    value: str
    label: str


class QuotaView(BaseModel):
    units_used_today: int
    daily_limit: int
    resets_at: datetime
    is_local_estimate: bool


class SourceView(BaseModel):
    platform: str
    provider_name: str
    status: Literal["active", "needs_credentials", "quota_exceeded", "restricted", "disabled", "error"]
    automatic: bool
    message: str
    last_sync_at: datetime | None
    last_error_code: str | None
    external_url: str | None
    quota: QuotaView | None


class Capabilities(BaseModel):
    supports_period_on_chart: bool
    supports_period_on_search: bool
    supports_language_on_search: bool
    metrics: list[str]
    notes: list[str]


class SourcesResponse(BaseModel):
    sources: list[SourceView]
    youtube_capabilities: Capabilities
    platforms: list[Option]
    regions: list[Option]
    niches: list[Option]
    periods: list[Option]
    languages: list[Option]
    sorts: list[Option]
    default_region: str


class RefreshRequest(BaseModel):
    platform: Platform = "youtube"
    region: str = Field(default="BR", min_length=2, max_length=2)
    niche: str = "all"
    q: str | None = Field(default=None, max_length=200)
    period: Period = "7d"
    language: Language | None = None


class QueryView(BaseModel):
    id: str | None
    status: Literal["never", "running", "ok", "error", "interrupted", "source_unavailable"]
    mode: Literal["chart", "search"]
    fetched_at: datetime | None
    is_stale: bool
    cache_ttl_minutes: int
    next_refresh_allowed_at: datetime | None
    error_code: str | None
    error_message: str | None
    estimated_quota_cost: int
    last_quota_cost: int | None
    filters_applied: dict
    notes: list[str]


class Metrics(BaseModel):
    views: int | None
    likes: int | None
    comments: int | None
    shares: int | None


class VideoCard(BaseModel):
    id: str
    platform: str
    platform_video_id: str
    canonical_url: str
    title: str
    creator_name: str | None
    thumbnail_url: str | None
    published_at: datetime | None
    duration_seconds: float | None
    discovery_origin: str | None
    source_rank: int | None
    metrics: Metrics
    live_now: bool
    views_per_hour: float | None
    relative_growth: float | None
    engagement_rate: float | None
    trend_score: float | None
    score_explanation: str | None
    signals_used: list[str]
    badge: str
    score_notes: list[str]
    snapshot_count: int
    first_seen_at: datetime
    last_metrics_at: datetime | None


class SnapshotView(BaseModel):
    captured_at: datetime
    views: int | None
    likes: int | None
    comments: int | None
    shares: int | None


class VideoDetail(VideoCard):
    description: str | None
    available_metrics: list[str]
    snapshots: list[SnapshotView]


class VideosResponse(BaseModel):
    query: QueryView
    items: list[VideoCard]
    total: int
    page: int
    page_size: int


class RefreshResponse(BaseModel):
    query_id: str
    status: str
