from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.core.database import SessionLocal
from app.core.errors import AppError
from app.main import app
from app.models.clips import Clip
from app.models.projects import MediaAsset, ProcessingJob, Project
from app.models.transcripts import Transcript
from app.services import clips as clips_service
from app.services.clip_editing import snap_bounds
from app.services.rendering import restore_status

PODCAST = json.loads(
    (Path(__file__).parent / "fixtures" / "podcast_pt_whisper.json").read_text(encoding="utf-8")
)
WORDS = sorted(
    ({"start": w["start"], "end": w["end"], "word": w["word"]} for s in PODCAST for w in s["words"]),
    key=lambda w: w["start"],
)


@pytest.fixture(autouse=True)
def _clean(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(clips_service, "rescorer_factory", lambda intent: None)
    with SessionLocal() as db:
        for model in (Clip, Transcript, MediaAsset, ProcessingJob, Project):
            db.execute(delete(model))
        db.commit()
    yield


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


def _project_with_clips() -> tuple[str, list[str]]:
    with SessionLocal() as db:
        p = Project(
            title="Podcast",
            source_type="upload",
            status="transcribed",
            rights_confirmed=True,
            settings_json=clips_service.validate_settings(
                {"clip_count": 3, "min_seconds": 12, "ideal_seconds": 25, "max_seconds": 45}
            ),
        )
        db.add(p)
        db.flush()
        db.add(
            MediaAsset(
                project_id=p.id,
                asset_type="original",
                storage_key=f"projects/{p.id}/original.mp4",
                mime_type="video/mp4",
                size_bytes=1,
                duration_seconds=95.0,
                metadata_json={"has_audio": True},
            )
        )
        db.add(
            Transcript(
                project_id=p.id,
                language="pt",
                full_text="x",
                segments_json=PODCAST,
                word_count=197,
                provider="faster_whisper",
                model_name="small",
                params_json={},
            )
        )
        db.commit()
        db.refresh(p)
        clips_service.analyze(db, p)
        db.commit()
        ids = [c.id for c in sorted(p.clips, key=lambda c: c.rank)]
        return p.id, ids


def _word_at(t: float) -> dict:
    return next(w for w in WORDS if w["start"] <= t <= w["end"])


# --------------------------------------------------------------- encaixe nas palavras
def test_snap_never_cuts_words() -> None:
    w1 = WORDS[40]
    w2 = WORDS[80]
    mid1 = (w1["start"] + w1["end"]) / 2
    mid2 = (w2["start"] + w2["end"]) / 2
    s, e = snap_bounds(mid1, mid2, WORDS, 95.0)
    assert s <= w1["start"] and e >= w2["end"]
    for w in WORDS:
        assert not (w["start"] < s < w["end"]) and not (w["start"] < e < w["end"])


@pytest.mark.parametrize(
    ("start", "end", "code"), [(10, 11, "too_short"), (0, 500, "too_long"), (20, 10, "invalid_range")]
)
def test_snap_limits(start: float, end: float, code: str) -> None:
    with pytest.raises(AppError) as exc:
        snap_bounds(start, end, WORDS, None if code == "too_long" else 95.0)
    assert exc.value.code == code


def test_snap_respects_media_duration() -> None:
    _, e = snap_bounds(80, 200, WORDS, 90.0)
    assert e == 90.0


# --------------------------------------------------------------- API
def test_adjust_bounds_and_title(client: TestClient) -> None:
    pid, ids = _project_with_clips()
    clip = client.get(f"/api/v1/clips/{ids[0]}").json()
    new_end = clip["end_seconds"] + 6
    res = client.patch(
        f"/api/v1/clips/{ids[0]}", json={"end_seconds": new_end, "suggested_title": "  Senhas: o erro  "}
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["suggested_title"] == "Senhas: o erro"
    assert data["end_seconds"] >= new_end - 0.3 and data["duration_seconds"] == pytest.approx(
        data["end_seconds"] - data["start_seconds"], abs=0.01
    )
    assert data["words"][0]["start"] >= 0 and data["words"][-1]["end"] <= data["duration_seconds"] + 0.01
    assert len(data["transcript_text"]) > len(clip["transcript_text"])
    assert data["render_status"] == "pending"
    assert client.patch(f"/api/v1/clips/{ids[0]}", json={"suggested_title": " "}).status_code == 422
    assert (
        client.patch(f"/api/v1/clips/{ids[0]}", json={"end_seconds": data["start_seconds"] + 1}).status_code
        == 422
    )


def test_edit_after_render_marks_outdated(client: TestClient) -> None:
    pid, ids = _project_with_clips()
    with SessionLocal() as db:
        asset = MediaAsset(
            project_id=pid,
            asset_type="clip",
            storage_key="x",
            mime_type="video/mp4",
            size_bytes=1,
            metadata_json={"clip_id": ids[0]},
        )
        db.add(asset)
        db.flush()
        clip = db.get(Clip, ids[0])
        clip.render_status = "rendered"
        clip.video_asset_id = asset.id
        db.commit()
    data = client.patch(f"/api/v1/clips/{ids[0]}", json={"start_seconds": 13.0}).json()
    assert data["render_status"] == "outdated" and data["has_video"] is True


def test_caption_editing_preserved_when_extending(client: TestClient) -> None:
    pid, ids = _project_with_clips()
    blocks = client.get(f"/api/v1/clips/{ids[0]}/captions").json()
    assert blocks["captions_edited"] is False and len(blocks["blocks"]) >= 3
    edited = blocks["blocks"]
    edited[0]["text"] = "Você sabia que 80% das contas hackeadas"  # muda palavras e quantidade
    edited[1]["text"] = ""  # apaga um bloco: trecho sem legenda
    res = client.put(f"/api/v1/clips/{ids[0]}/captions", json={"blocks": edited})
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["captions_edited"] is True and "hackeadas" in data["transcript_text"]
    first_words = [w for w in data["words"] if w["start"] < edited[0]["end"]]
    assert [w["word"].strip() for w in first_words] == "Você sabia que 80% das contas hackeadas".split()
    assert first_words[0]["start"] == pytest.approx(edited[0]["start"], abs=0.01)
    assert first_words[-1]["end"] == pytest.approx(edited[0]["end"], abs=0.01)

    extended = client.patch(f"/api/v1/clips/{ids[0]}", json={"end_seconds": data["end_seconds"] + 5}).json()
    assert "hackeadas" in extended["transcript_text"]  # correção preservada
    assert len(extended["words"]) > len(data["words"])  # palavras novas vieram da transcrição

    reset = client.delete(f"/api/v1/clips/{ids[0]}/captions").json()
    assert reset["captions_edited"] is False and "hackeadas" not in reset["transcript_text"]


@pytest.mark.parametrize(
    "blocks",
    [
        [{"start": 0, "end": 999, "text": "fora"}],
        [{"start": 0, "end": 2, "text": "a"}, {"start": 1, "end": 3, "text": "b"}],
        [{"start": 0, "end": 2, "text": "   "}],
    ],
)
def test_invalid_caption_blocks(client: TestClient, blocks: list[dict]) -> None:
    _, ids = _project_with_clips()
    assert client.put(f"/api/v1/clips/{ids[0]}/captions", json={"blocks": blocks}).status_code == 422


def test_manual_clip_delete_and_rank(client: TestClient) -> None:
    pid, ids = _project_with_clips()
    res = client.post(f"/api/v1/projects/{pid}/clips", json={"start_seconds": 39.0, "end_seconds": 47.5})
    assert res.status_code == 201, res.text
    manual = res.json()
    assert manual["origin"] == "manual" and manual["provider"] == "manual" and manual["rank"] == 4
    assert manual["suggested_title"]
    silent = client.post(f"/api/v1/projects/{pid}/clips", json={"start_seconds": 200, "end_seconds": 210})
    assert silent.status_code == 422

    assert client.delete(f"/api/v1/clips/{ids[0]}").status_code == 204
    ranks = [c["rank"] for c in client.get(f"/api/v1/projects/{pid}/clips").json()["items"]]
    assert sorted(ranks) == [1, 2, 3]


def test_review_and_quality_summary(client: TestClient) -> None:
    _, ids = _project_with_clips()
    res = client.put(
        f"/api/v1/clips/{ids[0]}/review",
        json={"useful": True, "standalone": True, "complete": False, "note": "começa bem, termina cedo"},
    )
    assert res.status_code == 200 and res.json()["review"]["complete"] is False
    client.put(f"/api/v1/clips/{ids[1]}/review", json={"useful": False})
    summary = client.get("/api/v1/quality/reviews").json()
    assert summary["reviewed_clips"] == 2
    assert summary["fields"]["useful"] == {"yes": 1, "no": 1}
    assert summary["by_intent"]["balanced"] == {"reviewed": 2, "useful": 1}


def test_editing_blocked_while_job_active(client: TestClient) -> None:
    pid, ids = _project_with_clips()
    with SessionLocal() as db:
        db.add(ProcessingJob(project_id=pid, job_type="render", status="rendering"))
        db.commit()
    res = client.patch(f"/api/v1/clips/{ids[0]}", json={"start_seconds": 13})
    assert res.status_code == 409 and res.json()["error"]["code"] == "job_active"


def test_restore_status_after_cancel() -> None:
    clip = Clip(render_settings_json={"_before_queue": "outdated"}, video_asset_id="a")
    assert restore_status(clip) == "outdated"
    clip.render_settings_json = {"_before_queue": "rendered"}
    assert restore_status(clip) == "rendered"
    clip.video_asset_id = None
    assert restore_status(clip) == "pending"
