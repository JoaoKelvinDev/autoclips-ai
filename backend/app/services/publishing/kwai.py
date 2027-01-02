"""K-2: Kwai semiautomático.

O Kwai não tem API de publicação aberta para pessoa física no Brasil (só com contrato de parceria). Então
o AutoClips faz tudo menos o último toque: cada vídeo que entra na agenda do TikTok ganha um post “gêmeo”
para cada perfil do Kwai cadastrado, no mesmo horário. Na hora, ele vira “Hora de postar no Kwai” (com
notificação), com o vídeo para baixar, o título (até 30 caracteres) e a legenda prontos para copiar, e um
link/QR code para abrir tudo no celular (o Kwai é usado pelo app).

Os perfis são só nomes (não há login): servem para separar a fila e lembrar onde postar.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import socket
import unicodedata

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.types import utcnow
from app.models.publishing import ACTIVE_STATUSES, AppSetting, ScheduledPost

PLATFORM = "kwai"
CONFIG_KEY = "kwai_profiles"
SHARE_KEY = "share_secret"
TITLE_MAX = 30
TEXT_MAX = 1000
MAX_PROFILES = 5
NAME_MAX = 40


# --------------------------------------------------------------------------- perfis
def get_config(db: Session) -> dict:
    row = db.get(AppSetting, CONFIG_KEY)
    stored = (row.value_json if row else None) or {}
    return {"profiles": list(stored.get("profiles") or []), "mirror": bool(stored.get("mirror", True))}


def _slug(name: str) -> str:
    base = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", base).strip("-")[:30] or "perfil"


def save_config(db: Session, names: list[str], mirror: bool) -> dict:
    """Salva os perfis pelo nome (mantém o id de quem já existia, para não perder os posts dele)."""
    old = {p["name"].casefold(): p for p in get_config(db)["profiles"]}
    profiles: list[dict] = []
    taken = {p["id"] for p in old.values()}
    for raw in names:
        name = " ".join(str(raw).split())[:NAME_MAX]
        if not name or name.casefold() in {p["name"].casefold() for p in profiles}:
            continue
        pid = (old.get(name.casefold()) or {}).get("id")
        if not pid:
            pid, n = f"kw-{_slug(name)}", 2
            while pid in taken:
                pid, n = f"kw-{_slug(name)}-{n}", n + 1
            taken.add(pid)
        profiles.append({"id": pid, "name": name})
    if len(profiles) > MAX_PROFILES:
        raise AppError("too_many_profiles", f"No máximo {MAX_PROFILES} perfis do Kwai.", 422)
    value = {"profiles": profiles, "mirror": bool(mirror)}
    row = db.get(AppSetting, CONFIG_KEY)
    if row is None:
        db.add(AppSetting(key=CONFIG_KEY, value_json=value))
    else:
        row.value_json = value
    db.commit()
    return value


def profile_names(db: Session) -> dict[str, str]:
    return {p["id"]: p["name"] for p in get_config(db)["profiles"]}


def check_profile(db: Session, profile_id: str | None) -> str:
    names = profile_names(db)
    if not names:
        raise AppError("kwai_no_profiles", "Cadastre um perfil do Kwai na Agenda primeiro.", 409)
    if profile_id is None:
        return next(iter(names))
    if profile_id not in names:
        raise AppError("unknown_account", "Esse perfil do Kwai não está cadastrado.", 422)
    return profile_id


# --------------------------------------------------------------------------- textos
def title_for(post: ScheduledPost) -> str:
    """Título do Kwai (até 30 caracteres), cortado no fim de uma palavra."""
    text = " ".join((post.caption or "").split())
    if not text and post.animation is not None:
        text = post.animation.title or ""
    if not text and post.clip is not None:
        text = post.clip.suggested_title or ""
    if len(text) <= TITLE_MAX:
        return text
    cut = text[: TITLE_MAX - 1]
    if " " in cut:
        cut = cut[: cut.rfind(" ")]
    return cut.rstrip(" ,.;:-") + "…"


def text_for(post: ScheduledPost) -> str:
    """Legenda + hashtags, até 1000 caracteres (as hashtags ficam; o texto é que encurta)."""
    tags = " ".join(post.hashtags_json or [])
    room = TEXT_MAX - (len(tags) + 1 if tags else 0)
    caption = (post.caption or "").strip()
    if len(caption) > room:
        caption = caption[: max(0, room - 1)].rstrip() + "…"
    return " ".join(x for x in (caption, tags) if x)


# --------------------------------------------------------------------------- posts
def _same_source(post: ScheduledPost):  # noqa: ANN202
    if post.animation_id:
        return ScheduledPost.animation_id == post.animation_id
    return ScheduledPost.clip_id == post.clip_id


def _has_twin(db: Session, post: ScheduledPost, profile_id: str) -> bool:
    """O vídeo já está na agenda deste perfil do Kwai, ou já saiu nele?"""
    stmt = select(ScheduledPost.id).where(
        _same_source(post),
        ScheduledPost.platform == PLATFORM,
        ScheduledPost.account_id == profile_id,
        ScheduledPost.status.in_((*ACTIVE_STATUSES, "published")),
    )
    return db.scalar(stmt) is not None


def _twin(post: ScheduledPost, profile_id: str) -> ScheduledPost:
    return ScheduledPost(
        clip_id=post.clip_id,
        project_id=post.project_id,
        animation_id=post.animation_id,
        platform=PLATFORM,
        scheduled_at=post.scheduled_at,
        caption=post.caption,
        hashtags_json=list(post.hashtags_json or []),
        status="pending" if post.status == "pending" else "scheduled",  # aprovação vale para os dois
        mode="manual",
        account_id=profile_id,
    )


def mirror(db: Session, posts: list[ScheduledPost]) -> list[ScheduledPost]:
    """Posts novos do TikTok ganham o gêmeo no Kwai (se ligado), um por perfil, no mesmo horário."""
    cfg = get_config(db)
    if not cfg["mirror"] or not cfg["profiles"]:
        return []
    out = []
    for post in posts:
        if post.platform == PLATFORM:
            continue
        for profile in cfg["profiles"]:
            if not _has_twin(db, post, profile["id"]):
                twin = _twin(post, profile["id"])
                db.add(twin)
                db.flush()  # o próximo _has_twin já enxerga este
                out.append(twin)
    if out:
        db.commit()
    return out


def add_twin(db: Session, post: ScheduledPost, profile_id: str | None = None) -> ScheduledPost:
    """Botão “Também no Kwai” de um post do TikTok."""
    if post.platform == PLATFORM:
        raise AppError("already_kwai", "Esse post já é do Kwai.", 409)
    if post.platform == "youtube":
        raise AppError("not_tiktok", "O post do Kwai é criado a partir do post do TikTok.", 409)
    profile_id = check_profile(db, profile_id)
    if _has_twin(db, post, profile_id):
        raise AppError("already_scheduled", "Este vídeo já saiu ou está na agenda desse Kwai.", 409)
    twin = _twin(post, profile_id)
    db.add(twin)
    db.commit()
    db.refresh(twin)
    return twin


def schedule_video(db: Session, kind: str, video_id: str, profile_id: str | None = None) -> ScheduledPost:
    """Agenda um vídeo pronto direto num perfil do Kwai, mesmo sem post ativo no TikTok.

    Se ele ainda vai sair no TikTok, acompanha esse post (horário e legenda); senão, usa o próximo horário
    livre do perfil, com a legenda que já foi usada no vídeo.
    """
    from app.services.publishing import mobile, service  # noqa: PLC0415

    video = mobile.ready_video(db, kind, video_id)
    profile_id = check_profile(db, profile_id)
    column = ScheduledPost.clip_id if kind == "clip" else ScheduledPost.animation_id
    stmt = (
        select(ScheduledPost)
        .where(column == video_id, ScheduledPost.platform == service.PLATFORM)
        .order_by(ScheduledPost.scheduled_at)
    )
    posts = list(db.scalars(stmt).unique())
    ahead = [p for p in posts if p.status in ("pending", "scheduled", "queued") and p.scheduled_at > utcnow()]
    if ahead:
        return add_twin(db, ahead[0], profile_id)
    post = mobile.draft_post(db, kind, video, {"platform": PLATFORM, "id": profile_id})
    if _has_twin(db, post, profile_id):
        raise AppError("already_scheduled", "Este vídeo já saiu ou está na agenda desse Kwai.", 409)
    used = [p for p in posts if p.caption]
    if used:
        post.caption, post.hashtags_json = used[-1].caption, list(used[-1].hashtags_json or [])
    slots = service.next_free_slots(db, 1, account=profile_id)
    if not slots:
        raise AppError("no_slots", "Não há horário livre nos próximos 60 dias. Ajuste as faixas.", 409)
    post.scheduled_at, post.status, post.mode = slots[0], "scheduled", "manual"
    db.add(post)
    db.commit()
    db.refresh(post)
    return post


# --------------------------------------------------------------------------- celular
def _secret(db: Session) -> bytes:
    row = db.get(AppSetting, SHARE_KEY)
    if row is None or not (row.value_json or {}).get("key"):
        value = {"key": secrets.token_hex(32)}
        if row is None:
            db.add(AppSetting(key=SHARE_KEY, value_json=value))
        else:
            row.value_json = value
        db.commit()
        return value["key"].encode()
    return row.value_json["key"].encode()


def share_token(db: Session, post_id: str) -> str:
    return hmac.new(_secret(db), post_id.encode(), hashlib.sha256).hexdigest()[:32]


def check_token(db: Session, post_id: str, token: str) -> None:
    if not hmac.compare_digest(share_token(db, post_id), token or ""):
        raise AppError("not_found", "Link inválido.", 404)


def lan_ip() -> str | None:
    """IP do PC na rede local (o celular abre por ele). O UDP não envia nada: só escolhe a interface."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            ip = s.getsockname()[0]
    except OSError:
        return None
    return None if ip.startswith("127.") else ip
