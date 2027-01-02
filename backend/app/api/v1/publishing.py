"""Agenda de publicação dos cortes no TikTok (Fase P-1)."""

from __future__ import annotations

from html import escape
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import FileResponse, HTMLResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import AppError
from app.schemas.publishing import (
    Approve,
    ApproveMany,
    BufferUpdate,
    BufferView,
    KwaiConfig,
    KwaiConfigUpdate,
    KwaiTwinRequest,
    PostList,
    PostUpdate,
    PostView,
    PublishingSettings,
    PublishingSettingsView,
    ScheduleAnimationRequest,
    ScheduleProjectRequest,
    ScheduleRequest,
    ScheduleYouTubeRequest,
    ShareLink,
    TikTokAccount,
    TikTokConnect,
    TikTokCreator,
    YouTubeSettings,
)
from app.services.publishing import (
    buffer,
    kwai,
    mobile,
    service,
    tiktok_account,
    tunnel,
    youtube_account,
    youtube_posts,
)

router = APIRouter(prefix="/publishing", tags=["publishing"])

DB = Annotated[Session, Depends(get_db)]


@router.get("/settings", response_model=PublishingSettingsView)
def get_settings_(db: DB) -> dict:
    return service.preferences_view(db)


@router.put("/settings", response_model=PublishingSettingsView)
def put_settings(db: DB, body: PublishingSettings) -> dict:
    values = body.model_dump()
    for key in ("post_defaults", "auto_schedule", "auto_accounts", "require_approval"):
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
        title=body.title,
    )
    return service.get_view(db, post)


@router.post("/posts/{post_id}/cancel", response_model=PostView)
def cancel(db: DB, post_id: str) -> dict:
    return service.get_view(db, service.cancel_post(db, post_id))


@router.post("/posts/{post_id}/approve", response_model=list[PostView])
def approve(db: DB, post_id: str, body: Approve | None = None) -> list[dict]:
    """Aprova o vídeo: ele (e os irmãos no Kwai/outras contas) vai para a fila de envio."""
    opts = body.options.model_dump(exclude_none=True) if body and body.options else None
    return service.views(db, service.approve_post(db, post_id, opts))


@router.post("/posts/{post_id}/reject", response_model=list[PostView])
def reject(db: DB, post_id: str) -> list[dict]:
    return service.views(db, service.reject_post(db, post_id))


@router.post("/posts/approve")
def approve_many(db: DB, body: ApproveMany) -> dict:
    opts = body.options.model_dump(exclude_none=True) if body.options else None
    return {"approved": service.approve_many(db, body.ids, opts)}


@router.post("/posts/{post_id}/published", response_model=PostView)
def published(db: DB, post_id: str) -> dict:
    return service.get_view(db, service.mark_published(db, post_id))


@router.delete("/posts/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete(db: DB, post_id: str) -> None:
    service.delete_post(db, post_id)


@router.post("/posts/{post_id}/send", response_model=PostView)
def send_now(db: DB, post_id: str) -> dict:
    return service.get_view(db, service.send_now(db, post_id))


# --------------------------------------------------------------------------- Buffer (publicação automática)
@router.get("/buffer", response_model=BufferView)
def buffer_view(db: DB) -> dict:
    return buffer.view(db)


@router.post("/buffer/check", response_model=BufferView)
def buffer_check(db: DB) -> dict:
    """“Verificar conexão”: lê a chave do .env e busca os canais do TikTok na conta do Buffer."""
    return buffer.check(db)


@router.put("/buffer", response_model=BufferView)
def buffer_save(db: DB, body: BufferUpdate) -> dict:
    return buffer.save(db, enabled=body.enabled, channel_map=body.channel_map)


# --------------------------------------------------------------------------- Kwai (K-2, semiautomático)
@router.get("/kwai", response_model=KwaiConfig)
def kwai_config(db: DB) -> dict:
    return kwai.get_config(db)


@router.put("/kwai", response_model=KwaiConfig)
def kwai_save(db: DB, body: KwaiConfigUpdate) -> dict:
    return kwai.save_config(db, body.names, body.mirror)


@router.post("/posts/{post_id}/kwai", response_model=PostView, status_code=status.HTTP_201_CREATED)
def kwai_twin(db: DB, post_id: str, body: KwaiTwinRequest) -> dict:
    """“Também no Kwai”: cria o post do Kwai do mesmo vídeo, no mesmo horário."""
    twin = kwai.add_twin(db, service._get_post(db, post_id), body.profile_id)  # noqa: SLF001
    return service.get_view(db, twin)


@router.post("/kwai/videos/{kind}/{video_id}", response_model=PostView, status_code=status.HTTP_201_CREATED)
def kwai_schedule(db: DB, kind: str, video_id: str, body: KwaiTwinRequest) -> dict:
    """Agenda um vídeo pronto num perfil do Kwai, mesmo que ele já tenha saído no TikTok."""
    return service.get_view(db, kwai.schedule_video(db, kind, video_id, body.profile_id))


# --------------------------------------------------------------------------- vídeos prontos (Agenda)
@router.get("/videos")
def ready_videos(db: DB) -> dict:
    return {"items": mobile.ready_videos(db)}


@router.get("/videos/{kind}/{video_id}/thumb", include_in_schema=False)
def video_thumb(db: DB, kind: str, video_id: str) -> FileResponse:
    path = mobile.thumb_path(db, kind, video_id)
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})


def _qr_available() -> bool:
    try:
        import segno  # noqa: F401, PLC0415
    except ImportError:
        return False
    return True


def _share_url(db: Session, request: Request, post_id: str) -> tuple[str, bool]:
    """Com o servidor do celular ligado (SHARE_LAN_ENABLED), o link usa o IP do PC na rede; senão, só abre
    neste PC. Esse servidor só entrega a página do post (a API continua fechada para a rede)."""
    path = f"/api/v1/publishing/share/{post_id}/{kwai.share_token(db, post_id)}"
    s = get_settings()
    ip = kwai.lan_ip() if s.share_lan_enabled else None
    if ip:
        return f"http://{ip}:{s.share_lan_port}{path}", True
    return f"http://{request.url.hostname or '127.0.0.1'}:{request.url.port or 8000}{path}", False


@router.get("/posts/{post_id}/share", response_model=ShareLink)
def share_link(db: DB, request: Request, post_id: str) -> dict:
    """Link (e QR code, se disponível) para abrir o vídeo e a legenda deste post no celular."""
    service._get_post(db, post_id)  # noqa: SLF001
    url, lan = _share_url(db, request, post_id)
    qr = f"/api/v1/publishing/posts/{post_id}/share.svg" if _qr_available() else None
    return {"url": url, "lan": lan, "qr_url": qr}


@router.get("/posts/{post_id}/share.svg", include_in_schema=False)
def share_qr(db: DB, request: Request, post_id: str) -> Response:
    service._get_post(db, post_id)  # noqa: SLF001
    if not _qr_available():
        raise AppError("qr_unavailable", "QR code indisponível: instale a biblioteca opcional segno.", 404)
    import io  # noqa: PLC0415

    import segno  # noqa: PLC0415

    buf = io.BytesIO()
    segno.make(_share_url(db, request, post_id)[0], error="m").save(buf, kind="svg", scale=6, border=2)
    return Response(buf.getvalue(), media_type="image/svg+xml", headers={"Cache-Control": "no-store"})


# --------------------------------------------------------------------------- Fase M: QR por vídeo
def _mobile_base(request: Request) -> tuple[str, bool]:
    """Túnel HTTPS (o que o celular precisa); sem ele, a rede local ou este PC."""
    st = tunnel.status()
    if st["state"] == "ready" and st["url"]:
        return st["url"], True
    s = get_settings()
    ip = kwai.lan_ip() if s.share_lan_enabled else None
    if ip:
        return f"http://{ip}:{s.share_lan_port}", False
    return f"http://{request.url.hostname or '127.0.0.1'}:{request.url.port or 8000}", False


@router.get("/mobile/status")
def mobile_status() -> dict:
    return tunnel.status()


@router.get("/mobile/link")
def mobile_link(db: DB, request: Request, kind: str, id: str, dest: str | None = None) -> dict:  # noqa: A002
    """Link e QR code da página do celular de um vídeo; ``dest`` já abre no perfil escolhido."""
    mobile.ready_video(db, kind, id)
    base, https = _mobile_base(request)
    path = f"/api/v1/publishing/share/v/{kind}/{id}/{mobile.video_token(db, kind, id)}"
    query = f"?dest={quote(dest, safe='')}" if dest else ""
    st = tunnel.status()
    return {
        "url": base + path + query,
        "https": https,
        "qr_url": f"/api/v1/publishing/mobile/qr.svg?kind={kind}&id={id}" if _qr_available() else None,
        "state": st["state"],
        "message": st["message"],
    }


@router.get("/mobile/qr.svg", include_in_schema=False)
def mobile_qr(db: DB, request: Request, kind: str, id: str, dest: str | None = None) -> Response:  # noqa: A002
    link = mobile_link(db, request, kind, id, dest)
    if not _qr_available():
        raise AppError("qr_unavailable", "QR code indisponível: instale a biblioteca opcional segno.", 404)
    import io  # noqa: PLC0415

    import segno  # noqa: PLC0415

    buf = io.BytesIO()
    segno.make(link["url"], error="m").save(buf, kind="svg", scale=6, border=2, dark="#0f172a")
    return Response(buf.getvalue(), media_type="image/svg+xml", headers={"Cache-Control": "no-store"})


@router.post("/posts/{post_id}/phone/confirm", response_model=PostView)
def phone_confirm(db: DB, post_id: str) -> dict:
    """“Publiquei pelo celular” (pela Agenda do PC)."""
    return service.get_view(db, mobile.confirm_post(db, service._get_post(db, post_id)))  # noqa: SLF001


@router.post("/posts/{post_id}/phone/undo", status_code=status.HTTP_204_NO_CONTENT)
def phone_undo(db: DB, post_id: str) -> None:
    """“Não publiquei”: o post volta para a fila (ou some, se foi criado pelo celular)."""
    mobile.undo_post(db, service._get_post(db, post_id))  # noqa: SLF001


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


def _login_page(title: str, text: str, ok: bool) -> HTMLResponse:
    """Página simples mostrada na volta do login; quando dá certo, volta sozinha para a agenda."""
    back = f"{get_settings().app_base_url.rstrip('/')}/agenda"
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


@router.get("/tiktok/callback/", response_class=HTMLResponse, include_in_schema=False)
def tiktok_callback(
    db: DB,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    error_description: str | None = None,
) -> HTMLResponse:
    """Volta do login do TikTok (aberto no navegador): conclui e manda de volta para a agenda."""
    try:
        view = tiktok_account.finish_login(db, code, state, error_description or error)
        title, text, ok = "TikTok conectado!", f"Conta: {view.get('display_name') or 'conectada'}.", True
    except AppError as exc:
        title, text, ok = "Não foi possível conectar", exc.message, False
    return _login_page(title, text, ok)


# --------------------------------------------------------------------------- canal do YouTube (Fase Y-1)
class YouTubeTestIn(BaseModel):
    animation_id: str = Field(max_length=36)


@router.get("/youtube")
def youtube_status(db: DB) -> dict:
    return youtube_account.view(db)


@router.post("/youtube/connect")
def youtube_connect() -> dict:
    return {"url": youtube_account.start_login()}


@router.post("/youtube/disconnect")
def youtube_disconnect(db: DB) -> dict:
    return youtube_account.disconnect(db)


@router.post("/youtube/test")
def youtube_send_test(db: DB, body: YouTubeTestIn) -> dict:
    """Envia um vídeo do Studio como não listado, para conferir se o canal recebe certo."""
    return youtube_account.send_test(db, body.animation_id)


@router.post("/youtube/test/check")
def youtube_check_test(db: DB) -> dict:
    return youtube_account.check_test(db)


@router.get("/youtube/settings", response_model=YouTubeSettings)
def youtube_settings(db: DB) -> dict:
    """Horários do YouTube (separados dos do TikTok)."""
    return youtube_posts.get_settings_(db)


@router.put("/youtube/settings", response_model=YouTubeSettings)
def youtube_save_settings(db: DB, body: YouTubeSettings) -> dict:
    return youtube_posts.save_settings(db, body.windows, body.max_per_day)


@router.post(
    "/youtube/animations/{animation_id}", response_model=PostView, status_code=status.HTTP_201_CREATED
)
def youtube_schedule(db: DB, animation_id: str, body: ScheduleYouTubeRequest) -> dict:
    """Agenda um vídeo do Studio no YouTube Shorts (entra aguardando a aprovação)."""
    post = youtube_posts.schedule(
        db,
        animation_id,
        when=body.scheduled_at,
        title=body.title,
        caption=body.caption,
        hashtags=body.hashtags,
    )
    return service.get_view(db, post)


@router.get("/youtube/callback", response_class=HTMLResponse, include_in_schema=False)
def youtube_callback(
    db: DB, code: str | None = None, state: str | None = None, error: str | None = None
) -> HTMLResponse:
    """Volta do login do Google (aberto no navegador)."""
    try:
        channel = youtube_account.finish_login(db, code, state, error)["channel"] or {}
    except AppError as exc:
        return _login_page("Não foi possível conectar", exc.message, False)
    return _login_page("YouTube conectado!", f"Canal: {channel.get('title') or 'conectado'}.", True)
