"""Modelos do Radar de Tendências (spec §12.7–12.9).

* ``trend_sources``          — conectores (YouTube, TikTok, Instagram) e seu estado.
* ``trend_queries``          — cada combinação de filtros consultada na fonte: cache,
                               status da atualização e lista ordenada de resultados.
* ``trending_videos``        — vídeo normalizado, único por fonte + ID da plataforma.
* ``trend_metric_snapshots`` — métricas públicas a cada coleta (base do "crescimento observado").

Métricas ausentes ficam ``NULL``: nunca são convertidas para zero.
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import JSON, BigInteger, Date, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.types import UTCDateTime, new_uuid, utcnow


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, onupdate=utcnow, nullable=False
    )


class TrendSource(TimestampMixin, Base):
    __tablename__ = "trend_sources"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    platform: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    provider_name: Mapped[str] = mapped_column(String(60), nullable=False)
    # active | needs_credentials | restricted | disabled | error
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    region_code: Mapped[str | None] = mapped_column(String(8))
    last_sync_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    last_error_code: Mapped[str | None] = mapped_column(String(60))
    # Sem segredos: apenas configuração pública do conector.
    configuration_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    # Controle local de quota (a fonte da verdade é o console do Google Cloud).
    quota_day: Mapped[date | None] = mapped_column(Date)
    quota_units_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    quota_exhausted_until: Mapped[datetime | None] = mapped_column(UTCDateTime())


class TrendQuery(TimestampMixin, Base):
    __tablename__ = "trend_queries"
    __table_args__ = (UniqueConstraint("source_id", "query_key", name="uq_trend_queries_source_key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    source_id: Mapped[str] = mapped_column(ForeignKey("trend_sources.id", ondelete="CASCADE"), index=True)
    query_key: Mapped[str] = mapped_column(String(300), nullable=False)
    region_code: Mapped[str] = mapped_column(String(8), nullable=False)
    niche: Mapped[str | None] = mapped_column(String(40))
    search_text: Mapped[str | None] = mapped_column(String(200))
    period: Mapped[str] = mapped_column(String(8), nullable=False)
    language: Mapped[str | None] = mapped_column(String(8))
    # chart = gráfico "mostPopular" (com ou sem categoria); search = busca por tema.
    mode: Mapped[str] = mapped_column(String(10), nullable=False)
    # never | running | ok | error
    status: Mapped[str] = mapped_column(String(10), default="never", nullable=False)
    last_error_code: Mapped[str | None] = mapped_column(String(60))
    last_error_message: Mapped[str | None] = mapped_column(Text)
    fetched_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    requested_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    last_viewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    # IDs (trending_videos.id) na ordem devolvida pela fonte.
    result_video_ids: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    # Filtros efetivamente aplicados na fonte e observações honestas sobre limitações.
    filters_applied_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    quota_cost: Mapped[int | None] = mapped_column(Integer)


class TrendingVideo(TimestampMixin, Base):
    __tablename__ = "trending_videos"
    __table_args__ = (
        UniqueConstraint("source_id", "platform_video_id", name="uq_trending_videos_source_video"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    source_id: Mapped[str] = mapped_column(ForeignKey("trend_sources.id", ondelete="CASCADE"), index=True)
    platform_video_id: Mapped[str] = mapped_column(String(64), nullable=False)
    canonical_url: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    creator_name: Mapped[str | None] = mapped_column(String(200))
    creator_id: Mapped[str | None] = mapped_column(String(64))
    thumbnail_url: Mapped[str | None] = mapped_column(Text)
    published_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    duration_seconds: Mapped[float | None] = mapped_column(Float)
    region_code: Mapped[str | None] = mapped_column(String(8))
    category_or_topic: Mapped[str | None] = mapped_column(String(200))
    available_metrics_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    source_rank: Mapped[int | None] = mapped_column(Integer)
    trend_score: Mapped[float | None] = mapped_column(Float)
    trend_score_explanation: Mapped[str | None] = mapped_column(Text)
    first_seen_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    last_metrics_at: Mapped[datetime | None] = mapped_column(UTCDateTime())

    snapshots: Mapped[list[TrendMetricSnapshot]] = relationship(
        back_populates="video", cascade="all, delete-orphan", order_by="TrendMetricSnapshot.captured_at"
    )


class TrendMetricSnapshot(Base):
    __tablename__ = "trend_metric_snapshots"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    trending_video_id: Mapped[str] = mapped_column(
        ForeignKey("trending_videos.id", ondelete="CASCADE"), index=True
    )
    captured_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, index=True)
    views: Mapped[int | None] = mapped_column(BigInteger)
    likes: Mapped[int | None] = mapped_column(BigInteger)
    comments: Mapped[int | None] = mapped_column(BigInteger)
    shares: Mapped[int | None] = mapped_column(BigInteger)
    other_metrics_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    video: Mapped[TrendingVideo] = relationship(back_populates="snapshots")
