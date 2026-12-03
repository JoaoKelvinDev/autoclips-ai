"""Endpoints do Radar de Notícias (spec §17).

``POST /trends/news/{cluster_id}/create-animation`` entra na Fase 0.7, junto com o Studio IA.
"""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.news import ClusterDetail, DetachResponse, NewsListResponse, NewsRefreshResponse
from app.services.news import service

router = APIRouter(prefix="/trends/news", tags=["news"])

DB = Annotated[Session, Depends(get_db)]


@router.get("", response_model=NewsListResponse)
def list_news(
    db: DB,
    period: Literal["6h", "24h", "72h"] = "24h",
    q: Annotated[str | None, Query(max_length=200)] = None,
    sort: Literal["coverage", "recent", "sources"] = "coverage",
    min_sources: Annotated[int, Query(ge=1, le=20)] = 1,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
) -> dict:
    return service.list_clusters(
        db, period=period, q=q, sort=sort, min_sources=min_sources, page=page, page_size=page_size
    )


@router.post("/refresh", response_model=NewsRefreshResponse, status_code=status.HTTP_202_ACCEPTED)
def refresh_news(db: DB) -> NewsRefreshResponse:
    run = service.request_refresh(db)
    return NewsRefreshResponse(run_id=run.id, status=run.status)


@router.get("/{cluster_id}", response_model=ClusterDetail)
def news_detail(db: DB, cluster_id: str) -> dict:
    return service.cluster_detail(db, cluster_id)


@router.post("/articles/{article_id}/detach", response_model=DetachResponse)
def detach(db: DB, article_id: str) -> dict:
    return service.detach_article(db, article_id)
