"""Contratos HTTP do Radar de Notícias."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class KeyClaim(BaseModel):
    claim: str
    source_reference_ids: list[str]
    confidence_label: Literal["corroborated", "single_source", "conflicting", "unverified"]


class Summary(BaseModel):
    summary: str
    key_claims: list[KeyClaim]
    known_unknowns: list[str]
    method: str
    generated_at: str | None
    last_verified_at: str | None


class NewsSourceView(BaseModel):
    key: str
    provider_name: str
    source_kind: str
    publisher_name: str | None
    status: Literal["active", "needs_credentials", "restricted", "disabled", "error", "rate_limited"]
    last_sync_at: datetime | None
    last_error_code: str | None
    last_error_message: str | None
    blocked_until: datetime | None
    terms_checked_at: datetime | None


class RunView(BaseModel):
    id: str | None
    status: Literal["never", "running", "ok", "partial", "error", "interrupted"]
    started_at: datetime | None
    finished_at: datetime | None
    articles_seen: int
    articles_new: int
    errors: dict
    is_stale: bool
    cache_ttl_minutes: int


class ArticleView(BaseModel):
    id: str
    title: str
    publisher_name: str
    publisher_domain: str | None
    canonical_url: str
    published_at: datetime | None
    discovered_at: datetime
    excerpt: str | None
    author_name: str | None
    collected_via: str
    is_republication: bool


class ClusterCard(BaseModel):
    id: str
    canonical_topic: str
    summary: Summary | None
    verification_status: str
    first_seen_at: datetime
    last_seen_at: datetime
    article_count: int
    independent_article_count: int
    republication_count: int
    publisher_count: int
    publishers: list[str]
    recent_3h: int
    previous_3h: int
    coverage_score: float
    coverage_label: str
    coverage_explanation: str
    signals_used: list[str]
    snapshot_count: int
    articles: list[ArticleView]


class NewsListResponse(BaseModel):
    run: RunView
    last_success_at: datetime | None
    sources: list[NewsSourceView]
    items: list[ClusterCard]
    total: int
    page: int
    page_size: int


class SnapshotView(BaseModel):
    captured_at: datetime
    article_count: int | None
    distinct_publisher_count: int | None


class ClusterDetail(BaseModel):
    id: str
    canonical_topic: str
    summary: Summary | None
    verification_status: str
    first_seen_at: datetime
    last_seen_at: datetime
    publisher_count: int
    independent_article_count: int
    republication_count: int
    articles: list[ArticleView]
    snapshots: list[SnapshotView]


class NewsRefreshResponse(BaseModel):
    run_id: str
    status: str


class DetachResponse(BaseModel):
    article_id: str
    new_cluster_id: str
    previous_cluster_id: str | None
