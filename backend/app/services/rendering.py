"""Motor de Cortes — Fase 4: render dos cortes (vídeo pronto para postar) e legendas.

``POST /projects/{id}/render`` (vários cortes) e ``POST /clips/{id}/render`` (um corte) criam um
job ``render`` que gera, para cada corte: MP4 vertical com legenda gravada, ``.srt`` e ``.ass``.
Cortes que falham não impedem os demais; o resultado fica por corte.
"""

from __future__ import annotations

import logging
import re
import shutil
import unicodedata
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import BACKEND_DIR
from app.core.database import SessionLocal
from app.core.errors import AppError
from app.core.types import utcnow
from app.media import storage
from app.media.errors import CancelledError, SourceError
from app.media.render import ASPECTS, FRAMING_LABELS, FRAMINGS, RenderRequest, output_size, run_render
from app.media.subtitles import STYLE_LABELS, STYLES, build_ass, build_srt
from app.models.clips import Clip
from app.models.projects import JOB_ACTIVE, MediaAsset, ProcessingJob, Project
from app.services.projects import _JobControl, get_project
from app.workers.dispatcher import get_dispatcher

logger = logging.getLogger(__name__)

RENDER_TASK = "media.render"
FONTS_DIR = BACKEND_DIR / "assets" / "fonts"
CLIP_ASSET_TYPES = ("clip", "caption", "caption_ass", "cover")

# Limites atuais das plataformas (podem mudar; servem como checklist, não como garantia).
PLATFORMS = (
    {"key": "tiktok", "label": "TikTok", "max_seconds": 600, "aspect": "9:16"},
    {"key": "reels", "label": "Instagram Reels", "max_seconds": 180, "aspect": "9:16"},
    {"key": "shorts", "label": "YouTube Shorts", "max_seconds": 180, "aspect": "9:16"},
)

DEFAULT_RENDER = {
    "aspect_ratio": "9:16",
    "framing": "blur",
    "caption_style": "dynamic",
    "normalize_audio": True,
}


def render_settings(project: Project, overrides: dict | None = None) -> dict:
    s = project.settings_json
    cfg = {
        "aspect_ratio": s.get("aspect_ratio", DEFAULT_RENDER["aspect_ratio"]),
        "framing": s.get("framing", DEFAULT_RENDER["framing"]),
        "caption_style": s.get("caption_style", DEFAULT_RENDER["caption_style"]),
        "normalize_audio": bool(s.get("normalize_audio", DEFAULT_RENDER["normalize_audio"])),
    }
    # Compatibilidade com os valores antigos de settings (Fase 1).
    if cfg["caption_style"] not in STYLES:
        cfg["caption_style"] = "dynamic"
    for k, v in (overrides or {}).items():
        if v is not None and k in cfg:
            cfg[k] = v
    if cfg["aspect_ratio"] not in ASPECTS:
        raise AppError("invalid_settings", "Proporção inválida.", 422)
    if cfg["framing"] not in FRAMINGS:
        raise AppError("invalid_settings", "Enquadramento inválido.", 422)
    if cfg["caption_style"] not in STYLES:
        raise AppError("invalid_settings", "Estilo de legenda inválido.", 422)
    return cfg


def platform_checks(duration: float, aspect: str) -> list[dict]:
    out = []
    for p in PLATFORMS:
        problems = []
        if duration > p["max_seconds"]:
            problems.append(f"passa de {p['max_seconds'] // 60} min")
        if aspect != p["aspect"]:
            problems.append(f"o formato ideal é {p['aspect']}")
        out.append({"platform": p["key"], "label": p["label"], "ok": not problems, "notes": problems})
    return out


def clip_dir(project_id: str, clip_id: str) -> Path:
    path = storage.project_dir(project_id) / "clips" / clip_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def _ensure_fonts(project_id: str) -> None:
    dest = storage.project_dir(project_id) / "clips" / "fonts"
    if dest.exists() and any(dest.glob("*.ttf")):
        return
    dest.mkdir(parents=True, exist_ok=True)
    for font in FONTS_DIR.glob("*.ttf"):
        shutil.copy2(font, dest / font.name)


def remove_clip_files(db: Session, project: Project) -> None:
    """Apaga arquivos e assets de cortes antigos (chamado ao refazer a seleção)."""
    for asset in [a for a in project.assets if a.asset_type in CLIP_ASSET_TYPES]:
        db.delete(asset)
    folder = storage.project_dir(project.id) / "clips"
    if folder.exists():
        shutil.rmtree(folder, ignore_errors=True)


def remove_single_clip_files(db: Session, project: Project, clip: Clip) -> None:
    for asset in [
        a
        for a in project.assets
        if a.asset_type in CLIP_ASSET_TYPES and a.metadata_json.get("clip_id") == clip.id
    ]:
        db.delete(asset)
    clip.video_asset_id = None
    clip.subtitle_asset_id = None
    folder = storage.project_dir(project.id) / "clips" / clip.id
    if folder.exists():
        shutil.rmtree(folder, ignore_errors=True)


def restore_status(clip: Clip) -> str:
    """Estado a restaurar quando um corte sai da fila sem ser gerado."""
    before = (clip.render_settings_json or {}).get("_before_queue")
    if not clip.video_asset_id:
        return "pending"
    return before if before in ("rendered", "outdated") else "rendered"


def request_render(
    db: Session, project_id: str, clip_ids: list[str] | None, overrides: dict
) -> ProcessingJob:
    project = get_project(db, project_id)
    if any(j.status in JOB_ACTIVE for j in project.jobs):
        raise AppError("job_active", "Já existe um processamento em andamento neste projeto.", 409)
    if not project.clips:
        raise AppError("no_clips", "Escolha os trechos antes de gerar os vídeos.", 409)
    if not any(a.asset_type == "original" for a in project.assets):
        raise AppError("not_ready", "O vídeo de origem não foi encontrado.", 409)
    targets = [c for c in project.clips if clip_ids is None or c.id in clip_ids]
    if not targets:
        raise AppError("not_found", "Nenhum corte encontrado para gerar.", 404)
    cfg = render_settings(project, overrides)
    project.settings_json = {**project.settings_json, **cfg}
    for clip in targets:
        # Guarda o estado anterior para restaurar se o render for cancelado/interrompido.
        clip.render_settings_json = {**(clip.render_settings_json or {}), "_before_queue": clip.render_status}
        clip.render_status = "queued"
        clip.render_error = None
    job = ProcessingJob(project_id=project.id, job_type="render", status="queued", current_stage="queued")
    project.jobs.append(job)
    project.status = "rendering"
    db.commit()
    get_dispatcher().enqueue(RENDER_TASK, job.id)
    return job


def _replace_asset(
    db: Session,
    project: Project,
    clip: Clip,
    asset_type: str,
    path: Path,
    mime: str,
    duration: float | None = None,
) -> MediaAsset:
    old_id = {"clip": clip.video_asset_id, "caption": clip.subtitle_asset_id}.get(asset_type)
    for a in list(project.assets):
        if a.asset_type == asset_type and (a.id == old_id or a.metadata_json.get("clip_id") == clip.id):
            db.delete(a)
    asset = MediaAsset(
        project_id=project.id,
        asset_type=asset_type,
        storage_key=storage.storage_key_for(path),
        mime_type=mime,
        size_bytes=path.stat().st_size,
        duration_seconds=duration,
        metadata_json={"clip_id": clip.id},
    )
    db.add(asset)
    db.flush()
    return asset


def _render_one(
    db: Session, project: Project, clip: Clip, cfg: dict, control: _JobControl, index: int, total: int
) -> None:
    original = next(a for a in project.assets if a.asset_type == "original")
    out = clip_dir(project.id, clip.id)
    width, height = output_size(cfg["aspect_ratio"])
    words = clip.words_json
    ass = build_ass(
        words, clip_duration=clip.duration_seconds, style=cfg["caption_style"], width=width, height=height
    )
    srt = build_srt(words, clip_duration=clip.duration_seconds)
    (out / "captions.srt").write_text(srt, encoding="utf-8")
    ass_path = out / "captions.ass"
    if ass:
        ass_path.write_text(ass, encoding="utf-8")
    else:
        ass_path.unlink(missing_ok=True)

    def progress(p: float) -> None:
        control.progress(round((index + p / 100) * 100 / total, 1))

    # Capa (C-3): no formato 9:16 ela abre o vídeo por 0,5 s e é a imagem da grade do perfil.
    from app.services import covers  # noqa: PLC0415 - evita import circular

    cover_used: dict | None = None
    (out / covers.COVER_FILE).unlink(missing_ok=True)
    if covers.project_cover(project)["enabled"] and cfg["aspect_ratio"] == "9:16":
        try:
            cover_used = covers.write_cover(project, clip, out)
        except Exception:  # noqa: BLE001 - sem capa o corte sai mesmo assim
            logger.warning("Capa do corte %s não pôde ser gerada; seguindo sem ela.", clip.id, exc_info=True)

    final = run_render(
        RenderRequest(
            source=storage.resolve_key(original.storage_key),
            out_dir=out,
            start=clip.start_seconds,
            duration=clip.duration_seconds,
            framing=cfg["framing"],
            aspect=cfg["aspect_ratio"],
            normalize_audio=cfg["normalize_audio"],
            has_audio=original.metadata_json.get("has_audio", True) is not False,
            subtitles_name="captions.ass" if ass else None,
            fonts_rel="../fonts" if ass else None,
            intro_image=covers.COVER_FILE if cover_used else None,
            intro_seconds=covers.INTRO_SECONDS if cover_used else 0.0,
        ),
        output_name=f"corte-{clip.rank:02d}.mp4",
        on_progress=progress,
        is_cancelled=control.cancelled,
    )
    for old in out.glob("corte-*.mp4"):
        if old != final:
            old.unlink(missing_ok=True)
    intro = covers.INTRO_SECONDS if cover_used else 0.0
    video = _replace_asset(db, project, clip, "clip", final, "video/mp4", clip.duration_seconds + intro)
    user_choices = {k: v for k, v in (clip.cover_json or {}).items() if not k.startswith("used_")}
    user_choices.pop("intro_seconds", None)
    if cover_used:
        _replace_asset(db, project, clip, "cover", out / covers.COVER_FILE, "image/png")
        clip.cover_json = {
            **user_choices,
            "used_text": cover_used["text"],
            "used_style": cover_used["style"],
            "used_frame_time": cover_used["frame_time"],
            "intro_seconds": intro,
        }
    else:
        for old in [
            x for x in project.assets if x.asset_type == "cover" and x.metadata_json.get("clip_id") == clip.id
        ]:
            db.delete(old)
        clip.cover_json = user_choices
    sub = _replace_asset(db, project, clip, "caption", out / "captions.srt", "application/x-subrip")
    if ass:
        _replace_asset(db, project, clip, "caption_ass", ass_path, "text/x-ssa")
    else:
        # Sem legenda gravada: remove o .ass antigo deste corte (arquivo e registro).
        for old in [
            x
            for x in project.assets
            if x.asset_type == "caption_ass" and x.metadata_json.get("clip_id") == clip.id
        ]:
            db.delete(old)
    clip.video_asset_id = video.id
    clip.subtitle_asset_id = sub.id
    clip.render_status = "rendered"
    clip.render_error = None
    clip.rendered_at = utcnow()
    clip.render_settings_json = dict(cfg)


def run_render_job(job_id: str) -> None:
    control = _JobControl(job_id)
    with SessionLocal() as db:
        job = db.get(ProcessingJob, job_id)
        if job is None or job.status != "queued":
            return
        project = db.get(Project, job.project_id)
        assert project is not None
        job.started_at = utcnow()
        job.status = "rendering"
        job.current_stage = "rendering"
        job.progress = 0.0
        db.commit()
        _ensure_fonts(project.id)
        cfg = render_settings(project)
        from app.services import covers  # noqa: PLC0415

        if covers.project_cover(project)["enabled"] and cfg["aspect_ratio"] == "9:16":
            job.current_stage = "cover_style"
            db.commit()
            try:
                covers.ensure_detected(db, project)  # 1 chamada por projeto (IA ou pistas da fala)
            except Exception:  # noqa: BLE001 - sem detecção, o estilo padrão
                db.rollback()
                logger.warning("Estilo da capa não detectado; usando o padrão.", exc_info=True)
            job.current_stage = "rendering"
            db.commit()
        queue = sorted((c for c in project.clips if c.render_status == "queued"), key=lambda c: c.rank)
        failures = 0
        cancelled = False
        for i, clip in enumerate(queue):
            if control.cancelled():
                cancelled = True
                break
            clip.render_status = "rendering"
            db.commit()
            try:
                _render_one(db, project, clip, cfg, control, i, len(queue))
                db.commit()
            except CancelledError:
                db.rollback()
                cancelled = True
                break
            except SourceError as exc:
                db.rollback()
                failures += 1
                clip = db.get(Clip, clip.id)  # type: ignore[assignment]
                clip.render_status = "failed"
                clip.render_error = exc.message
                db.commit()
            except Exception:
                logger.exception("Falha inesperada no render do corte %s", clip.id)
                db.rollback()
                failures += 1
                clip = db.get(Clip, clip.id)  # type: ignore[assignment]
                clip.render_status = "failed"
                clip.render_error = "Erro interno ao gerar o vídeo."
                db.commit()

        project = db.get(Project, job.project_id)
        job = db.get(ProcessingJob, job_id)
        assert project is not None and job is not None
        for clip in project.clips:
            if clip.render_status in ("queued", "rendering"):
                clip.render_status = restore_status(clip)
        project.status = "clips_ready"
        job.finished_at = utcnow()
        if cancelled:
            job.status = job.current_stage = "cancelled"
        elif failures and failures == len(queue):
            job.status = job.current_stage = "failed"
            job.error_code = "render_failed"
            job.error_message = "Nenhum corte pôde ser gerado."
        else:
            job.status = job.current_stage = "completed"
            job.progress = 100.0
            if failures:
                job.error_message = f"{failures} corte(s) não puderam ser gerados."
        db.commit()
        if job.status == "completed":  # cortes prontos entram sozinhos na agenda (se ligado)
            from app.services.publishing.service import auto_schedule_clips  # noqa: PLC0415

            auto_schedule_clips(db, project.id)


def _slug(text: str) -> str:
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    t = re.sub(r"[^A-Za-z0-9]+", "-", t).strip("-").lower()
    return t[:60] or "corte"


def clip_file(db: Session, clip_id: str, kind: str) -> tuple[Path, str, str]:
    clip = db.get(Clip, clip_id)
    if clip is None:
        raise AppError("not_found", "Corte não encontrado.", 404)
    asset_type = {"video": "clip", "srt": "caption", "ass": "caption_ass", "cover": "cover"}[kind]
    project = get_project(db, clip.project_id)
    asset = next(
        (
            a
            for a in project.assets
            if a.asset_type == asset_type and a.metadata_json.get("clip_id") == clip.id
        ),
        None,
    )
    if asset is None:
        raise AppError("not_rendered", "Este corte ainda não foi gerado.", 404)
    path = storage.resolve_key(asset.storage_key)
    if not path.exists():
        raise AppError("not_found", "Arquivo do corte não encontrado.", 404)
    ext = {"video": "mp4", "srt": "srt", "ass": "ass", "cover": "png"}[kind]
    name = f"{clip.rank:02d}-{_slug(clip.suggested_title)}.{ext}"
    return path, asset.mime_type, name


def render_options() -> dict:
    return {
        "aspect_ratios": [{"value": a, "label": a} for a in ASPECTS],
        "framings": [{"value": k, "label": v} for k, v in FRAMING_LABELS.items()],
        "caption_styles": [{"value": k, "label": v} for k, v in STYLE_LABELS.items()],
    }
