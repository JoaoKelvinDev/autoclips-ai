"""Publicação pelo Buffer: só sai o que foi aprovado, sem duplicar, e o que sai da agenda sai do Buffer.

O Buffer é simulado: nenhum teste acessa a internet.
"""

from __future__ import annotations

import base64
import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import delete

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.main import app
from app.models.animations import AnimationProject, AnimationScene, GeneratedAsset, SourceReference
from app.models.clips import Clip
from app.models.projects import MediaAsset, ProcessingJob, Project
from app.models.publishing import AppSetting, ScheduledPost
from app.models.transcripts import Transcript
from app.providers.publishing import buffer as api
from app.providers.publishing.buffer import BufferError, BufferPost
from app.services.publishing import buffer, service
from app.services.publishing.scheduler import PublishScheduler
from tests.test_publishing_studio import _animation
from tests.test_publishing_tiktok import FakeTikTok, _clip, _connect, fake  # noqa: F401

P = "/api/v1/publishing"


class FakeBuffer:
    def __init__(self) -> None:
        self.posts: dict[str, dict] = {}
        self.uploads: list[str] = []
        self.assets: set[str] = set()
        self.deleted: list[str] = []
        self.orgs = [{"id": "org-1", "name": "Minha conta", "limit": 10}]
        self.tiktok = [self.channel("c1", "zedoscortes")]
        self.fail_create: list[BufferError] = []
        self.create_then_drop = False  # o Buffer cria, mas a resposta se perde
        self.offline = False

    @staticmethod
    def channel(cid: str, name: str, **extra: bool) -> dict:
        base = {"disconnected": False, "locked": False, "paused": False}
        return {"id": cid, "name": name, "display_name": name, "service": "tiktok", **base, **extra}

    def _net(self) -> None:
        if self.offline:
            raise BufferError("network", "Sem conexão com o Buffer.")

    def organizations(self) -> list[dict]:
        self._net()
        return self.orgs

    def channels(self, org: str) -> list[dict]:
        return [*self.tiktok, {**self.channel("ig", "zedoscortes"), "service": "instagram"}]

    def upload(self, org, video, filename):  # noqa: ANN001, ANN201
        self._net()
        assert org == "org-1" and video.exists() and filename.endswith(".mp4")
        asset = f"a{len(self.uploads) + 1}"
        self.uploads.append(asset)
        self.assets.add(asset)
        return asset

    def create_post(self, channel_id, text, asset_id, **kw):  # noqa: ANN001, ANN003, ANN201
        self._net()
        if self.fail_create:
            raise self.fail_create.pop(0)
        if asset_id not in self.assets:
            raise BufferError("invalid", f"Asset {asset_id} not found.")
        pid = f"b{len(self.posts) + 1}"
        self.posts[pid] = {
            "channel": channel_id,
            "text": text,
            "asset": asset_id,
            "status": "scheduled",
            **kw,
        }
        if self.create_then_drop:
            self.create_then_drop = False
            raise BufferError("network", "A conexão com o Buffer caiu.", ambiguous=True)
        return BufferPost(pid, "scheduled")

    def find_post(self, org, channel, text, since):  # noqa: ANN001, ANN201
        self._net()
        return next((k for k, p in self.posts.items() if p["channel"] == channel and p["text"] == text), None)

    def get_post(self, post_id):  # noqa: ANN001, ANN201
        self._net()
        p = self.posts.get(post_id)
        if p is None:
            return None
        return BufferPost(post_id, p["status"], p["due_at"], p.get("sent_at"), p.get("link"), p.get("error"))

    def delete_post(self, post_id):  # noqa: ANN001, ANN201
        self._net()
        del self.posts[post_id]
        self.deleted.append(post_id)


@pytest.fixture
def buf(monkeypatch: pytest.MonkeyPatch) -> FakeBuffer:
    f = FakeBuffer()
    monkeypatch.setattr(buffer, "client_factory", lambda: f)
    monkeypatch.setattr(get_settings(), "buffer_api_key", SecretStr("chave-buffer"))
    return f


@pytest.fixture(autouse=True)
def _clean() -> Iterator[None]:
    models = (ScheduledPost, AppSetting, Clip, Transcript, MediaAsset, ProcessingJob, Project)
    studio = (GeneratedAsset, AnimationScene, SourceReference, AnimationProject)
    with SessionLocal() as db:
        for model in (*models, *studio):
            db.execute(delete(model))
        db.commit()
    yield


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


@pytest.fixture
def ready(client, fake, buf) -> FakeBuffer:  # noqa: ANN001, F811
    """TikTok e Buffer conectados."""
    _connect(client, fake)
    assert client.post(f"{P}/buffer/check").json()["active"]
    return buf


def _tick() -> None:
    PublishScheduler().tick()


def _view(client: TestClient, post_id: str) -> dict:
    items = client.get(f"{P}/posts?include_done=true").json()["items"]
    return next(p for p in items if p["id"] == post_id)


def _change(post_id: str, **values: object) -> None:
    with SessionLocal() as db:
        post = db.get(ScheduledPost, post_id)
        for k, v in values.items():
            setattr(post, k, v)
        db.commit()


def _retry_now(post_id: str) -> None:
    with SessionLocal() as db:
        post = db.get(ScheduledPost, post_id)
        buffer._set_info(post, retry_at=None)  # noqa: SLF001
        db.commit()


def _approved(client: TestClient) -> dict:
    """Corte na agenda, aprovado e já no Buffer."""
    post = client.post(f"{P}/posts", json={"clip_id": _clip()}).json()
    assert client.post(f"{P}/posts/{post['id']}/approve", json={}).status_code == 200
    _tick()
    post = _view(client, post["id"])
    assert post["status"] == "queued", post
    return post


# --------------------------------------------------------------------------- conexão
def test_sem_chave_nada_muda(client, fake):  # noqa: F811
    _connect(client, fake)
    view = client.get(f"{P}/buffer").json()
    assert not view["configured"] and not view["active"]
    res = client.post(f"{P}/buffer/check")
    assert res.status_code == 409 and ".env" in res.json()["error"]["message"]
    post = client.post(f"{P}/posts", json={"clip_id": _clip()}).json()
    assert post["status"] == "scheduled" and post["send_via"] == "draft"


def test_verificar_acha_o_canal_do_tiktok_e_nao_devolve_a_chave(client, ready):
    res = client.get(f"{P}/buffer")
    view = res.json()
    assert [c["id"] for c in view["channels"]] == ["c1"] and view["limit"] == 10
    assert view["accounts"][0]["channel_id"] == "c1"
    assert "chave-buffer" not in res.text


def test_chave_recusada_explica_e_nao_usa_o_buffer(client, ready, monkeypatch):
    def refuse() -> list:
        raise BufferError("auth", "O Buffer não aceitou a chave.")

    monkeypatch.setattr(ready, "organizations", refuse)
    view = client.post(f"{P}/buffer/check").json()
    assert not view["active"] and "chave" in view["last_error"]


def test_canal_certo_com_varios_canais(client, ready):
    ready.tiktok = [ready.channel("c0", "outro"), ready.channel("c1", "Zé dos Cortes")]
    view = client.post(f"{P}/buffer/check").json()
    assert view["accounts"][0]["channel_id"] == "c1"  # o de mesmo nome
    ready.tiktok = [ready.channel("c0", "outro"), ready.channel("c9", "mais um")]
    assert client.post(f"{P}/buffer/check").json()["accounts"][0]["channel_id"] is None  # não adivinha
    acc = view["accounts"][0]["id"]
    saved = client.put(f"{P}/buffer", json={"channel_map": {acc: "c9"}}).json()
    assert saved["accounts"][0]["channel_id"] == "c9"
    assert client.put(f"{P}/buffer", json={"channel_map": {acc: "x"}}).status_code == 422


def test_canal_sem_login_do_tiktok_vira_conta_propria(client, ready):
    ready.tiktok = [ready.channel("c1", "Zé dos Cortes"), ready.channel("c2", "segundoperfil")]
    view = client.post(f"{P}/buffer/check").json()
    assert view["own_accounts"] == [{"id": "buffer:c2", "name": "segundoperfil"}]
    clip = _clip()
    main = client.post(f"{P}/posts", json={"clip_id": clip}).json()
    client.post(f"{P}/posts/{main['id']}/approve", json={})
    post = client.post(f"{P}/posts", json={"clip_id": clip, "account_id": "buffer:c2"}).json()
    assert post["status"] == "pending" and post["send_via"] == "buffer"  # também espera o “Aprovar”
    assert post["account_name"] == "segundoperfil" and not post["account_missing"]
    assert post["scheduled_at"] != main["scheduled_at"]
    _tick()
    assert [p["channel"] for p in ready.posts.values()] == ["c1"]
    client.post(f"{P}/posts/{post['id']}/approve", json={})
    _tick()
    assert _view(client, post["id"])["status"] == "queued"
    assert [p["channel"] for p in ready.posts.values()] == ["c1", "c2"]
    assert client.post(f"{P}/posts", json={"clip_id": clip, "account_id": "buffer:c2"}).status_code == 409
    assert client.post(f"{P}/posts", json={"clip_id": clip, "account_id": "buffer:x"}).status_code == 422


def test_conta_so_do_buffer_nunca_sai_por_outra_conta(client, ready):
    ready.tiktok.append(ready.channel("c2", "segundoperfil"))
    client.post(f"{P}/buffer/check")
    post = client.post(f"{P}/posts", json={"clip_id": _clip(), "account_id": "buffer:c2"}).json()
    client.post(f"{P}/posts/{post['id']}/approve", json={})
    client.put(f"{P}/buffer", json={"enabled": False})
    assert _view(client, post["id"])["send_via"] is None
    _change(post["id"], scheduled_at=datetime.now(UTC) - timedelta(minutes=1))
    _tick()
    assert _view(client, post["id"])["status"] == "due" and ready.posts == {}


def test_desligar_volta_ao_tiktok_direto(client, ready):
    assert not client.put(f"{P}/buffer", json={"enabled": False}).json()["active"]
    post = client.post(f"{P}/posts", json={"clip_id": _clip()}).json()
    assert post["send_via"] == "draft" and post["status"] == "scheduled"


# --------------------------------------------------------------------------- aprovação
def test_nada_vai_ao_buffer_sem_aprovar(client, ready):
    prefs = client.get(f"{P}/settings").json()
    prefs["require_approval"] = False  # nem com a aprovação automática desligada
    client.put(f"{P}/settings", json=prefs)
    post = client.post(f"{P}/posts", json={"clip_id": _clip()}).json()
    assert post["status"] == "pending" and post["send_via"] == "buffer"
    assert post["buffer_channel"] == "zedoscortes"
    with SessionLocal() as db:
        auto = service.auto_schedule_animation(db, _animation())
        assert auto is not None and auto.status == "pending"
    _tick()
    assert client.post(f"{P}/posts/{post['id']}/send").status_code == 409
    assert ready.uploads == [] and ready.posts == {}


def test_agendado_antes_do_buffer_pede_aprovacao(client, fake, buf):  # noqa: F811
    _connect(client, fake)
    post = client.post(f"{P}/posts", json={"clip_id": _clip()}).json()
    assert post["status"] == "scheduled"  # o Buffer ainda não estava conectado
    client.post(f"{P}/buffer/check")
    _tick()
    view = _view(client, post["id"])
    assert view["status"] == "pending" and "Aprove" in view["last_error"]
    assert buf.uploads == [] and fake.uploads == []


def test_aprovado_vai_logo_com_horario_legenda_e_opcoes(client, ready):
    post = client.post(f"{P}/animations/{_animation()}", json={"caption": "Oi", "hashtags": ["a"]}).json()
    assert post["post_options"]["ai_generated"] is True
    client.patch(f"{P}/posts/{post['id']}", json={"options": {"brand_organic": True}})
    client.post(f"{P}/posts/{post['id']}/approve", json={})
    _tick()
    sent = ready.posts["b1"]
    assert sent["channel"] == "c1" and sent["text"] == "Oi #a"
    assert sent["due_at"] == datetime.fromisoformat(post["scheduled_at"].replace("Z", "+00:00"))
    assert sent["ai_generated"] and sent["brand_organic"] and not sent["brand_content"]
    view = _view(client, post["id"])
    assert view["status_label"] == "Agendado no Buffer" and not view["last_error"]
    _tick()
    assert len(ready.posts) == 1


def test_video_gerado_de_novo_pede_nova_aprovacao(client, ready):
    anim = _animation()
    post = client.post(f"{P}/animations/{anim}", json={}).json()
    client.post(f"{P}/posts/{post['id']}/approve", json={})
    (get_settings().storage_path / f"animations/{anim}/video.mp4").write_bytes(b"outro video")
    _tick()
    view = _view(client, post["id"])
    assert view["status"] == "pending" and "gerado de novo" in view["last_error"]
    assert ready.posts == {}
    client.post(f"{P}/posts/{post['id']}/approve", json={})
    _tick()
    assert len(ready.posts) == 1


def test_trocar_o_perfil_pede_nova_aprovacao(client, ready):
    post = client.post(f"{P}/posts", json={"clip_id": _clip()}).json()
    client.post(f"{P}/posts/{post['id']}/approve", json={})
    ready.tiktok.append(ready.channel("c2", "outroperfil"))
    acc = client.post(f"{P}/buffer/check").json()["accounts"][0]["id"]
    client.put(f"{P}/buffer", json={"channel_map": {acc: "c2"}})
    _tick()
    assert _view(client, post["id"])["status"] == "pending" and ready.posts == {}


# --------------------------------------------------------------------------- mudar depois de aprovado
def test_editar_tira_do_buffer_e_reenvia_sem_subir_o_video_outra_vez(client, ready):
    post = _approved(client)
    res = client.patch(f"{P}/posts/{post['id']}", json={"caption": "Nova legenda"})
    assert res.json()["status"] == "scheduled" and ready.deleted == ["b1"] and ready.posts == {}
    _tick()
    assert [p["text"].startswith("Nova legenda") for p in ready.posts.values()] == [True]
    assert len(ready.uploads) == 1


def test_arquivo_vencido_no_buffer_e_enviado_de_novo(client, ready):
    post = _approved(client)
    ready.assets.clear()  # o Buffer apaga arquivos sem post
    client.patch(f"{P}/posts/{post['id']}", json={"caption": "Outra"})
    _tick()
    assert _view(client, post["id"])["status"] == "queued" and len(ready.uploads) == 2


@pytest.mark.parametrize("acao", ["cancel", "delete", "published"])
def test_tirar_da_agenda_tira_do_buffer(client, ready, acao):
    post = _approved(client)
    url = f"{P}/posts/{post['id']}"
    res = client.delete(url) if acao == "delete" else client.post(f"{url}/{acao}")
    assert res.status_code < 300 and ready.posts == {}
    _tick()
    assert ready.posts == {}


def test_excluir_o_projeto_tira_do_buffer(client, ready):
    post = _approved(client)
    assert client.delete(f"/api/v1/projects/{post['project_id']}").status_code < 300
    assert ready.posts == {}


def test_sem_internet_nao_finge_que_cancelou(client, ready):
    post = _approved(client)
    ready.offline = True
    for res in (
        client.post(f"{P}/posts/{post['id']}/cancel"),
        client.patch(f"{P}/posts/{post['id']}", json={"caption": "x"}),
        client.delete(f"/api/v1/projects/{post['project_id']}"),
    ):
        assert res.status_code == 502 and "Buffer" in res.json()["error"]["message"]
    view = _view(client, post["id"])
    assert view["status"] == "queued" and view["caption"] == post["caption"]
    assert client.get(post["video_url"]).status_code == 200  # nenhum arquivo foi apagado


def test_mexer_no_que_ja_saiu_nao_publica_de_novo(client, ready):
    post = _approved(client)
    ready.posts["b1"]["status"] = "sent"
    res = client.patch(f"{P}/posts/{post['id']}", json={"caption": "tarde demais"})
    assert res.status_code == 409 and "já foi publicado" in res.json()["error"]["message"]
    view = _view(client, post["id"])
    assert view["status"] == "published" and view["caption"] == post["caption"]
    _tick()
    assert len(ready.posts) == 1


def test_publicando_agora_nao_deixa_mexer(client, ready):
    post = _approved(client)
    ready.posts["b1"]["status"] = "sending"
    assert client.post(f"{P}/posts/{post['id']}/cancel").status_code == 409
    assert _view(client, post["id"])["status"] == "queued"


def test_publicar_pelo_celular_tira_do_buffer(client, ready):
    from app.services.publishing import mobile  # noqa: PLC0415

    post = _approved(client)
    with SessionLocal() as db:
        phone = mobile.start(db, "clip", post["clip_id"], post["account_id"])
        assert phone.id == post["id"] and phone.status == "phone"
    assert ready.posts == {}
    client.post(f"{P}/posts/{post['id']}/phone/undo")
    _tick()
    assert len(ready.posts) == 1  # “Não publiquei”: volta para o Buffer


def test_postar_agora(client, ready):
    post = _approved(client)
    client.post(f"{P}/posts/{post['id']}/send")
    _tick()
    assert ready.deleted == ["b1"] and [p["due_at"] for p in ready.posts.values()] == [None]


# --------------------------------------------------------------------------- falhas
def test_conexao_cai_depois_de_criar_nao_duplica(client, ready):
    post = client.post(f"{P}/posts", json={"clip_id": _clip()}).json()
    client.post(f"{P}/posts/{post['id']}/approve", json={})
    ready.create_then_drop = True
    _tick()
    view = _view(client, post["id"])
    assert view["status"] == "scheduled" and "de novo" in view["last_error"]
    _retry_now(post["id"])
    _tick()
    assert _view(client, post["id"])["status"] == "queued" and len(ready.posts) == 1


def test_cancelar_depois_da_queda_apaga_o_que_foi_criado(client, ready):
    post = client.post(f"{P}/posts", json={"clip_id": _clip()}).json()
    client.post(f"{P}/posts/{post['id']}/approve", json={})
    ready.create_then_drop = True
    _tick()
    assert len(ready.posts) == 1
    assert client.post(f"{P}/posts/{post['id']}/cancel").status_code == 200 and ready.posts == {}


def test_app_fechado_no_meio_do_envio(client, ready):
    post = _approved(client)
    old = datetime.now(UTC) - timedelta(hours=1)
    with SessionLocal() as db:
        row = db.get(ScheduledPost, post["id"])
        buffer._set_info(row, creating_since=old.isoformat())  # noqa: SLF001
        row.status, row.external_id, row.updated_at = "publishing", None, old
        db.commit()
    _tick()
    assert _view(client, post["id"])["status"] == "queued" and len(ready.posts) == 1


def test_fila_cheia_espera_e_o_mais_proximo_vai_primeiro(client, ready):
    ready.orgs[0]["limit"] = 1
    client.post(f"{P}/buffer/check")
    posts = [client.post(f"{P}/posts", json={"clip_id": _clip()}).json() for _ in range(2)]
    client.post(f"{P}/posts/approve", json={"ids": [p["id"] for p in reversed(posts)]})
    _tick()
    first, second = (_view(client, p["id"]) for p in posts)
    assert first["status"] == "queued" and second["status"] == "scheduled"
    assert "cheia" in second["last_error"] and len(ready.uploads) == 1


def test_recusado_pelo_buffer_avisa_e_nao_insiste(client, ready):
    post = client.post(f"{P}/posts", json={"clip_id": _clip()}).json()
    client.post(f"{P}/posts/{post['id']}/approve", json={})
    ready.fail_create = [BufferError("invalid", "Video is too long.")]
    _tick()
    view = _view(client, post["id"])
    assert view["status"] == "failed" and "too long" in view["last_error"]
    _tick()
    assert ready.posts == {}
    client.post(f"{P}/posts/{post['id']}/send")
    _tick()
    assert _view(client, post["id"])["status"] == "queued"


def test_falhou_ate_a_hora_vira_hora_de_postar(client, ready):
    post = client.post(f"{P}/posts", json={"clip_id": _clip()}).json()
    client.post(f"{P}/posts/{post['id']}/approve", json={})
    _change(post["id"], scheduled_at=datetime.now(UTC) - timedelta(minutes=1))
    ready.offline = True
    for _ in range(3):
        _tick()
        _retry_now(post["id"])
    view = _view(client, post["id"])
    assert view["status"] == "due" and "conexão" in view["last_error"]


def test_app_desligado_na_hora_remarca_antes_de_enviar(client, ready):
    post = client.post(f"{P}/posts", json={"clip_id": _clip()}).json()
    client.post(f"{P}/posts/{post['id']}/approve", json={})
    _change(post["id"], scheduled_at=datetime.now(UTC) - timedelta(hours=5))
    _tick()
    assert ready.posts["b1"]["due_at"] > datetime.now(UTC)


# --------------------------------------------------------------------------- resultado
def _past(client: TestClient, ready: FakeBuffer, **remote: object) -> dict:
    post = _approved(client)
    _change(post["id"], scheduled_at=datetime.now(UTC) - timedelta(minutes=10))
    if remote.pop("gone", False):
        ready.posts.clear()
    else:
        ready.posts["b1"].update(remote)
    _tick()
    return _view(client, post["id"])


def test_publicado_mostra_o_link(client, ready):
    link = "https://www.tiktok.com/@zedoscortes/video/1"
    view = _past(client, ready, status="sent", link=link, sent_at=datetime.now(UTC))
    assert view["status"] == "published" and view["status_label"] == "Postado" and view["post_url"] == link


def test_recusado_pelo_tiktok_ou_apagado_no_buffer(client, ready):
    view = _past(client, ready, status="error", error="Vídeo inválido")
    assert view["status"] == "failed" and "Vídeo inválido" in view["last_error"]


def test_apagado_no_site_do_buffer(client, ready):
    view = _past(client, ready, gone=True)
    assert view["status"] == "failed" and "não está mais no Buffer" in view["last_error"]


# --------------------------------------------------------------------------- cliente HTTP
def _api(handler) -> api.BufferClient:  # noqa: ANN001
    return api.BufferClient("k", httpx.Client(transport=httpx.MockTransport(handler)))


def test_envio_num_pedido_so(tmp_path):
    video = tmp_path / "v.mp4"
    video.write_bytes(b"x" * 5000)

    def handler(req: httpx.Request) -> httpx.Response:
        assert req.headers["Authorization"] == "Bearer k" and req.headers["Upload-Length"] == "5000"
        assert "Transfer-Encoding" not in req.headers and req.headers["Content-Length"] == "5000"
        meta = dict(x.split(" ") for x in req.headers["Upload-Metadata"].split(","))
        assert base64.b64decode(meta["organizationId"]) == b"org" and len(req.read()) == 5000
        return httpx.Response(201, json={"id": "a1", "status": "ready"})

    assert _api(handler).upload("org", video, "v.mp4") == "a1"


def test_envio_em_partes_so_para_o_buffer(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "SINGLE_MAX", 10)
    monkeypatch.setattr(api, "CHUNK", 40)
    video = tmp_path / "v.mp4"
    video.write_bytes(bytes(range(100)))
    got = b""
    location = "https://uploads.buffer.com/uploads/u1"

    def handler(req: httpx.Request) -> httpx.Response:
        nonlocal got
        if req.method == "POST":
            return httpx.Response(201, headers={"Location": location})
        assert req.headers["Upload-Offset"] == str(len(got))
        got += req.read()
        return httpx.Response(200, json={"id": "a2"}) if len(got) == 100 else httpx.Response(204)

    assert _api(handler).upload("org", video, "v.mp4") == "a2" and got == bytes(range(100))
    got, location = b"", "https://malicioso.test/u1"
    with pytest.raises(BufferError):
        _api(handler).upload("org", video, "v.mp4")
    assert got == b""


def test_post_criado_com_horario_e_erros_traduzidos():
    replies = [
        {"data": {"createPost": {"post": {"id": "p1", "status": "scheduled", "dueAt": None}}}},
        {"data": {"createPost": {"__typename": "LimitReachedError", "message": "cheio"}}},
        {"errors": [{"message": "x", "extensions": {"code": "UNAUTHORIZED"}}]},
        {"errors": [{"message": "x", "extensions": {"code": "UNEXPECTED"}}]},
    ]
    seen: list[dict] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(json.loads(req.read())["variables"]["input"])
        return httpx.Response(200, json=replies[len(seen) - 1])

    c = _api(handler)
    when = datetime(2027, 1, 5, 15, 0, tzinfo=UTC)
    assert c.create_post("c1", "oi", "a1", due_at=when).id == "p1"
    assert seen[0]["mode"] == "customScheduled" and seen[0]["dueAt"] == "2027-01-05T15:00:00.000Z"
    assert seen[0]["schedulingType"] == "automatic"
    errors = []
    for _ in range(3):
        with pytest.raises(BufferError) as exc:
            c.create_post("c1", "oi", "a1", due_at=None)
        errors.append((exc.value.code, exc.value.ambiguous))
    assert errors == [("limit", False), ("auth", False), ("server", True)]
    assert seen[1]["mode"] == "shareNow" and "dueAt" not in seen[1]


# --------------------------------------------------------------------------- automático em várias contas
@pytest.fixture
def two(client, ready) -> FakeBuffer:  # noqa: ANN001
    """Zé dos Cortes (login) e segundoperfil (só Buffer), as duas no automático."""
    ready.tiktok = [ready.channel("c1", "Zé dos Cortes"), ready.channel("c2", "segundoperfil")]
    view = client.post(f"{P}/buffer/check").json()
    ids = [view["accounts"][0]["id"], view["own_accounts"][0]["id"]]
    prefs = client.get(f"{P}/settings").json()
    assert prefs["auto_accounts"] == []
    res = client.put(f"{P}/settings", json={**prefs, "auto_accounts": ids})
    assert res.json()["auto_accounts"] == ids
    return ready


def _far(posts: list[dict]) -> bool:
    a, b = (datetime.fromisoformat(p["scheduled_at"].replace("Z", "+00:00")) for p in posts)
    return abs(a - b) >= timedelta(minutes=120)


def test_studio_automatico_nas_duas_contas(client, two):
    anim = _animation()
    with SessionLocal() as db:
        assert service.auto_schedule_animation(db, anim) is not None
        assert service.auto_schedule_animation(db, anim) is None  # uma vez só
    posts = client.get(f"{P}/posts").json()["items"]
    assert [p["status"] for p in posts] == ["pending", "pending"] and _far(posts)
    assert {p["buffer_channel"] for p in posts} == {"Zé dos Cortes", "segundoperfil"}
    assert posts[0]["hashtags"] == posts[1]["hashtags"] and posts[0]["caption"] == posts[1]["caption"]
    _tick()
    assert two.posts == {}  # nada sai sem o “Aprovar”
    client.post(f"{P}/posts/{posts[0]['id']}/approve", json={})
    _tick()
    assert sorted(p["channel"] for p in two.posts.values()) == ["c1", "c2"]


def test_aprovar_atrasado_mantem_as_contas_em_horarios_diferentes(client, two):
    with SessionLocal() as db:
        service.auto_schedule_animation(db, _animation())
    ids = [p["id"] for p in client.get(f"{P}/posts").json()["items"]]
    for i, pid in enumerate(ids):
        _change(pid, scheduled_at=datetime.now(UTC) - timedelta(hours=5 + 3 * i))
    client.post(f"{P}/posts/{ids[0]}/approve", json={})
    assert _far([_view(client, pid) for pid in ids])


def test_cortes_automaticos_nas_duas_contas(client, two):
    with SessionLocal() as db:
        project_id = db.get(Clip, _clip()).project_id
        assert service.auto_schedule_clips(db, project_id) == 2
        assert service.auto_schedule_clips(db, project_id) == 0
    assert _far(client.get(f"{P}/posts").json()["items"])


def test_automatico_ignora_conta_que_saiu(client, two):
    two.tiktok = two.tiktok[:1]
    client.post(f"{P}/buffer/check")
    with SessionLocal() as db:
        assert service.auto_schedule_animation(db, _animation()) is not None
    assert [p["buffer_channel"] for p in client.get(f"{P}/posts").json()["items"]] == ["Zé dos Cortes"]
