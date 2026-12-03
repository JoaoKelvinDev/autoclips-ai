"""Modelos do Radar de Notícias (spec §12.10–12.13).

* ``news_sources``            — feeds RSS de veículos e agregadores (GDELT).
* ``news_articles``           — matéria normalizada (manchete, veículo, data, link, excerto curto).
* ``news_clusters``           — assunto que agrupa matérias semelhantes.
* ``news_coverage_snapshots`` — números agregados do assunto a cada coleta.
* ``news_refresh_runs``       — execuções de coleta (estado visível na UI).

Não guardamos texto integral de matérias nem inferimos leitores/engajamento.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.types import UTCDateTime, new_uuid, utcnow
from app.models.trends import TimestampMixin


class NewsSource(TimestampMixin, Base):
    __tablename__ = "news_sources"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    # Chave estável da configuração (ex.: "rss:g1", "gdelt").
    source_key: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)
    provider_name: Mapped[str] = mapped_column(String(40), nullable=False)
    source_kind: Mapped[str] = mapped_column(String(20), nullable=False)  # aggregator | rss
    publisher_name: Mapped[str | None] = mapped_column(String(120))
    base_url: Mapped[str] = mapped_column(Text, nullable=False)
    # active | needs_credentials | restricted | disabled | error | rate_limited
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    terms_checked_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    last_sync_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    last_error_code: Mapped[str | None] = mapped_column(String(60))
    last_error_message: Mapped[str | None] = mapped_column(Text)
    blocked_until: Mapped[datetime | None] = mapped_column(UTCDateTime())
    # Sem segredos: ETag/Last-Modified para GET condicional, idioma, país.
    configuration_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)


class NewsCluster(TimestampMixin, Base):
    __tablename__ = "news_clusters"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    canonical_topic: Mapped[str] = mapped_column(Text, nullable=False)
    # Estrutura do resumo extrativo (summary, key_claims, known_unknowns, last_verified_at).
    summary_json: Mapped[dict | None] = mapped_column(JSON)
    category: Mapped[str | None] = mapped_column(String(60))
    country_code: Mapped[str | None] = mapped_column(String(8))
    first_seen_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, index=True)
    coverage_score: Mapped[float | None] = mapped_column(Float)
    coverage_explanation: Mapped[str | None] = mapped_column(Text)
    # unreviewed | single_source | multi_source | conflicting_reports | reviewed
    verification_status: Mapped[str] = mapped_column(String(30), default="unreviewed", nullable=False)
    source_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    articles: Mapped[list[NewsArticle]] = relationship(back_populates="cluster")
    snapshots: Mapped[list[NewsCoverageSnapshot]] = relationship(
        back_populates="cluster", cascade="all, delete-orphan", order_by="NewsCoverageSnapshot.captured_at"
    )


class NewsArticle(TimestampMixin, Base):
    __tablename__ = "news_articles"
    __table_args__ = (UniqueConstraint("canonical_url", name="uq_news_articles_url"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    source_id: Mapped[str] = mapped_column(ForeignKey("news_sources.id", ondelete="CASCADE"), index=True)
    external_id: Mapped[str | None] = mapped_column(String(300))
    canonical_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    publisher_name: Mapped[str] = mapped_column(String(200), nullable=False)
    publisher_domain: Mapped[str | None] = mapped_column(String(200))
    author_name: Mapped[str | None] = mapped_column(String(200))
    language: Mapped[str | None] = mapped_column(String(16))
    country_code: Mapped[str | None] = mapped_column(String(8))
    published_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), index=True)
    discovered_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)
    description_or_excerpt: Mapped[str | None] = mapped_column(Text)
    # Hash do texto normalizado: páginas com o mesmo texto são republicações, não fontes independentes.
    content_hash: Mapped[str | None] = mapped_column(String(64), index=True)
    cluster_id: Mapped[str | None] = mapped_column(
        ForeignKey("news_clusters.id", ondelete="SET NULL"), index=True
    )
    # Matéria separada manualmente: o agrupamento automático não a junta de novo.
    manually_detached: Mapped[bool] = mapped_column(default=False, nullable=False)

    cluster: Mapped[NewsCluster | None] = relationship(back_populates="articles")


class NewsCoverageSnapshot(Base):
    __tablename__ = "news_coverage_snapshots"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    cluster_id: Mapped[str] = mapped_column(ForeignKey("news_clusters.id", ondelete="CASCADE"), index=True)
    captured_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    article_count: Mapped[int | None] = mapped_column(Integer)
    distinct_publisher_count: Mapped[int | None] = mapped_column(Integer)
    provider_volume_signal: Mapped[float | None] = mapped_column(Float)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    cluster: Mapped[NewsCluster] = relationship(back_populates="snapshots")


class NewsRefreshRun(Base):
    __tablename__ = "news_refresh_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    status: Mapped[str] = mapped_column(String(12), nullable=False)  # running | ok | partial | error
    trigger: Mapped[str] = mapped_column(String(12), nullable=False)  # manual | auto
    started_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, index=True)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    articles_seen: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    articles_new: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # {source_key: {"code": ..., "message": ...}} das fontes que falharam nesta execução.
    errors_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
