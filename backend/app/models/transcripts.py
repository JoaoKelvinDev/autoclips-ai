"""Transcrições (spec §12.4). Segmentos e palavras com timestamps são preservados em JSON."""

from __future__ import annotations

from sqlalchemy import JSON, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.types import new_uuid
from app.models.trends import TimestampMixin


class Transcript(TimestampMixin, Base):
    __tablename__ = "transcripts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    language: Mapped[str] = mapped_column(String(16), nullable=False)
    language_probability: Mapped[float | None] = mapped_column(Float)
    full_text: Mapped[str] = mapped_column(Text, nullable=False)
    # [{id, start, end, text, avg_logprob, no_speech_prob, words: [{start, end, word, probability}]}]
    segments_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    word_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    audio_duration_seconds: Mapped[float | None] = mapped_column(Float)
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    model_name: Mapped[str] = mapped_column(String(60), nullable=False)
    # Parâmetros usados (idioma forçado, VAD, device, compute_type, tempo de processamento...).
    params_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
