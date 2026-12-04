"""Fase P-1: agenda de publicação dos cortes no TikTok (horários, fila, legenda, agendador)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.core.database import SessionLocal
from app.main import app
from app.models.clips import Clip
from app.models.projects import MediaAsset, ProcessingJob, Project
from app.models.publishing import AppSetting, ScheduledPost
from app.models.transcripts import Transcript
from app.services.publishing import service
from app.services.publishing.scheduler import PublishScheduler

BRT = ZoneInfo("America/Sao_Paulo")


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


def _project(n: int = 3, rendered: bool = True) -> tuple[str, list[str]]:
    with SessionLocal() as db:
        p = Project(title="Podcast do Zé", source_type="upload", status="clips_ready", rights_confirmed=True)
        db.add(p)
        db.flush()
        ids = []
        for i in range(n):
            asset = MediaAsset(
                project_id=p.id,
                asset_type="clip_video",
                storage_key=f"x/{i}.mp4",
                mime_type="video/mp4",
                size_bytes=10,
            )
            db.add(asset)
            db.flush()
            c = Clip(
                project_id=p.id,
                rank=i + 1,
                start_seconds=i * 50,
                end_seconds=i * 50 + 40,
                duration_seconds=40,
                score=0.9 - i / 10,
                selection_reason="bom",
                suggested_title=f"Você sabia disso sobre investimentos {i}?",
                transcript_text="...",
                words_json=[],
                intent="balanced",
                provider="heuristic",
                render_status="rendered" if rendered else "pending",
                video_asset_id=asset.id if rendered else None,
            )
            db.add(c)
            db.flush()
            ids.append(c.id)
        db.commit()
        return p.id, ids


def _local(dt: str) -> datetime:
    return datetime.fromisoformat(dt).replace(tzinfo=BRT)


def test_horarios_respeitam_faixas_teto_e_intervalo(monkeypatch):
    # quarta-feira 03/12/2026, 13:00 em Brasília: a faixa das 12:00 já passou
    now = _local("2026-12-02T13:00").astimezone(UTC)
    monkeypatch.setattr(service, "utcnow", lambda: now)
    with SessionLocal() as db:
        prefs = {**service.DEFAULT_SETTINGS, "max_per_day": 2}
        slots = [s.astimezone(BRT) for s in service.next_free_slots(db, 4, taken=[], prefs=prefs)]
    assert [s.strftime("%a %H:%M") for s in slots] == ["Wed 18:30", "Wed 21:00", "Thu 12:00", "Thu 18:30"]
    with SessionLocal() as db:
        ocupado = [_local("2026-12-02T18:00").astimezone(UTC)]  # 30 min antes da faixa das 18:30
        slots = service.next_free_slots(db, 1, taken=ocupado, prefs=service.DEFAULT_SETTINGS)
    assert slots[0].astimezone(BRT).strftime("%H:%M") == "21:00"  # intervalo mínimo de 2 h


def test_preferencias_validadas(client):
    s = client.get("/api/v1/publishing/settings").json()
    assert s["timezone"] == "America/Sao_Paulo" and s["windows"]["0"] == ["12:00", "18:30", "21:00"]
    bad = client.put("/api/v1/publishing/settings", json={**s, "windows": {"0": ["25:00"]}})
    assert bad.status_code == 422
    novo = {
        **s,
        "windows": {**s["windows"], "6": []},
        "max_per_day": 1,
        "default_hashtags": ["humor", "#humor", "#br"],
    }
    res = client.put("/api/v1/publishing/settings", json=novo).json()
    assert (
        res["windows"]["6"] == [] and res["max_per_day"] == 1 and res["default_hashtags"] == ["#humor", "#br"]
    )


def test_agendar_corte_com_legenda_sugerida(client):
    _, (clip, *_rest) = _project()
    post = client.post("/api/v1/publishing/posts", json={"clip_id": clip}).json()
    assert post["status"] == "scheduled" and post["platform"] == "tiktok" and post["mode"] == "manual"
    assert post["caption"].startswith("Você sabia disso")
    assert "#investimentos" in post["hashtags"] and "#fyp" in post["hashtags"]
    assert post["full_caption"].endswith("#paravoce")
    assert datetime.fromisoformat(post["scheduled_at"]) > datetime.now(UTC)
    dup = client.post("/api/v1/publishing/posts", json={"clip_id": clip})
    assert dup.status_code == 409


def test_legenda_e_hashtags_da_ia_quando_ela_avaliou_o_corte(client):
    _, (clip, *_rest) = _project()
    with SessionLocal() as db:
        c = db.get(Clip, clip)
        c.score_breakdown_json = {
            "llm": {
                "caption": "Esse erro custa caro.  Você faz isso?",
                "hashtags": ["#investimento", "rendafixa"],
            }
        }
        db.commit()
    post = client.post("/api/v1/publishing/posts", json={"clip_id": clip}).json()
    assert post["caption"] == "Esse erro custa caro. Você faz isso?"
    assert post["hashtags"][:2] == ["#investimento", "#rendafixa"] and "#fyp" in post["hashtags"]


def test_nao_agenda_corte_sem_video(client):
    _, (clip,) = _project(1, rendered=False)
    res = client.post("/api/v1/publishing/posts", json={"clip_id": clip})
    assert res.status_code == 409 and "Gere o vídeo" in res.json()["error"]["message"]


def test_horario_escolhido_em_hora_local(client):
    _, (clip,) = _project(1)
    quando = (datetime.now(BRT) + timedelta(days=2)).replace(hour=19, minute=45, second=0, microsecond=0)
    post = client.post(
        "/api/v1/publishing/posts",
        json={
            "clip_id": clip,
            "scheduled_at": quando.strftime("%Y-%m-%dT%H:%M"),
            "caption": "Meu texto",
            "hashtags": ["a b"],
        },
    ).json()
    assert post["local_time"] == quando.strftime("%Y-%m-%dT%H:%M") and post["caption"] == "Meu texto"
    assert post["hashtags"] == ["#ab"]
    passado = client.post(
        "/api/v1/publishing/posts", json={"clip_id": clip, "scheduled_at": "2020-01-01T10:00"}
    )
    assert passado.status_code in (409, 422)


def test_agendar_todos_distribui_sem_repetir(client):
    pid, ids = _project(4)
    res = client.post(f"/api/v1/publishing/projects/{pid}", json={})
    assert res.status_code == 201
    posts = res.json()
    assert [p["clip_id"] for p in posts] == ids  # pela ordem de potencial
    horarios = sorted(datetime.fromisoformat(p["scheduled_at"]) for p in posts)
    assert all(b - a >= timedelta(minutes=120) for a, b in zip(horarios, horarios[1:], strict=False))
    de_novo = client.post(f"/api/v1/publishing/projects/{pid}", json={})
    assert de_novo.status_code == 409  # todos já estão na agenda


def test_editar_cancelar_e_marcar_postado(client):
    _, (a, b) = _project(2)
    pa = client.post("/api/v1/publishing/posts", json={"clip_id": a}).json()
    pb = client.post("/api/v1/publishing/posts", json={"clip_id": b}).json()
    ed = client.patch(
        f"/api/v1/publishing/posts/{pa['id']}", json={"caption": "Novo", "hashtags": ["#x"]}
    ).json()
    assert ed["full_caption"] == "Novo #x"
    assert client.post(f"/api/v1/publishing/posts/{pa['id']}/cancel").json()["status"] == "cancelled"
    assert client.post(f"/api/v1/publishing/posts/{pb['id']}/published").json()["status"] == "published"
    lista = client.get("/api/v1/publishing/posts").json()
    assert lista["items"] == [] and lista["connected"] is False
    tudo = client.get("/api/v1/publishing/posts?include_done=true").json()
    assert {p["status"] for p in tudo["items"]} == {"cancelled", "published"}
    # cancelado sai da agenda: o corte pode ser agendado de novo
    assert client.post("/api/v1/publishing/posts", json={"clip_id": a}).status_code == 201


def test_agendador_marca_hora_de_postar(client):
    _, (clip,) = _project(1)
    post = client.post("/api/v1/publishing/posts", json={"clip_id": clip}).json()
    with SessionLocal() as db:
        row = db.get(ScheduledPost, post["id"])
        row.scheduled_at = datetime.now(UTC) - timedelta(minutes=1)
        db.commit()
    assert PublishScheduler().tick() == 1
    lista = client.get("/api/v1/publishing/posts").json()
    assert lista["due_count"] == 1 and lista["items"][0]["status_label"] == "Hora de postar"
    # remarcar para o futuro volta para a fila
    futuro = (datetime.now(BRT) + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M")
    again = client.patch(f"/api/v1/publishing/posts/{post['id']}", json={"scheduled_at": futuro}).json()
    assert again["status"] == "scheduled" and again["due_at"] is None


def test_apagar_corte_remove_da_agenda(client):
    _, (clip,) = _project(1)
    client.post("/api/v1/publishing/posts", json={"clip_id": clip})
    assert client.delete(f"/api/v1/clips/{clip}").status_code == 204
    with SessionLocal() as db:
        assert db.query(ScheduledPost).count() == 0
    pid, (outro,) = _project(1)
    client.post("/api/v1/publishing/posts", json={"clip_id": outro})
    assert client.delete(f"/api/v1/projects/{pid}").status_code == 204
    with SessionLocal() as db:
        assert db.query(ScheduledPost).count() == 0
