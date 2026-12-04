"""Cortes candidatos/selecionados (spec §12.5).

Timestamps absolutos no vídeo original (``start_seconds``/``end_seconds``) e palavras com
timestamps relativos ao corte (``words_json``), prontos para a legenda da Fase 4.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, CheckConstraint, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.types import UTCDateTime, new_uuid
from app.models.trends import TimestampMixin


class Clip(TimestampMixin, Base):
    __tablename__ = "clips"
    __table_args__ = (
        CheckConstraint("end_seconds > start_seconds", name="ck_clips_end_after_start"),
        CheckConstraint("duration_seconds > 0", name="ck_clips_positive_duration"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    transcript_id: Mapped[str | None] = mapped_column(ForeignKey("transcripts.id", ondelete="SET NULL"))
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    start_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    end_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    duration_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    # {signals: {hook: 0.8, ...}, weights: {...}, positives: [...], warnings: [...], provider: ...}
    score_breakdown_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    selection_reason: Mapped[str] = mapped_column(Text, nullable=False)
    suggested_title: Mapped[str] = mapped_column(String(200), nullable=False)
    transcript_text: Mapped[str] = mapped_column(Text, nullable=False)
    words_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    intent: Mapped[str] = mapped_column(String(20), nullable=False)
    provider: Mapped[str] = mapped_column(String(20), nullable=False)
    # auto (seleção) | manual (criado pelo usuário)
    origin: Mapped[str] = mapped_column(String(10), default="auto", server_default="auto", nullable=False)
    # Legenda corrigida pelo usuário (words_json passa a ser a fonte da legenda, spec §8.4).
    captions_edited: Mapped[bool] = mapped_column(default=False, server_default="0", nullable=False)
    # Avaliação manual de qualidade (spec §17.4):
    # useful, standalone, complete, caption_quality, framing_quality, note.
    review_json: Mapped[dict | None] = mapped_column(JSON)
    # Capa (Fase C-3). Escolhas do usuário: text, style, frame_time. Gerado no render: used_text,
    # used_style, used_frame_time, intro_seconds.
    cover_json: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}", nullable=False)
    # pending | queued | rendering | rendered | outdated (editado depois do render) | failed
    render_status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    # Configuração usada no último render (enquadramento, proporção, estilo de legenda...).
    render_settings_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    rendered_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    render_error: Mapped[str | None] = mapped_column(Text)
    video_asset_id: Mapped[str | None] = mapped_column(ForeignKey("media_assets.id", ondelete="SET NULL"))
    subtitle_asset_id: Mapped[str | None] = mapped_column(ForeignKey("media_assets.id", ondelete="SET NULL"))
