# ruff: noqa: F811 - fixtures do pytest importadas de outros testes
"""Fase M: QR por vídeo para publicar pelo celular (túnel, página, start/confirm/undo e a Agenda)."""

from __future__ import annotations

import io
import json
import threading
import time
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.publishing import ScheduledPost
from app.services.publishing import tunnel
from app.services.publishing.scheduler import PublishScheduler
from app.share_server import create_share_app
from tests.test_publishing_studio import _animation, _clean  # noqa: F401 - limpa também o Studio
from tests.test_publishing_tiktok import FakeTikTok, _clip, _connect, client, fake  # noqa: F401


def _link(client: TestClient, kind: str, vid: str) -> dict:
    res = client.get(f"/api/v1/publishing/mobile/link?kind={kind}&id={vid}")
    assert res.status_code == 200, res.text
    return res.json()


def _path(link: dict) -> str:
    return "/" + link["url"].split("/", 3)[3]


def _data(page: str) -> dict:
    raw = page.split("const D=", 1)[1].split(";let file", 1)[0]
    return json.loads(raw)


def _posts() -> list[ScheduledPost]:
    with SessionLocal() as db:
        rows = db.query(ScheduledPost).all()
        db.expunge_all()
        return rows


def test_pagina_do_video_lista_os_destinos_e_a_chave_protege(client, fake) -> None:
    _connect(client, fake)
    client.put("/api/v1/publishing/kwai", json={"names": ["Meu Kwai"], "mirror": False})
    cid = _clip()
    link = _link(client, "clip", cid)
    assert link["https"] is False and link["state"] == "disabled" and link["qr_url"]
    page = client.get(_path(link))
    assert page.status_code == 200 and page.headers["x-robots-tag"] == "noindex"
    data = _data(page.text)
    assert [d["label"] for d in data["destinations"]] == ["TikTok: Zé dos Cortes", "Kwai: Meu Kwai"]
    tk, kw = data["destinations"]
    assert "#" in tk["text"] and tk["title"] is None and kw["title"] and len(kw["title"]) <= 30
    assert all(d["state"] == "ready" for d in data["destinations"])
    assert client.get(_path(link) + "/video").status_code == 200
    errado = _path(link)[:-4] + "0000"
    assert client.get(errado).status_code == 404
    assert client.post(errado + "/start", json={"dest": "open-1"}).status_code == 404
    assert client.get(link["qr_url"]).headers["content-type"].startswith("image/svg+xml")


def test_celular_assume_o_post_agendado_e_o_agendador_nao_envia(client, fake) -> None:
    _connect(client, fake)
    cid = _clip()
    post = client.post("/api/v1/publishing/posts", json={"clip_id": cid}).json()
    original = post["scheduled_at"]
    path = _path(_link(client, "clip", cid))
    assert client.post(path + "/start", json={"dest": "open-1"}).json() == {"ok": True}
    item = client.get("/api/v1/publishing/posts").json()["items"][0]
    assert item["status"] == "phone" and item["status_label"] == "Publicando pelo celular"
    assert _data(client.get(path).text)["destinations"][0]["state"] == "phone"

    with SessionLocal() as db:  # mesmo com a hora vencida, o agendador não mexe no post do celular
        db.get(ScheduledPost, post["id"]).scheduled_at = datetime.now(UTC) - timedelta(minutes=1)
        db.commit()
    PublishScheduler().tick()
    assert fake.uploads == [] and fake.direct == []

    # "Não": volta para a fila no horário de antes do celular (o original, não o que mudou depois)
    client.post(path + "/undo", json={"dest": "open-1"})
    [p] = _posts()
    assert p.status == "scheduled" and "_phone" not in (p.post_options_json or {})
    assert p.scheduled_at.replace(tzinfo=UTC) == datetime.fromisoformat(original.replace("Z", "+00:00"))

    client.post(path + "/start", json={"dest": "open-1"})
    client.post(path + "/confirm", json={"dest": "open-1"})
    [p] = _posts()
    assert p.status == "published" and p.done_at is not None
    assert _data(client.get(path).text)["destinations"][0]["state"] == "published"
    assert p.id == post["id"]  # o mesmo post do começo ao fim


def test_sem_post_na_agenda_cria_e_o_nao_apaga(client, fake) -> None:
    _connect(client, fake)
    aid = _animation()
    path = _path(_link(client, "studio", aid))
    client.post(path + "/start", json={"dest": "open-1"})
    [p] = _posts()
    assert p.status == "phone" and p.mode == "phone" and p.animation_id == aid and p.account_id == "open-1"
    client.post(path + "/undo", json={"dest": "open-1"})
    assert _posts() == []
    client.post(path + "/confirm", json={"dest": "open-1"})  # confirmar direto também registra
    [p] = _posts()
    assert p.status == "published"


def test_agenda_do_pc_responde_publicou(client, fake) -> None:
    _connect(client, fake)
    cid = _clip()
    post = client.post("/api/v1/publishing/posts", json={"clip_id": cid}).json()
    path = _path(_link(client, "clip", cid))
    client.post(path + "/start", json={"dest": "open-1"})
    res = client.post(f"/api/v1/publishing/posts/{post['id']}/phone/undo")
    assert res.status_code == 204 and _posts()[0].status == "scheduled"
    assert client.post(f"/api/v1/publishing/posts/{post['id']}/phone/confirm").status_code == 409
    client.post(path + "/start", json={"dest": "open-1"})
    ok = client.post(f"/api/v1/publishing/posts/{post['id']}/phone/confirm").json()
    assert ok["status"] == "published"


def test_destino_desconhecido_e_video_sem_render(client, fake) -> None:
    _connect(client, fake)
    path = _path(_link(client, "clip", _clip()))
    assert client.post(path + "/start", json={"dest": "outra-conta"}).status_code == 422
    sem = _animation(rendered=False)
    assert client.get(f"/api/v1/publishing/mobile/link?kind=studio&id={sem}").status_code == 409
    assert client.get("/api/v1/publishing/mobile/link?kind=x&id=1").status_code == 404


def test_servidor_do_celular_so_tem_as_paginas(client, fake) -> None:
    _connect(client, fake)
    cid = _clip()
    path = _path(_link(client, "clip", cid))
    lan = TestClient(create_share_app())
    assert lan.get(path).status_code == 200
    assert lan.post(path + "/start", json={"dest": "open-1"}).status_code == 200
    assert lan.get("/api/v1/publishing/mobile/link?kind=clip&id=" + cid).status_code == 404
    assert lan.get("/api/v1/publishing/posts").status_code == 404


# --------------------------------------------------------------------------- túnel
class _FakeProc:
    """cloudflared falso: escreve as linhas e só "termina" quando o teste manda."""

    def __init__(self, lines: list[str]) -> None:
        self.stderr = io.StringIO("".join(lines))
        self.ended = threading.Event()

    def wait(self) -> int:
        self.ended.wait(5)
        return 0

    def poll(self):  # noqa: ANN201
        return 0 if self.ended.is_set() else None

    def terminate(self) -> None:
        self.ended.set()


def _until(cond, seconds: float = 3) -> None:  # noqa: ANN001
    deadline = time.time() + seconds
    while not cond() and time.time() < deadline:
        time.sleep(0.01)


def test_tunel_le_o_endereco_e_link_usa_https(client, fake, monkeypatch: pytest.MonkeyPatch) -> None:
    line = "2026 INF |  https://abc-def-1.trycloudflare.com  |"
    assert tunnel.parse_url(line) == "https://abc-def-1.trycloudflare.com"
    assert tunnel.parse_url("nada aqui") is None
    monkeypatch.setattr(tunnel, "find_cloudflared", lambda: "cloudflared.exe")
    calls: list[list[str]] = []
    proc = _FakeProc(["INF Requesting new quick Tunnel...\n", "INF |  https://gato-azul.trycloudflare.com  |\n"])

    def popen(args, **kw):  # noqa: ANN001, ANN202, ARG001
        calls.append(args)
        return proc

    t = tunnel.MobileTunnel(popen=popen)
    t.start()
    _until(lambda: t.state == "ready")
    assert calls[0][:3] == ["cloudflared.exe", "tunnel", "--url"] and "http://127.0.0.1:8001" in calls[0]
    assert t.status() == {"state": "ready", "url": "https://gato-azul.trycloudflare.com", "message": None}

    monkeypatch.setattr(tunnel, "_tunnel", t)
    monkeypatch.setattr(get_settings(), "mobile_tunnel_enabled", True)
    _connect(client, fake)
    link = _link(client, "clip", _clip())
    assert link["https"] is True and link["url"].startswith("https://gato-azul.trycloudflare.com/api/v1/")

    proc.ended.set()  # o cloudflared caiu: o endereço some e o link volta a não ter HTTPS
    _until(lambda: t.state == "failed")
    assert t.state == "failed" and t.url is None and "caiu" in t.message


def test_tunel_sem_cloudflared(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tunnel, "find_cloudflared", lambda: None)
    t = tunnel.MobileTunnel()
    t.start()
    assert t.state == "missing" and "winget install Cloudflare.cloudflared" in t.message
