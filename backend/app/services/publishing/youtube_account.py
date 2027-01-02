"""Canal do YouTube conectado ao AutoClips (Fase Y-1): login e vídeo de teste não listado.

O login acontece no navegador (Google → volta para ``/publishing/youtube/callback``), onde o usuário escolhe
o canal. Os tokens ficam no banco local (``storage/``, fora do Git) e só são enviados ao Google.
"""

from __future__ import annotations

import logging
import secrets
import threading
import time
from collections.abc import Callable
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.types import utcnow
from app.models.publishing import AppSetting
from app.providers.publishing.youtube import (
    SCOPE,
    Tokens,
    YouTubeClient,
    YouTubeError,
    authorize_url,
    new_pkce,
)

log = logging.getLogger(__name__)

KEY = "youtube_account"
PREFIX = "yt:"
LOGIN_TTL = 15 * 60
REFRESH_MARGIN = timedelta(minutes=5)

_pending: dict[str, tuple[str, float]] = {}  # state → (verifier, criado em)
_lock = threading.Lock()
_sending = threading.Lock()


def default_client() -> YouTubeClient:
    s = get_settings()
    return YouTubeClient(s.youtube_client_id.strip(), s.youtube_client_secret.get_secret_value().strip())


client_factory: Callable[[], YouTubeClient] = default_client  # substituível nos testes


def configured() -> bool:
    s = get_settings()
    return bool(s.youtube_client_id.strip() and s.youtube_client_secret.get_secret_value().strip())


def reload_keys() -> None:
    """Lê o ``.env`` de novo: colou as chaves e clicou em verificar, sem reiniciar a API."""
    fresh, current = Settings(), get_settings()
    current.youtube_client_id = fresh.youtube_client_id
    current.youtube_client_secret = fresh.youtube_client_secret


# --------------------------------------------------------------------------- armazenamento
def _load(db: Session) -> dict:
    row = db.get(AppSetting, KEY)
    return dict((row.value_json if row else None) or {})


def _save(db: Session, data: dict) -> None:
    row = db.get(AppSetting, KEY)
    if row is None:
        db.add(AppSetting(key=KEY, value_json=data))
    else:
        row.value_json = data
    db.commit()


def _with_tokens(data: dict, tokens: Tokens) -> dict:
    return {
        **data,
        "access_token": tokens.access_token,
        "refresh_token": tokens.refresh_token or data.get("refresh_token"),
        "expires_at": (utcnow() + timedelta(seconds=tokens.expires_in)).isoformat(),
        "last_error": None,
    }


def account_id(db: Session) -> str | None:
    """Canal conectado agora, no formato usado pelos posts da agenda (``yt:<id do canal>``)."""
    data = _load(db)
    return f"{PREFIX}{data['channel']['id']}" if data.get("refresh_token") else None


def names(db: Session) -> dict[str, str]:
    data = _load(db)
    key = account_id(db)
    return {key: data["channel"].get("title") or "Canal do YouTube"} if key else {}


def view(db: Session) -> dict:
    data = _load(db)
    return {
        "configured": configured(),
        "connected": bool(data.get("refresh_token")),
        "channel": data.get("channel"),
        "connected_at": data.get("connected_at"),
        "last_error": data.get("last_error"),
        "test": data.get("test"),
    }


# --------------------------------------------------------------------------- login
def start_login() -> str:
    if not configured():
        reload_keys()
    if not configured():
        raise AppError(
            "youtube_not_configured",
            "Cole YOUTUBE_CLIENT_ID e YOUTUBE_CLIENT_SECRET no arquivo .env e salve.",
            409,
        )
    verifier, challenge = new_pkce()
    state = secrets.token_urlsafe(24)
    now = time.time()
    with _lock:
        for k in [k for k, (_, t) in _pending.items() if now - t > LOGIN_TTL]:
            _pending.pop(k, None)
        _pending[state] = (verifier, now)
    s = get_settings()
    return authorize_url(s.youtube_client_id.strip(), s.youtube_redirect_uri, state, challenge)


def finish_login(db: Session, code: str | None, state: str | None, error: str | None = None) -> dict:
    with _lock:
        pending = _pending.pop(state or "", None)
    if pending is None or time.time() - pending[1] > LOGIN_TTL:
        raise AppError("youtube_state", "Login expirado ou inválido. Clique em “Conectar” de novo.", 400)
    if error or not code:
        raise AppError("youtube_denied", f"O Google não autorizou ({error or 'sem código'}).", 400)
    client = client_factory()
    try:
        tokens = client.exchange_code(code, get_settings().youtube_redirect_uri, pending[0])
        if SCOPE not in tokens.scope.split():
            raise AppError(
                "youtube_scope", "Faltou marcar a permissão do YouTube no login. Conecte de novo.", 400
            )
        channel = client.channel(tokens.access_token)
    except YouTubeError as exc:
        raise AppError("youtube_login", f"Não foi possível conectar: {exc.message}", 400) from exc
    if not tokens.refresh_token:
        raise AppError("youtube_login", "O Google não liberou o acesso contínuo. Conecte de novo.", 400)
    old = _load(db)
    same = (old.get("channel") or {}).get("id") == channel["id"]
    test = old.get("test") if same else None
    data = {"channel": channel, "connected_at": utcnow().isoformat(), "test": test}
    _save(db, _with_tokens(data, tokens))
    return view(db)


def disconnect(db: Session) -> dict:
    data = _load(db)
    if data.get("refresh_token"):
        try:
            client_factory().revoke(data["refresh_token"])
        except Exception:  # noqa: BLE001 - desconectar localmente mesmo sem rede
            log.warning("Não foi possível revogar o acesso no Google; desconectando só no AutoClips.")
    _save(db, {})
    return view(db)


def access_token(db: Session) -> str:
    """Token válido do canal (renova sozinho perto de vencer)."""
    data = _load(db)
    if not data.get("refresh_token"):
        raise YouTubeError("not_connected", "Nenhum canal do YouTube conectado.")
    if datetime.fromisoformat(data["expires_at"]) - utcnow() > REFRESH_MARGIN:
        return data["access_token"]
    try:
        tokens = client_factory().refresh(data["refresh_token"])
    except YouTubeError as exc:
        if exc.code == "invalid_grant":  # acesso vencido ou retirado na conta do Google
            _save(db, {**data, "last_error": "O acesso ao YouTube venceu. Conecte o canal de novo."})
        raise
    data = _with_tokens(data, tokens)
    _save(db, data)
    return data["access_token"]


# --------------------------------------------------------------------------- vídeo de teste
def send_test(db: Session, animation_id: str) -> dict:
    """Envia um vídeo do Studio como **não listado** (só quem tem o link vê)."""
    from app.models.animations import AnimationProject  # noqa: PLC0415
    from app.services.studio import jobs as studio_jobs  # noqa: PLC0415

    path, _name = studio_jobs.video_file(db, animation_id)
    title = db.get(AnimationProject, animation_id).title
    if not _sending.acquire(blocking=False):
        raise AppError("youtube_busy", "Já há um envio ao YouTube em andamento. Aguarde.", 409)
    try:
        token = access_token(db)
        video_id = client_factory().upload(token, path, title=title, privacy="unlisted", ai_generated=True)
    except YouTubeError as exc:
        raise AppError("youtube_upload", f"O YouTube não aceitou o vídeo: {exc.message}", 502) from exc
    finally:
        _sending.release()
    test = {
        "video_id": video_id,
        "url": f"https://www.youtube.com/shorts/{video_id}",
        "title": title,
        "sent_at": utcnow().isoformat(),
        "privacy": None,
        "upload_status": None,
        "problem": None,
    }
    _save(db, {**_load(db), "test": test})
    return view(db)


def check_test(db: Session) -> dict:
    """Confere no YouTube se o teste foi processado e se continua não listado (e não preso como privado)."""
    test = _load(db).get("test")
    if not test:
        raise AppError("youtube_no_test", "Nenhum vídeo de teste foi enviado ainda.", 404)
    try:
        status = client_factory().video_status(access_token(db), test["video_id"])
    except YouTubeError as exc:
        raise AppError("youtube_status", f"Não consegui consultar o YouTube: {exc.message}", 502) from exc
    if status is None:
        test = {**test, "privacy": None, "upload_status": "deleted", "problem": "O vídeo saiu do canal."}
    else:
        privacy = status.get("privacyStatus")
        reason = status.get("rejectionReason") or status.get("failureReason")
        problem = f"O YouTube recusou o vídeo ({reason})." if reason else None
        if not problem and privacy == "private":
            problem = "O YouTube deixou o vídeo como privado: o envio automático ainda não sairia público."
        test = {**test, "privacy": privacy, "upload_status": status.get("uploadStatus"), "problem": problem}
    _save(db, {**_load(db), "test": test})
    return view(db)
