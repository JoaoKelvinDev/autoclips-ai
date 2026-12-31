"""Fase M: publicar pelo celular com um QR code por vídeo (corte ou Studio IA).

O QR abre uma página (pelo túnel HTTPS da Cloudflare, ver ``tunnel.py``) com um botão por destino: cada
conta do TikTok conectada e cada perfil do Kwai. O botão copia a legenda e abre a tela de compartilhar do
Android com o vídeo (o app abre no editor). A Agenda se ajusta sozinha:

* ``start``: o post ativo desse vídeo nessa conta vira ``phone`` (fora do agendador; o estado anterior fica
  guardado). Sem post, cria um ``phone`` só do celular.
* ``confirm``: publicado. ``undo``: o post volta para a fila (o da agenda) ou some (o criado pelo celular).
"""

from __future__ import annotations

import hashlib
import hmac
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.types import utcnow
from app.models.animations import AnimationProject
from app.models.clips import Clip
from app.models.publishing import ScheduledPost
from app.services.publishing import kwai, service, tiktok_account

KINDS = ("clip", "studio")
REOPEN = ("scheduled", "due", "failed", "queued")  # posts da agenda que o celular pode assumir
PHONE_KEY = "_phone"  # em post_options_json: estado anterior (status e horário) para o "Não"


# --------------------------------------------------------------------------- vídeo e chave
def video_token(db: Session, kind: str, video_id: str) -> str:
    return hmac.new(kwai._secret(db), f"{kind}:{video_id}".encode(), hashlib.sha256).hexdigest()[:32]  # noqa: SLF001


def check_video(db: Session, kind: str, video_id: str, token: str) -> Clip | AnimationProject:
    if kind not in KINDS or not hmac.compare_digest(video_token(db, kind, video_id), token or ""):
        raise AppError("not_found", "Link inválido.", 404)
    return ready_video(db, kind, video_id)


def ready_video(db: Session, kind: str, video_id: str) -> Clip | AnimationProject:
    if kind == "clip":
        return service._ready_clip(db, video_id)  # noqa: SLF001
    if kind == "studio":
        return service._ready_animation(db, video_id)  # noqa: SLF001
    raise AppError("not_found", "Vídeo não encontrado.", 404)


def video_path(db: Session, kind: str, video_id: str):  # noqa: ANN201
    if kind == "studio":
        from app.services.studio import jobs as studio_jobs  # noqa: PLC0415

        return studio_jobs.video_file(db, video_id)[0]
    from app.services import rendering  # noqa: PLC0415

    return rendering.clip_file(db, video_id, "video")[0]


def video_title(video: Clip | AnimationProject) -> str:
    return (video.title if isinstance(video, AnimationProject) else video.suggested_title) or "Vídeo"


# --------------------------------------------------------------------------- destinos
def destinations(db: Session) -> list[dict]:
    """Contas do TikTok conectadas e perfis do Kwai, na ordem em que aparecem na página."""
    out = [
        {"id": acc_id, "platform": "tiktok", "label": f"TikTok: {name}"}
        for acc_id, name in tiktok_account.account_names(db).items()
    ]
    out += [
        {"id": pid, "platform": kwai.PLATFORM, "label": f"Kwai: {name}"}
        for pid, name in kwai.profile_names(db).items()
    ]
    return out


def _destination(db: Session, dest_id: str) -> dict:
    for d in destinations(db):
        if d["id"] == dest_id:
            return d
    raise AppError("unknown_account", "Essa conta não está mais conectada ao AutoClips.", 422)


def _video_filter(kind: str, video_id: str):  # noqa: ANN202
    column = ScheduledPost.clip_id if kind == "clip" else ScheduledPost.animation_id
    return column == video_id


def _posts(
    db: Session, kind: str, video_id: str, dest: dict, statuses: tuple[str, ...]
) -> list[ScheduledPost]:
    rows = db.scalars(
        select(ScheduledPost)
        .where(
            _video_filter(kind, video_id),
            ScheduledPost.platform == dest["platform"],
            ScheduledPost.status.in_(statuses),
        )
        .order_by(ScheduledPost.scheduled_at)
    ).unique()
    if dest["platform"] == kwai.PLATFORM:
        return [p for p in rows if p.account_id == dest["id"]]
    return [p for p in rows if service._acct(db, p.account_id) == dest["id"]]  # noqa: SLF001


def _draft_post(db: Session, kind: str, video: Clip | AnimationProject, dest: dict) -> ScheduledPost:
    """Post (ainda fora do banco) com a legenda sugerida, como a Agenda faria."""
    tags = service.get_preferences(db)["default_hashtags"]
    if kind == "clip":
        caption = service.suggest_caption(video)
        hashtags = service.suggest_hashtags(video, tags)
    else:
        caption = service.suggest_animation_caption(video)
        hashtags = service.suggest_animation_hashtags(video, tags)
    return ScheduledPost(
        clip_id=video.id if kind == "clip" else None,
        project_id=video.project_id if kind == "clip" else None,
        animation_id=video.id if kind == "studio" else None,
        platform=dest["platform"],
        account_id=dest["id"],
        caption=caption,
        hashtags_json=hashtags,
        scheduled_at=utcnow(),
        status="phone",
        mode="phone",
    )


def texts_for(post: ScheduledPost, platform: str) -> dict:
    if platform == kwai.PLATFORM:
        return {"title": kwai.title_for(post), "text": kwai.text_for(post)}
    return {"title": None, "text": service.full_caption(post)}


def page_data(db: Session, kind: str, video_id: str) -> dict:
    """O que a página do celular mostra: título do vídeo e, por destino, o texto a copiar e o estado."""
    video = ready_video(db, kind, video_id)
    items = []
    for dest in destinations(db):
        current = _posts(db, kind, video_id, dest, (*REOPEN, "phone"))
        done = _posts(db, kind, video_id, dest, ("published",))
        post = current[0] if current else _draft_post(db, kind, video, dest)
        items.append(
            {
                **dest,
                **texts_for(post, dest["platform"]),
                "state": "phone"
                if current and current[0].status == "phone"
                else "published"
                if done
                else "ready",
            }
        )
    return {"title": video_title(video), "destinations": items}


# --------------------------------------------------------------------------- start / confirm / undo
def start(db: Session, kind: str, video_id: str, dest_id: str) -> ScheduledPost:
    video = ready_video(db, kind, video_id)
    dest = _destination(db, dest_id)
    phone = _posts(db, kind, video_id, dest, ("phone",))
    if phone:  # tocou de novo no mesmo botão
        return phone[0]
    current = _posts(db, kind, video_id, dest, REOPEN)
    if current:
        post = current[0]
        service.leave_buffer(db, post)  # publicar pelo celular e pelo Buffer sairia em dobro
        prev = {"status": post.status, "scheduled_at": post.scheduled_at.isoformat()}
        post.post_options_json = {**(post.post_options_json or {}), PHONE_KEY: prev}
        if dest["platform"] != kwai.PLATFORM and not post.account_id:
            post.account_id = dest["id"]  # fixa a conta (era "a padrão")
    else:
        post = _draft_post(db, kind, video, dest)
        db.add(post)
    post.status = "phone"
    post.last_error = None
    db.commit()
    db.refresh(post)
    return post


def _phone_post(db: Session, kind: str, video_id: str, dest_id: str) -> ScheduledPost | None:
    dest = _destination(db, dest_id)
    found = _posts(db, kind, video_id, dest, ("phone",))
    return found[0] if found else None


def confirm_post(db: Session, post: ScheduledPost) -> ScheduledPost:
    if post.status != "phone":
        raise AppError("not_editable", "Esse post não está sendo publicado pelo celular.", 409)
    post.status = "published"
    post.done_at = utcnow()
    post.post_options_json = {k: v for k, v in (post.post_options_json or {}).items() if k != PHONE_KEY}
    db.commit()
    return post


def undo_post(db: Session, post: ScheduledPost) -> ScheduledPost | None:
    """“Não publiquei”: o post da agenda volta para a fila no horário original; o do celular some."""
    if post.status != "phone":
        raise AppError("not_editable", "Esse post não está sendo publicado pelo celular.", 409)
    if post.mode == "phone":
        db.delete(post)
        db.commit()
        return None
    prev = (post.post_options_json or {}).get(PHONE_KEY) or {}
    post.post_options_json = {k: v for k, v in (post.post_options_json or {}).items() if k != PHONE_KEY}
    post.status = "scheduled"  # se o horário já passou, o agendador remarca (regra do atraso)
    post.due_at = None
    if prev.get("scheduled_at"):
        post.scheduled_at = datetime.fromisoformat(prev["scheduled_at"])
    db.commit()
    return post


def confirm(db: Session, kind: str, video_id: str, dest_id: str) -> ScheduledPost:
    post = _phone_post(db, kind, video_id, dest_id)
    if post is None:  # a confirmação chegou sem o start (ou depois de um "Não"): registra mesmo assim
        post = start(db, kind, video_id, dest_id)
    return confirm_post(db, post)


def undo(db: Session, kind: str, video_id: str, dest_id: str) -> None:
    post = _phone_post(db, kind, video_id, dest_id)
    if post is not None:
        undo_post(db, post)
