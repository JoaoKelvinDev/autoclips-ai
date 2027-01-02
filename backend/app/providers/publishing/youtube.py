"""Cliente da API oficial do YouTube (OAuth + Data API v3), só o necessário para enviar Shorts.

* Login: credencial do tipo **App para computador**, com PKCE. O retorno vem para ``YOUTUBE_REDIRECT_URI``
  (127.0.0.1; nesse tipo de credencial o endereço não precisa ser cadastrado).
* Envio: upload retomável em partes. Desde 02/11/2026 o vídeo enviado por projeto sem auditoria não fica
  mais preso como privado (revision_history da API).
* Não existe campo “é Short”: o YouTube decide pelo formato (vertical ou quadrado, até 3 minutos).

Documentação: developers.google.com/youtube/v3/docs/videos e .../guides/using_resumable_upload_protocol.
"""

from __future__ import annotations

import base64
import hashlib
import re
import secrets
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlencode

import httpx

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105 - endereço, não senha
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
API = "https://www.googleapis.com/youtube/v3"
UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"
# Cobre enviar, consultar, remarcar e cancelar um vídeo agendado (o escopo só de envio não cancela).
SCOPE = "https://www.googleapis.com/auth/youtube.force-ssl"
CHUNK = 8 * 1024 * 1024  # múltiplo de 256 KB (regra do upload retomável)
MAX_TRIES = 4
TITLE_MAX = 100
DESCRIPTION_MAX = 5000
TAGS_MAX = 450  # caracteres, somando todas (o YouTube aceita 500)
TIMEOUT = httpx.Timeout(60, connect=15)

_REASONS = {
    "quotaExceeded": "A cota gratuita de hoje acabou. Ela renova de madrugada; tente amanhã.",
    "rateLimitExceeded": "Muitos pedidos seguidos ao YouTube. Aguarde alguns minutos.",
    "uploadLimitExceeded": "O canal atingiu o limite de envios de hoje. Tente amanhã.",
    "youtubeSignupRequired": "Esta conta do Google ainda não tem um canal. Crie o canal e conecte de novo.",
    "accessNotConfigured": "Ative a “YouTube Data API v3” no projeto do Google Cloud e tente de novo.",
}


class YouTubeError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(slots=True)
class Tokens:
    access_token: str
    refresh_token: str  # vazio na renovação (o Google só manda no login)
    expires_in: int
    scope: str


def new_pkce() -> tuple[str, str]:
    """(verifier, challenge). Challenge = SHA-256 em base64url, sem ``=`` (padrão S256)."""
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode()).digest()
    return verifier, base64.urlsafe_b64encode(digest).decode().rstrip("=")


def authorize_url(client_id: str, redirect_uri: str, state: str, challenge: str) -> str:
    query = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": SCOPE,
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "access_type": "offline",
        "prompt": "consent select_account",  # sempre pergunta o canal e devolve o refresh token
    }
    return f"{AUTH_URL}?{urlencode(query)}"


def clean_text(text: str, limit: int) -> str:
    """O YouTube recusa ``<`` e ``>`` no título e na descrição."""
    return re.sub(r"[<>]", "", text or "").strip()[:limit].strip()


def resource(
    *,
    title: str,
    description: str = "",
    tags: list[str] | None = None,
    privacy: str = "private",
    publish_at: datetime | None = None,
    ai_generated: bool = False,
    category: str = "24",  # Entretenimento
) -> dict:
    """Dados do vídeo no formato da API. ``publish_at``: fica privado e o YouTube publica no horário."""
    status: dict = {
        "privacyStatus": "private" if publish_at else privacy,
        "selfDeclaredMadeForKids": False,
        "containsSyntheticMedia": ai_generated,
        # na edição, o que não vai no pedido volta ao padrão: manda tudo sempre
        "embeddable": True,
        "publicStatsViewable": True,
        "license": "youtube",
    }
    if publish_at:
        status["publishAt"] = publish_at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    words = [re.sub(r"[<>,\"#]", "", t).strip() for t in tags or []]
    while sum(len(w) + 3 for w in words) > TAGS_MAX:  # o limite conta aspas e vírgulas
        words.pop()
    return {
        "snippet": {
            "title": clean_text(title, TITLE_MAX) or "Vídeo",
            "description": clean_text(description, DESCRIPTION_MAX),
            "tags": [w for w in words if w],
            "categoryId": category,
            "defaultLanguage": "pt-BR",
        },
        "status": status,
    }


def _check(resp: httpx.Response) -> dict:
    try:
        body = resp.json() if resp.content else {}
    except ValueError as exc:
        raise YouTubeError("bad_response", f"Resposta inválida (HTTP {resp.status_code}).") from exc
    err = body.get("error") if isinstance(body, dict) else None
    if isinstance(err, str):  # login: error/error_description
        raise YouTubeError(err, str(body.get("error_description") or err))
    if isinstance(err, dict):
        reason = next((e.get("reason") for e in err.get("errors") or [] if e.get("reason")), None)
        code = str(reason or err.get("status") or err.get("code"))
        raise YouTubeError(code, _REASONS.get(code) or str(err.get("message") or code))
    if resp.status_code >= 400:
        raise YouTubeError(f"http_{resp.status_code}", f"O YouTube recusou (HTTP {resp.status_code}).")
    return body


class YouTubeClient:
    def __init__(self, client_id: str, client_secret: str, http: httpx.Client | None = None) -> None:
        self.client_id = client_id
        self.client_secret = client_secret
        self.http = http or httpx.Client(timeout=TIMEOUT)

    def _call(self, method: str, url: str, **kw: object) -> httpx.Response:
        try:
            return self.http.request(method, url, **kw)  # type: ignore[arg-type]
        except httpx.HTTPError as exc:
            raise YouTubeError("network", "Sem conexão com o YouTube. Confira a internet.") from exc

    # --- login --------------------------------------------------------------------------------
    def _token(self, **data: str) -> Tokens:
        data |= {"client_id": self.client_id, "client_secret": self.client_secret}
        body = _check(self._call("POST", TOKEN_URL, data=data))
        return Tokens(
            access_token=body["access_token"],
            refresh_token=body.get("refresh_token") or "",
            expires_in=int(body.get("expires_in") or 3600),
            scope=body.get("scope") or "",
        )

    def exchange_code(self, code: str, redirect_uri: str, verifier: str) -> Tokens:
        return self._token(
            grant_type="authorization_code", code=code, redirect_uri=redirect_uri, code_verifier=verifier
        )

    def refresh(self, refresh_token: str) -> Tokens:
        return self._token(grant_type="refresh_token", refresh_token=refresh_token)

    def revoke(self, token: str) -> None:
        self._call("POST", REVOKE_URL, data={"token": token})

    # --- consultas ----------------------------------------------------------------------------
    def channel(self, access_token: str) -> dict:
        """Canal escolhido no login: ``{id, title, handle, avatar_url}``."""
        resp = self._call(
            "GET",
            f"{API}/channels",
            params={"part": "snippet", "mine": "true"},
            headers={"Authorization": f"Bearer {access_token}"},
        )
        items = _check(resp).get("items") or []
        if not items:
            raise YouTubeError("youtubeSignupRequired", _REASONS["youtubeSignupRequired"])
        snippet = items[0].get("snippet") or {}
        return {
            "id": items[0]["id"],
            "title": snippet.get("title"),
            "handle": snippet.get("customUrl"),
            "avatar_url": ((snippet.get("thumbnails") or {}).get("default") or {}).get("url"),
        }

    def video_status(self, access_token: str, video_id: str) -> dict | None:
        """Situação do vídeo (``privacyStatus``, ``uploadStatus``...) ou ``None`` se foi apagado."""
        resp = self._call(
            "GET",
            f"{API}/videos",
            params={"part": "status", "id": video_id},
            headers={"Authorization": f"Bearer {access_token}"},
        )
        items = _check(resp).get("items") or []
        return (items[0].get("status") or {}) if items else None

    # --- envio --------------------------------------------------------------------------------
    def upload(self, access_token: str, video: Path, **meta: object) -> str:
        """Envia o MP4 de uma vez e devolve o id do vídeo (``meta``: ver ``resource``)."""
        return self.send(access_token, self.open_upload(access_token, video, **meta), video)

    def open_upload(self, access_token: str, video: Path, **meta: object) -> str:
        """Abre o envio e devolve o endereço da sessão (com ele dá para continuar depois de uma queda)."""
        resp = self._call(
            "POST",
            UPLOAD_URL,
            params={"uploadType": "resumable", "part": "snippet,status"},
            json=resource(**meta),  # type: ignore[arg-type]
            headers={
                "Authorization": f"Bearer {access_token}",
                "X-Upload-Content-Length": str(video.stat().st_size),
                "X-Upload-Content-Type": "video/mp4",
            },
        )
        _check(resp)
        session = resp.headers.get("Location")
        if not session:
            raise YouTubeError("bad_response", "O YouTube não devolveu o endereço de envio.")
        return session

    def probe(self, access_token: str, session: str, size: int) -> str | None:
        """O envio desta sessão chegou a terminar? Devolve o id do vídeo ou ``None``."""
        headers = {"Authorization": f"Bearer {access_token}", "Content-Range": f"bytes */{size}"}
        resp = self._call("PUT", session, content=b"", headers=headers)
        if resp.status_code in (308, 404, 410):
            return None
        return _check(resp).get("id")

    def update(self, access_token: str, video_id: str, **meta: object) -> None:
        """Troca os textos, a visibilidade e o horário de um vídeo que já está no canal."""
        resp = self._call(
            "PUT",
            f"{API}/videos",
            params={"part": "snippet,status"},
            json={"id": video_id, **resource(**meta)},  # type: ignore[arg-type]
            headers={"Authorization": f"Bearer {access_token}"},
        )
        _check(resp)

    def delete(self, access_token: str, video_id: str) -> None:
        resp = self._call(
            "DELETE",
            f"{API}/videos",
            params={"id": video_id},
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if resp.status_code != 404:  # 404: já não estava lá
            _check(resp)

    def send(self, access_token: str, session: str, video: Path, *, resume: bool = False) -> str:
        """Manda as partes; se uma cair, pergunta ao YouTube de onde continuar (não recomeça nem duplica).

        ``resume``: a sessão é de um envio anterior, interrompido."""
        auth = {"Authorization": f"Bearer {access_token}"}
        size = video.stat().st_size
        offset = tries = 0
        ask = resume
        with video.open("rb") as fh:
            while True:
                if ask:
                    content, span = b"", f"bytes */{size}"
                else:
                    fh.seek(offset)
                    content = fh.read(CHUNK)
                    span = f"bytes {offset}-{offset + len(content) - 1}/{size}"
                try:
                    resp = self.http.put(
                        session,
                        content=content,
                        headers={**auth, "Content-Type": "video/mp4", "Content-Range": span},
                        timeout=httpx.Timeout(300, connect=15),
                    )
                except httpx.HTTPError as exc:
                    resp, cause = None, exc
                if resp is not None and resp.status_code == 308:
                    done = re.search(r"-(\d+)$", resp.headers.get("Range", ""))
                    reached = int(done.group(1)) + 1 if done else 0
                    if reached > offset:
                        tries = 0
                    elif not ask:
                        tries += 1
                    offset, ask = reached, False
                elif resp is not None and resp.status_code in (404, 410):
                    raise YouTubeError("session_gone", "O envio anterior venceu no YouTube.")
                elif resp is not None and resp.status_code < 500:
                    video_id = _check(resp).get("id")
                    if not video_id:
                        raise YouTubeError("bad_response", "O YouTube não devolveu o código do vídeo.")
                    return video_id
                else:
                    tries += 1
                    ask = True
                    if tries < MAX_TRIES:
                        time.sleep(2**tries)
                if tries >= MAX_TRIES:
                    raise YouTubeError(
                        "upload", "O envio ao YouTube caiu no meio. Confira a internet e tente de novo."
                    ) from (cause if resp is None else None)
