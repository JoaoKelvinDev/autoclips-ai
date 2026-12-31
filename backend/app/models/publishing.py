"""Agenda de publicação dos cortes e dos vídeos do Studio IA (Fase P-1: só TikTok).

Cada ``ScheduledPost`` é um corte agendado para uma rede num horário (sempre em UTC no banco). O
agendador em segundo plano (``app.services.publishing.scheduler``) olha a fila a cada ~30 s: sem a rede
conectada, o post vira “hora de postar” (o usuário publica à mão com o vídeo e a legenda prontos).

``AppSetting`` guarda preferências globais simples (chave → JSON), como as faixas de horário.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.types import UTCDateTime, new_uuid
from app.models.animations import AnimationProject
from app.models.clips import Clip
from app.models.trends import TimestampMixin

# scheduled: na fila | due: chegou a hora, aguardando o usuário postar à mão | publishing: enviando
# sent: rascunho enviado ao TikTok (P-2) | published: postado | failed | cancelled
# queued: aprovado e já agendado no Buffer, que publica no horário (mesmo com o PC desligado)
# phone: o usuário está publicando pelo celular (Fase M): fora do agendador, aguardando "Publicou?"
POST_STATUSES = (
    "scheduled",
    "due",
    "publishing",
    "sent",
    "published",
    "failed",
    "cancelled",
    "phone",
    "queued",
)
# "pending" (Fase A-1): entrou sozinho na agenda e espera a aprovação do usuário; já reserva o horário.
ACTIVE_STATUSES = ("pending", "scheduled", "due", "publishing", "phone", "queued")


class ScheduledPost(TimestampMixin, Base):
    __tablename__ = "scheduled_posts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    # um post é de um corte (clip_id + project_id) OU de um vídeo do Studio IA (animation_id, migração 0014)
    clip_id: Mapped[str | None] = mapped_column(ForeignKey("clips.id", ondelete="CASCADE"), index=True)
    project_id: Mapped[str | None] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    animation_id: Mapped[str | None] = mapped_column(
        ForeignKey("animation_projects.id", ondelete="CASCADE"), index=True
    )
    platform: Mapped[str] = mapped_column(String(20), default="tiktok", nullable=False)
    scheduled_at: Mapped[datetime] = mapped_column(UTCDateTime(), index=True, nullable=False)
    caption: Mapped[str] = mapped_column(Text, default="", nullable=False)
    hashtags_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="scheduled", index=True, nullable=False)
    # manual (usuário posta) | draft (rascunho no TikTok, P-2) | direct (publicação direta, após auditoria)
    mode: Mapped[str] = mapped_column(String(10), default="manual", nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_error: Mapped[str | None] = mapped_column(Text)
    due_at: Mapped[datetime | None] = mapped_column(UTCDateTime())  # quando virou “hora de postar”
    done_at: Mapped[datetime | None] = mapped_column(UTCDateTime())  # enviado/postado
    external_id: Mapped[str | None] = mapped_column(String(100))  # publish_id do TikTok (P-2)
    # P-2B: auto (Buffer, direto ou rascunho, o que a conta permitir) | buffer | draft | direct
    delivery: Mapped[str] = mapped_column(String(10), default="auto", nullable=False)
    # privacy_level, allow_comment/duet/stitch, brand_content/brand_organic (só no post direto)
    post_options_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    post_url: Mapped[str | None] = mapped_column(String(300))  # link do post público, quando houver
    # P-3A: open_id da conta do TikTok que vai postar; vazio = a conta padrão na hora do envio
    account_id: Mapped[str | None] = mapped_column(String(100))

    clip: Mapped[Clip | None] = relationship(lazy="joined")
    animation: Mapped[AnimationProject | None] = relationship(lazy="joined")


class AppSetting(TimestampMixin, Base):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
