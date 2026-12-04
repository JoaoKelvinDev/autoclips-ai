"""Cliente da API oficial do TikTok (Login Kit + Content Posting API), só o necessário para a P-2.

* Login: app **Desktop** com PKCE (o TikTok usa o SHA-256 do verifier em **hexadecimal** como
  ``code_challenge``). O retorno vem para ``TIKTOK_REDIRECT_URI`` (127.0.0.1, cadastrado no Login Kit).
* Envio: **rascunho na caixa de entrada** (escopo ``video.upload``): o vídeo chega no app do TikTok e o
  usuário finaliza (legenda, som, publicar). Esse fluxo não aceita legenda pela API.
* Post direto (escopo ``video.publish``, Fase P-2B): consulta ``creator_info`` e publica com legenda,
  privacidade e interações. Enquanto o app não passar pela auditoria do TikTok, só ``SELF_ONLY`` (privado).

Documentação: developers.tiktok.com/docs (login-kit-desktop, content-posting-api-reference-upload-video,
content-posting-api-media-transfer-guide, content-posting-api-reference-get-video-status).
"""

from __future__ import annotations

import hashlib
import math
import secrets
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlencode

import httpx

AUTH_URL = "https://www.tiktok.com/v2/auth/authorize/"
API = "https://open.tiktokapis.com"
SCOPES = ("user.info.basic", "video.upload")
DIRECT_SCOPE = "video.publish"
PRIVACY_LEVELS = ("PUBLIC_TO_EVERYONE", "MUTUAL_FOLLOW_FRIENDS", "FOLLOWER_OF_CREATOR", "SELF_ONLY")
MIN_CHUNK = 5 * 1024 * 1024
CHUNK = 10 * 1024 * 1024  # entre 5 e 64 MB; o último pode ir até 128 MB
SINGLE_MAX = 64 * 1024 * 1024  # até aqui o vídeo vai inteiro, numa parte só (chunk_size = video_size)
TIMEOUT = httpx.Timeout(60, connect=15)


class TikTokError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(slots=True)
class Tokens:
    access_token: str
    refresh_token: str
    expires_in: int  # segundos
    refresh_expires_in: int
    open_id: str
    scope: str


def new_pkce() -> tuple[str, str]:
    """(verifier, challenge). Challenge = SHA-256 hexadecimal do verifier (regra do TikTok Desktop)."""
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~"
    verifier = "".join(secrets.choice(alphabet) for _ in range(64))
    return verifier, hashlib.sha256(verifier.encode()).hexdigest()


def authorize_url(
    client_key: str, redirect_uri: str, state: str, challenge: str, scopes: tuple[str, ...] = SCOPES
) -> str:
    query = {
        "client_key": client_key,
        "scope": ",".join(scopes),
        "response_type": "code",
        "redirect_uri": redirect_uri,
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    return f"{AUTH_URL}?{urlencode(query)}"


def _check(resp: httpx.Response) -> dict:
    try:
        body = resp.json()
    except ValueError as exc:
        raise TikTokError("bad_response", f"Resposta inválida do TikTok (HTTP {resp.status_code}).") from exc
    err = body.get("error")
    if isinstance(err, dict) and err.get("code") not in (None, "ok"):
        raise TikTokError(str(err.get("code")), str(err.get("message") or err.get("code")))
    if isinstance(err, str) and err:  # endpoints de token devolvem error/error_description
        raise TikTokError(err, str(body.get("error_description") or err))
    if resp.status_code >= 400:
        raise TikTokError(f"http_{resp.status_code}", f"O TikTok recusou o pedido (HTTP {resp.status_code}).")
    return body


def _tokens(body: dict) -> Tokens:
    return Tokens(
        access_token=body["access_token"],
        refresh_token=body["refresh_token"],
        expires_in=int(body.get("expires_in") or 86400),
        refresh_expires_in=int(body.get("refresh_expires_in") or 0),
        open_id=body.get("open_id") or "",
        scope=body.get("scope") or "",
    )


class TikTokClient:
    def __init__(self, client_key: str, client_secret: str, http: httpx.Client | None = None) -> None:
        self.client_key = client_key
        self.client_secret = client_secret
        self.http = http or httpx.Client(timeout=TIMEOUT)

    # --- login --------------------------------------------------------------------------------
    def exchange_code(self, code: str, redirect_uri: str, verifier: str) -> Tokens:
        resp = self.http.post(
            f"{API}/v2/oauth/token/",
            data={
                "client_key": self.client_key,
                "client_secret": self.client_secret,
                "code": code,
                "grant_type": "authorization_code",
                "redirect_uri": redirect_uri,
                "code_verifier": verifier,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        return _tokens(_check(resp))

    def refresh(self, refresh_token: str) -> Tokens:
        resp = self.http.post(
            f"{API}/v2/oauth/token/",
            data={
                "client_key": self.client_key,
                "client_secret": self.client_secret,
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        return _tokens(_check(resp))

    def revoke(self, access_token: str) -> None:
        self.http.post(
            f"{API}/v2/oauth/revoke/",
            data={"client_key": self.client_key, "client_secret": self.client_secret, "token": access_token},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )

    def user_info(self, access_token: str) -> dict:
        resp = self.http.get(
            f"{API}/v2/user/info/",
            params={"fields": "open_id,display_name,avatar_url"},
            headers={"Authorization": f"Bearer {access_token}"},
        )
        return (_check(resp).get("data") or {}).get("user") or {}

    # --- envio --------------------------------------------------------------------------------
    @staticmethod
    def chunk_plan(size: int) -> tuple[int, int]:
        """(chunk_size, total_chunk_count): até 64 MB vai inteiro (chunk_size = tamanho, 1 parte); acima,
        partes de 10 MB e o resto entra na última (Media Transfer Guide: total = piso(tamanho / chunk)).
        Antes, um vídeo de 10–20 MB virava "1 parte de 10 MB" e o TikTok recusava
        ("chunk size is invalid")."""
        if size <= max(SINGLE_MAX, MIN_CHUNK):
            return size, 1
        return CHUNK, max(2, math.floor(size / CHUNK))

    def _json_headers(self, access_token: str) -> dict:
        return {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json; charset=UTF-8"}

    def _init(
        self, access_token: str, path: str, video: Path, post_info: dict | None = None
    ) -> tuple[str, str]:
        size = video.stat().st_size
        chunk, total = self.chunk_plan(size)
        body: dict = {
            "source_info": {
                "source": "FILE_UPLOAD",
                "video_size": size,
                "chunk_size": chunk,
                "total_chunk_count": total,
            }
        }
        if post_info is not None:
            body["post_info"] = post_info
        resp = self.http.post(f"{API}{path}", json=body, headers=self._json_headers(access_token))
        data = _check(resp).get("data") or {}
        publish_id, upload_url = data.get("publish_id"), data.get("upload_url")
        if not publish_id or not upload_url:
            raise TikTokError("bad_response", "O TikTok não devolveu o endereço de envio.")
        self._upload(upload_url, video, chunk, total)
        return publish_id, upload_url

    def _upload(self, upload_url: str, video: Path, chunk: int, total: int) -> None:
        size = video.stat().st_size
        with video.open("rb") as fh:
            for i in range(total):
                start = i * chunk
                end = size - 1 if i == total - 1 else start + chunk - 1
                fh.seek(start)
                part = fh.read(end - start + 1)
                put = self.http.put(
                    upload_url,
                    content=part,
                    headers={
                        "Content-Type": "video/mp4",
                        "Content-Length": str(len(part)),
                        "Content-Range": f"bytes {start}-{end}/{size}",
                    },
                    timeout=httpx.Timeout(300, connect=15),
                )
                if put.status_code not in (200, 201, 206):
                    raise TikTokError(
                        f"upload_{put.status_code}", f"Falha ao enviar o vídeo (parte {i + 1}/{total})."
                    )

    def upload_draft(self, access_token: str, video: Path) -> str:
        """Envia o MP4 como rascunho para a caixa de entrada do TikTok. Devolve o ``publish_id``."""
        return self._init(access_token, "/v2/post/publish/inbox/video/init/", video)[0]

    def creator_info(self, access_token: str) -> dict:
        """Opções da conta para o post direto: privacidades aceitas, interações bloqueadas, duração máxima."""
        resp = self.http.post(
            f"{API}/v2/post/publish/creator_info/query/", json={}, headers=self._json_headers(access_token)
        )
        return _check(resp).get("data") or {}

    def direct_post(self, access_token: str, video: Path, post_info: dict) -> str:
        """Publica direto no perfil (legenda + privacidade + interações). Devolve o ``publish_id``."""
        return self._init(access_token, "/v2/post/publish/video/init/", video, post_info)[0]

    def status(self, access_token: str, publish_id: str) -> dict:
        resp = self.http.post(
            f"{API}/v2/post/publish/status/fetch/",
            json={"publish_id": publish_id},
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json; charset=UTF-8",
            },
        )
        return _check(resp).get("data") or {}
