# ruff: noqa: F811 - fixtures do pytest importadas de outros testes
"""O mesmo vídeo nunca sai duas vezes no mesmo perfil (TikTok pelo Buffer, Kwai, celular e YouTube)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.core.database import SessionLocal
from app.models.publishing import ScheduledPost
from app.services.publishing import repeats
from tests.test_publishing_buffer import (  # noqa: F401
    P,
    _change,
    _clean,
    _tick,
    _view,
    buf,
    client,
    fake,
    ready,
)
from tests.test_publishing_studio import _animation


def _two_channels(client, ready) -> str:
    """Conta com login no canal c1 e um segundo perfil (c2) só pelo Buffer. Devolve a conta com login."""
    ready.tiktok = [ready.channel("c1", "Zé dos Cortes"), ready.channel("c2", "segundoperfil")]
    return client.post(f"{P}/buffer/check").json()["accounts"][0]["id"]


def _swap(client, account: str, channel: str) -> None:
    client.put(f"{P}/buffer", json={"channel_map": {account: channel}})


def _schedule(client, video: str, account: str | None = None):  # noqa: ANN202
    return client.post(f"{P}/animations/{video}", json={"account_id": account} if account else {})


def _approve(client, post: dict):  # noqa: ANN202
    return client.post(f"{P}/posts/{post['id']}/approve", json={})


def _copy(post_id: str, **values: object) -> str:
    """Cria o repetido direto no banco, como os que já existiam antes da trava."""
    with SessionLocal() as db:
        old = db.get(ScheduledPost, post_id)
        fields = (
            "clip_id",
            "project_id",
            "animation_id",
            "platform",
            "account_id",
            "caption",
            "scheduled_at",
        )
        new = ScheduledPost(**{**{f: getattr(old, f) for f in fields}, "status": "pending", **values})
        db.add(new)
        db.commit()
        return new.id


def test_trocar_o_canal_nao_abre_caminho_para_repetir(client, ready) -> None:
    """O caso real: o vídeo saiu pelo c1, a conta passou para o c2 e o c1 virou “conta só do Buffer”."""
    account, video = _two_channels(client, ready), _animation()
    first = _schedule(client, video).json()
    _approve(client, first)
    _tick()
    _swap(client, account, "c2")
    again = _schedule(client, video, "buffer:c1")
    assert again.status_code == 409 and again.json()["error"]["code"] == "repeated"
    assert "Zé dos Cortes" in again.json()["error"]["message"]
    other = _schedule(client, video, account)  # a mesma conta agora leva a outro perfil: pode
    assert other.status_code == 201, other.text


def test_ja_publicado_so_volta_se_apagar_o_historico(client, ready) -> None:
    video = _animation()
    post = _schedule(client, video).json()
    _change(post["id"], status="published", done_at=datetime.now(UTC))
    res = _schedule(client, video)
    assert res.status_code == 409 and "já saiu" in res.json()["error"]["message"]
    client.delete(f"{P}/posts/{post['id']}")
    assert _schedule(client, video).status_code == 201


def test_repetido_antigo_nao_e_aprovado_nem_enviado(client, ready) -> None:
    first = _schedule(client, _animation()).json()
    _approve(client, first)
    _tick()
    twin = _copy(first["id"])
    assert _approve(client, {"id": twin}).status_code == 409
    client.post(f"{P}/posts/approve", json={"ids": [twin]})  # “Aprovar todos” pula e explica
    view = _view(client, twin)
    assert view["status"] == "pending" and "só sai uma vez" in view["last_error"]
    _change(twin, status="scheduled")  # mesmo que tenha passado da aprovação
    assert client.post(f"{P}/posts/{twin}/send", json={}).status_code == 409
    _tick()
    assert len(ready.posts) == 1


def test_conta_trocada_depois_de_aprovar_e_barrada_no_envio(client, ready) -> None:
    account, video = _two_channels(client, ready), _animation()
    second = _schedule(client, video, "buffer:c2").json()
    _approve(client, second)
    _tick()
    first = _schedule(client, video).json()
    _swap(client, account, "c2")  # agora os dois levam ao c2
    assert _approve(client, first).status_code == 409
    _tick()
    assert [p["channel"] for p in ready.posts.values()] == ["c2"]


def test_ultima_conferencia_na_hora_do_envio(client, ready) -> None:
    first = _schedule(client, _animation()).json()
    _approve(client, first)
    with SessionLocal() as db:
        approved = dict(db.get(ScheduledPost, first["id"]).post_options_json)
    later = datetime.now(UTC) + timedelta(days=2)
    twin = _copy(first["id"], status="scheduled", scheduled_at=later, post_options_json=approved)
    _tick()
    _tick()
    assert _view(client, first["id"])["status"] == "queued" and len(ready.posts) == 1
    view = _view(client, twin)
    assert view["status"] == "pending" and "só sai uma vez" in view["last_error"]


def test_kwai_e_celular_tambem(client, ready) -> None:
    client.put(f"{P}/kwai", json={"names": ["Um", "Dois"], "mirror": False})
    um, dois = (p["id"] for p in client.get(f"{P}/kwai").json()["profiles"])
    video = _animation()
    url = f"{P}/kwai/videos/studio/{video}"
    post = client.post(url, json={"profile_id": um}).json()
    client.post(f"{P}/posts/{post['id']}/published", json={})
    assert client.post(url, json={"profile_id": um}).status_code == 409
    assert client.post(url, json={"profile_id": dois}).status_code == 201  # outro perfil: pode
    link = client.get(f"{P}/mobile/link?kind=studio&id={video}").json()["url"]
    page = "/" + link.split("/", 3)[3]
    assert client.post(f"{page}/start", json={"dest": um}).status_code == 409
    assert client.post(f"{page}/start", json={"dest": dois}).status_code == 200


def test_perfil_do_publicado_vem_do_link(client, ready) -> None:
    """Posts antigos, sem o canal gravado, são reconhecidos pelo @ do link."""
    account = _two_channels(client, ready)
    post = _schedule(client, _animation()).json()
    _change(post["id"], status="published", post_url="https://tiktok.com/@segundoperfil/video/1")
    with SessionLocal() as db:
        assert repeats.profile(db, db.get(ScheduledPost, post["id"])) == "canal:c2"
        assert repeats.account_profile(db, "tiktok", account) == "canal:c1"
