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

KEY = "tiktok_accounts"  # {"accounts": {open_id: dados}, "default": open_id} (P-3A: várias contas)
LEGACY_KEY = "tiktok_auth"  # uma conta só (P-1/P-2); migrada sozinha na primeira leitura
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


# --------------------------------------------------------------------------- armazenamento
def _store(db: Session) -> dict:
    row = db.get(AppSetting, KEY)
    if row and row.value_json:
        data = dict(row.value_json)
        return {"accounts": dict(data.get("accounts") or {}), "default": data.get("default")}
    legacy = db.get(AppSetting, LEGACY_KEY)
    if legacy and (legacy.value_json or {}).get("refresh_token"):
        old = dict(legacy.value_json)
        acc_id = old.get("open_id") or "conta-1"
        data = {"accounts": {acc_id: {**old, "open_id": acc_id}}, "default": acc_id}
        db.delete(legacy)
        _write(db, data)
        return data
    return {"accounts": {}, "default": None}


def _write(db: Session, data: dict) -> None:
    row = db.get(AppSetting, KEY)
    if row is None:
        db.add(AppSetting(key=KEY, value_json=data))
    else:
        row.value_json = data
    db.commit()


def default_id(db: Session) -> str | None:
    store = _store(db)
    if store["default"] in store["accounts"]:
        return store["default"]
    return next(iter(store["accounts"]), None)


def resolve_id(db: Session, account: str | None = None) -> str | None:
    """Conta pedida (só se ainda estiver conectada) ou, sem pedido, a conta padrão."""
    if account:
        return account if account in _store(db)["accounts"] else None
    return default_id(db)


def _load(db: Session, account: str | None = None) -> dict:
    acc_id = resolve_id(db, account)
    return dict(_store(db)["accounts"].get(acc_id) or {}) if acc_id else {}


def _save(db: Session, acc_id: str, data: dict) -> None:
    store = _store(db)
    store["accounts"][acc_id] = data
    if store["default"] not in store["accounts"]:
        store["default"] = acc_id
    _write(db, store)


def _store_tokens(db: Session, tokens: Tokens, extra: dict | None = None, acc_id: str | None = None) -> dict:
    now = utcnow()
    acc_id = acc_id or tokens.open_id or f"conta-{len(_store(db)['accounts']) + 1}"
    old = _store(db)["accounts"].get(acc_id) or {}
    data = {
        **old,
        **(extra or {}),
        "access_token": tokens.access_token,
        "refresh_token": tokens.refresh_token,
        "expires_at": (now + timedelta(seconds=tokens.expires_in)).isoformat(),
        "refresh_expires_at": (now + timedelta(seconds=tokens.refresh_expires_in)).isoformat()
        if tokens.refresh_expires_in
        else None,
        "open_id": acc_id,
        "scope": tokens.scope,
    }
    _save(db, acc_id, data)
    return data


def account_ids(db: Session) -> list[str]:
    return list(_store(db)["accounts"])


def account_names(db: Session) -> dict[str, str]:
    return {k: v.get("display_name") or "Conta do TikTok" for k, v in _store(db)["accounts"].items()}


def is_connected(db: Session, account: str | None = None) -> bool:
    return bool(_load(db, account).get("refresh_token"))


def required_scopes() -> tuple[str, ...]:
    return (*SCOPES, DIRECT_SCOPE) if get_settings().tiktok_direct_post else SCOPES


def granted_scopes(db: Session, account: str | None = None) -> list[str]:
    return [x for x in (_load(db, account).get("scope") or "").split(",") if x]


def can_direct_post(db: Session, account: str | None = None) -> bool:
    """A conta autorizou o post direto (escopo video.publish) e o app pede esse modo."""
    return (
        get_settings().tiktok_direct_post
        and is_connected(db, account)
        and DIRECT_SCOPE in granted_scopes(db, account)
    )


def audited() -> bool:
    return get_settings().tiktok_app_audited


CREATOR_TTL = 5 * 60
_creator_cache: dict[str, tuple[float, dict]] = {}


def creator_info(db: Session, *, fresh: bool = False, account: str | None = None) -> dict:
    """Opções atuais da conta para o post direto (o TikTok pede para consultar antes de cada post)."""
    if not can_direct_post(db, account):
        raise AppError(
            "tiktok_no_direct",
            "O post direto não está liberado: ligue o Direct Post no portal e reconecte a conta.",
            409,
        )
    key = _load(db, account).get("open_id") or "me"
    hit = _creator_cache.get(key)
    if hit and not fresh and time.time() - hit[0] < CREATOR_TTL:
        return hit[1]
    try:
        data = client_factory().creator_info(access_token(db, account))
    except TikTokError as exc:
        raise AppError(
            "tiktok_creator", f"O TikTok não informou as opções da conta: {exc.message}", 502
        ) from exc
    _creator_cache[key] = (time.time(), data)
    return data


def _summary(db: Session, acc_id: str, data: dict, default: str | None) -> dict:
    scope = (data.get("scope") or "").split(",")
    return {
        "id": acc_id,
        "display_name": data.get("display_name"),
        "avatar_url": data.get("avatar_url"),
        "connected_at": data.get("connected_at"),
        "is_default": acc_id == default,
        "mode": "direct" if can_direct_post(db, acc_id) else "draft",
        "missing_scopes": [x for x in required_scopes() if x not in scope],
        "last_error": data.get("last_error"),
    }


def account_view(db: Session, account: str | None = None) -> dict:
    """Conta pedida (ou a padrão) no formato de antes, mais a lista de todas as contas conectadas."""
    acc_id = resolve_id(db, account)
    data = _load(db, account)
    scope = data.get("scope") or ""
    default = default_id(db)
    return {
        "configured": configured(),
        "connected": bool(data.get("refresh_token")),
        "id": acc_id,
        "display_name": data.get("display_name"),
        "avatar_url": data.get("avatar_url"),
        "connected_at": data.get("connected_at"),
        "scopes": [x for x in scope.split(",") if x],
        "missing_scopes": [
            x for x in required_scopes() if data.get("refresh_token") and x not in scope.split(",")
        ],
        "mode": "direct" if can_direct_post(db, acc_id) else "draft",
        "audited": audited(),
        "redirect_uri": get_settings().tiktok_redirect_uri,
        "last_error": data.get("last_error"),
        "accounts": [_summary(db, k, v, default) for k, v in _store(db)["accounts"].items()],
    }


def start_login(*, add: bool = False) -> str:
    """URL de login. ``add``: força o TikTok a perguntar qual conta usar (para conectar outra conta)."""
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
    url = authorize_url(s.tiktok_client_key, s.tiktok_redirect_uri, state, challenge, required_scopes())
    return f"{url}&disable_auto_auth=1" if add else url


def finish_login(db: Session, code: str | None, state: str | None, error: str | None = None) -> dict:
    """Conta nova entra na lista (a primeira vira a padrão); conta já conectada só renova os dados."""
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
    data = _store_tokens(db, tokens, extra)
    return account_view(db, data["open_id"])


def set_default(db: Session, account: str) -> dict:
    store = _store(db)
    if account not in store["accounts"]:
        raise AppError("not_found", "Conta do TikTok não encontrada.", 404)
    store["default"] = account
    _write(db, store)
    return account_view(db)


def disconnect(db: Session, account: str | None = None) -> dict:
    """Desconecta a conta pedida (ou a padrão). Os posts dela ficam na agenda, esperando outra conta."""
    store = _store(db)
    acc_id = resolve_id(db, account)
    data = store["accounts"].pop(acc_id, None) if acc_id else None
    if data and data.get("access_token"):
        try:
            client_factory().revoke(data["access_token"])
        except Exception:  # noqa: BLE001 - desconectar localmente mesmo sem rede
            log.warning("Não foi possível revogar o acesso no TikTok; desconectando só no AutoClips.")
    _creator_cache.pop(acc_id or "", None)
    if store["default"] == acc_id:
        store["default"] = next(iter(store["accounts"]), None)
    _write(db, store)
    return account_view(db)


def access_token(db: Session, account: str | None = None) -> str:
    """Token válido da conta (renova sozinho perto de vencer)."""
    from datetime import datetime  # noqa: PLC0415

    acc_id = resolve_id(db, account)
    data = _load(db, account)
    if not acc_id or not data.get("refresh_token"):
        raise TikTokError("not_connected", "Conta do TikTok não conectada.")
    expires = datetime.fromisoformat(data["expires_at"]) if data.get("expires_at") else utcnow()
    if expires - utcnow() > REFRESH_MARGIN:
        return data["access_token"]
    try:
        tokens = client_factory().refresh(data["refresh_token"])
    except TikTokError as exc:
        _save(db, acc_id, {**data, "last_error": f"Reconecte o TikTok: {exc.message}"})
        raise
    return _store_tokens(db, tokens, {"last_error": None}, acc_id)["access_token"]
