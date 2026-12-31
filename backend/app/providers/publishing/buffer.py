"""Cliente da API oficial do Buffer (GraphQL + envio de arquivos), só o necessário para publicar vídeos.

* ``https://api.buffer.com``: contas, canais e posts (criar, consultar, apagar).
* ``https://uploads.buffer.com``: o arquivo do vídeo (protocolo tus). Até 100 MB vai num pedido só; acima
  disso, em partes.

Documentação: developers.buffer.com (hosting-media, posts-and-scheduling, error-handling, api-limits).
"""

from __future__ import annotations

import base64
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urljoin, urlparse

import httpx

API = "https://api.buffer.com"
UPLOADS = "https://uploads.buffer.com/uploads"
SINGLE_MAX = 95 * 1024 * 1024  # o limite por pedido é 100 MB
CHUNK = 48 * 1024 * 1024
MAX_BYTES = 1024 * 1024 * 1024  # 1 GB por vídeo
READ_BLOCK = 1024 * 1024
TIMEOUT = httpx.Timeout(90, connect=15)
UPLOAD_TIMEOUT = httpx.Timeout(300, connect=15)

Q_ORGS = "query { account { organizations { id name limits { scheduledPosts } } } }"
Q_CHANNELS = """query($input: ChannelsInput!) { channels(input: $input) {
  id name displayName service isDisconnected isLocked isQueuePaused } }"""
Q_POST = """query($input: PostInput!) { post(input: $input) {
  id status dueAt sentAt externalLink error { message } } }"""
Q_RECENT = """query($input: PostsInput!, $first: Int) { posts(input: $input, first: $first) {
  edges { node { id text status dueAt } } } }"""
M_CREATE = """mutation($input: CreatePostInput!) { createPost(input: $input) { __typename
  ... on PostActionSuccess { post { id status dueAt } }
  ... on MutationError { message } } }"""
M_DELETE = """mutation($input: DeletePostInput!) { deletePost(input: $input) { __typename
  ... on DeletePostSuccess { id }
  ... on MutationError { message } } }"""


class BufferError(Exception):
    """``code``: auth, scope, rate_limit, limit, invalid, not_found, network ou server.

    ``ambiguous``: não dá para saber se o pedido foi aceito (caiu a conexão depois de enviar)."""

    def __init__(
        self, code: str, message: str, *, retry_after: int | None = None, ambiguous: bool = False
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retry_after = retry_after
        self.ambiguous = ambiguous


@dataclass(slots=True)
class BufferPost:
    id: str
    status: str  # draft | needs_approval | scheduled | sending | sent | error
    due_at: datetime | None = None
    sent_at: datetime | None = None
    link: str | None = None
    error: str | None = None


def iso(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def _date(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None


def _post(data: dict) -> BufferPost:
    return BufferPost(
        id=data["id"],
        status=data.get("status") or "scheduled",
        due_at=_date(data.get("dueAt")),
        sent_at=_date(data.get("sentAt")),
        link=data.get("externalLink"),
        error=(data.get("error") or {}).get("message"),
    )


def _same_text(a: str, b: str) -> bool:
    return " ".join((a or "").split()) == " ".join((b or "").split())


def _retry_after(res: httpx.Response) -> int | None:
    value = res.headers.get("Retry-After", "")
    return int(value) if value.isdigit() else None


class BufferClient:
    def __init__(self, api_key: str, http: httpx.Client | None = None) -> None:
        self._key = api_key
        self._http = http or httpx.Client(timeout=TIMEOUT)

    @property
    def _auth(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._key}"}

    # ----------------------------------------------------------------- GraphQL
    def _query(self, query: str, variables: dict | None = None) -> dict:
        try:
            res = self._http.post(
                API, headers=self._auth, json={"query": query, "variables": variables or {}}, timeout=TIMEOUT
            )
        except (httpx.ConnectError, httpx.ConnectTimeout) as exc:  # nem chegou a sair
            raise BufferError("network", "Sem conexão com o Buffer.") from exc
        except httpx.HTTPError as exc:
            raise BufferError("network", "A conexão com o Buffer caiu.", ambiguous=True) from exc
        if res.status_code == 429:
            raise BufferError(
                "rate_limit", "O Buffer pediu para esperar (muitos pedidos).", retry_after=_retry_after(res)
            )
        if res.status_code == 401:
            raise BufferError("auth", "O Buffer não aceitou a chave.")
        if res.status_code >= 500:
            raise BufferError("server", f"O Buffer está instável (HTTP {res.status_code}).", ambiguous=True)
        try:
            body = res.json()
        except ValueError as exc:
            raise BufferError("server", "Resposta inesperada do Buffer.", ambiguous=True) from exc
        if body.get("errors"):
            raise self._graphql_error(body["errors"][0])
        if res.status_code >= 400 or not isinstance(body.get("data"), dict):
            raise BufferError("server", f"Resposta inesperada do Buffer (HTTP {res.status_code}).")
        return body["data"]

    @staticmethod
    def _graphql_error(err: dict) -> BufferError:
        ext = err.get("extensions") or {}
        code = str(ext.get("code") or "").upper()
        message = str(err.get("message") or "erro sem descrição")[:300]
        if code in ("UNAUTHORIZED", "UNAUTHENTICATED"):
            return BufferError("auth", "O Buffer não aceitou a chave.")
        if code in ("FORBIDDEN", "INSUFFICIENT_SCOPE"):
            return BufferError("scope", f"A chave do Buffer não tem a permissão necessária: {message}")
        if code == "NOT_FOUND":
            return BufferError("not_found", message)
        if code == "RATE_LIMIT_EXCEEDED":
            wait = ext.get("retryAfterSeconds")
            return BufferError(
                "rate_limit",
                "O Buffer pediu para esperar (muitos pedidos).",
                retry_after=int(wait) if isinstance(wait, int | float) else None,
            )
        if code in ("BAD_USER_INPUT", "GRAPHQL_VALIDATION_FAILED"):
            return BufferError("invalid", message)
        return BufferError("server", f"Erro do Buffer: {message}", ambiguous=True)

    def organizations(self) -> list[dict]:
        account = self._query(Q_ORGS).get("account") or {}
        return [
            {
                "id": o["id"],
                "name": o.get("name") or "",
                "limit": int((o.get("limits") or {}).get("scheduledPosts") or 0),
            }
            for o in account.get("organizations") or []
        ]

    def channels(self, organization_id: str) -> list[dict]:
        data = self._query(Q_CHANNELS, {"input": {"organizationId": organization_id}})
        return [
            {
                "id": c["id"],
                "name": c.get("name") or "",
                "display_name": c.get("displayName") or c.get("name") or "",
                "service": c.get("service"),
                "disconnected": bool(c.get("isDisconnected")),
                "locked": bool(c.get("isLocked")),
                "paused": bool(c.get("isQueuePaused")),
            }
            for c in data.get("channels") or []
        ]

    def create_post(
        self,
        channel_id: str,
        text: str,
        asset_id: str,
        *,
        due_at: datetime | None,
        cover_ms: int = 1000,
        ai_generated: bool = False,
        brand_content: bool = False,
        brand_organic: bool = False,
    ) -> BufferPost:
        """``due_at`` vazio = publicar agora. Sempre ``automatic`` (nunca o lembrete no celular)."""
        value: dict = {
            "channelId": channel_id,
            "text": text,
            "schedulingType": "automatic",
            "mode": "customScheduled" if due_at else "shareNow",
            "assets": [{"video": {"id": asset_id, "metadata": {"thumbnailOffset": cover_ms}}}],
            "metadata": {
                "tiktok": {
                    "isAiGenerated": ai_generated,
                    "isBrandedContent": brand_content,
                    "isBrandOrganic": brand_organic,
                }
            },
        }
        if due_at:
            value["dueAt"] = iso(due_at)
        result = self._query(M_CREATE, {"input": value}).get("createPost") or {}
        if result.get("post"):
            return _post(result["post"])
        kind = result.get("__typename")
        message = str(result.get("message") or "motivo não informado")[:300]
        if kind == "LimitReachedError":
            raise BufferError("limit", message)
        if kind == "UnauthorizedError":
            raise BufferError("scope", f"O Buffer não autorizou o post: {message}")
        if kind in ("UnexpectedError", "RestProxyError", None):
            raise BufferError("server", f"Erro do Buffer: {message}", ambiguous=True)
        raise BufferError("invalid", message)

    def find_post(self, organization_id: str, channel_id: str, text: str, since: datetime) -> str | None:
        """Id de um post criado há pouco com este texto (depois de uma queda, evita criar em dobro)."""
        value = {
            "organizationId": organization_id,
            "filter": {"channelIds": [channel_id], "createdAt": {"start": iso(since)}},
            "sort": [{"field": "createdAt", "direction": "desc"}],
        }
        data = self._query(Q_RECENT, {"input": value, "first": 50})
        for edge in (data.get("posts") or {}).get("edges") or []:
            node = edge.get("node") or {}
            if _same_text(node.get("text") or "", text):
                return node["id"]
        return None

    def get_post(self, post_id: str) -> BufferPost | None:
        try:
            data = self._query(Q_POST, {"input": {"id": post_id}}).get("post")
        except BufferError as exc:
            if exc.code == "not_found":
                return None
            raise
        return _post(data) if data else None

    def delete_post(self, post_id: str) -> None:
        try:
            result = self._query(M_DELETE, {"input": {"id": post_id}}).get("deletePost") or {}
        except BufferError as exc:
            if exc.code == "not_found":
                return
            raise
        if result.get("__typename") != "DeletePostSuccess":
            raise BufferError("invalid", str(result.get("message") or "O Buffer não apagou o post.")[:300])

    # ----------------------------------------------------------------- arquivo
    def upload(self, organization_id: str, video: Path, filename: str) -> str:
        """Envia o vídeo e devolve o id do arquivo no Buffer."""
        size = video.stat().st_size
        if size > MAX_BYTES:
            raise BufferError("invalid", "O vídeo passa de 1 GB, o máximo do Buffer.")
        meta = ",".join(
            f"{k} {base64.b64encode(v.encode()).decode()}"
            for k, v in (("filename", filename), ("organizationId", organization_id))
        )
        headers = {
            **self._auth,
            "Tus-Resumable": "1.0.0",
            "Upload-Length": str(size),
            "Upload-Metadata": meta,
        }
        if size <= SINGLE_MAX:
            res = self._send(
                "POST",
                UPLOADS,
                {**headers, "Content-Type": "application/offset+octet-stream", "Content-Length": str(size)},
                _blocks(video, 0, size),
            )
        else:
            res = self._upload_parts(video, size, headers)
        try:
            data = res.json()
        except ValueError as exc:
            raise BufferError("server", "O Buffer não confirmou o arquivo.") from exc
        if not data.get("id") or data.get("status", "ready") != "ready":
            raise BufferError("server", "O Buffer não terminou de receber o vídeo.")
        return data["id"]

    def _upload_parts(self, video: Path, size: int, headers: dict[str, str]) -> httpx.Response:
        created = self._send("POST", UPLOADS, {**headers, "Content-Length": "0"}, None)
        target = urljoin(UPLOADS, created.headers.get("Location", ""))
        # a chave só vai para o endereço de envio do próprio Buffer
        if urlparse(target).scheme != "https" or urlparse(target).hostname != urlparse(UPLOADS).hostname:
            raise BufferError("server", "O Buffer devolveu um endereço de envio inesperado.")
        offset = 0
        while True:
            part = min(CHUNK, size - offset)
            res = self._send(
                "PATCH",
                target,
                {
                    **self._auth,
                    "Tus-Resumable": "1.0.0",
                    "Upload-Offset": str(offset),
                    "Content-Type": "application/offset+octet-stream",
                    "Content-Length": str(part),
                },
                _blocks(video, offset, part),
            )
            offset += part
            if offset >= size:
                return res

    def _send(
        self, method: str, url: str, headers: dict[str, str], content: Iterator[bytes] | None
    ) -> httpx.Response:
        try:
            res = self._http.request(method, url, headers=headers, content=content, timeout=UPLOAD_TIMEOUT)
        except httpx.HTTPError as exc:
            raise BufferError("network", "A conexão caiu durante o envio do vídeo ao Buffer.") from exc
        if res.status_code < 300:
            return res
        if res.status_code == 401:
            raise BufferError("auth", "O Buffer não aceitou a chave.")
        if res.status_code == 403:
            raise BufferError(
                "scope", "A chave do Buffer não tem permissão para enviar arquivos (assets:write)."
            )
        if res.status_code == 429:
            raise BufferError(
                "rate_limit", "O Buffer pediu para esperar (muitos envios).", retry_after=_retry_after(res)
            )
        if res.status_code in (400, 413, 415, 422):
            raise BufferError("invalid", f"O Buffer recusou o arquivo do vídeo (HTTP {res.status_code}).")
        raise BufferError("server", f"O envio ao Buffer falhou (HTTP {res.status_code}).")


def _blocks(path: Path, start: int, length: int) -> Iterator[bytes]:
    with path.open("rb") as f:
        f.seek(start)
        left = length
        while left > 0:
            block = f.read(min(READ_BLOCK, left))
            if not block:
                return
            left -= len(block)
            yield block
