"""Contrato dos conectores do Radar de Tendências (spec §22.4).

A camada de domínio só conhece estes tipos normalizados; nenhuma resposta crua de API
vaza para os serviços. Métricas que a fonte não retornou ficam ``None`` (nunca zero).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol


@dataclass(slots=True)
class TrendVideoMetrics:
    views: int | None = None
    likes: int | None = None
    comments: int | None = None
    shares: int | None = None
    other: dict = field(default_factory=dict)


@dataclass(slots=True)
class TrendVideo:
    platform_video_id: str
    canonical_url: str
    title: str
    source_rank: int
    metrics: TrendVideoMetrics
    description: str | None = None
    creator_name: str | None = None
    creator_id: str | None = None
    thumbnail_url: str | None = None
    published_at: datetime | None = None
    duration_seconds: float | None = None
    category_or_topic: str | None = None


@dataclass(slots=True)
class TrendSourcePage:
    items: list[TrendVideo]
    source_name: str
    fetched_at: datetime
    region_applied: str | None
    filters_applied: dict
    next_cursor: str | None = None
    quota_cost: int | None = None
    notes: list[str] = field(default_factory=list)


@dataclass(slots=True)
class TrendSourceCapabilities:
    platform: str
    automatic: bool
    supports_region: bool
    supports_category: bool
    supports_search: bool
    supports_period_on_chart: bool
    supports_period_on_search: bool
    supports_language_on_search: bool
    metrics: list[str]
    notes: list[str] = field(default_factory=list)


@dataclass(slots=True)
class DiscoveryRequest:
    """Uma consulta de descoberta. ``search_text``/``keywords`` vazios = gráfico da fonte."""

    region: str
    mode: str  # "chart" | "search"
    limit: int
    category_id: str | None = None
    search_text: str | None = None
    published_after: datetime | None = None
    language: str | None = None
    cursor: str | None = None


class TrendProviderError(Exception):
    """Falha conhecida da fonte, com código estável para a UI."""

    def __init__(self, code: str, message: str, *, retry_after_seconds: int | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retry_after_seconds = retry_after_seconds


class TrendSourceProvider(Protocol):
    platform: str
    provider_name: str

    async def get_trending_videos(self, request: DiscoveryRequest) -> TrendSourcePage: ...

    async def get_video_metrics(self, platform_video_ids: list[str]) -> list[TrendVideo]: ...

    def get_capabilities(self) -> TrendSourceCapabilities: ...
