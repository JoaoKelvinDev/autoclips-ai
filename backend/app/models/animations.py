"""Studio IA — projetos de animação, fontes, cenas e assets gerados (spec §12.14–12.16).

O roteiro estruturado fica em ``script_json`` (blocos com narração, texto na tela, afirmações
ligadas às fontes e incertezas). As cenas do storyboard ficam em ``animation_scenes``.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Boolean, Float, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.types import UTCDateTime, new_uuid, utcnow
from app.models.trends import TimestampMixin

ANIMATION_STATUSES = (
    "draft",
    "researching",
    "script_ready",
    "storyboard_ready",
    "generating_assets",
    "rendering",
    "review",
    "completed",
    "failed",
    "cancelled",
)


class AnimationProject(TimestampMixin, Base):
    __tablename__ = "animation_projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str | None] = mapped_column(String(36))
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    # news_cluster | trending_video | url | text | topic
    input_type: Mapped[str] = mapped_column(String(20), nullable=False)
    news_cluster_id: Mapped[str | None] = mapped_column(
        ForeignKey("news_clusters.id", ondelete="SET NULL"), index=True
    )
    trending_video_id: Mapped[str | None] = mapped_column(
        ForeignKey("trending_videos.id", ondelete="SET NULL")
    )
    brief_text: Mapped[str | None] = mapped_column(Text)
    objective: Mapped[str] = mapped_column(String(20), nullable=False)
    visual_style: Mapped[str] = mapped_column(String(30), nullable=False)
    aspect_ratio: Mapped[str] = mapped_column(String(8), default="9:16", nullable=False)
    target_duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    language: Mapped[str] = mapped_column(String(10), default="pt-BR", nullable=False)
    tone: Mapped[str] = mapped_column(String(20), default="informativo", nullable=False)
    voice_preset: Mapped[str | None] = mapped_column(String(60))
    status: Mapped[str] = mapped_column(String(20), default="draft", nullable=False, index=True)
    budget_limit_usd: Mapped[float | None] = mapped_column(Numeric(10, 4))
    estimated_cost_usd: Mapped[float | None] = mapped_column(Numeric(10, 4))
    actual_cost_usd: Mapped[float | None] = mapped_column(Numeric(10, 4))
    rights_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # Assunto sensível (morte, violência, crianças, desastres...): exige revisão humana atenta.
    sensitive: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    script_json: Mapped[dict | None] = mapped_column(JSON)
    script_approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    style_guide_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    # Link de vídeo (Fase H-2): url, modo (retell/inspired), título/canal de origem e transcrição
    input_data_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    # Análise do link: idle | queued | running | completed | failed | cancelled (separada do render)
    link_status: Mapped[str] = mapped_column(String(20), default="idle", nullable=False)
    link_progress: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    link_message: Mapped[str | None] = mapped_column(String(200))
    link_error: Mapped[str | None] = mapped_column(Text)
    link_cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Render local (Fase 0.7B): idle | queued | rendering | completed | failed | cancelled
    render_status: Mapped[str] = mapped_column(String(20), default="idle", nullable=False)
    render_progress: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    render_message: Mapped[str | None] = mapped_column(String(200))
    render_error: Mapped[str | None] = mapped_column(Text)
    render_cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    render_settings_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    video_storage_key: Mapped[str | None] = mapped_column(String(500))
    video_duration_seconds: Mapped[float | None] = mapped_column(Float)
    rendered_at: Mapped[datetime | None] = mapped_column(UTCDateTime())

    sources: Mapped[list[SourceReference]] = relationship(
        back_populates="project", cascade="all, delete-orphan", order_by="SourceReference.position"
    )
    scenes: Mapped[list[AnimationScene]] = relationship(
        back_populates="project", cascade="all, delete-orphan", order_by="AnimationScene.scene_index"
    )
    assets: Mapped[list[GeneratedAsset]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )


class SourceReference(Base):
    __tablename__ = "source_references"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    animation_project_id: Mapped[str] = mapped_column(
        ForeignKey("animation_projects.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    # news_article | trending_video | url | user_text
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    url: Mapped[str | None] = mapped_column(Text)
    publisher: Mapped[str | None] = mapped_column(String(200))
    title: Mapped[str] = mapped_column(Text, nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    # Só o trecho efetivamente usado (manchete/metadado curto), nunca a matéria inteira.
    excerpt: Mapped[str | None] = mapped_column(Text)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)

    project: Mapped[AnimationProject] = relationship(back_populates="sources")


class AnimationScene(TimestampMixin, Base):
    __tablename__ = "animation_scenes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    animation_project_id: Mapped[str] = mapped_column(
        ForeignKey("animation_projects.id", ondelete="CASCADE"), index=True
    )
    scene_index: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    block_id: Mapped[str | None] = mapped_column(String(20))
    duration_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    narration_text: Mapped[str] = mapped_column(Text, nullable=False)
    visual_description: Mapped[str] = mapped_column(Text, nullable=False)
    on_screen_text: Mapped[str | None] = mapped_column(String(120))
    transition: Mapped[str | None] = mapped_column(String(20))
    # Modelo de composição: character_prop | big_text | prop_focus | checklist | title_card | sources_end
    layout: Mapped[str] = mapped_column(String(20), nullable=False)
    asset_requirements_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    source_reference_ids_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    # pending | generated | failed | manual
    asset_status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    # pending | rendered | failed
    render_status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    asset_ids_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)

    project: Mapped[AnimationProject] = relationship(back_populates="scenes")


class GeneratedAsset(Base):
    __tablename__ = "generated_assets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    animation_project_id: Mapped[str] = mapped_column(
        ForeignKey("animation_projects.id", ondelete="CASCADE"), index=True
    )
    scene_id: Mapped[str | None] = mapped_column(ForeignKey("animation_scenes.id", ondelete="CASCADE"))
    # image | video_scene | audio | svg | subtitle | final_video
    asset_type: Mapped[str] = mapped_column(String(20), nullable=False)
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    model: Mapped[str | None] = mapped_column(String(80))
    prompt: Mapped[str | None] = mapped_column(Text)
    storage_key: Mapped[str | None] = mapped_column(String(500))
    duration_seconds: Mapped[float | None] = mapped_column(Float)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    cost_usd: Mapped[float | None] = mapped_column(Numeric(10, 4))
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False, index=True)

    project: Mapped[AnimationProject] = relationship(back_populates="assets")
