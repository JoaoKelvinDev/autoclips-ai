"""Shorts na Agenda (Fase Y-2): posts do YouTube para vídeos do Studio, com fila e horários próprios.

* **Só sai o que foi aprovado:** todo post nasce “aguardando aprovação”. O “Aprovar” grava qual vídeo e qual
  canal foram aprovados; se um dos dois mudar antes do envio, volta a pedir aprovação.
* **Envio em dois passos:** o vídeo sobe sempre **privado** e só depois recebe o horário (``publishAt``).
  Uma queda no meio nunca publica nada fora de hora, e o envio continua de onde parou, sem duplicar.
* Com o horário marcado (estado ``queued``) quem publica é o YouTube, mesmo com o PC desligado.
* Editar um vídeo já agendado muda no canal na hora. Tirar da agenda **apaga** de lá o vídeo ainda privado;
  o que já está público nunca é apagado pelo app.

Os dados do envio ficam em ``post_options_json``: ``title``, ``_approved`` e ``_youtube``.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.types import utcnow
from app.models.publishing import ACTIVE_STATUSES, AppSetting, ScheduledPost
from app.providers.publishing.youtube import TITLE_MAX, YouTubeClient, YouTubeError, clean_text
from app.services.publishing import buffer, repeats, youtube_account

logger = logging.getLogger(__name__)

PLATFORM = "youtube"
MODE = "youtube"
QUEUED = "queued"
INFO = "_youtube"
SETTINGS_KEY = "youtube_settings"
MAX_SECONDS = 180  # acima de 3 min o YouTube não trata como Short
MIN_LEAD = timedelta(minutes=2)
STALE_SEND = timedelta(minutes=30)
CONFIRM_LIMIT = timedelta(days=1)
LABELS = {
    "publishing": "Enviando ao YouTube",
    "queued": "Agendado no YouTube",
    "published": "Publicado no YouTube",
}
# Ponto de partida, editável na Agenda: um Short por dia.
DEFAULTS = {
    "windows": {str(d): ["12:00", "19:00"] if d < 5 else ["11:00", "19:00"] for d in range(7)},
    "max_per_day": 1,
}
_WAIT_LONG = {"quotaExceeded", "uploadLimitExceeded", "rateLimitExceeded", "not_connected", "invalid_grant"}
_WAIT_SHORT = {"network", "upload", "bad_response", "backendError", "internalError"}


# --------------------------------------------------------------------------- horários
def get_settings_(db: Session) -> dict:
    row = db.get(AppSetting, SETTINGS_KEY)
    return {**DEFAULTS, **((row.value_json if row else None) or {})}


def _prefs(db: Session) -> dict:
    from app.services.publishing import service  # noqa: PLC0415

    return {**service.get_preferences(db), **get_settings_(db)}


def save_settings(db: Session, windows: dict, max_per_day: int) -> dict:
    from app.services.publishing import service  # noqa: PLC0415

    checked = service.validate_preferences({**_prefs(db), "windows": windows, "max_per_day": max_per_day})
    value = {k: checked[k] for k in DEFAULTS}
    row = db.get(AppSetting, SETTINGS_KEY)
    if row is None:
        db.add(AppSetting(key=SETTINGS_KEY, value_json=value))
    else:
        row.value_json = value
    db.commit()
    return value


def _free_slot(db: Session, account: str | None, exclude_id: str | None = None) -> datetime | None:
    from app.services.publishing import service  # noqa: PLC0415

    taken = service._active_times(db, exclude_id=exclude_id, account=account)  # noqa: SLF001
    slots = service.next_free_slots(db, 1, taken=taken, prefs=_prefs(db), account=account)
    return slots[0] if slots else None


def _need_slot(db: Session, account: str | None, exclude_id: str | None = None) -> datetime:
    slot = _free_slot(db, account, exclude_id)
    if slot is None:
        raise AppError("no_slots", "Não há horário livre no YouTube nos próximos 60 dias.", 409)
    return slot


def _future(db: Session, when: datetime) -> datetime:
    from app.services.publishing import service  # noqa: PLC0415

    when = service.parse_when(when, service.get_preferences(db))
    if when < utcnow() + timedelta(minutes=1):
        raise AppError("past_time", "Escolha um horário no futuro.", 422)
    return when


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


# --------------------------------------------------------------------------- dados do post
def _options(post: ScheduledPost) -> dict:
    return dict(post.post_options_json or {})


def info(post: ScheduledPost) -> dict:
    return dict(_options(post).get(INFO) or {})


def _set_info(post: ScheduledPost, **values: object) -> None:
    data = {k: v for k, v in {**info(post), **values}.items() if v is not None}
    post.post_options_json = {**_options(post), INFO: data}


def title_for(post: ScheduledPost) -> str:
    own = _options(post).get("title")
    return own or clean_text(post.animation.title if post.animation else "", TITLE_MAX)


def _clean_title(title: str) -> str:
    text = clean_text(" ".join(title.split()), TITLE_MAX)
    if not text:
        raise AppError("title_required", "Escreva um título para o YouTube.", 422)
    return text


def _meta(post: ScheduledPost) -> dict:
    tags = list(post.hashtags_json or [])
    return {
        "title": title_for(post),
        "description": "\n\n".join(x for x in (post.caption.strip(), " ".join(tags)) if x),
        "tags": [t.lstrip("#") for t in tags],
        "ai_generated": bool(_options(post).get("ai_generated", bool(post.animation_id))),
    }


def holds(post: ScheduledPost) -> bool:
    """Existe (ou pode existir) um vídeo deste post no canal que ainda não foi publicado?"""
    if post.platform != PLATFORM or post.status in ("published", "cancelled"):
        return False
    return bool(post.external_id or info(post).get("session"))


def _client(db: Session, post: ScheduledPost) -> tuple[YouTubeClient, str]:
    """Cliente e token, só se o canal conectado for o dono do post."""
    if post.account_id != youtube_account.account_id(db):
        raise YouTubeError(
            "not_connected", "O canal deste vídeo não está conectado. Conecte-o de novo na Agenda."
        )
    return youtube_account.client_factory(), youtube_account.access_token(db)


def _mark_published(post: ScheduledPost, when: datetime | None = None) -> None:
    post.status = "published"
    post.mode = MODE
    post.done_at = when or utcnow()
    post.last_error = None
    _set_info(post, session=None, retry_at=None, tries=None)


def _not_public_yet(db: Session, post: ScheduledPost, client: YouTubeClient, token: str) -> bool:
    """``False``: o vídeo não existe mais no canal. Se já está público, registra e avisa."""
    remote = client.video_status(token, post.external_id)
    if remote is None:
        return False
    if remote.get("privacyStatus") != "public":
        return True
    post_id = post.id
    db.rollback()  # a mudança pedida não vale mais: o vídeo já foi ao ar
    post = db.get(ScheduledPost, post_id)
    _mark_published(post)
    db.commit()
    raise AppError("already_published", "Este vídeo já está público no YouTube. Mude por lá.", 409)


def _unreachable(exc: YouTubeError) -> AppError:
    return AppError("youtube_unreachable", f"Não consegui mudar no YouTube: {exc.message} Nada mudou.", 502)


# --------------------------------------------------------------------------- agendar e editar
def _posts(db: Session, animation_id: str, statuses: tuple[str, ...]) -> list[ScheduledPost]:
    stmt = select(ScheduledPost).where(
        ScheduledPost.platform == PLATFORM,
        ScheduledPost.animation_id == animation_id,
        ScheduledPost.status.in_(statuses),
    )
    return list(db.scalars(stmt).unique().all())


def schedule(
    db: Session,
    animation_id: str,
    *,
    when: datetime | None = None,
    title: str | None = None,
    caption: str | None = None,
    hashtags: list[str] | None = None,
) -> ScheduledPost:
    from app.services.publishing import service  # noqa: PLC0415

    p = service._ready_animation(db, animation_id)  # noqa: SLF001
    account = youtube_account.account_id(db)
    if account is None:
        raise AppError("youtube_not_connected", "Conecte o canal do YouTube na Agenda primeiro.", 409)
    if (p.video_duration_seconds or 0) > MAX_SECONDS:
        raise AppError("too_long", "O YouTube Shorts aceita vídeos de até 3 minutos.", 409)
    if _posts(db, p.id, (*ACTIVE_STATUSES, "failed")):
        raise AppError("already_scheduled", "Este vídeo já está na agenda do YouTube.", 409)
    if any(x.account_id == account for x in _posts(db, p.id, ("published",))):
        raise AppError("already_published", "Este vídeo já foi publicado neste canal do YouTube.", 409)
    # o texto que já foi revisado para o TikTok vale aqui também
    tiktok = service._source_posts(db, animation_id=p.id, active=False)  # noqa: SLF001
    base = max(tiktok, key=lambda x: x.updated_at, default=None)
    if caption is None:
        caption = base.caption if base else service.suggest_animation_caption(p)
    if hashtags is None:
        fixed = service.get_preferences(db)["default_hashtags"]
        hashtags = base.hashtags_json if base else service.suggest_animation_hashtags(p, fixed, caption)
    tags = service._clean_tags(hashtags)  # noqa: SLF001
    service._check_caption(caption, tags)  # noqa: SLF001
    post = ScheduledPost(
        animation_id=p.id,
        platform=PLATFORM,
        scheduled_at=_future(db, when) if when else _need_slot(db, account),
        caption=caption.strip(),
        hashtags_json=tags,
        status="pending",
        mode=MODE,
        account_id=account,
        post_options_json={"title": _clean_title(title or p.title), "ai_generated": True},
    )
    db.add(post)
    db.commit()
    db.refresh(post)
    return post


def approve(db: Session, post: ScheduledPost) -> ScheduledPost:
    """“Aprovar”: o vídeo vai para o canal com o horário marcado (o envio começa em até 30 s)."""
    account = youtube_account.account_id(db)
    if account is None:
        raise AppError("youtube_not_connected", "Conecte o canal do YouTube na Agenda primeiro.", 409)
    post.account_id = account
    repeats.refuse(db, repeats.ahead(db, post))
    if _aware(post.scheduled_at) < utcnow() + timedelta(minutes=10):
        post.scheduled_at = _need_slot(db, account, post.id)
    approved = {"at": utcnow().isoformat(), "video": buffer.video_mark(db, post), "channel": account}
    post.post_options_json = {**_options(post), buffer.APPROVED: approved}
    _set_info(post, retry_at=None, tries=None)
    post.status = "scheduled"
    post.last_error = None
    db.commit()
    return post


def update(
    db: Session,
    post: ScheduledPost,
    *,
    when: datetime | None = None,
    title: str | None = None,
    caption: str | None = None,
    hashtags: list[str] | None = None,
    options: dict | None = None,
) -> ScheduledPost:
    from app.services.publishing import service  # noqa: PLC0415

    if post.status not in ("pending", "scheduled", "failed", QUEUED):
        raise AppError("not_editable", "Esse agendamento não pode mais ser alterado.", 409)
    values = _options(post)
    if title is not None:
        values["title"] = _clean_title(title)
    if options and options.get("ai_generated") is not None:
        values["ai_generated"] = bool(options["ai_generated"])
    post.post_options_json = values
    if caption is not None:
        post.caption = caption.strip()
    if hashtags is not None:
        post.hashtags_json = service._clean_tags(hashtags)  # noqa: SLF001
    service._check_caption(post.caption, post.hashtags_json)  # noqa: SLF001
    if when is not None:
        post.scheduled_at = _future(db, when)
        if post.status == "failed":
            post.status = "scheduled"
        post.last_error = None
    if post.status == QUEUED:  # já está no canal: muda lá antes de gravar aqui
        meta, due = _meta(post), _aware(post.scheduled_at)
        try:
            with db.no_autoflush:
                client, token = _client(db, post)
                if not _not_public_yet(db, post, client, token):
                    raise YouTubeError("gone", "o vídeo não está mais no canal.")
                client.update(token, post.external_id, **meta, publish_at=due)
        except YouTubeError as exc:
            db.rollback()
            raise _unreachable(exc) from exc
    else:
        _set_info(post, retry_at=None, tries=None)  # mudou algo: tenta já, sem esperar o intervalo
    db.commit()
    return post


def withdraw(db: Session, post: ScheduledPost) -> None:
    """Antes de tirar da agenda: apaga do canal o vídeo ainda não publicado. Falhou: nada muda aqui."""
    if post.status == "publishing":
        raise AppError("busy", "O envio ao YouTube está em andamento; aguarde terminar.", 409)
    if not holds(post):
        return
    try:
        client, token = _client(db, post)
        if not post.external_id:  # o envio caiu no meio: pode ter terminado do lado de lá
            data = info(post)
            size = int(str(data.get("session_video") or "0").split("-")[0])  # a marca começa pelo tamanho
            post.external_id = client.probe(token, data["session"], size)
        if post.external_id and _not_public_yet(db, post, client, token):
            client.delete(token, post.external_id)
    except YouTubeError as exc:
        db.rollback()
        raise _unreachable(exc) from exc
    post.external_id = None
    post.post_url = None
    _set_info(post, session=None, session_video=None)


def send_now(db: Session, post: ScheduledPost) -> ScheduledPost:
    """“Publicar agora”: o que já está no canal fica público; o resto é enviado em até 30 s."""
    if post.status == "pending":
        raise AppError("not_approved", "Aprove o vídeo antes de enviar.", 409)
    if post.status not in ("scheduled", "failed", QUEUED):
        raise AppError("not_editable", "Esse agendamento já foi enviado.", 409)
    if post.status == QUEUED:
        try:
            client, token = _client(db, post)
            if not _not_public_yet(db, post, client, token):
                raise YouTubeError("gone", "o vídeo não está mais no canal.")
            client.update(token, post.external_id, **_meta(post), privacy="public")
        except YouTubeError as exc:
            db.rollback()
            raise _unreachable(exc) from exc
        post.scheduled_at = utcnow()
        _mark_published(post)
    else:
        post.status = "scheduled"
        post.scheduled_at = utcnow()
        post.last_error = None
        _set_info(post, retry_at=None, tries=None)
    db.commit()
    return post


# --------------------------------------------------------------------------- envio (agendador)
def run(db: Session, now: datetime | None = None, max_sends: int = 2) -> int:
    """Passo do agendador: manda ao YouTube os aprovados, sem esperar o horário."""
    from app.services.publishing import service  # noqa: PLC0415

    now = now or utcnow()
    mine = select(ScheduledPost).where(ScheduledPost.platform == PLATFORM)
    for post in db.scalars(mine.where(ScheduledPost.status == "publishing")).unique().all():
        if now - _aware(post.updated_at) > STALE_SEND:  # o app fechou no meio: continua o envio
            post.status = "scheduled"
    db.commit()
    waiting = list(
        db.scalars(mine.where(ScheduledPost.status == "scheduled").order_by(ScheduledPost.scheduled_at))
        .unique()
        .all()
    )
    if not waiting:
        return 0
    if youtube_account.account_id(db) is None:
        for post in waiting:
            post.last_error = "Conecte o canal do YouTube para este vídeo ser enviado."
        db.commit()
        return 0
    changed = 0
    for post in waiting:
        if changed >= max_sends:
            break
        retry = info(post).get("retry_at")
        if retry and datetime.fromisoformat(retry) > now:
            continue
        if service._too_late(post, now):  # noqa: SLF001
            slot = _free_slot(db, post.account_id, post.id)
            if slot is None:
                _fail(db, post, "O horário passou antes do envio. Escolha outro em “Editar”.")
                continue
            post.scheduled_at = slot
        changed += 1
        deliver(db, post, now)
    return changed


def _approval_problem(db: Session, post: ScheduledPost) -> str | None:
    approved = _options(post).get(buffer.APPROVED)
    if not approved:
        return "Aprove para publicar no YouTube."
    if approved.get("channel") != youtube_account.account_id(db):
        return "O canal do YouTube mudou. Confira e aprove de novo."
    if not post.external_id and approved.get("video") != buffer.video_mark(db, post):
        return "O vídeo foi gerado de novo depois da aprovação. Confira e aprove a versão nova."
    return None


def _fail(db: Session, post: ScheduledPost, message: str) -> None:
    post.status = "failed"
    post.last_error = message
    db.commit()


def _back(db: Session, post: ScheduledPost, now: datetime, message: str, minutes: int) -> None:
    tries = int(info(post).get("tries") or 0) + 1
    post.status = "scheduled"
    post.last_error = f"{message} Vou tentar de novo."
    _set_info(post, tries=tries, retry_at=(now + timedelta(minutes=minutes * min(tries, 6))).isoformat())
    db.commit()


def deliver(db: Session, post: ScheduledPost, now: datetime | None = None) -> None:
    now = now or utcnow()
    db.refresh(post, attribute_names=["status"])
    if post.status != "scheduled":
        return
    try:
        problem = _approval_problem(db, post)
        if problem:
            post.status = "pending"
            post.last_error = problem
            db.commit()
            return
        if repeats.hold_back(db, post):
            return
        post.status = "publishing"
        post.mode = MODE
        post.attempts += 1
        post.last_error = None
        db.commit()
        client, token = _client(db, post)
        if not post.external_id:
            post.external_id = _upload(db, post, client, token)
            post.post_url = f"https://www.youtube.com/shorts/{post.external_id}"
            _set_info(post, session=None, session_video=None, sent_at=utcnow().isoformat())
            db.commit()
        due = _aware(post.scheduled_at)
        if due > utcnow() + MIN_LEAD:
            client.update(token, post.external_id, **_meta(post), publish_at=due)
            post.status = QUEUED
            _set_info(post, retry_at=None, tries=None, checked_at=None)
        else:
            client.update(token, post.external_id, **_meta(post), privacy="public")
            _mark_published(post)
        db.commit()
    except YouTubeError as exc:
        logger.warning("Envio ao YouTube falhou (%s): %s", exc.code, exc.message)
        message = f"Envio ao YouTube falhou: {exc.message}"
        if exc.code in _WAIT_LONG:
            _back(db, post, now, message, 60)
        elif exc.code in _WAIT_SHORT or exc.code.startswith("http_5"):
            _back(db, post, now, message, 5)
        else:
            _fail(db, post, message)
    except (AppError, OSError) as exc:
        _fail(db, post, f"Envio ao YouTube falhou: {getattr(exc, 'message', None) or exc}")


def _upload(db: Session, post: ScheduledPost, client: YouTubeClient, token: str) -> str:
    """Sobe o vídeo como privado. Um envio interrompido do mesmo arquivo continua de onde parou."""
    video, mark = buffer._video_path(db, post), buffer.video_mark(db, post)  # noqa: SLF001
    old = info(post)
    if old.get("session") and old.get("session_video") == mark:
        try:
            return client.send(token, old["session"], video, resume=True)
        except YouTubeError as exc:
            if exc.code != "session_gone":
                raise
    session = client.open_upload(token, video, **_meta(post), privacy="private")
    _set_info(post, session=session, session_video=mark)
    db.commit()  # gravado antes de enviar: se o app fechar, a próxima tentativa continua
    return client.send(token, session, video)


# --------------------------------------------------------------------------- acompanhar
def _should_poll(post: ScheduledPost, now: datetime) -> bool:
    data = info(post)
    checked = datetime.fromisoformat(data["checked_at"]) if data.get("checked_at") else None
    late = now - _aware(post.scheduled_at)
    if late < timedelta(minutes=1):  # antes da hora, confere uma vez se o YouTube aceitou o vídeo
        sent = datetime.fromisoformat(data["sent_at"]) if data.get("sent_at") else now
        return checked is None and now - sent > timedelta(minutes=5)
    every = timedelta(minutes=5) if late < timedelta(hours=2) else timedelta(hours=6)
    return checked is None or now - checked >= every or checked < _aware(post.scheduled_at)


def poll(db: Session, now: datetime | None = None) -> int:
    """Pergunta ao YouTube se o vídeo foi aceito e, depois do horário, se ficou público."""
    now = now or utcnow()
    account = youtube_account.account_id(db)
    if account is None:
        return 0
    stmt = select(ScheduledPost).where(
        ScheduledPost.platform == PLATFORM,
        ScheduledPost.status == QUEUED,
        ScheduledPost.account_id == account,
    )
    changed = 0
    for post in [p for p in db.scalars(stmt).unique().all() if _should_poll(p, now)][:5]:
        video_id = post.external_id
        try:
            client, token = _client(db, post)
            remote = client.video_status(token, video_id)
        except YouTubeError as exc:
            logger.warning("Consulta ao YouTube falhou (%s): %s", exc.code, exc.message)
            _set_info(post, checked_at=now.isoformat())
            db.commit()
            continue
        db.refresh(post)  # o usuário pode ter mexido no post durante a consulta
        if post.status != QUEUED or post.external_id != video_id:
            continue
        _set_info(post, checked_at=now.isoformat())
        _apply(post, remote, now)
        db.commit()
        changed += 1
    return changed


def _apply(post: ScheduledPost, remote: dict | None, now: datetime) -> None:
    due = _aware(post.scheduled_at)
    problem = None
    if remote is None:
        problem = "Este vídeo não está mais no canal (foi apagado no YouTube)."
    elif reason := remote.get("rejectionReason") or remote.get("failureReason"):
        problem = f"O YouTube recusou o vídeo ({reason}). Veja o motivo no YouTube Studio."
    elif remote.get("privacyStatus") == "public":
        _mark_published(post, min(due, now))
        return
    elif not remote.get("publishAt"):
        problem = (
            "O agendamento foi tirado no YouTube Studio: o vídeo está no canal, mas não vai sair sozinho."
        )
    else:
        planned = datetime.fromisoformat(remote["publishAt"])
        if planned > now and abs(planned - due) >= timedelta(minutes=1):
            post.scheduled_at = planned  # o horário foi mudado no YouTube Studio
        elif now - due > CONFIRM_LIMIT:
            problem = "O YouTube não confirmou a publicação. Confira no YouTube Studio."
    if problem:  # solta o vídeo: daqui em diante ele é do usuário, e o app não apaga
        post.status = "failed"
        post.last_error = problem
        post.external_id = None
        _set_info(post, session=None)
