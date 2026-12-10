"""Agenda de publicação dos cortes no TikTok (Fase P-1)."""

from __future__ import annotations

from html import escape
from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import AppError
from app.schemas.publishing import (
    PostList,
    PostUpdate,
    PostView,
    PublishingSettings,
    PublishingSettingsView,
    ScheduleAnimationRequest,
    ScheduleProjectRequest,
    ScheduleRequest,
    TikTokAccount,
    TikTokConnect,
    TikTokCreator,
)
from app.services.publishing import service, tiktok_account

router = APIRouter(prefix="/publishing", tags=["publishing"])

DB = Annotated[Session, Depends(get_db)]


@router.get("/settings", response_model=PublishingSettingsView)
def get_settings_(db: DB) -> dict:
    return service.preferences_view(db)


@router.put("/settings", response_model=PublishingSettingsView)
def put_settings(db: DB, body: PublishingSettings) -> dict:
    values = body.model_dump()
    for key in ("post_defaults", "auto_schedule"):
        if values.get(key) is None:
            values.pop(key)
    service.update_preferences(db, values)
    return service.preferences_view(db)


@router.get("/posts", response_model=PostList)
def list_posts(db: DB, include_done: bool = False, project_id: str | None = None) -> dict:
    return service.list_posts(db, include_done=include_done, project_id=project_id)


@router.post("/posts", response_model=PostView, status_code=status.HTTP_201_CREATED)
def schedule(db: DB, body: ScheduleRequest) -> dict:
    post = service.schedule_clip(
        db,
        body.clip_id,
        when=body.scheduled_at,
        caption=body.caption,
        hashtags=body.hashtags,
        account_id=body.account_id,
    )
    return service.get_view(db, post)


@router.post("/projects/{project_id}", response_model=list[PostView], status_code=status.HTTP_201_CREATED)
def schedule_project(db: DB, project_id: str, body: ScheduleProjectRequest) -> list[dict]:
    posts = service.schedule_project(db, project_id, body.clip_ids, body.account_id)
    return service.views(db, posts)


@router.post("/animations/{animation_id}", response_model=PostView, status_code=status.HTTP_201_CREATED)
def schedule_animation(db: DB, animation_id: str, body: ScheduleAnimationRequest) -> dict:
    """Agenda o vídeo de um projeto do Studio IA no TikTok."""
    post = service.schedule_animation(
        db,
        animation_id,
        when=body.scheduled_at,
        caption=body.caption,
        hashtags=body.hashtags,
        account_id=body.account_id,
    )
    return service.get_view(db, post)


@router.patch("/posts/{post_id}", response_model=PostView)
def update(db: DB, post_id: str, body: PostUpdate) -> dict:
    post = service.update_post(
        db,
        post_id,
        when=body.scheduled_at,
        caption=body.caption,
        hashtags=body.hashtags,
        delivery=body.delivery,
        options=body.options.model_dump(exclude_none=True) if body.options else None,
        account_id=body.account_id,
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


@router.post("/posts/{post_id}/send", response_model=PostView)
def send_now(db: DB, post_id: str) -> dict:
    return service.get_view(db, service.send_now(db, post_id))


# --------------------------------------------------------------------------- conta do TikTok
@router.get("/tiktok", response_model=TikTokAccount)
def tiktok_status(db: DB, account: str | None = None) -> dict:
    return tiktok_account.account_view(db, account)


@router.get("/tiktok/creator", response_model=TikTokCreator)
def tiktok_creator(db: DB, account: str | None = None) -> dict:
    data = tiktok_account.creator_info(db, account=account)
    return {
        "nickname": data.get("creator_nickname"),
        "username": data.get("creator_username"),
        "avatar_url": data.get("creator_avatar_url"),
        "privacy_options": data.get("privacy_level_options") or [],
        "privacy_labels": service.PRIVACY_LABELS,
        "comment_disabled": bool(data.get("comment_disabled")),
        "duet_disabled": bool(data.get("duet_disabled")),
        "stitch_disabled": bool(data.get("stitch_disabled")),
        "max_duration_seconds": data.get("max_video_post_duration_sec"),
        "audited": tiktok_account.audited(),
    }


@router.post("/tiktok/connect", response_model=TikTokConnect)
def tiktok_connect(add: bool = False) -> dict:
    """``add=true``: o TikTok pergunta qual conta usar (para conectar mais uma)."""
    return {"url": tiktok_account.start_login(add=add)}


@router.post("/tiktok/disconnect", response_model=TikTokAccount)
def tiktok_disconnect(db: DB, account: str | None = None) -> dict:
    return tiktok_account.disconnect(db, account)


@router.post("/tiktok/accounts/{account_id}/default", response_model=TikTokAccount)
def tiktok_set_default(db: DB, account_id: str) -> dict:
    return tiktok_account.set_default(db, account_id)


@router.get("/tiktok/callback/", response_class=HTMLResponse, include_in_schema=False)
def tiktok_callback(
    db: DB,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    error_description: str | None = None,
) -> HTMLResponse:
    """Volta do login do TikTok (aberto no navegador): conclui e manda de volta para a agenda."""
    back = f"{get_settings().app_base_url.rstrip('/')}/agenda"
    try:
        view = tiktok_account.finish_login(db, code, state, error_description or error)
        title, text, ok = "TikTok conectado!", f"Conta: {view.get('display_name') or 'conectada'}.", True
    except AppError as exc:
        title, text, ok = "Não foi possível conectar", exc.message, False
    color = "#10b981" if ok else "#f43f5e"
    redirect = f'<meta http-equiv="refresh" content="2;url={escape(back)}">' if ok else ""
    html = (
        f"<!doctype html><html lang=pt-BR><head><meta charset=utf-8>{redirect}<title>AutoClips</title></head>"
        "<body style='font-family:system-ui;background:#0f172a;color:#e2e8f0;display:grid;place-items:center;"
        "height:100vh;margin:0'><div style='text-align:center'>"
        f"<h1 style='color:{color}'>{escape(title)}</h1><p>{escape(text)}</p>"
        f"<p><a style='color:#fb7185' href='{escape(back)}'>Voltar para a agenda</a></p></div></body></html>"
    )
    return HTMLResponse(html, status_code=200 if ok else 400)
