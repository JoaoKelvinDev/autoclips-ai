"""Contratos HTTP do Motor de Cortes (Fase 1: projetos e ingestão)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class SourceValidateRequest(BaseModel):
    url: str = Field(min_length=8, max_length=2048)


class SourceValidateResponse(BaseModel):
    supported: bool
    adapter: str | None
    title: str | None = None
    duration_seconds: float | None = None
    size_bytes: int | None = None
    notes: list[str] = []
    error_code: str | None
    message: str | None


class ProjectCreate(BaseModel):
    source_type: Literal["upload", "url"]
    source_url: str | None = Field(default=None, max_length=2048)
    title: str | None = Field(default=None, max_length=300)
    rights_confirmed: bool = False


class IngestRequest(BaseModel):
    rights_confirmed: bool


class JobView(BaseModel):
    id: str
    project_id: str
    job_type: str
    status: str
    current_stage: str | None
    stage_label: str | None
    progress: float | None
    cancel_requested: bool
    error_code: str | None
    error_message: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class MediaView(BaseModel):
    size_bytes: int
    duration_seconds: float | None
    mime_type: str
    checksum_sha256: str | None
    width: int | None = None
    height: int | None = None
    fps: float | None = None
    video_codec: str | None = None
    audio_codec: str | None = None
    has_audio: bool | None = None
    container: str | None = None
    rotation: int | None = None
    bit_rate: int | None = None


class TranscriptSummary(BaseModel):
    id: str
    language: str
    word_count: int
    segment_count: int
    model_name: str
    created_at: datetime


class ProjectView(BaseModel):
    id: str
    title: str
    status: str
    origin: str
    source_type: str
    source_url: str | None
    source_adapter: str | None
    source_filename: str | None
    rights_confirmed: bool
    rights_confirmed_at: datetime | None
    trending_video_id: str | None
    created_at: datetime
    updated_at: datetime
    settings: dict
    media: MediaView | None
    has_thumbnail: bool
    has_source_video: bool
    transcript: TranscriptSummary | None = None
    latest_job: JobView | None
    clip_count: int = 0


class ProjectList(BaseModel):
    items: list[ProjectView]
    total: int
    page: int
    page_size: int


class SourceCapabilities(BaseModel):
    upload: bool
    direct_url: bool
    platform_links: bool
    platform_links_domains: list[str]
    max_upload_size_mb: int
    max_duration_minutes: int
    allowed_formats: list[str]


class ProcessRequest(BaseModel):
    language: Literal["auto", "pt", "en", "es", "fr", "it", "de"] = "auto"


class WordView(BaseModel):
    start: float
    end: float
    word: str
    probability: float | None = None


class SegmentView(BaseModel):
    id: int
    start: float
    end: float
    text: str
    avg_logprob: float | None = None
    no_speech_prob: float | None = None
    words: list[WordView]


class TranscriptView(BaseModel):
    id: str
    project_id: str
    language: str
    language_probability: float | None
    full_text: str
    word_count: int
    audio_duration_seconds: float | None
    provider: str
    model_name: str
    params: dict
    segments: list[SegmentView]
    created_at: datetime


class SelectRequest(BaseModel):
    intent: (
        Literal["balanced", "educational", "storytelling", "funny_reaction", "opinion", "highlights"] | None
    ) = None
    clip_count: int | None = Field(default=None, ge=1, le=20)
    # Faixa validada em app.services.clips (cortes de até 45 s); aqui só barra valores absurdos.
    min_seconds: float | None = Field(default=None, ge=1, le=600)
    ideal_seconds: float | None = Field(default=None, ge=1, le=600)
    max_seconds: float | None = Field(default=None, ge=1, le=600)
    order: Literal["potential", "chronological"] | None = None
    auto_render: bool | None = None  # gerar os vídeos legendados logo após escolher os trechos


class ClipView(BaseModel):
    id: str
    project_id: str
    rank: int
    start_seconds: float
    end_seconds: float
    duration_seconds: float
    score: float
    signals: dict[str, float]
    weights: dict[str, float]
    positives: list[str]
    warnings: list[str]
    selection_reason: str
    suggested_title: str
    transcript_text: str
    words: list[WordView]
    intent: str
    provider: str
    render_status: str
    render_error: str | None = None
    rendered_at: datetime | None = None
    render_settings: dict | None = None
    has_video: bool = False
    platforms: list[dict] = []
    origin: str = "auto"
    captions_edited: bool = False
    review: dict | None = None
    cover: dict | None = None
    created_at: datetime


class CoverUpdate(BaseModel):
    text: str | None = Field(default=None, max_length=80)
    style: str | None = None
    frame_time: float | None = None
    reset: bool = False


class ProjectCoverUpdate(BaseModel):
    enabled: bool | None = None
    style: str | None = None


class SelectionSettings(BaseModel):
    intent: str
    clip_count: int
    min_seconds: float
    ideal_seconds: float
    max_seconds: float
    order: str
    auto_render: bool = True


class ClipList(BaseModel):
    items: list[ClipView]
    cover_settings: dict | None = None
    settings: SelectionSettings
    notes: list[str]
    provider: str | None
    generated_at: str | None
    intents: list[dict]
    signal_labels: dict[str, str]
    render_settings: dict
    render_options: dict


class RenderRequestBody(BaseModel):
    clip_ids: list[str] | None = Field(default=None, max_length=20)
    aspect_ratio: Literal["9:16", "1:1", "16:9"] | None = None
    framing: Literal["blur", "crop", "fit"] | None = None
    caption_style: Literal["dynamic", "bold", "clean", "none"] | None = None
    normalize_audio: bool | None = None


class ClipUpdate(BaseModel):
    start_seconds: float | None = Field(default=None, ge=0)
    end_seconds: float | None = Field(default=None, gt=0)
    suggested_title: str | None = Field(default=None, max_length=200)


class CaptionBlock(BaseModel):
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    text: str = Field(max_length=300)


class CaptionBlocks(BaseModel):
    clip_id: str | None = None
    captions_edited: bool = False
    blocks: list[CaptionBlock] = Field(max_length=500)


class ManualClip(BaseModel):
    start_seconds: float = Field(ge=0)
    end_seconds: float = Field(gt=0)
    suggested_title: str | None = Field(default=None, max_length=200)


class ClipReview(BaseModel):
    useful: bool | None = None
    standalone: bool | None = None
    complete: bool | None = None
    caption_quality: bool | None = None
    framing_quality: bool | None = None
    note: str | None = Field(default=None, max_length=500)
