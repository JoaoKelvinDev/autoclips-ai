"""Endpoints do Radar de Tendências (spec §17 e §22.8).

Nenhum endpoint chama a API externa de forma síncrona: a coleta roda no worker.
``POST /trends/videos/{id}/create-project`` entra na Fase 1, junto com o Motor de Cortes.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import AppError
from app.core.types import utcnow
from app.providers.trends.youtube import youtube_capabilities
from app.schemas.projects import ProjectView
from app.schemas.trends import (
    Capabilities,
    Language,
    Option,
    Period,
    Platform,
    RefreshRequest,
    RefreshResponse,
    Sort,
    SourcesResponse,
    SourceView,
    VideoDetail,
    VideosResponse,
)
from app.services import projects as projects_service
from app.services.trends import service
from app.services.trends.catalog import LANGUAGES, NICHES, PERIOD_LABELS, PLATFORMS, REGIONS, SORTS

router = APIRouter(prefix="/trends", tags=["trends"])

DB = Annotated[Session, Depends(get_db)]


def _validate(region: str, niche: str) -> None:
    if region not in REGIONS:
        raise AppError("invalid_region", "Região não suportada pelo Radar.", 422)
    if niche not in NICHES:
        raise AppError("invalid_niche", "Nicho desconhecido.", 422)


@router.get("/sources", response_model=SourcesResponse)
def list_sources(db: DB) -> SourcesResponse:
    now = utcnow()
    sources = service.ensure_sources(db)
    caps = youtube_capabilities()
    return SourcesResponse(
        sources=[SourceView(**service.source_view(sources[p], now)) for p in PLATFORMS],
        youtube_capabilities=Capabilities(
            supports_period_on_chart=caps.supports_period_on_chart,
            supports_period_on_search=caps.supports_period_on_search,
            supports_language_on_search=caps.supports_language_on_search,
            metrics=caps.metrics,
            notes=caps.notes,
        ),
        platforms=[Option(value=k, label=v) for k, v in PLATFORMS.items()],
        regions=[Option(value=k, label=v) for k, v in REGIONS.items()],
        niches=[Option(value=n.key, label=n.label) for n in NICHES.values()],
        periods=[Option(value=k, label=v) for k, v in PERIOD_LABELS.items()],
        languages=[Option(value=k, label=v) for k, v in LANGUAGES.items()],
        sorts=[Option(value=k, label=v) for k, v in SORTS.items()],
        default_region=get_settings().trend_default_region,
    )


@router.get("/videos", response_model=VideosResponse)
def list_videos(
    db: DB,
    platform: Platform = "youtube",
    region: Annotated[str, Query(min_length=2, max_length=2)] = "BR",
    niche: str = "all",
    q: Annotated[str | None, Query(max_length=200)] = None,
    period: Period = "7d",
    language: Language | None = None,
    sort: Sort = "trend",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 24,
) -> dict:
    _validate(region, niche)
    filters = service.TrendFilters(
        platform=platform,
        region=region,
        niche=niche,
        q=q,
        period=period,
        language=language,
        sort=sort,
        page=page,
        page_size=page_size,
    )
    return service.list_videos(db, filters)


@router.post("/refresh", response_model=RefreshResponse, status_code=status.HTTP_202_ACCEPTED)
def refresh(db: DB, body: RefreshRequest) -> RefreshResponse:
    _validate(body.region, body.niche)
    query = service.request_refresh(db, service.TrendFilters(**body.model_dump()))
    return RefreshResponse(query_id=query.id, status=query.status)


@router.post(
    "/videos/{video_id}/create-project", response_model=ProjectView, status_code=status.HTTP_201_CREATED
)
def create_project_from_trend(db: DB, video_id: str) -> dict:
    """Cria o projeto com a URL canônica; NÃO baixa nada até o usuário confirmar os direitos."""
    project = projects_service.create_from_trend(db, video_id)
    return projects_service.project_view(projects_service.get_project(db, project.id))


@router.get("/videos/{video_id}", response_model=VideoDetail)
def video_detail(db: DB, video_id: str) -> dict:
    return service.video_detail(db, video_id)
