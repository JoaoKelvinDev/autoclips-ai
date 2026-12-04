"""Fase P-2: conta do TikTok (login PKCE), envio do rascunho na hora, novas tentativas e status.

O TikTok é simulado: nenhum teste acessa a internet.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.main import app
from app.models.clips import Clip
from app.models.projects import MediaAsset, ProcessingJob, Project
from app.models.publishing import AppSetting, ScheduledPost
from app.models.transcripts import Transcript
from app.providers.publishing import tiktok as tk
from app.services.publishing import service, tiktok_account
from app.services.publishing.scheduler import PublishScheduler


class FakeTikTok:
    def __init__(self) -> None:
        self.uploads: list[str] = []
        self.fail_uploads = 0
        self.refreshed = 0
        self.status_value = "SEND_TO_USER_INBOX"
        self.exchanged: list[tuple[str, str]] = []

    def exchange_code(self, code, redirect_uri, verifier):  # noqa: ANN001, ANN201
        self.exchanged.append((code, verifier))
        return tk.Tokens("acesso-1", "refresh-1", 86400, 31536000, "open-1", "user.info.basic,video.upload")

    def refresh(self, refresh_token):  # noqa: ANN001, ANN201
        self.refreshed += 1
        return tk.Tokens("acesso-2", "refresh-2", 86400, 31536000, "open-1", "user.info.basic,video.upload")

    def user_info(self, token):  # noqa: ANN001, ANN201
        return {"display_name": "Zé dos Cortes"}

    def revoke(self, token):  # noqa: ANN001, ANN201
        return None

    def upload_draft(self, token, video):  # noqa: ANN001, ANN201
        if self.fail_uploads:
            self.fail_uploads -= 1
            raise tk.TikTokError("rate_limit_exceeded", "muitos pedidos")
        assert video.exists()
        self.uploads.append(token)
        return f"pub-{len(self.uploads)}"

    def status(self, token, publish_id):  # noqa: ANN001, ANN201
        return {"status": self.status_value}


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeTikTok:
    f = FakeTikTok()
    monkeypatch.setattr(tiktok_account, "client_factory", lambda: f)
    s = get_settings()
    monkeypatch.setattr(s, "tiktok_client_key", "chave-teste")
    monkeypatch.setattr(s, "tiktok_client_secret", type(s.tiktok_client_secret)("segredo-teste"))
    return f


@pytest.fixture(autouse=True)
def _clean() -> Iterator[None]:
    with SessionLocal() as db:
        for model in (ScheduledPost, AppSetting, Clip, Transcript, MediaAsset, ProcessingJob, Project):
            db.execute(delete(model))
        db.commit()
    yield


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


def _clip() -> str:
    with SessionLocal() as db:
        p = Project(title="Live", source_type="upload", status="clips_ready", rights_confirmed=True)
        db.add(p)
        db.flush()
        c = Clip(
            project_id=p.id,
            rank=1,
            start_seconds=0,
            end_seconds=40,
            duration_seconds=40,
            score=0.9,
            selection_reason="bom",
            suggested_title="Golaço no último minuto",
            transcript_text="...",
            words_json=[],
            intent="balanced",
            provider="heuristic",
            render_status="rendered",
        )
        db.add(c)
        db.flush()
        key = f"projects/{p.id}/clips/{c.id}.mp4"
        path = get_settings().storage_path / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"\x00" * 2048)
        asset = MediaAsset(
            project_id=p.id,
            asset_type="clip",
            storage_key=key,
            mime_type="video/mp4",
            size_bytes=2048,
            metadata_json={"clip_id": c.id},
        )
        db.add(asset)
        db.flush()
        c.video_asset_id = asset.id
        db.commit()
        return c.id


def _connect(client: TestClient, fake: FakeTikTok) -> None:
    url = client.post("/api/v1/publishing/tiktok/connect").json()["url"]
    state = parse_qs(urlparse(url).query)["state"][0]
    res = client.get(f"/api/v1/publishing/tiktok/callback/?code=abc&state={state}")
    assert res.status_code == 200 and "TikTok conectado" in res.text


def _due(post_id: str) -> None:
    with SessionLocal() as db:
        db.get(ScheduledPost, post_id).scheduled_at = datetime.now(UTC) - timedelta(minutes=1)
        db.commit()


def test_pkce_em_hexadecimal_e_url_de_login():
    verifier, challenge = tk.new_pkce()
    assert 43 <= len(verifier) <= 128 and challenge == hashlib.sha256(verifier.encode()).hexdigest()
    url = tk.authorize_url("k", "http://127.0.0.1:8000/cb/", "st", challenge)
    q = parse_qs(urlparse(url).query)
    assert q["scope"] == ["user.info.basic,video.upload"] and q["code_challenge_method"] == ["S256"]


def test_partes_do_envio():
    assert tk.TikTokClient.chunk_plan(3_000_000) == (3_000_000, 1)
    # cortes reais de 17–20 MB: inteiros, numa parte só (antes saía (10 MB, 1) e o TikTok recusava)
    assert tk.TikTokClient.chunk_plan(17_139_024) == (17_139_024, 1)
    assert tk.TikTokClient.chunk_plan(64 * 1024 * 1024) == (64 * 1024 * 1024, 1)
    assert tk.TikTokClient.chunk_plan(95 * 1024 * 1024) == (tk.CHUNK, 9)  # o resto vai na última parte


def test_upload_em_partes_com_content_range(tmp_path, monkeypatch):
    monkeypatch.setattr(tk, "SINGLE_MAX", 15 * 1024 * 1024)  # força o envio em partes sem criar 64 MB
    video = tmp_path / "v.mp4"
    video.write_bytes(b"x" * (21 * 1024 * 1024))
    puts: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/inbox/video/init/"):
            body = request.read().decode()
            assert '"total_chunk_count":2' in body.replace(" ", "")
            return httpx.Response(
                200,
                json={
                    "data": {"publish_id": "p1", "upload_url": "https://up.test/x"},
                    "error": {"code": "ok"},
                },
            )
        puts.append(request.headers["Content-Range"])
        return httpx.Response(206 if len(puts) == 1 else 201)

    c = tk.TikTokClient("k", "s", httpx.Client(transport=httpx.MockTransport(handler)))
    assert c.upload_draft("tok", video) == "p1"
    size = 21 * 1024 * 1024
    assert puts == [f"bytes 0-{tk.CHUNK - 1}/{size}", f"bytes {tk.CHUNK}-{size - 1}/{size}"]


def test_sem_chaves_nao_conecta(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "tiktok_client_key", "")
    res = client.post("/api/v1/publishing/tiktok/connect")
    assert res.status_code == 409 and ".env" in res.json()["error"]["message"]


def test_login_conecta_e_estado_invalido_recusa(client, fake):
    assert client.get("/api/v1/publishing/tiktok").json()["connected"] is False
    bad = client.get("/api/v1/publishing/tiktok/callback/?code=abc&state=forjado")
    assert bad.status_code == 400
    _connect(client, fake)
    conta = client.get("/api/v1/publishing/tiktok").json()
    assert conta["connected"] and conta["display_name"] == "Zé dos Cortes" and conta["missing_scopes"] == []
    assert fake.exchanged[0][0] == "abc" and len(fake.exchanged[0][1]) >= 43  # verifier enviado
    assert client.get("/api/v1/publishing/posts").json()["connected"] is True
    assert client.post("/api/v1/publishing/tiktok/disconnect").json()["connected"] is False


def test_na_hora_envia_rascunho_e_acompanha_status(client, fake):
    _connect(client, fake)
    post = client.post("/api/v1/publishing/posts", json={"clip_id": _clip()}).json()
    _due(post["id"])
    assert PublishScheduler().tick() == 1
    enviado = client.get("/api/v1/publishing/posts").json()["items"][0]
    assert (
        enviado["status"] == "sent"
        and enviado["status_label"] == "Rascunho no TikTok"
        and enviado["mode"] == "draft"
    )
    fake.status_value = "PUBLISH_COMPLETE"
    with SessionLocal() as db:
        assert service.poll_sent(db) == 1
    tudo = client.get("/api/v1/publishing/posts?include_done=true").json()["items"][0]
    assert tudo["status"] == "published"


def test_token_vencido_e_renovado(client, fake):
    _connect(client, fake)
    with SessionLocal() as db:
        row = db.get(AppSetting, tiktok_account.KEY)
        row.value_json = {
            **row.value_json,
            "expires_at": (datetime.now(UTC) - timedelta(minutes=1)).isoformat(),
        }
        db.commit()
        assert tiktok_account.access_token(db) == "acesso-2"
    assert fake.refreshed == 1


def test_falha_tenta_de_novo_e_depois_vira_hora_de_postar(client, fake):
    _connect(client, fake)
    post = client.post("/api/v1/publishing/posts", json={"clip_id": _clip()}).json()
    fake.fail_uploads = 5
    for _ in range(3):
        _due(post["id"])
        PublishScheduler().tick()
    item = client.get("/api/v1/publishing/posts").json()["items"][0]
    assert (
        item["status"] == "due" and item["attempts"] == 3 and "rate_limit" not in (item["last_error"] or "x")
    )
    assert "muitos pedidos" in item["last_error"]
    # “Enviar agora” manda de novo
    fake.fail_uploads = 0
    again = client.post(f"/api/v1/publishing/posts/{post['id']}/send").json()
    assert again["status"] == "scheduled" and again["attempts"] == 0
    PublishScheduler().tick()
    assert client.get("/api/v1/publishing/posts").json()["items"][0]["status"] == "sent"


def test_enviar_agora_exige_conta(client, fake):
    post = client.post("/api/v1/publishing/posts", json={"clip_id": _clip()}).json()
    res = client.post(f"/api/v1/publishing/posts/{post['id']}/send")
    assert res.status_code == 409
