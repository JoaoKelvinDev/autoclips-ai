"""Trava contra repetição: o mesmo vídeo nunca sai duas vezes no mesmo perfil.

O que conta é o perfil onde o post sai de verdade. No TikTok, uma conta do app pode publicar por outro canal
do Buffer, e dois nomes de conta podem levar ao mesmo perfil. Por isso a comparação usa o canal por onde o
post já foi enviado ou, se ainda não foi, o canal que a conta usa hoje.

A conferência acontece ao agendar, ao aprovar, ao trocar de conta, no celular e de novo na hora do envio.
Para repostar de propósito, o usuário apaga o post antigo do histórico.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.publishing import ACTIVE_STATUSES, ScheduledPost

CODE = "repeated"
LIVE = (*ACTIVE_STATUSES, "sent", "published")
COMMITTED = ("published", "queued", "publishing", "sent", "phone")  # saiu, ou já está saindo
ROUTED = ("published", "queued", "publishing")
_HANDLE = re.compile(r"/@([^/?]+)")


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def account_profile(db: Session, platform: str, account_id: str | None) -> str:
    """Perfil em que um post desta conta sairia hoje."""
    from app.services.publishing import buffer, service  # noqa: PLC0415

    if platform != service.PLATFORM:
        return f"{platform}:{account_id or ''}"
    channel = buffer.route(db, account_id)
    if channel:
        return f"canal:{channel['id']}"
    if buffer.is_own(account_id):
        return f"canal:{account_id.removeprefix(buffer.OWN)}"
    return f"conta:{service._acct(db, account_id)}"  # noqa: SLF001


def profile(db: Session, post: ScheduledPost) -> str:
    """Perfil onde o post saiu, está marcado ou vai sair."""
    from app.services.publishing import buffer, service  # noqa: PLC0415

    if post.platform == service.PLATFORM and post.status in ROUTED:
        sent = buffer.info(post).get("channel") if post.mode == buffer.MODE else None
        if sent:
            return f"canal:{sent}"
        handle = _HANDLE.search(post.post_url or "")
        if handle:
            for account_id, name in buffer.channel_names(db).items():
                if name.casefold() == handle.group(1).casefold():
                    return f"canal:{account_id.removeprefix(buffer.OWN)}"
    return account_profile(db, post.platform, post.account_id)


def _others(db: Session, post: ScheduledPost, where: str) -> list[ScheduledPost]:
    column = ScheduledPost.clip_id if post.clip_id else ScheduledPost.animation_id
    stmt = select(ScheduledPost).where(
        column == (post.clip_id or post.animation_id),
        ScheduledPost.platform == post.platform,
        ScheduledPost.status.in_(LIVE),
    )
    found = [p for p in db.scalars(stmt).unique() if p is not post and profile(db, p) == where]
    return sorted(found, key=lambda p: (p.status != "published", _aware(p.scheduled_at), p.id or ""))


def find(db: Session, post: ScheduledPost) -> ScheduledPost | None:
    """Outro post deste vídeo no mesmo perfil, inclusive os que ainda esperam aprovação."""
    return next(iter(_others(db, post, profile(db, post))), None)


def ahead(db: Session, post: ScheduledPost) -> ScheduledPost | None:
    """O post que tem a vez neste perfil: já saiu, já está a caminho ou está na fila antes deste."""
    mine = (_aware(post.scheduled_at), post.id or "")
    for other in _others(db, post, profile(db, post)):
        if other.status in COMMITTED:
            return other
        if other.status in ("scheduled", "due") and (_aware(other.scheduled_at), other.id) < mine:
            return other
    return None


def message(db: Session, other: ScheduledPost) -> str:
    from app.services.publishing import service  # noqa: PLC0415

    view = service.get_view(db, other)
    local = service._zone(service.get_preferences(db))  # noqa: SLF001
    when = _aware((other.status == "published" and other.done_at) or other.scheduled_at).astimezone(local)
    place = f"{view['platform_label']} {view['buffer_channel'] or view['account_name'] or ''}".strip()
    if other.status == "published":
        return (
            f"Este vídeo já saiu em {place} ({when:%d/%m às %H:%M}). Para não repetir, ele não entra de novo "
            "nesse perfil. Se quiser mesmo repostar, apague antes o post antigo do histórico."
        )
    return f"Este vídeo já está na agenda de {place} ({when:%d/%m às %H:%M}). Ele só sai uma vez por perfil."


def refuse(db: Session, other: ScheduledPost | None) -> None:
    if other is not None:
        raise AppError(CODE, message(db, other), 409)


def hold_back(db: Session, post: ScheduledPost) -> bool:
    """Última conferência, na hora do envio: o repetido não sai e volta para o usuário decidir."""
    other = ahead(db, post)
    if other is None:
        return False
    post.status = "pending"
    post.last_error = message(db, other)
    db.commit()
    return True
