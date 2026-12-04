"""Capas dos cortes (Fase C-3): estilo do projeto, texto e quadro de cada corte, prévia e render.

* **Projeto** (``settings_json["cover"]``): ``enabled`` (padrão: ligado), ``style`` (``auto`` = o que a
  detecção achou, ou um estilo fixo) e ``detected`` (resultado da C-2, calculado uma vez).
* **Corte** (``Clip.cover_json``): escolhas do usuário (``text``, ``style``, ``frame_time``) e o que o
  último render usou (``used_*``, ``intro_seconds``).
* No render (9:16), a capa vira os primeiros 0,5 s do vídeo; o post direto manda o TikTok usar esse
  momento como capa, então é ela que aparece na grade do perfil.
"""

from __future__ import annotations

import io
import logging
from pathlib import Path

from PIL import Image
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.covers import design, detect, frames
from app.media import storage
from app.models.clips import Clip
from app.models.projects import Project

logger = logging.getLogger(__name__)

INTRO_SECONDS = 0.5
COVER_FILE = "cover.png"
STYLE_CHOICES = {"auto": "Automático (de acordo com o vídeo)", **design.STYLES}


def _original(project: Project):  # noqa: ANN202
    asset = next((a for a in project.assets if a.asset_type == "original"), None)
    if asset is None:
        raise AppError("no_source", "O vídeo original deste projeto não está disponível.", 409)
    return asset


def project_cover(project: Project) -> dict:
    s = (project.settings_json or {}).get("cover") or {}
    return {
        "enabled": bool(s.get("enabled", True)),
        "style": s.get("style") if s.get("style") in STYLE_CHOICES else "auto",
        "detected": s.get("detected"),
    }


def _save_project_cover(project: Project, **values: object) -> None:
    project.settings_json = {
        **(project.settings_json or {}),
        "cover": {**((project.settings_json or {}).get("cover") or {}), **values},
    }


def _mark_outdated(clip: Clip) -> None:
    if clip.render_status == "rendered":
        clip.render_status = "outdated"


def set_project_cover(db: Session, project: Project, *, enabled: bool | None, style: str | None) -> dict:
    current = project_cover(project)
    changes: dict = {}
    if enabled is not None and enabled != current["enabled"]:
        changes["enabled"] = enabled
    if style is not None:
        if style not in STYLE_CHOICES:
            raise AppError("invalid_style", "Estilo de capa inválido.", 422)
        if style != current["style"]:
            changes["style"] = style
    if changes:
        _save_project_cover(project, **changes)
        for clip in project.clips:
            _mark_outdated(clip)
        db.commit()
    return project_cover(project)


def ensure_detected(db: Session, project: Project) -> dict:
    """Estilo do vídeo (IA ou pistas da fala), calculado uma vez por projeto."""
    cfg = project_cover(project)
    if cfg["detected"]:
        return cfg["detected"]
    original = _original(project)
    duration = original.duration_seconds or max((c.end_seconds for c in project.clips), default=30.0)
    transcript = project.transcripts[-1].full_text if project.transcripts else ""
    text = transcript or " ".join(c.transcript_text for c in project.clips)
    result = detect.detect_style(storage.resolve_key(original.storage_key), duration, text)
    _save_project_cover(project, detected=result)
    db.commit()
    return result


def clip_spec(project: Project, clip: Clip) -> dict:
    """Texto, estilo e quadro que a capa deste corte vai usar (escolha do usuário > IA > local)."""
    cfg = project_cover(project)
    c = clip.cover_json or {}
    llm = (clip.score_breakdown_json or {}).get("llm") or {}
    text = (c.get("text") or llm.get("cover_text") or detect.local_cover_text(clip.suggested_title)).strip()
    if c.get("style") in design.STYLES:
        style = c["style"]
    elif cfg["style"] in design.STYLES:
        style = cfg["style"]
    else:
        style = ((cfg["detected"] or {}).get("style")) or "default"
    return {"text": text, "style": style, "frame_time": c.get("frame_time")}


def build_cover(project: Project, clip: Clip, spec: dict | None = None) -> tuple[Image.Image, dict]:
    spec = spec or clip_spec(project, clip)
    source = storage.resolve_key(_original(project).storage_key)
    t = spec.get("frame_time")
    if t is None or not clip.start_seconds <= float(t) <= clip.end_seconds:
        t = frames.best_time(source, clip.start_seconds, clip.end_seconds, count=8)
    frame = frames.grab_frame(source, float(t))
    image = design.render_cover(frame, spec["text"], spec["style"])
    return image, {**spec, "frame_time": round(float(t), 2)}


def write_cover(project: Project, clip: Clip, out_dir: Path) -> dict:
    """Gera ``cover.png`` na pasta do corte; devolve o que foi usado."""
    image, used = build_cover(project, clip)
    image.save(out_dir / COVER_FILE, optimize=True)
    return used


def preview_png(project: Project, clip: Clip, overrides: dict) -> bytes:
    spec = clip_spec(project, clip)
    if overrides.get("text"):
        spec["text"] = str(overrides["text"])[:80]
    if overrides.get("style") in design.STYLES:
        spec["style"] = overrides["style"]
    if overrides.get("frame_time") is not None:
        spec["frame_time"] = float(overrides["frame_time"])
    image, _ = build_cover(project, clip, spec)
    buf = io.BytesIO()
    image.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def update_clip_cover(
    db: Session,
    clip: Clip,
    *,
    text: str | None = None,
    style: str | None = None,
    frame_time: float | None = None,
    reset: bool = False,
) -> dict:
    data = {} if reset else dict(clip.cover_json or {})
    if text is not None:
        data["text"] = " ".join(text.split())[:80] or None
    if style is not None:
        if style not in (*design.STYLES, "auto"):
            raise AppError("invalid_style", "Estilo de capa inválido.", 422)
        data["style"] = None if style == "auto" else style
    if frame_time is not None:
        if not clip.start_seconds <= frame_time <= clip.end_seconds:
            raise AppError("invalid_frame", "Escolha um momento dentro do corte.", 422)
        data["frame_time"] = round(frame_time, 2)
    clip.cover_json = {k: v for k, v in data.items() if v is not None}
    _mark_outdated(clip)
    db.commit()
    return clip.cover_json


def other_frame(project: Project, clip: Clip) -> float:
    """Outro bom quadro, longe do atual (botão “trocar quadro”)."""
    source = storage.resolve_key(_original(project).storage_key)
    current = (clip.cover_json or {}).get("frame_time", (clip.cover_json or {}).get("used_frame_time"))
    cands = sorted(
        frames.sample_frames(source, clip.start_seconds, clip.end_seconds, 10),
        key=lambda c: c.score,
        reverse=True,
    )
    for cand in cands:
        if current is None or abs(cand.t - float(current)) > 1.5:
            return round(cand.t, 2)
    return round(cands[0].t, 2) if cands else clip.start_seconds


def cover_view(project: Project, clip: Clip) -> dict:
    spec = clip_spec(project, clip)
    c = clip.cover_json or {}
    return {
        "text": spec["text"],
        "style": spec["style"],
        "style_label": design.STYLES.get(spec["style"], spec["style"]),
        "custom_text": bool(c.get("text")),
        "custom_style": bool(c.get("style")),
        "frame_time": c.get("frame_time", c.get("used_frame_time")),
        "in_video": bool(c.get("intro_seconds")),
        "url": f"/api/v1/clips/{clip.id}/cover" if c.get("intro_seconds") or c.get("used_text") else None,
    }
