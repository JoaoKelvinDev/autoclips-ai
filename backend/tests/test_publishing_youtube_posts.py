"""Fase Y-2: Shorts na Agenda (aprovar, enviar privado, marcar horário, editar e tirar). YouTube simulado."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.types import utcnow
from app.main import app
from app.models.animations import AnimationProject
from app.models.publishing import AppSetting, ScheduledPost
from app.providers.publishing import youtube as yt
from app.services.publishing import buffer, service, youtube_account, youtube_posts

BASE = "/api/v1/publishing"


class FakeYouTube:
    """Canal de mentira: guarda os vídeos e a situação de cada um."""

    def __init__(self) -> None:
        self.videos: dict[str, dict] = {}
        self.sessions = 0
        self.resumed = 0
        self.probed: str | None = None
        self.fail: dict[str, yt.YouTubeError] = {}

    def _maybe(self, name: str) -> None:
        if name in self.fail:
            raise self.fail.pop(name)

    def open_upload(self, token, video, **meta):  # noqa: ANN001, ANN003, ANN201
        self._maybe("open_upload")
        assert meta["privacy"] == "private"  # nunca sobe público
        self.sessions += 1
        return f"https://upload.test/{self.sessions}"

    def send(self, token, session, video, *, resume=False):  # noqa: ANN001, ANN201
        self._maybe("send")
        self.resumed += resume
        video_id = f"vid{len(self.videos) + 1}"
        self.videos[video_id] = {"privacyStatus": "private", "uploadStatus": "uploaded"}
        return video_id

    def update(self, token, video_id, *, publish_at=None, privacy="private", **meta):  # noqa: ANN001, ANN003, ANN201
        self._maybe("update")
        item = self.videos[video_id]
        item.pop("publishAt", None)
        item["privacyStatus"] = privacy
        item["meta"] = meta
        if publish_at:
            item["publishAt"] = publish_at.astimezone(UTC).isoformat()

    def video_status(self, token, video_id):  # noqa: ANN001, ANN201
        self._maybe("video_status")
        return self.videos.get(video_id)

    def probe(self, token, session, size):  # noqa: ANN001, ANN201
        assert size == len(b"video")
        return self.probed

    def delete(self, token, video_id):  # noqa: ANN001, ANN201
        self._maybe("delete")
        del self.videos[video_id]


def _save_account(db, channel: str) -> None:  # noqa: ANN001
    data = {
        "channel": {"id": channel, "title": f"Canal {channel}"},
        "refresh_token": "r",
        "access_token": "t",
        "expires_at": (utcnow() + timedelta(hours=1)).isoformat(),
    }
    youtube_account._save(db, data)


@pytest.fixture(autouse=True)
def fake(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeYouTube]:
    item = FakeYouTube()
    monkeypatch.setattr(youtube_account, "client_factory", lambda: item)
    with SessionLocal() as db:
        _save_account(db, "A")
    yield item
    with SessionLocal() as db:
        db.execute(delete(ScheduledPost))
        for key in (youtube_account.KEY, youtube_posts.SETTINGS_KEY):
            row = db.get(AppSetting, key)
            if row:
                db.delete(row)
        db.commit()


@pytest.fixture
def client() -> Iterator[TestClient]:
    yield TestClient(app)  # sem o agendador em segundo plano: os testes chamam run/poll


@pytest.fixture
def animation() -> Iterator[str]:
    folder = get_settings().storage_path
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "yt-post.mp4").write_bytes(b"video")
    with SessionLocal() as db:
        item = AnimationProject(
            title="A Barraca do Meu Pai",
            input_type="topic",
            objective="entreter",
            visual_style="frutas_reais",
            target_duration_seconds=30,
            video_storage_key="yt-post.mp4",
            video_duration_seconds=32,
            render_status="completed",
        )
        db.add(item)
        db.commit()
        key = item.id
    yield key
    with SessionLocal() as db:
        db.execute(delete(ScheduledPost))
        item = db.get(AnimationProject, key)
        if item:
            db.delete(item)
        db.commit()


def _schedule(client: TestClient, animation: str, **body: object) -> dict:
    res = client.post(f"{BASE}/youtube/animations/{animation}", json=body)
    assert res.status_code == 201, res.text
    return res.json()


def _approve(client: TestClient, post: dict) -> None:
    res = client.post(f"{BASE}/posts/{post['id']}/approve", json={})
    assert res.status_code == 200, res.text


def _run(now: datetime | None = None) -> None:
    with SessionLocal() as db:
        youtube_posts.run(db, now)


def _poll(now: datetime) -> None:
    with SessionLocal() as db:
        youtube_posts.poll(db, now)


def _get(post: dict) -> ScheduledPost:
    with SessionLocal() as db:
        return db.get(ScheduledPost, post["id"])


def _queued(client: TestClient, animation: str) -> dict:
    post = _schedule(client, animation)
    _approve(client, post)
    _run()
    assert _get(post).status == "queued"
    return post


def test_nasce_aguardando_e_nada_sobe_sem_aprovar(client, fake, animation):
    before = client.get(f"{BASE}/posts").json()["pending_count"]
    post = _schedule(client, animation)
    assert (post["status"], post["youtube_title"]) == ("pending", "A Barraca do Meu Pai")
    assert (post["platform_label"], post["account_name"]) == ("YouTube Shorts", "Canal A")
    _run()
    assert fake.videos == {}
    assert client.post(f"{BASE}/posts/{post['id']}/send").status_code == 409
    assert client.get(f"{BASE}/posts").json()["pending_count"] == before + 1


def test_usa_o_texto_ja_revisado_do_tiktok(client, animation):
    with SessionLocal() as db:
        db.add(
            ScheduledPost(
                animation_id=animation,
                platform="tiktok",
                scheduled_at=utcnow(),
                caption="O pai dele construiu tudo.",
                hashtags_json=["#frutas"],
                status="published",
            )
        )
        db.commit()
    post = _schedule(client, animation)
    assert (post["caption"], post["hashtags"]) == ("O pai dele construiu tudo.", ["#frutas"])


def test_aprovado_sobe_privado_com_horario_e_aviso_de_ia(client, fake, animation):
    post = _queued(client, animation)
    video = fake.videos["vid1"]
    assert video["privacyStatus"] == "private"
    assert datetime.fromisoformat(video["publishAt"]) == _get(post).scheduled_at
    assert video["meta"]["ai_generated"] is True
    view = client.get(f"{BASE}/posts").json()["items"][0]
    assert (view["status_label"], view["send_via"]) == ("Agendado no YouTube", None)
    _run()
    assert len(fake.videos) == 1  # não envia de novo


def test_aprovar_o_youtube_nao_aprova_o_tiktok(client, animation):
    with SessionLocal() as db:
        tiktok = ScheduledPost(
            animation_id=animation, platform="tiktok", scheduled_at=utcnow(), status="pending"
        )
        db.add(tiktok)
        db.commit()
        tiktok_id = tiktok.id
    post = _schedule(client, animation)
    _approve(client, post)
    assert _get({"id": tiktok_id}).status == "pending"
    with SessionLocal() as db:
        assert service._group(db, db.get(ScheduledPost, tiktok_id), "scheduled") == []


def test_depois_do_horario_confirma_que_ficou_publico(client, fake, animation):
    post = _queued(client, animation)
    later = _get(post).scheduled_at + timedelta(minutes=3)
    _poll(later)
    assert _get(post).status == "queued"  # ainda privado: continua esperando
    fake.videos["vid1"] = {"privacyStatus": "public"}
    _poll(later + timedelta(minutes=6))
    done = _get(post)
    assert (done.status, done.post_url) == ("published", "https://www.youtube.com/shorts/vid1")
    again = client.post(f"{BASE}/youtube/animations/{animation}", json={})
    assert again.json()["error"]["code"] == "already_published"


def test_editar_o_que_ja_esta_no_canal_muda_la_tambem(client, fake, animation):
    post = _queued(client, animation)
    when = (datetime.now() + timedelta(days=3)).strftime("%Y-%m-%dT%H:%M")
    res = client.patch(
        f"{BASE}/posts/{post['id']}",
        json={"title": "Título novo", "scheduled_at": when, "options": {"ai_generated": False}},
    )
    assert (res.json()["youtube_title"], res.json()["status"]) == ("Título novo", "queued")
    video = fake.videos["vid1"]
    assert (video["meta"]["title"], video["meta"]["ai_generated"]) == ("Título novo", False)
    assert datetime.fromisoformat(video["publishAt"]) == _get(post).scheduled_at
    fake.fail["update"] = yt.YouTubeError("network", "Sem conexão.")
    res = client.patch(f"{BASE}/posts/{post['id']}", json={"title": "Outro"})
    assert res.status_code == 502
    assert _get(post).post_options_json["title"] == "Título novo"  # nada mudou aqui


def test_tirar_da_agenda_apaga_so_o_que_nao_e_publico(client, fake, animation):
    post = _queued(client, animation)
    fake.fail["delete"] = yt.YouTubeError("network", "Sem conexão.")
    assert client.post(f"{BASE}/posts/{post['id']}/cancel").status_code == 502
    assert _get(post).status == "queued"
    assert client.post(f"{BASE}/posts/{post['id']}/cancel").json()["status"] == "cancelled"
    assert fake.videos == {}

    other = _queued(client, animation)
    fake.videos["vid1"] = {"privacyStatus": "public"}
    assert client.post(f"{BASE}/posts/{other['id']}/cancel").status_code == 409
    assert _get(other).status == "published"
    assert "vid1" in fake.videos


def test_publicar_agora(client, fake, animation):
    post = _queued(client, animation)
    assert client.post(f"{BASE}/posts/{post['id']}/send").json()["status"] == "published"
    assert fake.videos["vid1"]["privacyStatus"] == "public"


def test_queda_no_envio_continua_sem_duplicar(client, fake, animation):
    post = _schedule(client, animation)
    _approve(client, post)
    fake.fail["send"] = yt.YouTubeError("upload", "Caiu.")
    _run()
    assert (_get(post).status, fake.videos) == ("scheduled", {})
    _run()
    assert fake.videos == {}  # espera o intervalo
    _run(utcnow() + timedelta(minutes=6))
    assert (_get(post).status, fake.resumed, fake.sessions) == ("queued", 1, 1)


def test_subiu_mas_o_horario_falhou_nao_sobe_de_novo(client, fake, animation):
    post = _schedule(client, animation)
    _approve(client, post)
    fake.fail["update"] = yt.YouTubeError("backendError", "Erro no YouTube.")
    _run()
    assert _get(post).status == "scheduled"
    assert fake.videos["vid1"]["privacyStatus"] == "private"
    _run(utcnow() + timedelta(minutes=6))
    assert (_get(post).status, list(fake.videos)) == ("queued", ["vid1"])


def test_cancelar_depois_de_queda_apaga_o_que_terminou_la(client, fake, animation):
    post = _schedule(client, animation)
    _approve(client, post)
    fake.fail["send"] = yt.YouTubeError("upload", "Caiu.")
    _run()
    fake.videos["perdido"] = {"privacyStatus": "private"}
    fake.probed = "perdido"
    assert client.post(f"{BASE}/posts/{post['id']}/cancel").status_code == 200
    assert fake.videos == {}


def test_atrasado_ganha_outro_horario_em_vez_de_sair_fora_de_hora(client, fake, animation):
    post = _schedule(client, animation)
    _approve(client, post)
    with SessionLocal() as db:
        item = db.get(ScheduledPost, post["id"])
        item.scheduled_at = utcnow() - timedelta(hours=5)
        db.commit()
    _run()
    assert _get(post).scheduled_at > utcnow()
    assert fake.videos["vid1"]["privacyStatus"] == "private"


def test_video_ou_canal_trocado_pede_nova_aprovacao(client, fake, animation):
    post = _schedule(client, animation)
    _approve(client, post)
    (get_settings().storage_path / "yt-post.mp4").write_bytes(b"outro video")
    _run()
    assert (_get(post).status, fake.videos) == ("pending", {})
    _approve(client, post)
    with SessionLocal() as db:
        _save_account(db, "B")
    _run()
    assert (_get(post).status, fake.videos) == ("pending", {})


def test_canal_trocado_nao_da_o_video_agendado_como_apagado(client, fake, animation):
    post = _queued(client, animation)
    with SessionLocal() as db:
        _save_account(db, "B")
    _poll(_get(post).scheduled_at + timedelta(hours=1))
    assert _get(post).status == "queued"
    assert client.post(f"{BASE}/posts/{post['id']}/cancel").status_code == 502


def test_mudancas_feitas_no_youtube_studio(client, fake, animation):
    post = _queued(client, animation)
    moved = _get(post).scheduled_at + timedelta(hours=4)
    fake.videos["vid1"]["publishAt"] = moved.isoformat()
    _poll(utcnow() + timedelta(minutes=10))
    assert _get(post).scheduled_at == moved
    fake.videos["vid1"].pop("publishAt")
    _poll(moved + timedelta(minutes=5))
    item = _get(post)
    assert item.status == "failed"
    client.delete(f"{BASE}/posts/{post['id']}")
    assert "vid1" in fake.videos  # o vídeo agora é do usuário: o app não apaga


def test_cota_espera_e_recusa_falha(client, fake, animation):
    post = _schedule(client, animation)
    _approve(client, post)
    fake.fail["open_upload"] = yt.YouTubeError("quotaExceeded", "A cota acabou.")
    _run()
    assert _get(post).status == "scheduled"
    fake.fail["open_upload"] = yt.YouTubeError("forbidden", "Sem permissão.")
    _run(utcnow() + timedelta(hours=2))
    assert (_get(post).status, "Sem permissão" in _get(post).last_error) == ("failed", True)


def test_filas_separadas_do_tiktok_e_do_buffer(client, fake, animation):
    saved = client.put(
        f"{BASE}/youtube/settings",
        json={"windows": {str(d): ["15:00"] for d in range(7)}, "max_per_day": 1},
    )
    assert saved.status_code == 200
    post = _queued(client, animation)
    assert post["local_time"].endswith("15:00")
    with SessionLocal() as db:
        item = db.get(ScheduledPost, post["id"])
        assert buffer.holds(item) is False
        assert service._active_times(db) == []  # não ocupa vaga do TikTok
        assert buffer.poll(db, item.scheduled_at + timedelta(hours=1)) == 0
        service.run_due(db, item.scheduled_at + timedelta(hours=1))
    assert _get(post).status == "queued"
    bad = {"windows": {"0": ["25:00"]}, "max_per_day": 1}
    assert client.put(f"{BASE}/youtube/settings", json=bad).status_code == 422


def test_apagar_o_projeto_tira_o_agendado_do_canal(client, fake, animation):
    _queued(client, animation)
    assert client.delete(f"/api/v1/animations/{animation}").status_code == 204
    assert fake.videos == {}


def test_formato_enviado_a_api():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(204 if request.method == "DELETE" else 200, json=None)

    api = yt.YouTubeClient("id", "s", httpx.Client(transport=httpx.MockTransport(handler)))
    when = datetime(2027, 1, 5, 22, 0, tzinfo=UTC)
    api.update("t", "v1", title="T", tags=["#a", "x" * 300, "y" * 300], publish_at=when, privacy="public")
    body = json.loads(seen[0].content)
    assert body["id"] == "v1"
    assert (body["status"]["privacyStatus"], body["status"]["publishAt"]) == (
        "private",
        "2027-01-05T22:00:00Z",
    )
    assert body["snippet"]["tags"] == ["a", "x" * 300]
    api.delete("t", "v1")
    assert (seen[1].method, seen[1].url.params["id"]) == ("DELETE", "v1")


def test_repetido_no_mesmo_canal_nao_e_aprovado(client, animation) -> None:
    post = _schedule(client, animation)
    with SessionLocal() as db:
        old = db.get(ScheduledPost, post["id"])
        twin = ScheduledPost(
            animation_id=old.animation_id,
            platform="youtube",
            account_id=old.account_id,
            caption="x",
            scheduled_at=old.scheduled_at,
            status="published",
        )
        db.add(twin)
        db.commit()
    res = client.post(f"{BASE}/posts/{post['id']}/approve", json={})
    assert res.status_code == 409 and res.json()["error"]["code"] == "repeated"
