"""Boneco 3D dentro do Studio: criação em segundo plano, "criar outro" por parte, edição das falas e prévias.

A criação pede umas dez respostas à IA gratuita e pode levar minutos: roda na fila, com andamento e
cancelamento nas mesmas colunas ``link_*`` da análise de link de vídeo. O que já ficou pronto é guardado
em disco, então uma nova tentativa só pede o que faltou.
"""

from __future__ import annotations

import hashlib
import json
import logging
import shutil
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.core.database import SessionLocal
from app.core.errors import AppError
from app.core.types import utcnow
from app.media.errors import CancelledError
from app.models.animations import AnimationProject
from app.providers.gemini_client import GeminiError
from app.services.studio import brick, brick_writer, video_link
from app.services.studio.catalog import BRICK_STYLE, FRUIT_STYLE
from app.studio_art.brick import spec

logger = logging.getLogger(__name__)

BRICK_TASK = "studio.brick"
MIN_SECONDS, MAX_SECONDS = 30, 60  # o roteiro e o número de planos são pensados para vídeo curto
PARTS = {
    "elenco": "Personagens",
    "gigante": "Gigante",
    "mundo": "Terreno e céu",
    "objetos": "Construções e objetos",
    "planos": "Câmeras e atuação",
}

CAM_LABELS = {
    "geral": "Lugar inteiro",
    "aereo": "Vista de cima",
    "corpo": "Corpo inteiro",
    "medio": "Da cintura para cima",
    "close": "Rosto de perto",
    "pes": "Pés",
    "costas": "Por trás do personagem",
    "heroi": "De baixo para cima",
    "multidao": "O povo",
    "marco": "Construção principal",
    "objeto": "Detalhe de um objeto",
    "gigante": "Gigante inteiro",
    "gigante_rosto": "Rosto do gigante",
    "gigante_olho": "Olho do gigante",
    "vista_gigante": "Pelos olhos do gigante",
}


def is_brick(p: AnimationProject) -> bool:
    return (p.script_json or {}).get("kind") == "brick"


def raw_of(p: AnimationProject) -> dict | None:
    return p.script_json["brick"] if is_brick(p) else None


def _need(db: Session, project_id: str) -> tuple[AnimationProject, dict]:
    p = db.get(AnimationProject, project_id)
    if p is None:
        raise AppError("not_found", "Projeto de animação não encontrado.", 404)
    raw = raw_of(p)
    if raw is None:
        raise AppError("not_brick", "Este projeto ainda não tem uma história em boneco 3D.", 409)
    return p, raw


def ensure_idle(p: AnimationProject) -> None:
    if p.link_status in video_link.LINK_ACTIVE:
        raise AppError("creation_active", "A IA ainda está criando. Espere terminar ou cancele.", 409)
    if p.render_status in ("queued", "rendering"):
        raise AppError("render_active", "Espere o vídeo terminar para mudar a história.", 409)


# ------------------------------------------------------------------------------- o que a tela recebe
def view(p: AnimationProject) -> dict:
    """Só o que a tela usa: as peças 3D de cada objeto são grandes demais para ir a cada atualização."""
    raw = p.script_json["brick"]
    script = spec.clean(raw)
    people = {spec.slug(c.get("id")): c for c in raw.get("cast") or [] if isinstance(c, dict)}
    return {
        "title": script["title"],
        "premise": raw.get("premise") or "",
        "style": raw.get("style") or "",
        "narrator_is": script["narrator_is"],
        "narrator_voice": script["narrator_voice"],
        "cast": [
            {
                "id": c["id"],
                "name": str((people.get(c["id"]) or {}).get("name") or c["id"]),
                "voice": brick.voice_of(script, c["id"]),
            }
            for c in script["cast"]
        ],
        "giant": script["giant"] and script["giant"]["name"],
        "objects": [
            str(o.get("name") or o.get("id")) for o in raw.get("objects") or [] if isinstance(o, dict)
        ],
        "lines": brick_writer.plain_lines(script),
        "seconds": round(brick.estimate(script)[-1]["end"]),
    }


def creation_view(p: AnimationProject) -> dict | None:
    if p.visual_style not in (BRICK_STYLE, FRUIT_STYLE):
        return None
    return {
        "status": p.link_status,
        "progress": round(p.link_progress or 0, 1),
        "message": p.link_message,
        "error": p.link_error,
    }


def options() -> dict:
    return {
        "voices": [{"value": k, "label": v["label"]} for k, v in spec.VOICES.items()],
        "cams": [{"value": k, "label": CAM_LABELS[k]} for k in spec.CAMS],
        "parts": [{"value": k, "label": v} for k, v in PARTS.items()],
        "min_seconds": MIN_SECONDS,
        "max_seconds": MAX_SECONDS,
        "max_shots": spec.MAX_SHOTS,
    }


def warnings(raw: dict, target: int) -> list[str]:
    seconds = brick.estimate(spec.clean(raw))[-1]["end"]
    if seconds > target * 1.35:
        return [f"As falas somam cerca de {seconds:.0f} s, acima dos {target} s pedidos."]
    if seconds < target * 0.6:
        return [f"As falas somam cerca de {seconds:.0f} s, abaixo dos {target} s pedidos."]
    return []


# ------------------------------------------------------------------------------- criação
def start(db: Session, p: AnimationProject, part: str | None = None, wish: str = "") -> AnimationProject:
    """Põe na fila a criação inteira ou só uma parte (``PARTS``)."""
    from app.services.studio.service import _ai_ready  # noqa: PLC0415 - evita import circular
    from app.workers.dispatcher import get_dispatcher  # noqa: PLC0415

    ensure_idle(p)
    if part is not None:
        if part not in PARTS:
            raise AppError("not_found", "Parte desconhecida.", 404)
        if raw_of(p) is None:
            raise AppError("no_script", "Crie a história primeiro.", 409)
        if part == "gigante" and not ((p.script_json.get("plan") or {}).get("giant") or {}).get("name"):
            raise AppError("no_giant", "Esta história não tem gigante.", 409)
    if not _ai_ready():
        raise AppError(
            "ai_not_configured",
            "O estilo Boneco 3D precisa da IA. Configure a chave gratuita do Gemini.",
            409,
        )
    p.link_status, p.link_progress, p.link_message = "queued", 0, "Na fila"
    p.link_error, p.link_cancel_requested = None, False
    db.commit()
    get_dispatcher().enqueue(BRICK_TASK, p.id, part, wish)
    return p


def _idea(p: AnimationProject) -> str:
    if p.input_type == "video_link":
        found = video_link.saved_premise(p)
        if found:
            return found
    return p.brief_text or "\n".join(f"{s.title}. {s.excerpt or ''}" for s in p.sources)


def told_before(db: Session, project_id: str) -> list[str]:
    """Últimas histórias criadas, para a próxima não repetir o tema."""
    rows = db.scalars(
        select(AnimationProject)
        .where(AnimationProject.visual_style == BRICK_STYLE, AnimationProject.script_json.is_not(None))
        .order_by(AnimationProject.created_at.desc())
        .limit(8)
    )
    said = [r.script_json["brick"] for r in rows if is_brick(r) and r.id != project_id]
    return [f"{r.get('title')} ({str(r.get('premise') or '')[:120]})" for r in said][:6]


def create(project_id: str, idea: str, seconds: int, avoid: list[str], on_progress, is_cancelled) -> dict:  # noqa: ANN001, PLR0913
    """História completa. O que a IA gratuita não entregar na 1ª volta é pedido mais uma vez."""
    from app.services.studio import service  # noqa: PLC0415
    from app.services.studio.jobs import animation_dir  # noqa: PLC0415

    mark = hashlib.sha256(json.dumps([idea, seconds]).encode()).hexdigest()[:12]
    base = animation_dir(project_id) / "criacao"
    result: dict = {}
    for _ in range(2):
        result = brick_writer.compose(
            idea,
            seconds=seconds,
            avoid=avoid,
            transport=service.http_transport,
            store=base / mark,
            on_progress=on_progress,
            is_cancelled=is_cancelled,
        )
        if not result["notes"]:
            break
    shutil.rmtree(base, ignore_errors=True)  # terminou: a próxima criação começa do zero
    return result


def apply(db: Session, p: AnimationProject, result: dict, notes: list[str] | None = None) -> None:
    """Guarda a história nova e o título (se a pessoa não escolheu um)."""
    from app.services.studio import service  # noqa: PLC0415

    auto = " ".join((p.brief_text or "").split())[:80]
    title = str(result["raw"].get("title") or p.title)[:150]
    if p.title in (auto, (p.script_json or {}).get("title")) or p.input_type in ("video_link", "url"):
        p.title = title
    p.script_json = service.sc.finalize(
        {
            "kind": "brick",
            "title": title,
            "brick": result["raw"],
            "plan": result["story"],
            "blocks": [],
            "notes": [],
        },
        "gemini",
        result["notes"] + (notes or []),
    )
    _changed(db, p)


def _changed(db: Session, p: AnimationProject) -> None:
    from app.services.studio import service  # noqa: PLC0415

    p.script_approved_at = None
    service._clear_storyboard(db, p)  # noqa: SLF001
    p.status = "script_ready"


def run(project_id: str, part: str | None = None, wish: str = "") -> None:
    from app.services.studio import service  # noqa: PLC0415

    control = video_link._Control(project_id)  # noqa: SLF001
    with SessionLocal() as db:
        p = db.get(AnimationProject, project_id)
        if p is None or p.link_status != "queued":
            return
        p.link_status, p.link_progress = "running", 0
        db.commit()
        idea, seconds, avoid = _idea(p), p.target_duration_seconds, told_before(db, project_id)
        script = p.script_json or {}
    outcome, error, result = "completed", None, None
    try:
        if part is None:
            result = create(project_id, idea, seconds, avoid, control.set, control.cancelled)
        else:
            control.set(15, f"Criando de novo: {PARTS[part].lower()}")
            result = brick_writer.redo(
                script["brick"], script["plan"], part, wish, transport=service.http_transport
            )
        if control.cancelled():
            raise CancelledError
    except CancelledError:
        outcome = "cancelled"
    except AppError as exc:
        outcome, error = "failed", exc.message
    except GeminiError as exc:
        logger.warning("Boneco 3D: %s falhou (%s)", part, exc.kind)
        outcome, error = (
            "failed",
            "A IA gratuita não respondeu agora; nada foi trocado. Tente em alguns minutos.",
        )
    except Exception as exc:
        logger.exception("Falha ao criar o boneco 3D %s", project_id)
        outcome, error = "failed", f"Erro inesperado ({type(exc).__name__})."

    with SessionLocal() as db:
        p = db.get(AnimationProject, project_id)
        if p is None:
            return
        if p.link_cancel_requested and outcome == "completed":  # cancelou no último instante
            outcome = "cancelled"
        if outcome == "completed":
            if part is None:
                apply(db, p, result)
            else:
                p.script_json = {**p.script_json, "brick": result, "edited_at": utcnow().isoformat()}
                _changed(db, p)
            p.link_progress = 100
        p.link_status, p.link_cancel_requested, p.link_error = outcome, False, error
        ready = "História pronta" if part is None else f"{PARTS[part]}: versão nova pronta"
        p.link_message = {"completed": ready, "cancelled": "Cancelado"}.get(outcome, "Falhou")
        db.commit()


# ------------------------------------------------------------------------------- edição
def save(db: Session, project_id: str, lines: list[dict], voices: dict[str, str]) -> AnimationProject:
    """Falas, câmeras e vozes editadas pela pessoa. Desfaz a aprovação."""
    p, raw = _need(db, project_id)
    ensure_idle(p)
    lines = [q for q in lines if str(q.get("text") or "").replace("|", " ").strip()]
    if not lines:
        raise AppError("empty_script", "A história precisa de pelo menos uma fala.", 422)
    cuts = sum(len([w for w in str(q["text"]).split("|") if w.strip()]) for q in lines)
    if len(lines) > 40 or cuts > spec.MAX_SHOTS:
        raise AppError(
            "too_long",
            f"São no máximo 40 falas e {spec.MAX_SHOTS} planos. Junte ou apague algumas falas.",
            422,
        )
    new = {**raw, "lines": lines, "cast": [dict(c) for c in raw.get("cast") or []]}
    narrator = spec.slug(raw.get("narrator_is"))
    for who, voice in voices.items():
        if voice not in spec.VOICES:
            raise AppError("invalid_voice", "Voz inválida.", 422)
        if who in ("narrador", narrator):
            new["narrator_voice"] = voice
        for c in new["cast"]:
            if spec.slug(c.get("id")) == who:
                c["voice"] = voice
    new["lines"] = brick_writer.plain_lines(spec.clean(new))
    p.script_json = {**p.script_json, "brick": new, "edited_at": utcnow().isoformat()}
    flag_modified(p, "script_json")
    _changed(db, p)
    db.commit()
    return p


# ------------------------------------------------------------------------------- prévias
def _folder(p: AnimationProject) -> Path:
    from app.services.studio.jobs import animation_dir  # noqa: PLC0415

    return animation_dir(p.id) / "previews"


def _guard(p: AnimationProject):  # noqa: ANN202
    def check() -> None:
        if p.render_status in ("queued", "rendering"):
            raise AppError(
                "render_active", "A placa de vídeo está gerando o vídeo; a prévia volta depois.", 409
            )

    return check


def shot_file(db: Session, project_id: str, index: int) -> Path:
    p, raw = _need(db, project_id)
    files = brick.stills(raw, _folder(p), before=_guard(p))
    if not 0 <= index < len(files):
        raise AppError("not_found", "Plano não encontrado.", 404)
    return files[index]


def line_file(db: Session, project_id: str, line: int) -> Path:
    """Primeiro plano da fala (cada fala é uma cena do storyboard)."""
    _, raw = _need(db, project_id)
    counts = [len(q["shots"]) for q in spec.clean(raw)["lines"]]
    return shot_file(db, project_id, sum(counts[:line]))


def person_file(db: Session, project_id: str, key: str) -> Path:
    p, raw = _need(db, project_id)
    ids = [c["id"] for c in spec.clean(raw)["cast"]]
    if key not in ids:
        raise AppError("not_found", "Personagem não encontrado.", 404)
    return brick.portraits(raw, _folder(p), before=_guard(p))[ids.index(key)]


def giant_file(db: Session, project_id: str) -> Path:
    p, raw = _need(db, project_id)
    if spec.clean(raw)["giant"] is None:
        raise AppError("not_found", "Esta história não tem gigante.", 404)
    return brick.giant_picture(raw, _folder(p), before=_guard(p))
