"""Agenda de publicação dos cortes no TikTok (Fase P-1)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.publishing import (
    PostList,
    PostUpdate,
    PostView,
    PublishingSettings,
    PublishingSettingsView,
    ScheduleProjectRequest,
    ScheduleRequest,
)
from app.services.publishing import service

router = APIRouter(prefix="/publishing", tags=["publishing"])

DB = Annotated[Session, Depends(get_db)]


@router.get("/settings", response_model=PublishingSettingsView)
def get_settings_(db: DB) -> dict:
    return service.preferences_view(db)


@router.put("/settings", response_model=PublishingSettingsView)
def put_settings(db: DB, body: PublishingSettings) -> dict:
    service.update_preferences(db, body.model_dump())
    return service.preferences_view(db)


@router.get("/posts", response_model=PostList)
def list_posts(db: DB, include_done: bool = False, project_id: str | None = None) -> dict:
    return service.list_posts(db, include_done=include_done, project_id=project_id)


@router.post("/posts", response_model=PostView, status_code=status.HTTP_201_CREATED)
def schedule(db: DB, body: ScheduleRequest) -> dict:
    post = service.schedule_clip(
        db, body.clip_id, when=body.scheduled_at, caption=body.caption, hashtags=body.hashtags
    )
    return service.get_view(db, post)


@router.post("/projects/{project_id}", response_model=list[PostView], status_code=status.HTTP_201_CREATED)
def schedule_project(db: DB, project_id: str, body: ScheduleProjectRequest) -> list[dict]:
    posts = service.schedule_project(db, project_id, body.clip_ids)
    return service.views(db, posts)


@router.patch("/posts/{post_id}", response_model=PostView)
def update(db: DB, post_id: str, body: PostUpdate) -> dict:
    post = service.update_post(
        db, post_id, when=body.scheduled_at, caption=body.caption, hashtags=body.hashtags
    )
    return service.get_view(db, post)


@router.post("/posts/{post_id}/cancel", response_model=PostView)
def cancel(db: DB, post_id: str) -> dict:
    return service.get_view(db, service.cancel_post(db, post_id))


@router.post("/posts/{post_id}/published", response_model=PostView)
def published(db: DB, post_id: str) -> dict:
    return service.get_view(db, service.mark_published(db, post_id))


@router.delete("/posts/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete(db: DB, post_id: str) -> None:
    service.delete_post(db, post_id)
