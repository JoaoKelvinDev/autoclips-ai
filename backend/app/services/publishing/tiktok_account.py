"""Conta do TikTok conectada ao AutoClips (Fase P-2).

O login acontece no navegador (TikTok → volta para ``/publishing/tiktok/callback/``). Os tokens ficam no
banco local (``storage/``, fora do Git): acesso dura ~24 h e é renovado sozinho com o refresh token
(~1 ano). Nada disso sai do computador do usuário, exceto as chamadas à API oficial do TikTok.
"""

from __future__ import annotations

import logging
import secrets
import threading
import time
from collections.abc import Callable
from datetime import timedelta

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.types import utcnow
from app.models.publishing import AppSetting
from app.providers.publishing.tiktok import (
    DIRECT_SCOPE,
    SCOPES,
    TikTokClient,
    TikTokError,
    Tokens,
    authorize_url,
    new_pkce,
)

log = logging.getLogger(__name__)

KEY = "tiktok_auth"
LOGIN_TTL = 15 * 60  # segundos para concluir o login no navegador
REFRESH_MARGIN = timedelta(minutes=10)

_pending: dict[str, tuple[str, float]] = {}  # state → (verifier, criado em)
_lock = threading.Lock()


def default_client() -> TikTokClient:
    s = get_settings()
    return TikTokClient(s.tiktok_client_key, s.tiktok_client_secret.get_secret_value())


client_factory: Callable[[], TikTokClient] = default_client  # substituível nos testes


def configured() -> bool:
    s = get_settings()
    return bool(s.tiktok_client_key and s.tiktok_client_secret.get_secret_value())


def _load(db: Session) -> dict:
    row = db.get(AppSetting, KEY)
    return dict(row.value_json) if row and row.value_json else {}


def _save(db: Session, data: dict) -> None:
    row = db.get(AppSetting, KEY)
    if row is None:
        db.add(AppSetting(key=KEY, value_json=data))
    else:
        row.value_json = data
    db.commit()


def _store_tokens(db: Session, tokens: Tokens, extra: dict | None = None) -> dict:
    now = utcnow()
    data = {
        **_load(db),
        **(extra or {}),
        "access_token": tokens.access_token,
        "refresh_token": tokens.refresh_token,
        "expires_at": (now + timedelta(seconds=tokens.expires_in)).isoformat(),
        "refresh_expires_at": (now + timedelta(seconds=tokens.refresh_expires_in)).isoformat()
        if tokens.refresh_expires_in
        else None,
        "open_id": tokens.open_id or _load(db).get("open_id", ""),
        "scope": tokens.scope,
    }
    _save(db, data)
    return data


def is_connected(db: Session) -> bool:
    return bool(_load(db).get("refresh_token"))


def required_scopes() -> tuple[str, ...]:
    return (*SCOPES, DIRECT_SCOPE) if get_settings().tiktok_direct_post else SCOPES


def granted_scopes(db: Session) -> list[str]:
    return [x for x in (_load(db).get("scope") or "").split(",") if x]


def can_direct_post(db: Session) -> bool:
    """A conta autorizou o post direto (escopo video.publish) e o app pede esse modo."""
    return get_settings().tiktok_direct_post and is_connected(db) and DIRECT_SCOPE in granted_scopes(db)


def audited() -> bool:
    return get_settings().tiktok_app_audited


CREATOR_TTL = 5 * 60
_creator_cache: dict[str, tuple[float, dict]] = {}


def creator_info(db: Session, *, fresh: bool = False) -> dict:
    """Opções atuais da conta para o post direto (o TikTok pede para consultar antes de cada post)."""
    if not can_direct_post(db):
        raise AppError(
            "tiktok_no_direct",
            "O post direto não está liberado: ligue o Direct Post no portal e reconecte a conta.",
            409,
        )
    key = _load(db).get("open_id") or "me"
    hit = _creator_cache.get(key)
    if hit and not fresh and time.time() - hit[0] < CREATOR_TTL:
        return hit[1]
    try:
        data = client_factory().creator_info(access_token(db))
    except TikTokError as exc:
        raise AppError(
            "tiktok_creator", f"O TikTok não informou as opções da conta: {exc.message}", 502
        ) from exc
    _creator_cache[key] = (time.time(), data)
    return data


def account_view(db: Session) -> dict:
    data = _load(db)
    scope = data.get("scope") or ""
    return {
        "configured": configured(),
        "connected": bool(data.get("refresh_token")),
        "display_name": data.get("display_name"),
        "avatar_url": data.get("avatar_url"),
        "connected_at": data.get("connected_at"),
        "scopes": [x for x in scope.split(",") if x],
        "missing_scopes": [
            x for x in required_scopes() if data.get("refresh_token") and x not in scope.split(",")
        ],
        "mode": "direct" if can_direct_post(db) else "draft",
        "audited": audited(),
        "redirect_uri": get_settings().tiktok_redirect_uri,
        "last_error": data.get("last_error"),
    }


def start_login() -> str:
    if not configured():
        raise AppError(
            "tiktok_not_configured", "Preencha TIKTOK_CLIENT_KEY e TIKTOK_CLIENT_SECRET no .env.", 409
        )
    verifier, challenge = new_pkce()
    state = secrets.token_urlsafe(24)
    now = time.time()
    with _lock:
        for k in [k for k, (_, t) in _pending.items() if now - t > LOGIN_TTL]:
            _pending.pop(k, None)
        _pending[state] = (verifier, now)
    s = get_settings()
    return authorize_url(s.tiktok_client_key, s.tiktok_redirect_uri, state, challenge, required_scopes())


def finish_login(db: Session, code: str | None, state: str | None, error: str | None = None) -> dict:
    if error:
        raise AppError("tiktok_denied", f"O TikTok não autorizou ({error}).", 400)
    with _lock:
        pending = _pending.pop(state or "", None)
    if not code or pending is None or time.time() - pending[1] > LOGIN_TTL:
        raise AppError("tiktok_state", "Login expirado ou inválido. Clique em “Conectar” de novo.", 400)
    client = client_factory()
    try:
        tokens = client.exchange_code(code, get_settings().tiktok_redirect_uri, pending[0])
    except TikTokError as exc:
        raise AppError("tiktok_token", f"O TikTok recusou o login: {exc.message}", 400) from exc
    extra: dict = {"connected_at": utcnow().isoformat(), "last_error": None}
    try:
        user = client.user_info(tokens.access_token)
        extra["display_name"] = user.get("display_name")
        extra["avatar_url"] = user.get("avatar_url")
    except TikTokError:
        pass  # nome é só para exibir
    _store_tokens(db, tokens, extra)
    return account_view(db)


def disconnect(db: Session) -> dict:
    data = _load(db)
    if data.get("access_token"):
        try:
            client_factory().revoke(data["access_token"])
        except Exception:  # noqa: BLE001 - desconectar localmente mesmo sem rede
            log.warning("Não foi possível revogar o acesso no TikTok; desconectando só no AutoClips.")
    _creator_cache.clear()
    row = db.get(AppSetting, KEY)
    if row is not None:
        db.delete(row)
        db.commit()
    return account_view(db)


def access_token(db: Session) -> str:
    """Token válido (renova sozinho perto de vencer)."""
    from datetime import datetime  # noqa: PLC0415

    data = _load(db)
    if not data.get("refresh_token"):
        raise TikTokError("not_connected", "Conta do TikTok não conectada.")
    expires = datetime.fromisoformat(data["expires_at"]) if data.get("expires_at") else utcnow()
    if expires - utcnow() > REFRESH_MARGIN:
        return data["access_token"]
    try:
        tokens = client_factory().refresh(data["refresh_token"])
    except TikTokError as exc:
        _save(db, {**data, "last_error": f"Reconecte o TikTok: {exc.message}"})
        raise
    return _store_tokens(db, tokens, {"last_error": None})["access_token"]
