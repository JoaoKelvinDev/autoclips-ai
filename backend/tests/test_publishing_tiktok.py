"""Fases P-2/P-2B: conta do TikTok (login PKCE), rascunho ou post direto na hora, novas tentativas e status.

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
        self.scope = (
            "user.info.basic,video.upload"  # conta só com rascunho; os testes P-2B somam video.publish
        )
        self.direct: list[dict] = []
        self.creator = {
            "creator_username": "zedoscortes",
            "creator_nickname": "Zé dos Cortes",
            "privacy_level_options": ["PUBLIC_TO_EVERYONE", "MUTUAL_FOLLOW_FRIENDS", "SELF_ONLY"],
            "comment_disabled": False,
            "duet_disabled": False,
            "stitch_disabled": True,
            "max_video_post_duration_sec": 600,
        }
        self.status_extra: dict = {}

    def exchange_code(self, code, redirect_uri, verifier):  # noqa: ANN001, ANN201
        self.exchanged.append((code, verifier))
        return tk.Tokens("acesso-1", "refresh-1", 86400, 31536000, "open-1", self.scope)

    def refresh(self, refresh_token):  # noqa: ANN001, ANN201
        self.refreshed += 1
        return tk.Tokens("acesso-2", "refresh-2", 86400, 31536000, "open-1", self.scope)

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

    def creator_info(self, token):  # noqa: ANN001, ANN201
        return dict(self.creator)

    def direct_post(self, token, video, post_info):  # noqa: ANN001, ANN201
        assert video.exists()
        self.direct.append(post_info)
        return f"direct-{len(self.direct)}"

    def status(self, token, publish_id):  # noqa: ANN001, ANN201
        return {"status": self.status_value, **self.status_extra}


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
    assert conta["connected"] and conta["display_name"] == "Zé dos Cortes"
    assert conta["missing_scopes"] == ["video.publish"] and conta["mode"] == "draft"  # falta o Direct Post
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
        acc = tiktok_account.default_id(db)
        data = tiktok_account._load(db)
        tiktok_account._save(
            db, acc, {**data, "expires_at": (datetime.now(UTC) - timedelta(minutes=1)).isoformat()}
        )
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


# --------------------------------------------------------------------------- P-2B: post direto
def test_login_pede_o_escopo_de_post_direto(client, fake, monkeypatch):
    url = client.post("/api/v1/publishing/tiktok/connect").json()["url"]
    assert parse_qs(urlparse(url).query)["scope"] == ["user.info.basic,video.upload,video.publish"]
    monkeypatch.setattr(get_settings(), "tiktok_direct_post", False)
    url = client.post("/api/v1/publishing/tiktok/connect").json()["url"]
    assert parse_qs(urlparse(url).query)["scope"] == ["user.info.basic,video.upload"]


def test_post_direto_sem_auditoria_sai_privado_com_legenda(client, fake):
    fake.scope = "user.info.basic,video.upload,video.publish"
    _connect(client, fake)
    conta = client.get("/api/v1/publishing/tiktok").json()
    assert conta["mode"] == "direct" and conta["missing_scopes"] == [] and conta["audited"] is False
    criador = client.get("/api/v1/publishing/tiktok/creator").json()
    assert criador["username"] == "zedoscortes" and criador["stitch_disabled"] is True
    post = client.post(
        "/api/v1/publishing/posts",
        json={"clip_id": _clip(), "caption": "Que golaço!", "hashtags": ["#futebol"]},
    ).json()
    # mesmo pedindo "Todo mundo", sem auditoria vai como "Só eu"; costura bloqueada pela conta
    client.patch(
        f"/api/v1/publishing/posts/{post['id']}",
        json={
            "delivery": "direct",  # pedido explícito: no automático, sem auditoria, iria para a caixa de entrada
            "options": {"privacy_level": "PUBLIC_TO_EVERYONE", "allow_stitch": True},
        },
    )
    _due(post["id"])
    assert PublishScheduler().tick() == 1
    assert fake.uploads == [] and len(fake.direct) == 1
    info = fake.direct[0]
    assert info["title"] == "Que golaço! #futebol" and info["privacy_level"] == "SELF_ONLY"
    assert (
        info["disable_comment"] is False and info["disable_stitch"] is True and info["disable_duet"] is True
    )
    item = client.get("/api/v1/publishing/posts").json()["items"][0]
    assert (
        item["status"] == "sent"
        and item["mode"] == "direct"
        and item["status_label"] == "Publicando no TikTok"
    )
    fake.status_value = "PUBLISH_COMPLETE"
    with SessionLocal() as db:
        assert service.poll_sent(db) == 1
    feito = client.get("/api/v1/publishing/posts?include_done=true").json()["items"][0]
    assert feito["status"] == "published" and feito["status_label"] == "Postado (só eu)"


def test_conta_publica_sem_auditoria_cai_para_rascunho_com_aviso(client, fake):
    fake.scope = "user.info.basic,video.upload,video.publish"
    _connect(client, fake)

    def recusa(token, video, post_info):  # noqa: ANN001, ANN202
        raise tk.TikTokError(
            "unaudited_client_can_only_post_to_private_accounts",
            "Please review our integration guidelines at "
            "https://developers.tiktok.com/doc/content-sharing-guidelines/",
        )

    fake.direct_post = recusa
    post = client.post("/api/v1/publishing/posts", json={"clip_id": _clip()}).json()
    client.patch(f"/api/v1/publishing/posts/{post['id']}", json={"delivery": "direct"})
    _due(post["id"])
    assert PublishScheduler().tick() == 1
    assert len(fake.uploads) == 1  # o vídeo não se perde: foi para os rascunhos
    item = client.get("/api/v1/publishing/posts").json()["items"][0]
    assert item["status"] == "sent" and item["mode"] == "draft"
    assert "Conta privada" in item["last_error"]


def test_post_direto_auditado_publico_guarda_link(client, fake, monkeypatch):
    monkeypatch.setattr(get_settings(), "tiktok_app_audited", True)
    fake.scope = "user.info.basic,video.upload,video.publish"
    _connect(client, fake)
    post = client.post("/api/v1/publishing/posts", json={"clip_id": _clip()}).json()
    client.patch(
        f"/api/v1/publishing/posts/{post['id']}", json={"options": {"privacy_level": "PUBLIC_TO_EVERYONE"}}
    )
    _due(post["id"])
    PublishScheduler().tick()
    assert fake.direct[0]["privacy_level"] == "PUBLIC_TO_EVERYONE"
    fake.status_value = "PUBLISH_COMPLETE"
    fake.status_extra = {"publicaly_available_post_id": [7311]}
    with SessionLocal() as db:
        service.poll_sent(db)
    feito = client.get("/api/v1/publishing/posts?include_done=true").json()["items"][0]
    assert (
        feito["status_label"] == "Postado"
        and feito["post_url"] == "https://www.tiktok.com/@zedoscortes/video/7311"
    )


def test_privacidade_que_a_conta_nao_aceita_vira_hora_de_postar(client, fake, monkeypatch):
    monkeypatch.setattr(get_settings(), "tiktok_app_audited", True)
    fake.scope = "user.info.basic,video.upload,video.publish"
    fake.creator["privacy_level_options"] = ["SELF_ONLY"]
    _connect(client, fake)
    post = client.post("/api/v1/publishing/posts", json={"clip_id": _clip()}).json()
    client.patch(
        f"/api/v1/publishing/posts/{post['id']}", json={"options": {"privacy_level": "PUBLIC_TO_EVERYONE"}}
    )
    _due(post["id"])
    PublishScheduler().tick()
    item = client.get("/api/v1/publishing/posts").json()["items"][0]
    assert item["status"] == "due" and "Todo mundo" in item["last_error"] and fake.direct == []


def test_modo_rascunho_por_post_e_direto_sem_escopo(client, fake):
    fake.scope = "user.info.basic,video.upload,video.publish"
    _connect(client, fake)
    post = client.post("/api/v1/publishing/posts", json={"clip_id": _clip()}).json()
    res = client.patch(f"/api/v1/publishing/posts/{post['id']}", json={"delivery": "draft"}).json()
    assert res["delivery"] == "draft"
    _due(post["id"])
    PublishScheduler().tick()
    assert len(fake.uploads) == 1 and fake.direct == []
    assert client.patch(f"/api/v1/publishing/posts/{post['id']}", json={"delivery": "x"}).status_code in (
        409,
        422,
    )


def test_direto_pedido_sem_escopo_avisa(client, fake):
    _connect(client, fake)  # conta só com video.upload
    post = client.post("/api/v1/publishing/posts", json={"clip_id": _clip()}).json()
    client.patch(f"/api/v1/publishing/posts/{post['id']}", json={"delivery": "direct"})
    _due(post["id"])
    PublishScheduler().tick()
    item = client.get("/api/v1/publishing/posts").json()["items"][0]
    assert item["status"] == "due" and "Direct Post" in item["last_error"]


def test_padroes_do_post_direto_nas_preferencias(client):
    prefs = client.get("/api/v1/publishing/settings").json()
    assert prefs["post_defaults"]["privacy_level"] == "SELF_ONLY"
    body = {
        k: prefs[k] for k in ("timezone", "windows", "max_per_day", "min_gap_minutes", "default_hashtags")
    }
    body["post_defaults"] = {**prefs["post_defaults"], "allow_duet": True}
    assert client.put("/api/v1/publishing/settings", json=body).json()["post_defaults"]["allow_duet"] is True
    body["post_defaults"]["privacy_level"] = "QUALQUER"
    assert client.put("/api/v1/publishing/settings", json=body).status_code == 422


def test_cliente_post_direto_manda_post_info_e_video_inteiro(tmp_path):
    video = tmp_path / "v.mp4"
    size = 17 * 1024 * 1024  # como os cortes reais: uma parte só
    video.write_bytes(b"x" * size)
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/post/publish/video/init/"):
            import json  # noqa: PLC0415

            seen["init"] = json.loads(request.read())
            return httpx.Response(
                200,
                json={
                    "data": {"publish_id": "d1", "upload_url": "https://up.test/x"},
                    "error": {"code": "ok"},
                },
            )
        seen.setdefault("puts", []).append(request.headers["Content-Range"])
        return httpx.Response(201)

    c = tk.TikTokClient("k", "s", httpx.Client(transport=httpx.MockTransport(handler)))
    assert c.direct_post("tok", video, {"title": "oi", "privacy_level": "SELF_ONLY"}) == "d1"
    assert seen["init"]["post_info"]["privacy_level"] == "SELF_ONLY"
    assert seen["init"]["source_info"] == {
        "source": "FILE_UPLOAD",
        "video_size": size,
        "chunk_size": size,
        "total_chunk_count": 1,
    }
    assert seen["puts"] == [f"bytes 0-{size - 1}/{size}"]


# --------------------------------------------------------------- P-3A: várias contas
def _add_account(client, fake, open_id: str, name: str) -> None:  # noqa: ANN001
    fake.exchange_code = lambda code, uri, verifier: tk.Tokens(  # noqa: ARG005
        f"acesso-{open_id}", f"refresh-{open_id}", 86400, 31536000, open_id, fake.scope
    )
    fake.user_info = lambda token: {"display_name": name}  # noqa: ARG005
    url = client.post("/api/v1/publishing/tiktok/connect?add=true").json()["url"]
    assert "disable_auto_auth=1" in url
    state = parse_qs(urlparse(url).query)["state"][0]
    assert client.get(f"/api/v1/publishing/tiktok/callback/?code=x&state={state}").status_code == 200


def test_conta_antiga_e_migrada_sem_reconectar(client, fake):
    with SessionLocal() as db:
        db.add(
            AppSetting(
                key=tiktok_account.LEGACY_KEY,
                value_json={
                    "access_token": "velho",
                    "refresh_token": "r",
                    "expires_at": (datetime.now(UTC) + timedelta(hours=5)).isoformat(),
                    "open_id": "open-velho",
                    "display_name": "Conta Antiga",
                    "scope": "user.info.basic,video.upload",
                },
            )
        )
        db.commit()
    conta = client.get("/api/v1/publishing/tiktok").json()
    assert conta["connected"] and conta["display_name"] == "Conta Antiga" and conta["id"] == "open-velho"
    assert [a["is_default"] for a in conta["accounts"]] == [True]
    with SessionLocal() as db:
        assert db.get(AppSetting, tiktok_account.LEGACY_KEY) is None
        assert tiktok_account.access_token(db) == "velho"


def test_duas_contas_cada_post_na_sua(client, fake, monkeypatch):
    monkeypatch.setattr(get_settings(), "tiktok_app_audited", True)  # post direto em cada conta
    fake.scope = "user.info.basic,video.upload,video.publish"
    _add_account(client, fake, "open-a", "Conta A")
    _add_account(client, fake, "open-b", "Conta B")
    conta = client.get("/api/v1/publishing/tiktok").json()
    assert conta["id"] == "open-a"  # a primeira vira a padrão
    assert {a["id"]: a["is_default"] for a in conta["accounts"]} == {"open-a": True, "open-b": False}

    clip = _clip()
    a = client.post("/api/v1/publishing/posts", json={"clip_id": clip}).json()
    assert a["account_id"] == "open-a" and a["account_name"] == "Conta A"
    assert client.post("/api/v1/publishing/posts", json={"clip_id": clip}).status_code == 409
    b = client.post("/api/v1/publishing/posts", json={"clip_id": clip, "account_id": "open-b"}).json()
    assert b["account_id"] == "open-b" and b["account_name"] == "Conta B"
    gap = abs(datetime.fromisoformat(a["scheduled_at"]) - datetime.fromisoformat(b["scheduled_at"]))
    assert gap >= timedelta(minutes=60)  # o mesmo corte não sai no mesmo horário nas duas contas
    bad = client.post("/api/v1/publishing/posts", json={"clip_id": _clip(), "account_id": "nao-existe"})
    assert bad.status_code == 422

    # cada post sai com o token da própria conta
    tokens: list[str] = []
    fake.direct_post = lambda token, video, info: tokens.append(token) or f"d-{len(tokens)}"  # noqa: ARG005
    fake.creator_info = lambda token: dict(fake.creator)  # noqa: ARG005
    _due(a["id"])
    _due(b["id"])
    assert PublishScheduler().tick() == 2
    assert sorted(tokens) == ["acesso-open-a", "acesso-open-b"]

    # trocar a padrão não muda a conta de posts já enviados
    assert client.post("/api/v1/publishing/tiktok/accounts/open-b/default").json()["id"] == "open-b"
    with SessionLocal() as db:
        assert db.get(ScheduledPost, a["id"]).account_id == "open-a"


def test_desconectar_uma_conta_deixa_os_posts_dela_esperando(client, fake):
    _add_account(client, fake, "open-a", "Conta A")
    _add_account(client, fake, "open-b", "Conta B")
    post = client.post("/api/v1/publishing/posts", json={"clip_id": _clip(), "account_id": "open-b"}).json()
    # mudar a conta de um post agendado
    moved = client.patch(f"/api/v1/publishing/posts/{post['id']}", json={"account_id": "open-a"}).json()
    assert moved["account_id"] == "open-a"
    client.patch(f"/api/v1/publishing/posts/{post['id']}", json={"account_id": "open-b"})

    view = client.post("/api/v1/publishing/tiktok/disconnect?account=open-b").json()
    assert [x["id"] for x in view["accounts"]] == ["open-a"]
    _due(post["id"])
    PublishScheduler().tick()
    item = client.get("/api/v1/publishing/posts").json()["items"][0]
    assert item["status"] == "due" and item["account_missing"] and "desconectada" in item["last_error"]
    assert fake.uploads == []  # não foi parar na conta errada
    assert client.post(f"/api/v1/publishing/posts/{post['id']}/send").status_code == 409


def test_automatico_sem_auditoria_vai_para_a_caixa_de_entrada(client, fake, monkeypatch):
    """Conta pública + app sem auditoria: o automático manda o rascunho direto (sem tentar o post)."""
    fake.scope = "user.info.basic,video.upload,video.publish"
    _connect(client, fake)
    post = client.post("/api/v1/publishing/posts", json={"clip_id": _clip()}).json()
    assert post["delivery"] == "auto"
    _due(post["id"])
    assert PublishScheduler().tick() == 1
    assert len(fake.uploads) == 1 and fake.direct == []
    item = client.get("/api/v1/publishing/posts").json()["items"][0]
    assert item["status"] == "sent" and item["mode"] == "draft" and item["last_error"] is None

    monkeypatch.setattr(get_settings(), "tiktok_app_audited", True)  # auditado: automático = post direto
    outro = client.post("/api/v1/publishing/posts", json={"clip_id": _clip()}).json()
    _due(outro["id"])
    PublishScheduler().tick()
    assert len(fake.direct) == 1 and len(fake.uploads) == 1


def test_post_atrasado_e_remarcado_e_nao_sai_na_hora(client, fake):
    """O AutoClips estava desligado no horário: o post vai para o próximo horário livre, com aviso."""
    _connect(client, fake)
    post = client.post("/api/v1/publishing/posts", json={"clip_id": _clip()}).json()
    with SessionLocal() as db:
        db.get(ScheduledPost, post["id"]).scheduled_at = datetime.now(UTC) - timedelta(hours=5)
        db.commit()
    assert PublishScheduler().tick() == 1
    assert fake.uploads == [] and fake.direct == []
    item = client.get("/api/v1/publishing/posts").json()["items"][0]
    assert item["status"] == "scheduled" and "estava desligado" in item["last_error"]
    with SessionLocal() as db:
        when = db.get(ScheduledPost, post["id"]).scheduled_at
    assert when.replace(tzinfo=when.tzinfo or UTC) > datetime.now(UTC)

    _due(post["id"])  # na nova hora (dentro da tolerância) ele sai normalmente e o aviso some
    PublishScheduler().tick()
    item = client.get("/api/v1/publishing/posts?include_done=true").json()["items"][0]
    assert len(fake.uploads) == 1 and item["status"] == "sent" and item["last_error"] is None
