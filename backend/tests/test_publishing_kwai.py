# ruff: noqa: F811 - fixtures do pytest importadas de outros testes
"""K-2: Kwai semiautomático (perfis, gêmeo do post do TikTok, hora de postar, página para o celular).

Nada acessa a internet: o TikTok é simulado e o Kwai não tem API (o usuário posta).
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.publishing import ScheduledPost
from app.services.publishing import kwai
from app.services.publishing.scheduler import PublishScheduler
from app.share_server import create_share_app
from tests.test_publishing_tiktok import (  # noqa: F401 - fixtures reaproveitadas
    FakeTikTok,
    _clean,
    _clip,
    _connect,
    _due,
    client,
    fake,
)


def _perfis(client: TestClient, *names: str, mirror: bool = True) -> dict:
    res = client.put("/api/v1/publishing/kwai", json={"names": list(names), "mirror": mirror})
    assert res.status_code == 200
    return res.json()


def _kwai_posts(client: TestClient, done: bool = False) -> list[dict]:
    items = client.get(f"/api/v1/publishing/posts?include_done={str(done).lower()}").json()["items"]
    return [p for p in items if p["platform"] == "kwai"]


def test_perfis_mantem_o_id_e_ignoram_repetidos(client: TestClient) -> None:
    cfg = _perfis(client, "Meu Kwai", "  meu   kwai ", "Cortes Já")
    assert [p["name"] for p in cfg["profiles"]] == ["Meu Kwai", "Cortes Já"]
    ids = {p["name"]: p["id"] for p in cfg["profiles"]}
    assert ids == {"Meu Kwai": "kw-meu-kwai", "Cortes Já": "kw-cortes-ja"}
    cfg = _perfis(client, "Cortes Já", "Novo")
    assert {p["name"]: p["id"] for p in cfg["profiles"]}["Cortes Já"] == "kw-cortes-ja"  # mesmo id
    cfg = _perfis(client, "Meu Kwai")  # recriado com o mesmo nome: volta o mesmo id (e os posts dele)
    assert cfg["profiles"][0]["id"] == "kw-meu-kwai"
    cfg = _perfis(client, "Meu Kwai", "meu-kwai!")  # nome diferente com o mesmo "slug": id próprio
    assert [p["id"] for p in cfg["profiles"]] == ["kw-meu-kwai", "kw-meu-kwai-2"]
    assert client.put("/api/v1/publishing/kwai", json={"names": [f"p{i}" for i in range(6)]}).status_code == 422


def test_post_do_tiktok_ganha_o_gemeo_no_kwai_e_vira_hora_de_postar(client, fake) -> None:
    _connect(client, fake)
    _perfis(client, "Meu Kwai")
    post = client.post(
        "/api/v1/publishing/posts",
        json={"clip_id": _clip(), "caption": "Golaço no último minuto do jogo de ontem", "hashtags": ["#futebol"]},
    ).json()
    [k] = _kwai_posts(client)
    assert k["scheduled_at"] == post["scheduled_at"] and k["account_name"] == "Meu Kwai"
    assert k["platform_label"] == "Kwai" and k["account_kind"] == "kwai"
    assert len(k["kwai_title"]) <= 30 and k["kwai_title"].endswith("…")
    assert k["kwai_text"] == "Golaço no último minuto do jogo de ontem #futebol"

    with SessionLocal() as db:  # chegou a hora dos dois
        for p in db.query(ScheduledPost).all():
            p.scheduled_at = p.scheduled_at.replace(year=2020)
        db.commit()
    _due(post["id"])
    _due(k["id"])
    PublishScheduler().tick()
    assert len(fake.uploads) == 1  # só o TikTok foi enviado; o Kwai nunca vai para a API do TikTok
    [k] = _kwai_posts(client)
    assert k["status"] == "due" and k["status_label"] == "Hora de postar no Kwai"
    lista = client.get("/api/v1/publishing/posts").json()
    assert lista["due_kwai"] == 1 and lista["due_count"] == 1
    assert client.post(f"/api/v1/publishing/posts/{k['id']}/send").status_code == 409
    feito = client.post(f"/api/v1/publishing/posts/{k['id']}/published").json()
    assert feito["status"] == "published"


def test_espelho_desligado_e_botao_tambem_no_kwai(client, fake) -> None:
    _connect(client, fake)
    _perfis(client, "A", "B", mirror=False)
    post = client.post("/api/v1/publishing/posts", json={"clip_id": _clip()}).json()
    assert _kwai_posts(client) == []
    k = client.post(f"/api/v1/publishing/posts/{post['id']}/kwai", json={}).json()
    assert k["platform"] == "kwai" and k["account_id"] == "kw-a"
    again = client.post(f"/api/v1/publishing/posts/{post['id']}/kwai", json={"profile_id": "kw-a"})
    assert again.status_code == 409
    b = client.post(f"/api/v1/publishing/posts/{post['id']}/kwai", json={"profile_id": "kw-b"})
    assert b.status_code == 201
    assert client.post(f"/api/v1/publishing/posts/{k['id']}/kwai", json={}).status_code == 409
    # editar o post do Kwai: troca de perfil para um que já tem o vídeo é recusada; texto muda
    res = client.patch(f"/api/v1/publishing/posts/{k['id']}", json={"account_id": "kw-b"})
    assert res.status_code == 409
    res = client.patch(f"/api/v1/publishing/posts/{k['id']}", json={"caption": "Novo texto", "delivery": "direct"})
    assert res.status_code == 200 and res.json()["kwai_text"].startswith("Novo texto")


def test_sem_perfil_nao_espelha_e_botao_avisa(client, fake) -> None:
    _connect(client, fake)
    post = client.post("/api/v1/publishing/posts", json={"clip_id": _clip()}).json()
    assert _kwai_posts(client) == []
    res = client.post(f"/api/v1/publishing/posts/{post['id']}/kwai", json={})
    assert res.status_code == 409 and res.json()["error"]["code"] == "kwai_no_profiles"


def test_legenda_longa_corta_no_limite_do_kwai() -> None:
    post = ScheduledPost(caption="palavra " * 300, hashtags_json=["#a", "#b"])
    text = kwai.text_for(post)
    assert len(text) <= kwai.TEXT_MAX and text.endswith("#a #b")


def test_pagina_do_celular_com_token(client, fake) -> None:
    _connect(client, fake)
    _perfis(client, "Meu Kwai")
    client.post("/api/v1/publishing/posts", json={"clip_id": _clip(), "caption": "Olá <b>"})
    [k] = _kwai_posts(client)
    link = client.get(f"/api/v1/publishing/posts/{k['id']}/share").json()
    assert link["lan"] is False and "/publishing/share/" in link["url"]  # servidor do celular desligado
    path = "/" + link["url"].split("/", 3)[3]
    page = client.get(path)
    assert page.status_code == 200 and "Copiar título" in page.text
    assert "Olá &lt;b&gt;" in page.text and "Olá <b>" not in page.text
    video = client.get(f"{path}/video?download=true")
    assert video.status_code == 200 and "attachment" in video.headers["content-disposition"]
    assert client.get(path[:-4] + "0000").status_code == 404  # token errado

    # servidor da rede local: só a página do post existe lá
    lan = TestClient(create_share_app())
    assert lan.get(path).status_code == 200
    assert lan.get("/api/v1/publishing/posts").status_code == 404
    assert lan.get("/api/v1/health").status_code == 404


def test_link_usa_o_ip_da_rede_quando_ligado(client, fake, monkeypatch) -> None:
    _connect(client, fake)
    _perfis(client, "Meu Kwai")
    client.post("/api/v1/publishing/posts", json={"clip_id": _clip()})
    [k] = _kwai_posts(client)
    monkeypatch.setattr(get_settings(), "share_lan_enabled", True)
    monkeypatch.setattr(kwai, "lan_ip", lambda: "192.168.0.10")
    link = client.get(f"/api/v1/publishing/posts/{k['id']}/share").json()
    assert link["lan"] is True and link["url"].startswith("http://192.168.0.10:8001/api/v1/publishing/share/")


def test_qr_code_do_link_do_celular(client, fake) -> None:
    _connect(client, fake)
    _perfis(client, "Meu Kwai")
    client.post("/api/v1/publishing/posts", json={"clip_id": _clip()})
    [k] = _kwai_posts(client)
    link = client.get(f"/api/v1/publishing/posts/{k['id']}/share").json()
    assert link["qr_url"] == f"/api/v1/publishing/posts/{k['id']}/share.svg"
    svg = client.get(link["qr_url"])
    assert svg.status_code == 200 and svg.headers["content-type"].startswith("image/svg+xml")
    assert b"<svg" in svg.content
