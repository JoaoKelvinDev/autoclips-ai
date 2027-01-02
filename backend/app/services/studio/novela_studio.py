"""Frutas realistas dentro do Studio: história pela IA, imagens de conferência (grátis), edição e próxima parte.

A criação usa as colunas ``link_*``, como o Boneco 3D. O vídeo (que gasta os créditos do Flow) só é gerado
pelo botão "Gerar vídeo", depois de a pessoa aprovar a história.
"""

from __future__ import annotations

import logging
import shutil
import threading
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
from app.services.studio import flow_robot, novela_render, video_link
from app.services.studio import novela_writer as writer
from app.services.studio.brick_studio import ensure_idle
from app.services.studio.catalog import FRUIT_STYLE

logger = logging.getLogger(__name__)

NOVELA_TASK = "studio.novela"
MIN_SECONDS, MAX_SECONDS = 30, 60
IMAGES = "imagens"


def is_novela(p: AnimationProject) -> bool:
    return (p.script_json or {}).get("kind") == "novela"


def folder_of(project_id: str) -> Path:
    from app.services.studio.jobs import animation_dir  # noqa: PLC0415 - evita import circular

    return animation_dir(project_id) / "novela"


def _need(db: Session, project_id: str) -> tuple[AnimationProject, dict]:
    p = db.get(AnimationProject, project_id)
    if p is None:
        raise AppError("not_found", "Projeto de animação não encontrado.", 404)
    if not is_novela(p):
        raise AppError("not_novela", "Este projeto ainda não tem uma história de frutas.", 409)
    return p, p.script_json["novela"]


# ------------------------------------------------------------------------------- o que a tela recebe
def options() -> dict:
    return {
        "min_seconds": MIN_SECONDS,
        "max_seconds": MAX_SECONDS,
        "credits_by_duration": {
            str(d): writer.scene_count(d) * flow_robot.CLIP_COST for d in (30, 45, 60)
        },
        "max_words": writer.MAX_WORDS,
        "moods": [{"value": k, "label": v} for k, v in writer.MOODS.items()],
    }


def view(p: AnimationProject) -> dict:
    novela, folder = p.script_json["novela"], folder_of(p.id)
    todo, store = writer.plan(novela), novela_render.Store(folder)
    scenes = []
    for s, recipe in zip(novela["scenes"], todo["scenes"], strict=True):
        image, clip = recipe["image"]["key"], recipe["clip"]["key"]
        ready = store.clip(clip).is_file()
        scenes.append(
            {
                **{k: s[k] for k in ("summary", "left", "right", "mood", "place")},
                "context": s.get("context", ""),
                "lines": s["lines"],
                "seconds": writer.seconds(s),
                # a chave muda quando a imagem muda: o navegador busca a nova
                "image": image if store.image(image).is_file() else None,
                "clip": clip if ready else None,
                "problem": novela_render.heard_problem(s, store.items.get(clip, {}).get("words"))
                if ready
                else None,
            }
        )
    lack = novela_render.missing(novela, folder)
    return {
        "title": novela["title"],
        "premise": novela["premise"],
        "part": novela["part"],
        "cast": [
            {
                **{k: c[k] for k in ("id", "name", "fruit")},
                "image": todo["cast"][c["id"]]["key"]
                if c["id"] in todo["cast"] and store.image(todo["cast"][c["id"]]["key"]).is_file()
                else None,
            }
            for c in novela["cast"]
        ],
        "scenes": scenes,
        "seconds": round(sum(writer.seconds(s) for s in novela["scenes"])),
        "missing_images": lack["images"],
        "missing_clips": lack["clips"],
        "credits": lack["credits"],
        "clip_cost": flow_robot.CLIP_COST,
    }


def storyboard(novela: dict) -> list[dict]:
    """Uma cena do Studio por cena da novela."""
    names = {c["id"]: c["name"] for c in novela["cast"]}
    return [
        {
            "block_id": None,
            "duration_seconds": writer.seconds(s),
            "narration_text": " ".join(f"{names[q['who']]}: {q['text']}" for q in s["lines"]),
            "visual_description": s["summary"] or s["action"][:300],
            "on_screen_text": s.get("context") or None,
            "transition": None,
            "layout": "novela",
            "asset_requirements": [],
            "source_reference_ids": [],
        }
        for s in novela["scenes"]
    ]


# ------------------------------------------------------------------------------- criação
def start(db: Session, p: AnimationProject, part: str | None = None, wish: str = "") -> AnimationProject:
    """Põe na fila a história inteira, as imagens (``imagens``) ou outra versão de uma cena (``cena:2``)."""
    from app.services.studio.service import _ai_ready  # noqa: PLC0415 - evita import circular
    from app.workers.dispatcher import get_dispatcher  # noqa: PLC0415

    ensure_idle(p)
    if part is not None:
        if not is_novela(p):
            raise AppError("no_script", "Crie a história primeiro.", 409)
        if part != IMAGES:
            kind, _, number = part.partition(":")
            if kind != "cena" or not number.isdigit() or int(number) >= len(p.script_json["novela"]["scenes"]):
                raise AppError("not_found", "Cena não encontrada.", 404)
    if part == IMAGES:
        need_flow()
    elif (part is None or wish) and not _ai_ready():
        raise AppError(
            "ai_not_configured",
            "O estilo Frutas realistas precisa da IA. Configure a chave gratuita do Gemini.",
            409,
        )
    p.link_status, p.link_progress, p.link_message = "queued", 0, "Na fila"
    p.link_error, p.link_cancel_requested = None, False
    db.commit()
    get_dispatcher().enqueue(NOVELA_TASK, p.id, part, wish)
    return p


def need_flow() -> None:
    """Antes de pôr na fila: navegador instalado e conta conectada."""
    flow = flow_robot.status()
    if not flow["available"]:
        raise AppError("no_browser", "Este estilo precisa do Microsoft Edge instalado neste computador.", 409)
    if not flow["connected"]:
        raise AppError("flow_login", "Conecte a sua conta do Google Flow primeiro.", 409)


def told_before(db: Session, project_id: str) -> list[str]:
    rows = db.scalars(
        select(AnimationProject)
        .where(AnimationProject.visual_style == FRUIT_STYLE, AnimationProject.script_json.is_not(None))
        .order_by(AnimationProject.created_at.desc())
        .limit(10)
    )
    said = [r.script_json["novela"] for r in rows if is_novela(r) and r.id != project_id]
    return list(dict.fromkeys(f"{n['title']} ({n['premise'][:140]})" for n in said))[:6]


def create(idea: str, seconds: int, avoid: list[str], previous: dict | None = None) -> dict:
    from app.services.studio import service  # noqa: PLC0415

    return writer.write(
        idea, seconds=seconds, avoid=avoid, previous=previous, transport=service.http_transport
    )


def apply(db: Session, p: AnimationProject, novela: dict, notes: list[str] | None = None) -> None:
    from app.services.studio import service  # noqa: PLC0415

    auto = " ".join((p.brief_text or "").split())[:80]
    title = (novela["title"] or p.title)[:140]
    if novela["part"] > 1:
        title = f"{title} (parte {novela['part']})"
    if p.title in (auto, (p.script_json or {}).get("title")) or p.input_type in ("video_link", "url"):
        p.title = title
    p.script_json = service.sc.finalize(
        {"kind": "novela", "title": title, "novela": novela, "blocks": [], "notes": []}, "gemini", notes or []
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
        idea = (p.input_type == "video_link" and video_link.saved_premise(p)) or p.brief_text
        idea = idea or "\n".join(f"{s.title}. {s.excerpt or ''}" for s in p.sources)
        seconds, avoid = p.target_duration_seconds, told_before(db, project_id)
        previous = (p.style_guide_json or {}).get("previous_novela")
        novela = (p.script_json or {}).get("novela")
    outcome, error, result = "completed", None, None
    try:
        if part is None:
            control.set(15, "A IA está escrevendo a história (1 a 2 minutos)")
            result = create(idea, seconds, [] if previous else avoid, previous)
        elif part == IMAGES:
            novela_render.generate(
                novela,
                folder_of(project_id),
                clips=False,
                on_progress=lambda v, m: control.set(v, m, force=False),
                is_cancelled=control.cancelled,
            )
        else:
            index = int(part.partition(":")[2])
            control.set(30, f"Refazendo a cena {index + 1}")
            result = writer.redo_scene(novela, index, wish, service.http_transport)
        if result is not None and control.cancelled():
            raise CancelledError
    except CancelledError:
        outcome = "cancelled"
    except (AppError, flow_robot.FlowError) as exc:
        outcome, error = "failed", exc.message
    except GeminiError as exc:
        logger.warning("Frutas realistas: %s falhou (%s)", part, exc.kind)
        outcome, error = (
            "failed",
            "A IA gratuita não respondeu agora; nada foi trocado. Tente em alguns minutos.",
        )
    except Exception as exc:
        logger.exception("Falha ao criar a história de frutas %s", project_id)
        outcome, error = "failed", f"Erro inesperado ({type(exc).__name__})."

    with SessionLocal() as db:
        p = db.get(AnimationProject, project_id)
        if p is None:
            return
        if p.link_cancel_requested and result is not None:
            outcome = "cancelled"
        if outcome == "completed":
            if part is None:
                apply(db, p, result)
            elif result is not None:
                p.script_json = {**p.script_json, "novela": result, "edited_at": utcnow().isoformat()}
                _changed(db, p)
            p.link_progress = 100
        p.link_status, p.link_cancel_requested, p.link_error = outcome, False, error
        ready = {None: "História pronta", IMAGES: "Imagens prontas"}.get(part, "Cena trocada")
        p.link_message = {"completed": ready, "cancelled": "Cancelado"}.get(outcome, "Falhou")
        db.commit()


# ------------------------------------------------------------------------------- edição
def save(db: Session, project_id: str, scenes: list[dict]) -> AnimationProject:
    """Falas, quem fala e clima de cada cena. ``source`` diz qual cena salva é esta (as outras saem)."""
    p, novela = _need(db, project_id)
    ensure_idle(p)
    new = []
    for s in scenes:
        if not 0 <= s["source"] < len(novela["scenes"]):
            raise AppError("not_found", "Cena não encontrada.", 404)
        old = novela["scenes"][s["source"]]
        lines = []
        for i, q in enumerate(s["lines"]):
            tone = old["lines"][i]["tone"] if i < len(old["lines"]) else ""
            lines.append({"who": q["who"], "text": q["text"], "tone": tone})
        context = old.get("context", "") if s.get("context") is None else s["context"]
        new.append({**old, "lines": lines, "mood": s.get("mood") or old["mood"], "context": context})
    clean = writer.clean({**novela, "scenes": new})
    if len(clean["scenes"]) != len(scenes) or not clean["scenes"]:
        raise AppError("empty_scene", "Cada cena precisa de pelo menos uma fala de quem aparece nela.", 422)
    p.script_json = {**p.script_json, "novela": clean, "edited_at": utcnow().isoformat()}
    flag_modified(p, "script_json")
    _changed(db, p)
    db.commit()
    return p


def next_part(db: Session, p: AnimationProject, new: AnimationProject) -> AnimationProject:
    """Continuação: mesmos personagens, mesmas imagens de referência e o mesmo projeto no Flow."""
    novela = p.script_json["novela"]
    new.style_guide_json = {**(p.style_guide_json or {}), "previous_novela": novela}
    db.add(new)
    db.commit()
    source, target = folder_of(p.id), folder_of(new.id)
    before, after = novela_render.Store(source), novela_render.Store(target)
    if before.data.get("project"):
        after.data["project"] = before.data["project"]
        after.save()
    for c in writer.plan(novela)["cast"].values():
        if before.image(c["key"]).is_file():
            after.image(c["key"]).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(before.image(c["key"]), after.image(c["key"]))
    return start(db, new)


# ------------------------------------------------------------------------------- arquivos e conta
def media_file(db: Session, project_id: str, kind: str, key: str) -> Path:
    """Imagem ou clipe já gerado. Só aceita chaves que estão na história."""
    _, novela = _need(db, project_id)
    todo, store = writer.plan(novela), novela_render.Store(folder_of(project_id))
    images = {c["key"] for c in todo["cast"].values()} | {s["image"]["key"] for s in todo["scenes"]}
    clips = {s["clip"]["key"] for s in todo["scenes"]}
    path = store.image(key) if kind == "image" else store.clip(key)
    if key not in (images if kind == "image" else clips) or not path.is_file():
        raise AppError("not_found", "Este arquivo ainda não foi gerado.", 404)
    return path


def connect() -> dict:
    """Abre a janela do Flow para a pessoa entrar na conta; fecha sozinha quando ler os créditos."""
    flow = flow_robot.status()
    if not flow["available"]:
        raise AppError("no_browser", "Este estilo precisa do Microsoft Edge instalado neste computador.", 409)
    if flow["busy"]:
        raise AppError("flow_busy", "A janela do Flow já está aberta.", 409)
    threading.Thread(target=flow_robot.connect, name="flow-connect", daemon=True).start()
    return {**flow, "busy": True, "signing_in": True, "error": None}
