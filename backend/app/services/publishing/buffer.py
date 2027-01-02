"""Publicação automática no TikTok pelo Buffer (o app do Buffer já é aprovado pelo TikTok).

* O usuário cria a conta no buffer.com, conecta o TikTok lá e põe a chave no ``.env`` (``BUFFER_API_KEY``).
* **Só sai o que foi aprovado.** Todo post com destino ao Buffer entra como “aguardando aprovação”. O
  “Aprovar” grava qual vídeo e qual canal foram aprovados; se um dos dois mudar, volta a pedir aprovação.
* Aprovado, o vídeo vai logo para o Buffer com o horário marcado (estado ``queued``). A partir daí quem
  publica é o Buffer, mesmo com o PC desligado.
* Editar, cancelar, excluir ou publicar pelo celular tira o post do Buffer antes (``withdraw``).
* Se a conexão cair na criação do post, a próxima tentativa procura no Buffer antes de criar outro.

Os dados deste envio ficam em ``post_options_json``: ``_approved`` e ``_buffer``.
"""

from __future__ import annotations

import hashlib
import logging
import re
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.types import utcnow
from app.models.publishing import AppSetting, ScheduledPost
from app.providers.publishing.buffer import BufferClient, BufferError
from app.services.publishing import repeats

logger = logging.getLogger(__name__)

KEY = "buffer"
MODE = "buffer"
QUEUED = "queued"
OWN = "buffer:"  # prefixo das contas que publicam só pelo Buffer
APPROVED = "_approved"
INFO = "_buffer"
FREE_LIMIT = 10  # posts agendados por canal no plano grátis (a API informa o limite real)
RECHECK = timedelta(hours=1)
RETRY_CHECK = timedelta(minutes=15)
MIN_LEAD = timedelta(minutes=2)
STALE_SEND = timedelta(minutes=30)
MAX_TRIES_DUE = 3
CONFIRM_DAYS = 7
CAPTION_MAX = 2200  # o Buffer conta em unidades UTF-16

_check_lock = threading.Lock()


# --------------------------------------------------------------------------- conexão
def _key() -> str:
    return get_settings().buffer_api_key.get_secret_value().strip()


def _reload_key() -> bool:
    """Lê a chave de novo do ``.env``: colou a chave e clicou em verificar, sem reiniciar a API."""
    fresh = Settings().buffer_api_key
    if fresh.get_secret_value().strip() and fresh.get_secret_value().strip() != _key():
        get_settings().buffer_api_key = fresh
        return True
    return False


def default_client() -> BufferClient:
    return BufferClient(_key())


client_factory: Callable[[], BufferClient] = default_client  # substituível nos testes


def configured() -> bool:
    return bool(_key())


def _fingerprint() -> str:
    return hashlib.sha256(_key().encode()).hexdigest()[:12] if _key() else ""


def _store(db: Session) -> dict:
    row = db.get(AppSetting, KEY)
    base = {"enabled": True, "channels": [], "channel_map": {}, "limit": FREE_LIMIT}
    return {**base, **((row.value_json if row else None) or {})}


def _write(db: Session, data: dict) -> None:
    row = db.get(AppSetting, KEY)
    if row is None:
        db.add(AppSetting(key=KEY, value_json=data))
    else:
        row.value_json = data
    db.commit()


def _parse(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def check(db: Session) -> dict:
    """Consulta o Buffer: organização, canais do TikTok e limite da fila. Guarda o resultado."""
    if not configured():
        _reload_key()
    if not configured():
        raise AppError("buffer_no_key", "Cole a chave do Buffer no arquivo .env (BUFFER_API_KEY).", 409)
    with _check_lock:
        try:
            found = _fetch()
        except BufferError as exc:
            if exc.code == "auth" and _reload_key():
                try:
                    found = _fetch()
                except BufferError as again:
                    return _check_failed(db, again)
            else:
                return _check_failed(db, exc)
        now = utcnow().isoformat()
        _write(
            db,
            {
                **_store(db),
                **found,
                "key": _fingerprint(),
                "checked_at": now,
                "tried_at": now,
                "last_error": None,
            },
        )
    return view(db)


def _fetch() -> dict:
    client = client_factory()
    chosen: dict | None = None
    for org in client.organizations():
        channels = [c for c in client.channels(org["id"]) if c["service"] == "tiktok"]
        if chosen is None or (channels and not chosen["channels"]):
            chosen = {
                "org_id": org["id"],
                "org_name": org["name"],
                "limit": org["limit"] or FREE_LIMIT,
                "channels": channels,
            }
        if channels:
            break
    if chosen is None:
        raise BufferError("invalid", "A conta do Buffer não tem nenhuma organização.")
    return chosen


def _check_failed(db: Session, exc: BufferError) -> dict:
    data = {**_store(db), "tried_at": utcnow().isoformat(), "last_error": exc.message}
    if exc.code in ("auth", "scope"):  # chave recusada: nada mais sai pelo Buffer até resolver
        data["key"] = None
    _write(db, data)
    return view(db)


def _known(store: dict) -> bool:
    """Os canais guardados são da chave atual?"""
    return bool(configured() and store.get("key") and store["key"] == _fingerprint())


def _simple(name: str | None) -> str:
    return re.sub(r"[^a-z0-9]", "", (name or "").casefold())


def _usable(channel: dict) -> bool:
    return not channel.get("disconnected") and not channel.get("locked")


def is_own(account_id: str | None) -> bool:
    """Conta que só existe no Buffer (sem login do TikTok neste app)?"""
    return bool(account_id and account_id.startswith(OWN))


def channel_names(db: Session) -> dict[str, str]:
    """Todos os canais como contas (para mostrar o nome nos posts)."""
    store = _store(db)
    return {f"{OWN}{c['id']}": c["name"] for c in store["channels"]} if _known(store) else {}


def own_accounts(db: Session) -> dict[str, str]:
    """Canais que nenhuma conta conectada do TikTok usa: cada um vira uma conta com a própria fila."""
    from app.services.publishing import tiktok_account  # noqa: PLC0415

    if not _store(db)["enabled"]:
        return {}
    used = {f"{OWN}{c['id']}" for a in (tiktok_account.account_ids(db) or [None]) if (c := route(db, a))}
    return {k: v for k, v in channel_names(db).items() if k not in used}


def route(db: Session, account_id: str | None = None) -> dict | None:
    """Canal do Buffer que publica por esta conta do TikTok (``None`` = o Buffer não atende).

    Ordem: o escolhido pelo usuário; o de mesmo nome; ou o único, quando só há uma conta e um canal."""
    from app.services.publishing import tiktok_account  # noqa: PLC0415

    store = _store(db)
    if not store["enabled"] or not _known(store):
        return None
    channels = store["channels"]
    if is_own(account_id):
        found = next((c for c in channels if f"{OWN}{c['id']}" == account_id), None)
        return found if found and _usable(found) else None
    names = tiktok_account.account_names(db)
    account = account_id or tiktok_account.default_id(db) or ""
    wanted = store["channel_map"].get(account)
    if wanted:
        found = next((c for c in channels if c["id"] == wanted), None)
    else:
        name = _simple(names.get(account))
        found = next(
            (c for c in channels if name and name in (_simple(c["name"]), _simple(c["display_name"]))), None
        )
        if found is None and len(channels) == 1 and len(names) <= 1:
            found = channels[0]
    return found if found and _usable(found) else None


def ready(db: Session, account_id: str | None = None) -> bool:
    return route(db, account_id) is not None


def is_active(db: Session) -> bool:
    store = _store(db)
    return bool(store["enabled"] and _known(store) and any(_usable(c) for c in store["channels"]))


def view(db: Session) -> dict:
    from app.services.publishing import tiktok_account  # noqa: PLC0415

    store = _store(db)
    known = _known(store)
    accounts = []
    for acc_id, name in (tiktok_account.account_names(db) or {"": "Conta do TikTok"}).items():
        channel = route(db, acc_id)
        accounts.append({"id": acc_id, "name": name, "channel_id": channel["id"] if channel else None})
    return {
        "configured": configured(),
        "connected": known,
        "enabled": store["enabled"],
        "active": is_active(db),
        "organization": store.get("org_name") if known else None,
        "limit": store["limit"],
        "channels": store["channels"] if known else [],
        "accounts": accounts,
        "own_accounts": [{"id": k, "name": v} for k, v in own_accounts(db).items()],
        "checked_at": store.get("checked_at") if known else None,
        "last_error": store.get("last_error"),
    }


def save(db: Session, *, enabled: bool | None = None, channel_map: dict[str, str] | None = None) -> dict:
    store = _store(db)
    if enabled is not None:
        store["enabled"] = enabled
    if channel_map is not None:
        ids = {c["id"] for c in store["channels"]}
        if any(v and v not in ids for v in channel_map.values()):
            raise AppError("unknown_channel", "Esse canal não existe no Buffer. Verifique a conexão.", 422)
        store["channel_map"] = {k: v for k, v in channel_map.items() if v}
    _write(db, store)
    return view(db)


def _refresh_if_old(db: Session, now: datetime) -> None:
    """Reconfere de tempos em tempos (canal desconectado, chave nova), sem insistir quando falha."""
    if not configured():
        return
    store = _store(db)
    tried = _parse(store.get("tried_at"))
    if tried and now - tried < RETRY_CHECK:
        return
    checked = _parse(store.get("checked_at")) if _known(store) else None
    if checked is None or now - checked >= RECHECK:
        check(db)


# --------------------------------------------------------------------------- dados do post
def _options(post: ScheduledPost) -> dict:
    return dict(post.post_options_json or {})


def info(post: ScheduledPost) -> dict:
    return dict(_options(post).get(INFO) or {})


def _set_info(post: ScheduledPost, **values: object) -> None:
    data = {k: v for k, v in {**info(post), **values}.items() if v is not None}
    post.post_options_json = {**_options(post), INFO: data}


def holds(post: ScheduledPost) -> bool:
    """O post está (ou pode estar) no Buffer agora?"""
    if post.platform != "tiktok":  # o YouTube também usa o estado ``queued``, mas na própria fila
        return False
    return post.status == QUEUED or (post.status != "published" and bool(info(post).get("creating_since")))


def _video_path(db: Session, post: ScheduledPost):  # noqa: ANN202
    from app.services import rendering  # noqa: PLC0415
    from app.services.publishing import service  # noqa: PLC0415

    return service._video_file(db, post, rendering)  # noqa: SLF001


def video_mark(db: Session, post: ScheduledPost) -> str:
    """Identifica o arquivo do vídeo: gerar de novo muda a marca (e pede nova aprovação)."""
    stat = _video_path(db, post).stat()
    return f"{stat.st_size}-{stat.st_mtime_ns}"


def approve(db: Session, post: ScheduledPost) -> None:
    """Registra no post o que o usuário aprovou: este vídeo, neste canal."""
    channel = route(db, post.account_id)
    if channel is None:
        return
    clear(post)
    approved = {"at": utcnow().isoformat(), "video": video_mark(db, post), "channel": channel["id"]}
    post.post_options_json = {**_options(post), APPROVED: approved}


def approval_problem(db: Session, post: ScheduledPost, channel: dict) -> str | None:
    approved = _options(post).get(APPROVED)
    if not approved:
        return "Aprove para publicar: pelo Buffer, o vídeo sai público no seu perfil."
    if approved.get("channel") != channel["id"]:
        return "O perfil do TikTok que vai publicar mudou. Confira e aprove de novo."
    if approved.get("video") != video_mark(db, post):
        return "O vídeo foi gerado de novo depois da aprovação. Confira e aprove a versão nova."
    return None


# --------------------------------------------------------------------------- tirar do Buffer
def withdraw(db: Session, post: ScheduledPost) -> bool:
    """Tira o post do Buffer. ``True``: já tinha sido publicado (nada a tirar).

    Falhou ou está saindo agora: levanta erro, para a tela nunca dizer que saiu da fila sem ter saído."""
    data = info(post)
    with db.no_autoflush:  # não segura o banco durante a chamada à internet
        store = _store(db)
        try:
            client = client_factory()
            post_id = post.external_id if post.status == QUEUED else None
            if post_id is None and data.get("creating_since"):
                post_id = _find(client, store, data)
            if post_id is None:
                return False
            remote = client.get_post(post_id)
            if remote is None:
                return False
            if remote.status == "sent":
                return True
            if remote.status == "sending":
                raise AppError(
                    "buffer_sending", "O Buffer está publicando este vídeo agora. Aguarde uns minutos.", 409
                )
            client.delete_post(post_id)
        except BufferError as exc:
            raise AppError(
                "buffer_unreachable",
                f"Este vídeo está agendado no Buffer e não consegui tirar de lá: {exc.message} "
                "Nada mudou; tente de novo ou apague o post no buffer.com.",
                502,
            ) from exc
    return False


def clear(post: ScheduledPost) -> None:
    """Depois do ``withdraw``: esquece o post do Buffer (o arquivo enviado pode ser reaproveitado)."""
    post.external_id = None
    _set_info(post, creating_since=None, sent_text=None, checked_at=None, retry_at=None, tries=None)


def mark_sent(post: ScheduledPost, when: datetime | None = None, link: str | None = None) -> None:
    post.status = "published"
    post.mode = MODE
    post.done_at = when or utcnow()
    post.post_url = (link or post.post_url or "")[:300] or None
    post.last_error = None
    _set_info(post, creating_since=None, retry_at=None)


def _find(client: BufferClient, store: dict, data: dict) -> str | None:
    since = _parse(data["creating_since"]) - timedelta(minutes=5)
    return client.find_post(store["org_id"], data["channel"], data.get("sent_text") or "", since)


# --------------------------------------------------------------------------- envio
def _candidates(db: Session, now: datetime) -> list[ScheduledPost]:
    from app.services.publishing import service  # noqa: PLC0415

    stmt = (
        select(ScheduledPost)
        .where(ScheduledPost.platform == service.PLATFORM, ScheduledPost.status == "scheduled")
        .order_by(ScheduledPost.scheduled_at)
    )
    return [p for p in db.scalars(stmt).unique().all() if owns(db, p)]


def owns(db: Session, post: ScheduledPost) -> bool:
    """Este post sai pelo Buffer (e não pela conexão direta com o TikTok)?"""
    from app.services.publishing import service  # noqa: PLC0415

    if holds(post):
        return True
    try:
        return service.resolve_delivery(db, post) == MODE
    except AppError:
        return False


def run(db: Session, now: datetime, max_sends: int = 3) -> int:
    """Passo do agendador: manda ao Buffer os aprovados (sem esperar o horário)."""
    from app.services.publishing import service  # noqa: PLC0415

    if not configured():
        return 0
    _recover(db, now)
    waiting = list(
        db.scalars(
            select(ScheduledPost.id).where(
                ScheduledPost.platform == service.PLATFORM, ScheduledPost.status.in_(("scheduled", QUEUED))
            )
        )
    )
    known = _known(_store(db))
    if waiting or not known:
        _refresh_if_old(db, now)
    changed = sends = 0
    for post in _candidates(db, now):
        late = service._too_late(post, now)  # noqa: SLF001
        tried = info(post).get("tries")
        if late and not holds(post):
            if tried:  # não conseguiu a tempo: o usuário decide
                post.status = "due"
                post.due_at = now
            else:
                service._reschedule_late(db, post, now)  # noqa: SLF001
            db.commit()
            changed += 1
            if post.status != "scheduled":
                continue
        retry = _parse(info(post).get("retry_at"))
        if (retry and retry > now) or sends >= max_sends:
            continue
        sends += 1
        changed += 1
        deliver(db, post, now)
    return changed


def _recover(db: Session, now: datetime) -> None:
    """O app fechou no meio de um envio: volta para a fila (antes de criar, procura no Buffer)."""
    stmt = select(ScheduledPost).where(ScheduledPost.status == "publishing", ScheduledPost.mode == MODE)
    stuck = [p for p in db.scalars(stmt).unique().all() if now - _aware(p.updated_at) > STALE_SEND]
    for post in stuck:
        post.status = "scheduled"
    if stuck:
        db.commit()


def _in_queue(db: Session, channel_id: str) -> int:
    stmt = select(ScheduledPost).where(ScheduledPost.status == QUEUED)
    return sum(1 for p in db.scalars(stmt).unique().all() if info(p).get("channel") == channel_id)


def _back(db: Session, post: ScheduledPost, now: datetime, message: str, minutes: int) -> None:
    tries = int(info(post).get("tries") or 0) + 1
    post.last_error = message
    post.status = "scheduled"
    _set_info(post, tries=tries, retry_at=(now + timedelta(minutes=minutes)).isoformat())
    if _aware(post.scheduled_at) <= now and tries >= MAX_TRIES_DUE and not holds(post):
        post.status = "due"
        post.due_at = now
    db.commit()


def _fail(db: Session, post: ScheduledPost, message: str) -> None:
    post.status = "failed"
    post.last_error = message
    db.commit()


def _keep(db: Session, post: ScheduledPost, remote_id: str, channel: dict) -> None:
    post.status = QUEUED
    post.mode = MODE
    post.external_id = remote_id
    post.last_error = None
    post.due_at = None
    _set_info(
        post,
        channel=channel["id"],
        channel_name=channel.get("name"),
        creating_since=None,
        retry_at=None,
        tries=None,
        checked_at=None,
    )
    db.commit()


def deliver(db: Session, post: ScheduledPost, now: datetime | None = None) -> None:
    """Envia o vídeo aprovado ao Buffer, com o horário marcado."""
    from app.services.publishing import service  # noqa: PLC0415

    now = now or utcnow()
    db.refresh(post)  # um envio anterior pode ter demorado: usa o que está na agenda agora
    if post.status != "scheduled":
        return
    store = _store(db)
    client = client_factory()
    try:
        if info(post).get("creating_since"):  # a tentativa anterior pode ter criado o post
            data = info(post)
            found = _find(client, store, data)
            if found:
                _keep(db, post, found, {"id": data["channel"], "name": data.get("channel_name")})
                return
            _set_info(post, creating_since=None)
            db.commit()
            if service._too_late(post, now):  # noqa: SLF001  (o próximo passo decide o que fazer)
                return
        channel = route(db, post.account_id)
        if channel is None:  # o Buffer foi desligado: o caminho normal cuida do post
            return
        problem = approval_problem(db, post, channel)
        if problem:
            post.status = "pending"
            post.last_error = problem
            db.commit()
            return
        if repeats.hold_back(db, post):
            return
        if channel.get("paused"):
            _back(db, post, now, "A fila deste canal está pausada no Buffer. Retome por lá.", 30)
            return
        if _in_queue(db, channel["id"]) >= store["limit"]:
            _back(
                db,
                post,
                now,
                f"A fila do Buffer está cheia ({store['limit']} vídeos). Este entra quando abrir uma vaga.",
                15,
            )
            return
        text = service.full_caption(post)
        if len(text.encode("utf-16-le")) // 2 > CAPTION_MAX:
            _fail(db, post, f"A legenda com hashtags passa de {CAPTION_MAX} caracteres. Encurte e salve.")
            return
        _send(db, post, client, store, channel, text)
    except BufferError as exc:
        logger.warning("Envio ao Buffer falhou (%s): %s", exc.code, exc.message)
        message = f"Envio ao Buffer falhou: {exc.message}"
        if exc.code == "invalid":
            _fail(db, post, message)
        elif exc.code in ("auth", "scope"):
            _back(db, post, now, message, 60)
        elif exc.code == "limit":
            _back(db, post, now, f"O Buffer não aceitou mais posts por enquanto: {exc.message}", 30)
        else:
            wait = (exc.retry_after or 0) // 60 + 1 if exc.retry_after else 5
            _back(db, post, now, f"{message} Vou tentar de novo.", min(max(wait, 5), 60))
    except (AppError, OSError) as exc:
        _back(db, post, now, f"Envio ao Buffer falhou: {getattr(exc, 'message', None) or exc}", 15)


def _send(
    db: Session, post: ScheduledPost, client: BufferClient, store: dict, channel: dict, text: str
) -> None:
    from app.services.publishing import service  # noqa: PLC0415

    post.status = "publishing"
    post.mode = MODE
    post.attempts += 1
    post.last_error = None
    _set_info(post, channel=channel["id"], channel_name=channel["name"])
    db.commit()
    mark = _options(post)[APPROVED]["video"]
    options = service.effective_options(post, service.get_preferences(db))
    reused = info(post).get("asset_video") == mark and bool(info(post).get("asset"))
    while True:
        if not reused:
            asset = client.upload(store["org_id"], _video_path(db, post), f"video-{post.id[:8]}.mp4")
            if video_mark(db, post) != mark:  # gerado de novo durante o envio
                raise BufferError("server", "O vídeo mudou durante o envio.")
            _set_info(post, asset=asset, asset_video=mark)
            db.commit()
        when = _aware(post.scheduled_at)
        _set_info(post, creating_since=utcnow().isoformat(), sent_text=text)
        db.commit()  # gravado antes de criar: se cair aqui, a próxima tentativa procura no Buffer
        try:
            created = client.create_post(
                channel["id"],
                text,
                info(post)["asset"],
                due_at=when if when > utcnow() + MIN_LEAD else None,
                cover_ms=service.cover_timestamp_ms(post),
                ai_generated=bool(options.get("ai_generated")),
                brand_content=bool(options.get("brand_content")),
                brand_organic=bool(options.get("brand_organic")),
            )
        except BufferError as exc:
            if not exc.ambiguous:
                _set_info(post, creating_since=None)
                if reused and exc.message.startswith("Asset "):  # o Buffer já apagou o arquivo: reenvia
                    _set_info(post, asset=None, asset_video=None)
                    db.commit()
                    reused = False
                    continue
            raise
        _keep(db, post, created.id, channel)
        return


# --------------------------------------------------------------------------- acompanhar
def _should_poll(post: ScheduledPost, now: datetime) -> bool:
    late = now - _aware(post.scheduled_at)
    if late < timedelta(minutes=2):
        return False
    checked = _parse(info(post).get("checked_at"))
    every = timedelta(minutes=5) if late < timedelta(hours=2) else timedelta(hours=6)
    return checked is None or now - checked >= every


def poll(db: Session, now: datetime | None = None) -> int:
    """Depois do horário, pergunta ao Buffer se o vídeo saiu (link do post) ou se falhou."""
    now = now or utcnow()
    if not configured():
        return 0
    stmt = (
        select(ScheduledPost)
        .where(ScheduledPost.status == QUEUED, ScheduledPost.platform == "tiktok")
        .order_by(ScheduledPost.scheduled_at)
    )
    changed = 0
    for post in [p for p in db.scalars(stmt).unique().all() if _should_poll(p, now)][:5]:
        post_id = post.external_id
        try:
            remote = client_factory().get_post(post_id)
        except BufferError as exc:
            logger.warning("Consulta ao Buffer falhou (%s): %s", exc.code, exc.message)
            _set_info(post, checked_at=now.isoformat())
            db.commit()
            continue
        db.refresh(post)  # o usuário pode ter mexido no post durante a consulta
        if post.status != QUEUED or post.external_id != post_id:
            continue
        _set_info(post, checked_at=now.isoformat())
        if remote is None:
            post.status = "failed"
            post.last_error = "Este post não está mais no Buffer (foi apagado por lá)."
        elif remote.status == "sent":
            mark_sent(post, remote.sent_at, remote.link)
        elif remote.status == "error":
            post.status = "failed"
            post.last_error = (
                f"O TikTok recusou o vídeo pelo Buffer: {remote.error or 'motivo não informado'}"
            )
        elif remote.status in ("draft", "needs_approval"):
            post.last_error = (
                "No Buffer este post virou rascunho: agende por lá ou tire daqui e envie de novo."
            )
        elif remote.status == "scheduled" and remote.due_at and remote.due_at > now:
            post.scheduled_at = remote.due_at  # o horário foi mudado no Buffer
        elif now - _aware(post.scheduled_at) > timedelta(days=CONFIRM_DAYS):
            post.status = "failed"
            post.last_error = "O Buffer não confirmou a publicação. Confira no seu perfil do TikTok."
        db.commit()
        changed += 1
    return changed
