"""Fase Y-1: conexão com o canal do YouTube e vídeo de teste não listado. O YouTube é simulado."""

from __future__ import annotations

import base64
import hashlib
import json
from collections.abc import Iterator
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.types import utcnow
from app.main import app
from app.models.animations import AnimationProject
from app.models.publishing import AppSetting
from app.providers.publishing import youtube as yt
from app.services.publishing import youtube_account

BASE = "/api/v1/publishing/youtube"


class FakeYouTube:
    def __init__(self) -> None:
        self.scope = yt.SCOPE
        self.refresh_error: yt.YouTubeError | None = None
        self.refreshed = 0
        self.uploads: list[dict] = []
        self.status: dict | None = {"privacyStatus": "unlisted", "uploadStatus": "processed"}

    def exchange_code(self, code, redirect_uri, verifier):  # noqa: ANN001, ANN201
        return yt.Tokens("acesso", "renova", 3600, self.scope)

    def refresh(self, refresh_token):  # noqa: ANN001, ANN201
        if self.refresh_error:
            raise self.refresh_error
        self.refreshed += 1
        return yt.Tokens("acesso-2", "", 3600, self.scope)

    def channel(self, token):  # noqa: ANN001, ANN201
        return {"id": "UC1", "title": "Novelas", "handle": "@novelas", "avatar_url": None}

    def revoke(self, token):  # noqa: ANN001, ANN201
        return None

    def upload(self, token, video, **kw):  # noqa: ANN001, ANN003, ANN201
        self.uploads.append({"token": token, "size": video.stat().st_size, **kw})
        return "vid123"

    def video_status(self, token, video_id):  # noqa: ANN001, ANN201
        return self.status


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeYouTube:
    item = FakeYouTube()
    monkeypatch.setattr(youtube_account, "client_factory", lambda: item)
    monkeypatch.setattr(get_settings(), "youtube_client_id", "cliente")
    monkeypatch.setattr(get_settings(), "youtube_client_secret", SecretStr("segredo"))
    return item


@pytest.fixture(autouse=True)
def _clean() -> Iterator[None]:
    yield
    with SessionLocal() as db:
        row = db.get(AppSetting, youtube_account.KEY)
        if row:
            db.delete(row)
            db.commit()


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


@pytest.fixture
def animation() -> Iterator[str]:
    folder = get_settings().storage_path
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "yt-teste.mp4").write_bytes(b"video")
    with SessionLocal() as db:
        item = AnimationProject(
            title="A Barraca",
            input_type="topic",
            objective="entreter",
            visual_style="frutas_reais",
            target_duration_seconds=30,
            video_storage_key="yt-teste.mp4",
        )
        db.add(item)
        db.commit()
        key = item.id
    yield key
    with SessionLocal() as db:
        db.delete(db.get(AnimationProject, key))
        db.commit()


def _connect(client: TestClient) -> httpx.Response:
    url = client.post(f"{BASE}/connect").json()["url"]
    state = parse_qs(urlparse(url).query)["state"][0]
    return client.get(f"{BASE}/callback", params={"code": "abc", "state": state})


def test_url_de_login_com_pkce_e_acesso_continuo():
    verifier, challenge = yt.new_pkce()
    expected = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    assert challenge == expected
    query = parse_qs(urlparse(yt.authorize_url("cid", "http://127.0.0.1:8000/x", "st", challenge)).query)
    assert query["access_type"] == ["offline"]
    assert query["code_challenge_method"] == ["S256"]
    assert query["scope"] == [yt.SCOPE]


def test_sem_chaves_explica_o_que_falta(client):
    res = client.post(f"{BASE}/connect")
    assert res.status_code == 409
    assert client.get(BASE).json()["configured"] is False


def test_login_conecta_sem_mostrar_tokens(client, fake):
    assert "Novelas" in _connect(client).text
    res = client.get(BASE)
    assert res.json()["connected"] is True
    assert res.json()["channel"]["handle"] == "@novelas"
    assert "renova" not in res.text and "acesso" not in res.text
    assert client.post(f"{BASE}/disconnect").json()["connected"] is False


def test_login_recusa_estado_invalido_e_permissao_desmarcada(client, fake):
    assert client.get(f"{BASE}/callback", params={"code": "abc", "state": "x"}).status_code == 400
    fake.scope = "openid"
    assert _connect(client).status_code == 400
    assert client.get(BASE).json()["connected"] is False


def test_envia_teste_nao_listado_com_aviso_de_ia(client, fake, animation):
    _connect(client)
    res = client.post(f"{BASE}/test", json={"animation_id": animation})
    assert res.status_code == 200, res.text
    assert res.json()["test"]["url"].endswith("/shorts/vid123")
    sent = fake.uploads[0]
    assert (sent["privacy"], sent["ai_generated"], sent["title"]) == ("unlisted", True, "A Barraca")
    test = client.post(f"{BASE}/test/check").json()["test"]
    assert (test["privacy"], test["upload_status"], test["problem"]) == ("unlisted", "processed", None)


def test_avisa_se_o_youtube_prender_como_privado(client, fake, animation):
    _connect(client)
    client.post(f"{BASE}/test", json={"animation_id": animation})
    fake.status = {"privacyStatus": "private", "uploadStatus": "processed"}
    assert "privado" in client.post(f"{BASE}/test/check").json()["test"]["problem"]
    fake.status = None
    assert client.post(f"{BASE}/test/check").json()["test"]["upload_status"] == "deleted"


def test_teste_sem_canal_nao_envia(client, fake, animation):
    assert client.post(f"{BASE}/test", json={"animation_id": animation}).status_code == 502
    assert fake.uploads == []


def test_token_vencido_renova_e_mantem_o_acesso(client, fake):
    _connect(client)
    with SessionLocal() as db:
        data = youtube_account._load(db)
        youtube_account._save(db, {**data, "expires_at": (utcnow() - timedelta(hours=1)).isoformat()})
        assert youtube_account.access_token(db) == "acesso-2"
        data = youtube_account._load(db)
        assert data["refresh_token"] == "renova"
        youtube_account._save(db, {**data, "expires_at": utcnow().isoformat()})
        fake.refresh_error = yt.YouTubeError("invalid_grant", "expirou")
        with pytest.raises(yt.YouTubeError):
            youtube_account.access_token(db)
    assert "Conecte o canal de novo" in client.get(BASE).json()["last_error"]


def _http(handler) -> yt.YouTubeClient:  # noqa: ANN001
    return yt.YouTubeClient("id", "segredo", httpx.Client(transport=httpx.MockTransport(handler)))


def test_envio_em_partes_continua_de_onde_parou(tmp_path, monkeypatch):
    monkeypatch.setattr(yt, "CHUNK", 4)
    monkeypatch.setattr(yt.time, "sleep", lambda _s: None)
    video = tmp_path / "v.mp4"
    video.write_bytes(b"0123456789")
    received = bytearray()
    ranges: list[str] = []
    meta: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            meta.update(json.loads(request.content))
            return httpx.Response(200, headers={"Location": "https://upload.test/s"})
        span = request.headers["Content-Range"]
        ranges.append(span)
        if len(ranges) == 2:  # a 2ª parte cai depois de o YouTube guardar só metade dela
            received.extend(request.content[:2])
            return httpx.Response(503)
        received.extend(request.content)
        if len(received) == 10:
            return httpx.Response(200, json={"id": "ok"})
        return httpx.Response(308, headers={"Range": f"bytes=0-{len(received) - 1}"})

    video_id = _http(handler).upload(
        "t", video, title="Um <b>título</b>", privacy="unlisted", ai_generated=True
    )
    assert video_id == "ok"
    assert bytes(received) == b"0123456789"
    assert ranges == ["bytes 0-3/10", "bytes 4-7/10", "bytes */10", "bytes 6-9/10"]
    assert meta["snippet"]["title"] == "Um btítulo/b"
    status = meta["status"]
    assert (status["privacyStatus"], status["containsSyntheticMedia"]) == ("unlisted", True)
    assert status["selfDeclaredMadeForKids"] is False


def test_envio_desiste_se_o_youtube_nao_volta(tmp_path, monkeypatch):
    monkeypatch.setattr(yt.time, "sleep", lambda _s: None)
    video = tmp_path / "v.mp4"
    video.write_bytes(b"0123")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(200, headers={"Location": "https://upload.test/s"})
        return httpx.Response(503)

    with pytest.raises(yt.YouTubeError, match="caiu no meio"):
        _http(handler).upload("t", video, title="x")


def test_erro_do_youtube_vira_mensagem_clara():
    body = {"error": {"code": 403, "message": "quota", "errors": [{"reason": "quotaExceeded"}]}}
    with pytest.raises(yt.YouTubeError, match="cota gratuita"):
        _http(lambda _r: httpx.Response(403, json=body)).channel("t")
    with pytest.raises(yt.YouTubeError, match="ainda não tem um canal"):
        _http(lambda _r: httpx.Response(200, json={"items": []})).channel("t")
