"""Vídeos do Studio IA na agenda do TikTok + agendamento automático (cortes e Studio)."""

from __future__ import annotations

from collections.abc import Iterator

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
from app.services.publishing import hashtags, service
from app.services.publishing.scheduler import PublishScheduler
from tests.test_publishing_tiktok import FakeTikTok, _clip, _connect, _due, fake  # noqa: F401


@pytest.fixture(autouse=True)
def _clean() -> Iterator[None]:
    with SessionLocal() as db:
        for model in (
            ScheduledPost,
            AppSetting,
            Clip,
            Transcript,
            MediaAsset,
            ProcessingJob,
            Project,
            GeneratedAsset,
            AnimationScene,
            SourceReference,
            AnimationProject,
        ):
            db.execute(delete(model))
        db.commit()
    yield


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


def _animation(rendered: bool = True, story: bool = True) -> str:
    with SessionLocal() as db:
        p = AnimationProject(
            title="As cartas da floresta",
            input_type="text",
            status="review",
            objective="story",
            visual_style="flat",
            aspect_ratio="9:16",
            target_duration_seconds=60,
            tone="descontraido",
            language="pt-BR",
            rights_confirmed=True,
            script_json={
                "kind": "story",
                "story": {
                    "series": "Cartas",
                    "episode": {"number": 1, "title": "A cabana", "cta": "Comenta o que tem na caixa!"},
                },
            }
            if story
            else None,
        )
        db.add(p)
        db.flush()
        if rendered:
            key = f"animations/{p.id}/video.mp4"
            path = get_settings().storage_path / key
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"\x00" * 2048)
            p.video_storage_key = key
            p.video_duration_seconds = 79.7
            p.render_status = "completed"
        db.commit()
        return p.id


def test_agendar_video_do_studio(client: TestClient) -> None:
    aid = _animation()
    post = client.post(f"/api/v1/publishing/animations/{aid}", json={}).json()
    assert post["kind"] == "studio" and post["animation_id"] == aid and post["clip_id"] is None
    assert post["caption"] == "Cartas | Ep. 1: A cabana Comenta o que tem na caixa!"
    assert post["hashtags"] == ["#cartas", "#floresta", "#historiaanimada", "#animacao", "#fantasia"]
    assert post["clip_title"] == "As cartas da floresta" and post["duration_seconds"] == 79.7
    assert post["project_title"] == "Studio IA: As cartas da floresta"
    assert post["video_url"] == f"/api/v1/animations/{aid}/video"
    # não agenda duas vezes na mesma conta; aparece na lista filtrada pelo projeto do Studio
    again = client.post(f"/api/v1/publishing/animations/{aid}", json={})
    assert again.status_code == 409
    lista = client.get(f"/api/v1/publishing/posts?project_id={aid}").json()
    assert [x["id"] for x in lista["items"]] == [post["id"]]


def test_hashtags_no_maximo_cinco_e_as_do_usuario_tem_vaga() -> None:
    own = ["#Vulcão", "#fyp", "#padaria", "#vulcao", "#historiaanimada", "#humorbr", "#misterio", "#doces"]
    assert hashtags.mix(own, []) == ["#vulcao", "#padaria", "#historiaanimada", "#humorbr", "#misterio"]
    assert hashtags.mix(own, ["#meucanal"])[-1] == "#meucanal" and len(hashtags.mix(own, ["#meucanal"])) == 5
    assert hashtags.mix(["#a"], ["#fyp"]) == ["#a", "#fyp"]  # se o usuário quiser a genérica, ela fica


def test_hashtags_da_ia_e_reserva_quando_ela_falha(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "script_provider", "gemini")
    monkeypatch.setattr(get_settings(), "gemini_api_key", SecretStr("x"))
    p = AnimationProject(title="A padaria", script_json={"brick": {"premise": "Pão.", "mood": "misterio"}})
    ok = '{"subject": ["Vulcão", "pão quente", "x"], "format": "#inventada", "emotions": ["humorbr", "zzz"]}'
    monkeypatch.setattr(hashtags, "generate_text", lambda *a, **k: (ok, "m"))
    assert service.suggest_animation_hashtags(p, []) == ["#vulcao", "#paoquente", "#historiaanimada", "#humorbr"]
    monkeypatch.setattr(hashtags, "generate_text", lambda *a, **k: ("quebrado", "m"))
    assert service.suggest_animation_hashtags(p, [])[:3] == ["#padaria", "#historiaanimada", "#misterio"]


def test_studio_sem_video_nao_agenda(client: TestClient) -> None:
    aid = _animation(rendered=False)
    assert client.post(f"/api/v1/publishing/animations/{aid}", json={}).status_code == 409
    assert client.post("/api/v1/publishing/animations/nao-existe", json={}).status_code == 404


def test_envio_do_video_do_studio(client: TestClient, fake: FakeTikTok) -> None:  # noqa: F811
    _connect(client, fake)
    aid = _animation()
    post = client.post(f"/api/v1/publishing/animations/{aid}", json={}).json()
    _due(post["id"])
    PublishScheduler().tick()
    with SessionLocal() as db:
        sent = db.get(ScheduledPost, post["id"])
        assert sent.status == "sent" and sent.external_id == "pub-1"
        assert service.cover_timestamp_ms(sent) == 1000


def test_studio_pronto_entra_sozinho_na_agenda(client: TestClient, fake: FakeTikTok) -> None:  # noqa: F811
    aid = _animation()
    with SessionLocal() as db:  # sem TikTok conectado: não agenda nada
        assert service.auto_schedule_animation(db, aid) is None
    _connect(client, fake)
    with SessionLocal() as db:
        post = service.auto_schedule_animation(db, aid)
        assert post is not None and post.status == "pending"  # A-1: espera o “Aprovar”
        assert service.auto_schedule_animation(db, aid) is None  # uma vez só
        db.delete(post)  # o usuário tirou da agenda (apagou): não volta sozinho no próximo render
        db.commit()
    with SessionLocal() as db:
        assert service.auto_schedule_animation(db, aid) is None


def test_automatico_desligavel(client: TestClient, fake: FakeTikTok) -> None:  # noqa: F811
    _connect(client, fake)
    s = client.get("/api/v1/publishing/settings").json()
    assert s["auto_schedule"] == {"clips": True, "studio": True}
    res = client.put("/api/v1/publishing/settings", json={**s, "auto_schedule": {"studio": False}}).json()
    assert res["auto_schedule"] == {"clips": True, "studio": False}
    aid = _animation()
    with SessionLocal() as db:
        assert service.auto_schedule_animation(db, aid) is None


def test_cortes_prontos_entram_sozinhos(client: TestClient, fake: FakeTikTok) -> None:  # noqa: F811
    _connect(client, fake)
    clip_id = _clip()
    with SessionLocal() as db:
        project_id = db.get(Clip, clip_id).project_id
        assert service.auto_schedule_clips(db, project_id) == 1
        assert service.auto_schedule_clips(db, project_id) == 0  # já foi para a agenda
    posts = client.get("/api/v1/publishing/posts").json()["items"]
    assert [(p["kind"], p["clip_id"]) for p in posts] == [("clip", clip_id)]


def test_apagar_projeto_do_studio_tira_da_agenda(client: TestClient) -> None:
    aid = _animation()
    client.post(f"/api/v1/publishing/animations/{aid}", json={})
    assert client.delete(f"/api/v1/animations/{aid}").status_code == 204
    with SessionLocal() as db:
        assert db.query(ScheduledPost).count() == 0


# --------------------------------------------------------------------------- Fase A-1: aprovação


def test_automatico_espera_aprovacao_e_nao_posta(client: TestClient, fake: FakeTikTok) -> None:  # noqa: F811
    _connect(client, fake)
    client.put("/api/v1/publishing/kwai", json={"names": ["Meu Kwai"], "mirror": True})
    aid = _animation()
    with SessionLocal() as db:
        post = service.auto_schedule_animation(db, aid)
        pid = post.id
        post.scheduled_at = post.scheduled_at.replace(year=2020)  # a hora já passou
        db.commit()
        assert service.run_due(db) == 0  # pendente nunca vai para o TikTok
    data = client.get("/api/v1/publishing/posts").json()
    assert data["pending_count"] == 1
    assert sorted((p["platform"], p["status"]) for p in data["items"]) == [
        ("kwai", "pending"),
        ("tiktok", "pending"),
    ]
    assert client.post(f"/api/v1/publishing/posts/{pid}/send").json()["error"]["code"] == "not_approved"

    res = client.post(f"/api/v1/publishing/posts/{pid}/approve")
    assert res.status_code == 200
    items = res.json()
    assert {p["status"] for p in items} == {"scheduled"} and len(items) == 2
    assert len({p["scheduled_at"] for p in items}) == 1  # o Kwai acompanha o novo horário do TikTok
    with SessionLocal() as db:
        assert db.get(ScheduledPost, pid).scheduled_at.year > 2020  # ganhou o próximo horário livre
    assert client.post(f"/api/v1/publishing/posts/{pid}/approve").json()["error"]["code"] == "not_pending"


def test_recusar_tira_tiktok_e_kwai(client: TestClient, fake: FakeTikTok) -> None:  # noqa: F811
    _connect(client, fake)
    client.put("/api/v1/publishing/kwai", json={"names": ["Meu Kwai"], "mirror": True})
    with SessionLocal() as db:
        pid = service.auto_schedule_animation(db, _animation()).id
    items = client.post(f"/api/v1/publishing/posts/{pid}/reject").json()
    assert {p["status"] for p in items} == {"cancelled"} and len(items) == 2
    assert client.get("/api/v1/publishing/posts").json()["items"] == []


def test_aprovar_varios_e_desligar_aprovacao(client: TestClient, fake: FakeTikTok) -> None:  # noqa: F811
    _connect(client, fake)
    clip_id = _clip()
    with SessionLocal() as db:
        project_id = db.get(Clip, clip_id).project_id
        assert service.auto_schedule_clips(db, project_id) == 1
        a = service.auto_schedule_animation(db, _animation()).id
    ids = [p["id"] for p in client.get("/api/v1/publishing/posts").json()["items"]]
    assert client.post("/api/v1/publishing/posts/approve", json={"ids": [*ids, a]}).json() == {"approved": 2}

    s = client.get("/api/v1/publishing/settings").json()
    assert s["require_approval"] is True
    s = client.put("/api/v1/publishing/settings", json={**s, "require_approval": False}).json()
    assert s["require_approval"] is False
    with SessionLocal() as db:
        assert service.auto_schedule_animation(db, _animation()).status == "scheduled"


def test_agendar_na_mao_nao_pede_aprovacao(client: TestClient, fake: FakeTikTok) -> None:  # noqa: F811
    _connect(client, fake)
    res = client.post(f"/api/v1/publishing/animations/{_animation()}", json={})
    assert res.status_code == 201 and res.json()["status"] == "scheduled"


# --------------------------------------------------------------------------- Fase A-2: publicar após aprovar


def test_auditado_aprovar_exige_privacidade_e_sai_publico(client, fake, monkeypatch):  # noqa: F811
    monkeypatch.setattr(get_settings(), "tiktok_app_audited", True)
    fake.scope = "user.info.basic,video.upload,video.publish"
    _connect(client, fake)
    with SessionLocal() as db:
        pid = service.auto_schedule_animation(db, _animation()).id
    res = client.post(f"/api/v1/publishing/posts/{pid}/approve")
    assert res.status_code == 422 and res.json()["error"]["code"] == "privacy_required"
    res = client.post(
        f"/api/v1/publishing/posts/{pid}/approve",
        json={"options": {"privacy_level": "PUBLIC_TO_EVERYONE", "allow_comment": True}},
    )
    assert res.status_code == 200 and res.json()[0]["status"] == "scheduled"
    _due(pid)
    PublishScheduler().tick()
    assert fake.direct and fake.direct[0]["privacy_level"] == "PUBLIC_TO_EVERYONE"  # sem privar a conta


def test_sem_auditoria_aprovar_vai_como_rascunho(client, fake):  # noqa: F811
    fake.scope = "user.info.basic,video.upload,video.publish"
    _connect(client, fake)
    with SessionLocal() as db:
        pid = service.auto_schedule_animation(db, _animation()).id
    assert client.post(f"/api/v1/publishing/posts/{pid}/approve").status_code == 200  # um clique
    _due(pid)
    PublishScheduler().tick()
    assert len(fake.uploads) == 1 and fake.direct == []  # caixa de entrada: conta pública ok


def test_aprovar_todos_com_privacidade(client, fake, monkeypatch):  # noqa: F811
    monkeypatch.setattr(get_settings(), "tiktok_app_audited", True)
    fake.scope = "user.info.basic,video.upload,video.publish"
    _connect(client, fake)
    with SessionLocal() as db:
        ids = [service.auto_schedule_animation(db, _animation()).id for _ in range(2)]
    res = client.post("/api/v1/publishing/posts/approve", json={"ids": ids})
    assert res.json()["error"]["code"] == "privacy_required"
    res = client.post(
        "/api/v1/publishing/posts/approve",
        json={"ids": ids, "options": {"privacy_level": "FOLLOWER_OF_CREATOR"}},
    )
    assert res.json() == {"approved": 2}
    with SessionLocal() as db:
        assert {db.get(ScheduledPost, i).post_options_json["privacy_level"] for i in ids} == {
            "FOLLOWER_OF_CREATOR"
        }
