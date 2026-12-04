"""Motor de Cortes — Fase 3: escolha dos melhores trechos.

* Depois da transcrição, o mesmo job ``process`` segue para ``analyzing`` e gera os cortes.
* ``POST /projects/{id}/select`` refaz só a seleção (outras durações/intenção) sem transcrever de novo.
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from sqlalchemy import delete
from sqlalchemy.orm import Session, object_session

from app.core.database import SessionLocal
from app.core.errors import AppError
from app.core.types import utcnow
from app.models.clips import Clip
from app.models.projects import JOB_ACTIVE, ProcessingJob, Project
from app.services import rendering
from app.services.projects import get_project
from app.services.selection import engine
from app.services.selection import lexicon as lx
from app.workers.dispatcher import get_dispatcher

logger = logging.getLogger(__name__)

SELECT_TASK = "media.select"
# Cortes curtos, prontos para Reels/Shorts/TikTok: 30–45 s (pedido do usuário em 03/12/2026).
CLIP_MIN_SECONDS, CLIP_IDEAL_SECONDS, CLIP_MAX_SECONDS = 30, 38, 45
LIMITS = {
    "clip_count": (1, 20),
    "min_seconds": (10, CLIP_MAX_SECONDS),
    "ideal_seconds": (10, CLIP_MAX_SECONDS),
    "max_seconds": (20, CLIP_MAX_SECONDS),
}
_OLD_DEFAULTS = (20.0, 40.0, 60.0)  # padrão antigo: projetos criados antes passam para 30–45 s


def default_rescorer_factory(intent: str):  # noqa: ANN201
    from app.providers.scoring.gemini import make_rescorer  # noqa: PLC0415

    return make_rescorer(intent)


# Substituível nos testes.
rescorer_factory: Callable = default_rescorer_factory


def validate_settings(values: dict) -> dict:
    out = dict(values)
    intent = out.get("intent", "balanced")
    if intent not in lx.INTENT_WEIGHTS:
        raise AppError("invalid_intent", "Tipo de corte desconhecido.", 422)
    for key, (lo, hi) in LIMITS.items():
        v = out.get(key)
        if v is None or not (lo <= v <= hi):
            raise AppError("invalid_settings", f"{key} deve ficar entre {lo} e {hi}.", 422)
    if not (out["min_seconds"] <= out["ideal_seconds"] <= out["max_seconds"]):
        raise AppError("invalid_settings", "A duração deve seguir: mínima ≤ ideal ≤ máxima.", 422)
    if out.get("order", "potential") not in ("potential", "chronological"):
        raise AppError("invalid_settings", "Ordenação inválida.", 422)
    out["auto_render"] = bool(out.get("auto_render", True))
    return out


def _settings(project: Project) -> dict:
    s = project.settings_json
    durations = (
        float(s.get("min_seconds", CLIP_MIN_SECONDS)),
        float(s.get("ideal_seconds", CLIP_IDEAL_SECONDS)),
        float(s.get("max_seconds", CLIP_MAX_SECONDS)),
    )
    if durations == _OLD_DEFAULTS:
        durations = (CLIP_MIN_SECONDS, CLIP_IDEAL_SECONDS, CLIP_MAX_SECONDS)

    def clamp(key: str, v: float) -> float:
        lo, hi = LIMITS[key]
        return float(min(hi, max(lo, v)))

    lo_ = clamp("min_seconds", durations[0])
    hi_ = max(lo_, clamp("max_seconds", durations[2]))
    return {
        "intent": s.get("intent", "balanced"),
        "clip_count": int(s.get("clip_count", 5)),
        "min_seconds": lo_,
        "ideal_seconds": min(hi_, max(lo_, clamp("ideal_seconds", durations[1]))),
        "max_seconds": hi_,
        "order": s.get("order", "potential"),
        "auto_render": bool(s.get("auto_render", True)),
    }


def auto_render(db: Session, project_id: str) -> None:
    """Depois de escolher os trechos, já gera os vídeos legendados (prontos para postar).

    Desligável por projeto (``auto_render: false``). Falha aqui não desfaz a seleção.
    """
    project = get_project(db, project_id)
    if not _settings(project)["auto_render"] or not project.clips:
        return
    try:
        rendering.request_render(db, project_id, None, {})
    except AppError as exc:
        logger.warning("Render automático não iniciou (%s): %s", project_id, exc.message)
        db.rollback()


def analyze(db: Session, project: Project) -> list[Clip]:
    """Gera e grava os cortes a partir da transcrição mais recente (sem commit)."""
    if not project.transcripts:
        raise AppError("no_transcript", "Transcreva o vídeo antes de escolher os trechos.", 409)
    transcript = project.transcripts[-1]
    cfg = _settings(project)
    original = next((a for a in project.assets if a.asset_type == "original"), None)
    results, notes = engine.select_clips(
        transcript.segments_json,
        intent=cfg["intent"],
        clip_count=cfg["clip_count"],
        min_seconds=cfg["min_seconds"],
        ideal_seconds=cfg["ideal_seconds"],
        max_seconds=cfg["max_seconds"],
        media_duration=original.duration_seconds if original else None,
        rescorer=rescorer_factory(cfg["intent"]),
    )
    # Cortes antigos: apaga também os vídeos/legendas já gerados.
    rendering.remove_clip_files(db, project)
    from app.services.publishing.service import forget  # noqa: PLC0415

    forget(db, project_id=project.id)  # a agenda dos cortes antigos sai junto
    db.execute(delete(Clip).where(Clip.project_id == project.id))
    clips: list[Clip] = []
    for rank, r in enumerate(results, start=1):
        clip = Clip(
            project_id=project.id,
            transcript_id=transcript.id,
            rank=rank,
            start_seconds=r.start,
            end_seconds=r.end,
            duration_seconds=round(r.end - r.start, 3),
            score=r.score,
            score_breakdown_json={
                "signals": r.signals,
                "weights": r.weights,
                "positives": r.positives,
                "warnings": r.warnings,
                "hook_text": r.hook_text,
                "llm": r.llm,
            },
            selection_reason=r.reason,
            suggested_title=r.title[:200],
            transcript_text=r.text,
            words_json=r.words,
            intent=cfg["intent"],
            provider=r.provider,
        )
        db.add(clip)
        clips.append(clip)
    project.settings_json = {
        **project.settings_json,
        "_selection": {
            "notes": notes,
            "generated_at": utcnow().isoformat(),
            "provider": "gemini" if any(r.provider == "gemini" for r in results) else "heuristic",
            "count": len(results),
        },
    }
    # Sem nenhum trecho possível (fala curta demais), o projeto continua só transcrito.
    project.status = "clips_ready" if clips else "transcribed"
    return clips


def request_selection(db: Session, project_id: str, values: dict) -> ProcessingJob:
    project = get_project(db, project_id)
    if any(j.status in JOB_ACTIVE for j in project.jobs):
        raise AppError("job_active", "Já existe um processamento em andamento neste projeto.", 409)
    if not project.transcripts:
        raise AppError("no_transcript", "Transcreva o vídeo antes de escolher os trechos.", 409)
    cfg = validate_settings({**_settings(project), **{k: v for k, v in values.items() if v is not None}})
    project.settings_json = {**project.settings_json, **cfg}
    job = ProcessingJob(project_id=project.id, job_type="select", status="queued", current_stage="queued")
    project.jobs.append(job)
    project.status = "analyzing"
    db.commit()
    get_dispatcher().enqueue(SELECT_TASK, job.id)
    return job


def run_selection(job_id: str) -> None:
    with SessionLocal() as db:
        job = db.get(ProcessingJob, job_id)
        if job is None or job.status != "queued":
            return
        project = db.get(Project, job.project_id)
        assert project is not None
        job.started_at = utcnow()
        job.status = "analyzing"
        job.current_stage = "analyzing"
        db.commit()
        try:
            if job.cancel_requested:
                raise AppError("cancelled", "Cancelado.", 409)
            analyze(db, project)
            job.status = "completed"
            job.current_stage = "completed"
            job.progress = 100.0
            job.finished_at = utcnow()
            db.commit()
            auto_render(db, project.id)
        except AppError as exc:
            db.rollback()
            _finish(db, job_id, "cancelled" if exc.code == "cancelled" else "failed", exc.code, exc.message)
        except Exception:
            logger.exception("Falha inesperada na seleção %s", job_id)
            db.rollback()
            _finish(db, job_id, "failed", "internal_error", "Erro interno ao escolher os trechos.")


def _finish(db: Session, job_id: str, status: str, code: str | None, message: str | None) -> None:
    job = db.get(ProcessingJob, job_id)
    if job is None:
        return
    job.status = status
    job.current_stage = status
    job.error_code = None if status == "cancelled" else code
    job.error_message = None if status == "cancelled" else message
    job.finished_at = utcnow()
    project = db.get(Project, job.project_id)
    if project is not None:
        project.status = "clips_ready" if project.clips else "transcribed"
    db.commit()


def _cover(clip: Clip) -> dict | None:
    from app.services import covers  # noqa: PLC0415

    session = object_session(clip)
    project = session.get(Project, clip.project_id) if session else None
    return covers.cover_view(project, clip) if project else None


def clip_view(clip: Clip) -> dict:
    b = clip.score_breakdown_json
    return {
        "id": clip.id,
        "project_id": clip.project_id,
        "rank": clip.rank,
        "start_seconds": clip.start_seconds,
        "end_seconds": clip.end_seconds,
        "duration_seconds": clip.duration_seconds,
        "score": clip.score,
        "signals": b.get("signals", {}),
        "weights": b.get("weights", {}),
        "positives": b.get("positives", []),
        "warnings": b.get("warnings", []),
        "selection_reason": clip.selection_reason,
        "suggested_title": clip.suggested_title,
        "transcript_text": clip.transcript_text,
        "words": clip.words_json,
        "intent": clip.intent,
        "provider": clip.provider,
        "render_status": clip.render_status,
        "render_error": clip.render_error,
        "rendered_at": clip.rendered_at,
        "render_settings": {
            k: v for k, v in (clip.render_settings_json or {}).items() if not k.startswith("_")
        }
        or None,
        "has_video": clip.video_asset_id is not None and clip.render_status in ("rendered", "outdated"),
        "origin": clip.origin,
        "captions_edited": clip.captions_edited,
        "review": clip.review_json,
        "cover": _cover(clip),
        "platforms": rendering.platform_checks(
            clip.duration_seconds, (clip.render_settings_json or {}).get("aspect_ratio", "9:16")
        ),
        "created_at": clip.created_at,
    }


def list_clips(db: Session, project_id: str) -> dict:
    project = get_project(db, project_id)
    cfg = _settings(project)
    clips = sorted(project.clips, key=lambda c: c.rank)
    if cfg["order"] == "chronological":
        clips = sorted(clips, key=lambda c: c.start_seconds)
    sel = project.settings_json.get("_selection") or {}
    return {
        "items": [clip_view(c) for c in clips],
        "settings": cfg,
        "notes": sel.get("notes", []),
        "provider": sel.get("provider"),
        "generated_at": sel.get("generated_at"),
        "intents": [{"value": k, "label": v} for k, v in lx.INTENT_LABELS.items()],
        "signal_labels": lx.SIGNAL_LABELS,
        "render_settings": rendering.render_settings(project),
        "render_options": rendering.render_options(),
        "cover_settings": _cover_settings(project),
    }


def _cover_settings(project: Project) -> dict:
    from app.services import covers  # noqa: PLC0415

    cfg = covers.project_cover(project)
    detected = cfg["detected"] or {}
    return {
        **cfg,
        "styles": [{"value": k, "label": v} for k, v in covers.STYLE_CHOICES.items()],
        "detected_label": covers.design.STYLES.get(detected.get("style", ""), None),
    }


def get_clip(db: Session, clip_id: str) -> Clip:
    clip = db.get(Clip, clip_id)
    if clip is None:
        raise AppError("not_found", "Corte não encontrado.", 404)
    return clip
