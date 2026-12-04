"""Endpoints do Motor de Cortes — projetos, origem e jobs (spec §13).

O upload é feito com ``PUT /projects/{id}/upload`` e corpo binário (``application/octet-stream``),
gravado em streaming: evita guardar o vídeo inteiro em memória ou em arquivo temporário extra.
"""

from __future__ import annotations

from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.responses import FileResponse, PlainTextResponse
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.ratelimit import create_limiter, upload_limiter, validate_limiter
from app.schemas.projects import (
    CaptionBlocks,
    ClipList,
    ClipReview,
    ClipUpdate,
    ClipView,
    CoverUpdate,
    IngestRequest,
    JobView,
    ManualClip,
    ProcessRequest,
    ProjectCoverUpdate,
    ProjectCreate,
    ProjectList,
    ProjectView,
    RenderRequestBody,
    SelectRequest,
    SourceCapabilities,
    SourceValidateRequest,
    SourceValidateResponse,
    TranscriptView,
)
from app.services import clip_editing, covers, rendering, transcription
from app.services import clips as clips_service
from app.services import projects as service

router = APIRouter(tags=["projects"])

DB = Annotated[Session, Depends(get_db)]


@router.get("/sources/capabilities", response_model=SourceCapabilities)
def capabilities() -> SourceCapabilities:
    s = get_settings()
    return SourceCapabilities(
        upload=True,
        direct_url=s.source_direct_url_enabled,
        platform_links=s.source_ytdlp_enabled,
        platform_links_domains=s.source_ytdlp_allowed_domains,
        max_upload_size_mb=s.max_upload_size_mb,
        max_duration_minutes=s.max_source_duration_minutes,
        allowed_formats=["MP4", "MOV", "MKV", "WebM"],
    )


@router.post(
    "/sources/validate", response_model=SourceValidateResponse, dependencies=[Depends(validate_limiter)]
)
def validate_source(body: SourceValidateRequest) -> dict:
    return service.validate_source(body.url)


@router.post(
    "/projects",
    response_model=ProjectView,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(create_limiter)],
)
def create_project(db: DB, body: ProjectCreate) -> dict:
    project = service.create_project(
        db,
        source_type=body.source_type,
        source_url=body.source_url,
        title=body.title,
        rights_confirmed=body.rights_confirmed,
    )
    return service.project_view(service.get_project(db, project.id))


@router.get("/projects", response_model=ProjectList)
def list_projects(
    db: DB,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> dict:
    return service.list_projects(db, page, page_size)


@router.get("/projects/{project_id}", response_model=ProjectView)
def get_project(db: DB, project_id: str) -> dict:
    return service.project_view(service.get_project(db, project_id))


@router.put(
    "/projects/{project_id}/upload",
    response_model=JobView,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(upload_limiter)],
)
async def upload(
    db: DB,
    request: Request,
    project_id: str,
    filename: Annotated[str, Query(min_length=1, max_length=255)],
    rights_confirmed: bool = False,
) -> dict:
    job = await service.receive_upload(
        db, project_id, filename=filename, rights_confirmed=rights_confirmed, chunks=request.stream()
    )
    return service.job_view(job)


@router.post("/projects/{project_id}/ingest", response_model=JobView, status_code=status.HTTP_202_ACCEPTED)
def ingest(db: DB, project_id: str, body: IngestRequest) -> dict:
    return service.job_view(service.confirm_and_ingest(db, project_id, body.rights_confirmed))


@router.delete("/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(db: DB, project_id: str) -> Response:
    service.delete_project(db, project_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/projects/{project_id}/thumbnail")
def thumbnail(db: DB, project_id: str) -> FileResponse:
    path, mime = service.asset_path(db, project_id, "thumbnail")
    return FileResponse(path, media_type=mime, headers={"Cache-Control": "private, max-age=300"})


@router.get("/projects/{project_id}/source")
def source_video(db: DB, project_id: str) -> FileResponse:
    """Vídeo original para prévia (suporta Range, usado pelo player)."""
    path, mime = service.asset_path(db, project_id, "original")
    return FileResponse(path, media_type=mime, headers={"Cache-Control": "private, no-store"})


@router.get("/jobs/{job_id}", response_model=JobView)
def get_job(db: DB, job_id: str) -> dict:
    return service.job_view(service.get_job(db, job_id))


@router.post("/jobs/{job_id}/cancel", response_model=JobView)
def cancel_job(db: DB, job_id: str) -> dict:
    return service.job_view(service.cancel_job(db, job_id))


@router.post("/projects/{project_id}/process", response_model=JobView, status_code=status.HTTP_202_ACCEPTED)
def process(db: DB, project_id: str, body: ProcessRequest) -> dict:
    """Fase 2: extrai o áudio e transcreve localmente (fases seguintes estendem este job)."""
    return service.job_view(transcription.request_transcription(db, project_id, body.language))


@router.get("/projects/{project_id}/transcript", response_model=TranscriptView)
def get_transcript(db: DB, project_id: str) -> dict:
    return transcription.transcript_view(transcription.get_transcript(db, project_id))


@router.get("/projects/{project_id}/transcript/export")
def export_transcript(
    db: DB, project_id: str, format: Literal["srt", "vtt", "txt"] = "srt"
) -> PlainTextResponse:
    content, mime, filename = transcription.export_transcript(db, project_id, format)
    return PlainTextResponse(
        content,
        media_type=f"{mime}; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )


@router.post("/projects/{project_id}/select", response_model=JobView, status_code=status.HTTP_202_ACCEPTED)
def select(db: DB, project_id: str, body: SelectRequest) -> dict:
    """Refaz a escolha dos trechos com outras configurações (sem transcrever de novo)."""
    return service.job_view(clips_service.request_selection(db, project_id, body.model_dump()))


@router.get("/projects/{project_id}/clips", response_model=ClipList)
def list_clips(db: DB, project_id: str) -> dict:
    return clips_service.list_clips(db, project_id)


@router.get("/clips/{clip_id}", response_model=ClipView)
def get_clip(db: DB, clip_id: str) -> dict:
    return clips_service.clip_view(clips_service.get_clip(db, clip_id))


@router.post("/projects/{project_id}/render", response_model=JobView, status_code=status.HTTP_202_ACCEPTED)
def render_project(db: DB, project_id: str, body: RenderRequestBody) -> dict:
    """Gera MP4 vertical com legenda (+ SRT/ASS) para os cortes escolhidos (todos por padrão)."""
    overrides = body.model_dump(exclude={"clip_ids"})
    return service.job_view(rendering.request_render(db, project_id, body.clip_ids, overrides))


@router.post("/clips/{clip_id}/render", response_model=JobView, status_code=status.HTTP_202_ACCEPTED)
def render_clip(db: DB, clip_id: str, body: RenderRequestBody) -> dict:
    clip = clips_service.get_clip(db, clip_id)
    overrides = body.model_dump(exclude={"clip_ids"})
    return service.job_view(rendering.request_render(db, clip.project_id, [clip.id], overrides))


@router.get("/clips/{clip_id}/video")
def clip_video(db: DB, clip_id: str) -> FileResponse:
    """Prévia no player (suporta Range)."""
    path, mime, _ = rendering.clip_file(db, clip_id, "video")
    return FileResponse(path, media_type=mime, headers={"Cache-Control": "private, no-store"})


@router.get("/clips/{clip_id}/download")
def clip_download(
    db: DB, clip_id: str, kind: Literal["video", "srt", "ass", "cover"] = "video"
) -> FileResponse:
    path, mime, name = rendering.clip_file(db, clip_id, kind)
    return FileResponse(
        path,
        media_type=mime,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"},
    )


# --------------------------------------------------------------------------- capas (Fase C-3)
@router.put("/projects/{project_id}/cover")
def project_cover(db: DB, project_id: str, body: ProjectCoverUpdate) -> dict:
    """Liga/desliga as capas do projeto e fixa um estilo (ou "auto")."""
    project = service.get_project(db, project_id)
    covers.set_project_cover(db, project, enabled=body.enabled, style=body.style)
    return clips_service.list_clips(db, project_id)["cover_settings"]


@router.get("/clips/{clip_id}/cover")
def clip_cover(db: DB, clip_id: str) -> FileResponse:
    """Capa usada no último render (PNG 1080x1920)."""
    path, mime, _ = rendering.clip_file(db, clip_id, "cover")
    return FileResponse(path, media_type=mime, headers={"Cache-Control": "private, no-store"})


@router.get("/clips/{clip_id}/cover/preview")
def clip_cover_preview(
    db: DB,
    clip_id: str,
    text: Annotated[str | None, Query(max_length=80)] = None,
    style: str | None = None,
    frame_time: float | None = None,
) -> Response:
    """Prévia da capa com as escolhas atuais (ou as passadas aqui), sem salvar nada."""
    clip = clips_service.get_clip(db, clip_id)
    project = service.get_project(db, clip.project_id)
    png = covers.preview_png(project, clip, {"text": text, "style": style, "frame_time": frame_time})
    return Response(png, media_type="image/png", headers={"Cache-Control": "private, no-store"})


@router.put("/clips/{clip_id}/cover", response_model=ClipView)
def update_clip_cover(db: DB, clip_id: str, body: CoverUpdate) -> dict:
    """Salva texto/estilo/quadro da capa; o vídeo fica "desatualizado" até gerar de novo."""
    clip = clips_service.get_clip(db, clip_id)
    covers.update_clip_cover(
        db, clip, text=body.text, style=body.style, frame_time=body.frame_time, reset=body.reset
    )
    return clips_service.clip_view(clip)


@router.post("/clips/{clip_id}/cover/other-frame", response_model=ClipView)
def clip_cover_other_frame(db: DB, clip_id: str) -> dict:
    clip = clips_service.get_clip(db, clip_id)
    project = service.get_project(db, clip.project_id)
    covers.update_clip_cover(db, clip, frame_time=covers.other_frame(project, clip))
    return clips_service.clip_view(clip)


@router.patch("/clips/{clip_id}", response_model=ClipView)
def update_clip(db: DB, clip_id: str, body: ClipUpdate) -> dict:
    """Ajusta início/fim (encaixados nas palavras) e/ou título."""
    clip = clip_editing.update_clip(
        db, clip_id, start=body.start_seconds, end=body.end_seconds, title=body.suggested_title
    )
    return clips_service.clip_view(clip)


@router.delete("/clips/{clip_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_clip(db: DB, clip_id: str) -> Response:
    clip_editing.delete_clip(db, clip_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/clips/{clip_id}/captions", response_model=CaptionBlocks)
def get_captions(db: DB, clip_id: str) -> dict:
    return clip_editing.caption_blocks(db, clip_id)


@router.put("/clips/{clip_id}/captions", response_model=ClipView)
def put_captions(db: DB, clip_id: str, body: CaptionBlocks) -> dict:
    blocks = [b.model_dump() for b in body.blocks]
    return clips_service.clip_view(clip_editing.save_caption_blocks(db, clip_id, blocks))


@router.delete("/clips/{clip_id}/captions", response_model=ClipView)
def reset_captions(db: DB, clip_id: str) -> dict:
    """Descarta as correções da legenda e volta à transcrição."""
    return clips_service.clip_view(clip_editing.reset_captions(db, clip_id))


@router.post("/projects/{project_id}/clips", response_model=ClipView, status_code=status.HTTP_201_CREATED)
def create_manual_clip(db: DB, project_id: str, body: ManualClip) -> dict:
    clip = clip_editing.create_manual_clip(
        db, project_id, body.start_seconds, body.end_seconds, body.suggested_title
    )
    return clips_service.clip_view(clip)


@router.put("/clips/{clip_id}/review", response_model=ClipView)
def review_clip(db: DB, clip_id: str, body: ClipReview) -> dict:
    return clips_service.clip_view(clip_editing.save_review(db, clip_id, body.model_dump()))


@router.get("/quality/reviews")
def quality_reviews(db: DB) -> dict:
    """Resumo das avaliações manuais (spec §17.4) para ajustar os pesos da seleção."""
    return clip_editing.quality_summary(db)
