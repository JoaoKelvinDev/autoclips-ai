from __future__ import annotations

import shutil
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.main import app
from app.media.errors import CancelledError
from app.media.probe import ffprobe
from app.media.render import RenderRequest, build_command, build_filtergraph, output_size, run_render
from app.media.subtitles import build_ass, build_srt, chunk_words, clean_words
from app.models.clips import Clip
from app.models.projects import MediaAsset, ProcessingJob, Project
from app.models.transcripts import Transcript
from app.services import clips as clips_service
from app.services import rendering

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg não instalado")


def _w(start: float, end: float, word: str) -> dict:
    return {"start": start, "end": end, "word": f" {word}", "probability": 0.9}


WORDS = [
    _w(0.0, 0.3, "Nunca"),
    _w(0.35, 0.6, "use"),
    _w(0.65, 0.8, "a"),
    _w(0.85, 1.1, "mesma"),
    _w(1.15, 1.5, "senha{x}."),
    _w(2.5, 2.8, "Ative"),
    _w(2.85, 3.0, "de"),
    _w(3.05, 3.4, "verdade!"),
]


# --------------------------------------------------------------- legendas
def test_clean_words_clips_to_bounds() -> None:
    words = [
        _w(-0.2, 0.3, "antes"),
        _w(0.5, 0.9, "dentro"),
        _w(1.9, 2.4, "fim"),
        _w(3.0, 3.5, "fora"),
        _w(1, 1.2, " "),
    ]
    cw = clean_words(words, 2.0)
    assert [w.text for w in cw] == ["antes", "dentro", "fim"]
    assert cw[0].start == 0.0 and cw[-1].end == 2.0


def test_continuation_tokens_join_previous_word() -> None:
    words = [
        _w(0.0, 0.4, "80"),
        {"start": 0.4, "end": 0.6, "word": "%", "probability": 0.9},
        _w(0.7, 1.0, "das"),
    ]
    assert [w.text for w in clean_words(words, 2.0)] == ["80%", "das"]


def test_chunks_respect_punctuation_gaps_and_weak_endings() -> None:
    cw = clean_words(WORDS, 5.0)
    chunks = chunk_words(cw, max_words=3, max_chars=30)
    texts = [c.text for c in chunks]
    # "a" (artigo) não fica sozinho no fim do bloco; ponto final e pausa longa fecham bloco.
    assert texts == ["Nunca use", "a mesma senha{x}.", "Ative de verdade!"]
    for a, b in zip(chunks, chunks[1:], strict=False):
        assert a.end <= b.start + 1e-9
    assert all(c.end - c.start >= 0.3 for c in chunks)


def test_ass_styles() -> None:
    dyn = build_ass(WORDS, clip_duration=5.0, style="dynamic", width=1080, height=1920)
    assert dyn is not None and "PlayResX: 1080" in dyn and "Poppins ExtraBold" in dyn
    assert "NUNCA" in dyn and r"\c&H0000D7FF&" in dyn  # palavra atual em amarelo
    assert "{x}" not in dyn and "SENHA(X)." in dyn  # chaves escapadas
    assert dyn.count("Dialogue:") == len([w for w in WORDS])  # um evento por palavra
    bold = build_ass(WORDS, clip_duration=5.0, style="bold", width=1080, height=1920)
    assert bold is not None and "Poppins Black" in bold and "&H0000D7FF&" in bold
    assert bold.count("Dialogue:") < dyn.count("Dialogue:")
    clean = build_ass(WORDS, clip_duration=5.0, style="clean", width=1080, height=1920)
    assert clean is not None and "Nunca use" in clean and "NUNCA" not in clean
    style_fields = dyn.split("Style: Main,")[1].splitlines()[0].split(",")
    margin_v = int(style_fields[20])
    assert margin_v > 1920 * 0.2  # acima da área dos botões das plataformas
    assert build_ass(WORDS, clip_duration=5.0, style="none", width=1080, height=1920) is None
    assert build_ass([], clip_duration=5.0, style="dynamic", width=1080, height=1920) is None


def test_srt_for_download() -> None:
    srt = build_srt(WORDS, clip_duration=5.0)
    assert srt.startswith("1\n00:00:00,000 --> ")
    assert "Nunca use a mesma senha{x}." in srt and "Ative de verdade!" in srt


# --------------------------------------------------------------- comando FFmpeg
def test_filtergraphs_and_command() -> None:
    blur = build_filtergraph("blur", 1080, 1920, 30, "captions.ass", "../fonts")
    assert "gblur" in blur and "overlay" in blur and "subtitles=f=captions.ass:fontsdir=../fonts[v]" in blur
    assert "crop=1080:1920" in build_filtergraph("crop", 1080, 1920, 30, None, None)
    assert "pad=1080:1920" in build_filtergraph("fit", 1080, 1920, 30, None, None)
    req = RenderRequest(
        Path("in.mp4"), Path("."), 1.5, 10, "blur", "9:16", True, True, "captions.ass", "../fonts"
    )
    cmd = build_command(req, "out.mp4")
    assert cmd[cmd.index("-ss") + 1] == "1.500" and cmd[cmd.index("-t") + 1] == "10.000"
    assert "loudnorm=I=-14:TP=-1.5:LRA=11" in cmd and "+faststart" in cmd and "yuv420p" in cmd
    mute = build_command(
        RenderRequest(Path("in.mp4"), Path("."), 0, 5, "crop", "1:1", False, False, None, None), "o.mp4"
    )
    assert "-an" in mute and "loudnorm=I=-14:TP=-1.5:LRA=11" not in mute


@needs_ffmpeg
@pytest.mark.parametrize("has_audio", [True, False])
def test_capa_entra_antes_do_corte(tmp_path: Path, sample_video: Path, has_audio: bool) -> None:
    from PIL import Image

    from app.covers.frames import grab_frame

    out = tmp_path / "clip"
    out.mkdir()
    shutil.copytree(rendering.FONTS_DIR, tmp_path / "fonts")
    (out / "captions.ass").write_text(
        build_ass(WORDS, clip_duration=1.6, style="bold", width=1080, height=1920) or "", encoding="utf-8"
    )
    Image.new("RGB", (1080, 1920), (255, 0, 255)).save(out / "cover.png")  # magenta: fácil de achar
    req = RenderRequest(
        sample_video, out, 0.2, 1.6, "blur", "9:16", True, has_audio, "captions.ass", "../fonts",
        intro_image="cover.png", intro_seconds=0.5,
    )  # fmt: skip
    cmd = build_command(req, "o.mp4")
    assert cmd.count("-i") == (3 if has_audio else 2) and "-af" not in cmd
    final = run_render(req, output_name="corte-01.mp4")
    info = ffprobe(final)
    assert abs(info.duration_seconds - 2.1) < 0.35 and info.has_audio is has_audio
    r, g, b = grab_frame(final, 0.25).resize((1, 1)).getpixel((0, 0))
    assert r > 200 and g < 60 and b > 200  # a capa é o que aparece no começo
    r, g, b = grab_frame(final, 1.5).resize((1, 1)).getpixel((0, 0))
    assert not (r > 200 and g < 60 and b > 200)  # depois vem o corte


def test_platform_checks() -> None:
    ok = rendering.platform_checks(45, "9:16")
    assert all(p["ok"] for p in ok)
    long = {p["platform"]: p for p in rendering.platform_checks(240, "16:9")}
    assert long["tiktok"]["notes"] == ["o formato ideal é 9:16"]
    assert not long["reels"]["ok"] and "passa de 3 min" in long["reels"]["notes"]


@needs_ffmpeg
def test_real_render_and_cancel(tmp_path: Path, sample_video: Path) -> None:
    out = tmp_path / "clip"
    out.mkdir()
    shutil.copytree(rendering.FONTS_DIR, tmp_path / "fonts")
    (out / "captions.ass").write_text(
        build_ass(WORDS, clip_duration=1.6, style="dynamic", width=1080, height=1920) or "", encoding="utf-8"
    )
    progress: list[float] = []
    req = RenderRequest(sample_video, out, 0.2, 1.6, "blur", "9:16", True, True, "captions.ass", "../fonts")
    final = run_render(req, output_name="corte-01.mp4", on_progress=progress.append)
    info = ffprobe(final)
    assert (info.width, info.height) == output_size("9:16") and abs(info.duration_seconds - 1.6) < 0.5
    assert info.has_audio and info.video_codec == "h264"
    assert not (out / "render.tmp.mp4").exists()

    with pytest.raises(CancelledError):
        run_render(req, output_name="x.mp4", is_cancelled=lambda: True)
    assert not (out / "render.tmp.mp4").exists() and not (out / "x.mp4").exists()


# --------------------------------------------------------------- API
@pytest.fixture(autouse=True)
def _clean(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(get_settings(), "video_output_preset", "ultrafast")
    monkeypatch.setattr(get_settings(), "video_output_width", 360)
    monkeypatch.setattr(get_settings(), "video_output_height", 640)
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


def _wait(client: TestClient, job_id: str) -> dict:
    deadline = time.time() + 60
    while time.time() < deadline:
        job = client.get(f"/api/v1/jobs/{job_id}").json()
        if job["status"] in ("completed", "failed", "cancelled"):
            return job
        time.sleep(0.05)
    raise AssertionError("job não terminou")


def _project_with_clips(sample_video: Path) -> tuple[str, list[str]]:
    with SessionLocal() as db:
        p = Project(
            title="Render",
            source_type="upload",
            status="clips_ready",
            rights_confirmed=True,
            settings_json={},
        )
        db.add(p)
        db.flush()
        folder = get_settings().storage_path / "projects" / p.id
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copy(sample_video, folder / "original.mp4")
        db.add(
            MediaAsset(
                project_id=p.id,
                asset_type="original",
                storage_key=f"projects/{p.id}/original.mp4",
                mime_type="video/mp4",
                size_bytes=1,
                duration_seconds=2.0,
                metadata_json={"has_audio": True},
            )
        )
        good = Clip(
            project_id=p.id,
            rank=1,
            start_seconds=0.2,
            end_seconds=1.8,
            duration_seconds=1.6,
            score=80,
            score_breakdown_json={},
            selection_reason="r",
            suggested_title="Senha forte já!",
            transcript_text="Nunca use a mesma senha.",
            words_json=WORDS[:5],
            intent="balanced",
            provider="heuristic",
        )
        broken = Clip(
            project_id=p.id,
            rank=2,
            start_seconds=30,
            end_seconds=40,
            duration_seconds=10,
            score=70,
            score_breakdown_json={},
            selection_reason="r",
            suggested_title="Fora do vídeo",
            transcript_text="x",
            words_json=[],
            intent="balanced",
            provider="heuristic",
        )
        db.add_all([good, broken])
        db.commit()
        return p.id, [good.id, broken.id]


@needs_ffmpeg
def test_render_api_flow(client: TestClient, sample_video: Path) -> None:
    pid, (good, broken) = _project_with_clips(sample_video)
    assert client.post(f"/api/v1/projects/{pid}/render", json={"framing": "zoom"}).status_code == 422
    assert client.get(f"/api/v1/clips/{good}/download").status_code == 404  # ainda não gerado

    job = client.post(f"/api/v1/projects/{pid}/render", json={"caption_style": "bold"}).json()
    done = _wait(client, job["id"])
    assert done["status"] == "completed" and "1 corte(s) não puderam" in done["error_message"]

    data = client.get(f"/api/v1/projects/{pid}/clips").json()
    by_id = {c["id"]: c for c in data["items"]}
    assert by_id[good]["render_status"] == "rendered" and by_id[good]["has_video"]
    assert by_id[good]["render_settings"]["caption_style"] == "bold"
    assert all(p["ok"] for p in by_id[good]["platforms"])
    assert by_id[broken]["render_status"] == "failed" and by_id[broken]["render_error"]
    assert data["render_settings"]["caption_style"] == "bold"
    assert {o["value"] for o in data["render_options"]["framings"]} == {"blur", "crop", "fit"}
    assert client.get(f"/api/v1/projects/{pid}").json()["status"] == "clips_ready"

    video = client.get(f"/api/v1/clips/{good}/video", headers={"Range": "bytes=0-99"})
    assert video.status_code == 206
    dl = client.get(f"/api/v1/clips/{good}/download")
    assert dl.status_code == 200 and "01-senha-forte-ja.mp4" in dl.headers["content-disposition"]
    srt = client.get(f"/api/v1/clips/{good}/download", params={"kind": "srt"})
    assert srt.status_code == 200 and "Nunca use" in srt.text
    assert client.get(f"/api/v1/clips/{good}/download", params={"kind": "ass"}).status_code == 200

    # Regerar um corte só, com outro estilo, substitui os arquivos (não acumula).
    one = client.post(f"/api/v1/clips/{good}/render", json={"caption_style": "none", "framing": "fit"}).json()
    assert _wait(client, one["id"])["status"] == "completed"
    with SessionLocal() as db:
        assert db.query(MediaAsset).filter_by(project_id=pid, asset_type="clip").count() == 1
        assert db.query(MediaAsset).filter_by(project_id=pid, asset_type="caption_ass").count() == 0
    assert client.get(f"/api/v1/clips/{good}").json()["render_settings"]["caption_style"] == "none"
    assert client.get(f"/api/v1/clips/{good}/download", params={"kind": "ass"}).status_code == 404

    clip_folder = get_settings().storage_path / "projects" / pid / "clips"
    assert clip_folder.exists()
    assert client.delete(f"/api/v1/projects/{pid}").status_code == 204
    assert not clip_folder.exists()


def test_render_requires_clips(client: TestClient) -> None:
    with SessionLocal() as db:
        p = Project(title="x", source_type="upload", status="transcribed", settings_json={})
        db.add(p)
        db.commit()
        pid = p.id
    res = client.post(f"/api/v1/projects/{pid}/render", json={})
    assert res.status_code == 409 and res.json()["error"]["code"] == "no_clips"


@needs_ffmpeg
def test_reselect_removes_rendered_files(client: TestClient, sample_video: Path) -> None:
    pid, (good, _) = _project_with_clips(sample_video)
    job = client.post(f"/api/v1/projects/{pid}/render", json={"clip_ids": [good]}).json()
    _wait(client, job["id"])
    folder = get_settings().storage_path / "projects" / pid / "clips" / good
    assert any(folder.glob("corte-*.mp4"))
    with SessionLocal() as db:
        db.add(
            Transcript(
                project_id=pid,
                language="pt",
                full_text="x",
                segments_json=[],
                word_count=0,
                provider="faster_whisper",
                model_name="small",
                params_json={},
            )
        )
        db.commit()
    sel = client.post(f"/api/v1/projects/{pid}/select", json={}).json()
    _wait(client, sel["id"])
    assert not folder.exists()
    with SessionLocal() as db:
        assert db.query(MediaAsset).filter_by(project_id=pid, asset_type="clip").count() == 0


def test_recover_interrupted_render(client: TestClient) -> None:
    from app.services.projects import recover_interrupted_jobs

    with SessionLocal() as db:
        p = Project(title="x", source_type="upload", status="rendering", settings_json={})
        db.add(p)
        db.flush()
        db.add(ProcessingJob(project_id=p.id, job_type="render", status="rendering"))
        db.add(
            Clip(
                project_id=p.id,
                rank=1,
                start_seconds=0,
                end_seconds=5,
                duration_seconds=5,
                score=1,
                score_breakdown_json={},
                selection_reason="r",
                suggested_title="t",
                transcript_text="t",
                words_json=[],
                intent="balanced",
                provider="heuristic",
                render_status="rendering",
            )
        )
        db.commit()
        pid = p.id
    recover_interrupted_jobs()
    data = client.get(f"/api/v1/projects/{pid}/clips").json()
    assert client.get(f"/api/v1/projects/{pid}").json()["status"] == "clips_ready"
    assert data["items"][0]["render_status"] == "pending"


# --------------------------------------------------------------- Fase C-3: capas
@needs_ffmpeg
def test_capa_no_render_na_api_e_no_post(client: TestClient, sample_video: Path) -> None:
    from PIL import Image

    pid, (good, _) = _project_with_clips(sample_video)
    job = client.post(f"/api/v1/projects/{pid}/render", json={"clip_ids": [good]}).json()
    assert _wait(client, job["id"])["status"] == "completed"

    clip = client.get(f"/api/v1/clips/{good}").json()
    cover = clip["cover"]
    assert cover["in_video"] and cover["style"] == "default" and cover["text"] == "Senha forte já!"
    with SessionLocal() as db:
        c = db.get(Clip, good)
        assert c.cover_json["intro_seconds"] == 0.5 and c.cover_json["used_style"] == "default"
        video = db.query(MediaAsset).filter_by(project_id=pid, asset_type="clip").one()
        assert video.duration_seconds == pytest.approx(2.1)
        project = db.get(Project, pid)
        assert project.settings_json["cover"]["detected"]["source"] == "local"  # sem chave: sem IA
    png = client.get(f"/api/v1/clips/{good}/cover")
    assert png.status_code == 200 and png.headers["content-type"] == "image/png"
    with Image.open(__import__("io").BytesIO(png.content)) as img:
        assert img.size == (1080, 1920)
    dl = client.get(f"/api/v1/clips/{good}/download", params={"kind": "cover"})
    assert dl.status_code == 200 and dl.headers["content-disposition"].endswith(".png")
    final = next((get_settings().storage_path / "projects" / pid / "clips" / good).glob("corte-*.mp4"))
    assert ffprobe(final).duration_seconds == pytest.approx(2.1, abs=0.35)

    # prévia sem salvar; salvar marca o vídeo como desatualizado
    prev = client.get(f"/api/v1/clips/{good}/cover/preview", params={"text": "OLHA ISSO", "style": "game"})
    assert prev.status_code == 200 and prev.content[:4] == b"\x89PNG"
    res = client.put(
        f"/api/v1/clips/{good}/cover", json={"text": "  OLHA   ISSO ", "style": "cartoon"}
    ).json()
    assert res["render_status"] == "outdated" and res["cover"]["text"] == "OLHA ISSO"
    assert res["cover"]["style"] == "cartoon" and res["cover"]["custom_style"]
    assert client.put(f"/api/v1/clips/{good}/cover", json={"style": "gta"}).status_code == 422
    assert client.put(f"/api/v1/clips/{good}/cover", json={"frame_time": 99}).status_code == 422
    outro = client.post(f"/api/v1/clips/{good}/cover/other-frame").json()
    assert 0.2 <= outro["cover"]["frame_time"] <= 1.8

    # o post direto usa o meio da capa como imagem da grade
    from app.models.publishing import ScheduledPost
    from app.services.publishing import service as pub

    with SessionLocal() as db:
        post = ScheduledPost(clip_id=good, project_id=pid, scheduled_at=__import__("datetime").datetime.now())
        post.clip = db.get(Clip, good)
        assert pub.cover_timestamp_ms(post) == 250

    # desligar as capas no projeto: o próximo render sai sem a capa
    settings = client.put(f"/api/v1/projects/{pid}/cover", json={"enabled": False}).json()
    assert settings["enabled"] is False and any(s["value"] == "auto" for s in settings["styles"])
    job = client.post(f"/api/v1/clips/{good}/render", json={}).json()
    assert _wait(client, job["id"])["status"] == "completed"
    clip = client.get(f"/api/v1/clips/{good}").json()
    assert not clip["cover"]["in_video"] and clip["cover"]["text"] == "OLHA ISSO"  # escolha mantida
    assert client.get(f"/api/v1/clips/{good}/cover").status_code == 404
    assert client.put(f"/api/v1/projects/{pid}/cover", json={"style": "xyz"}).status_code == 422
