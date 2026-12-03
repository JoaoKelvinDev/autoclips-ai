"""Modelos do Motor de Cortes — entrada de mídia (spec §12.1–12.3).

* ``projects``         — um vídeo de origem (upload ou link) e a confirmação de direitos.
* ``media_assets``     — arquivos privados do projeto (original, miniatura; depois áudio, cortes...).
* ``processing_jobs``  — execução em background com estado/etapa reais.

Caminhos locais nunca saem da API: ``storage_key`` é relativo ao storage e só o backend o resolve.
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import JSON, BigInteger, Boolean, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.types import UTCDateTime, new_uuid, utcnow
from app.models.trends import TimestampMixin

if TYPE_CHECKING:
    from app.models.clips import Clip
    from app.models.transcripts import Transcript

# Estados do projeto (entrada de mídia).
PROJECT_STATUSES = (
    "awaiting_confirmation",  # criado (ex.: pelo Radar) sem confirmação de direitos
    "awaiting_upload",  # direitos confirmados, aguardando o arquivo
    "ingesting",  # baixando/inspecionando
    "ready",  # origem validada e disponível para processamento
    "transcribing",  # extraindo áudio / transcrevendo (Fase 2)
    "transcribed",  # transcrição pronta
    "analyzing",  # escolhendo os melhores trechos (Fase 3)
    "clips_ready",  # cortes candidatos prontos
    "rendering",  # gerando os vídeos dos cortes (Fase 4)
    "failed",
    "cancelled",
)

# Estados de job (spec §14).
JOB_ACTIVE = ("queued", "downloading", "inspecting", "transcribing", "analyzing", "rendering")
JOB_TERMINAL = ("completed", "failed", "cancelled")


class Project(TimestampMixin, Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str | None] = mapped_column(String(36))
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    source_type: Mapped[str] = mapped_column(String(10), nullable=False)  # upload | url
    source_url: Mapped[str | None] = mapped_column(Text)
    source_adapter: Mapped[str | None] = mapped_column(String(20))  # upload | direct | ytdlp
    source_filename: Mapped[str | None] = mapped_column(String(255))
    rights_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    rights_confirmed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    status: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    origin: Mapped[str] = mapped_column(String(20), default="manual", nullable=False)  # manual | radar
    trending_video_id: Mapped[str | None] = mapped_column(
        ForeignKey("trending_videos.id", ondelete="SET NULL"), index=True
    )
    # Preferências de processamento (quantidade/duração de cortes etc.) — usadas a partir da Fase 3.
    settings_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    assets: Mapped[list[MediaAsset]] = relationship(
        back_populates="project", cascade="all, delete-orphan", order_by="MediaAsset.created_at"
    )
    jobs: Mapped[list[ProcessingJob]] = relationship(
        back_populates="project", cascade="all, delete-orphan", order_by="ProcessingJob.created_at"
    )
    transcripts: Mapped[list[Transcript]] = relationship(
        cascade="all, delete-orphan", order_by="Transcript.created_at"
    )
    clips: Mapped[list[Clip]] = relationship(cascade="all, delete-orphan", order_by="Clip.rank")


class MediaAsset(Base):
    __tablename__ = "media_assets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    # original | thumbnail | audio | clip | caption
    asset_type: Mapped[str] = mapped_column(String(20), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    duration_seconds: Mapped[float | None] = mapped_column(Float)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    checksum_sha256: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)

    project: Mapped[Project] = relationship(back_populates="assets")


class ProcessingJob(Base):
    __tablename__ = "processing_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    job_type: Mapped[str] = mapped_column(String(20), nullable=False)  # ingest | process (Fase 2+)
    status: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    current_stage: Mapped[str | None] = mapped_column(String(60))
    # 0–100 apenas quando há progresso real (bytes baixados); senão NULL.
    progress: Mapped[float | None] = mapped_column(Float)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    error_code: Mapped[str | None] = mapped_column(String(60))
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False, index=True)

    project: Mapped[Project] = relationship(back_populates="jobs")
