"""Elenco montado pela descrição (Fase V-2): prévia, "Redesenhar" e edição da aparência.

A aparência mora na própria chave do personagem (``look:...``, ver ``app.studio_art.looks``). Trocar a
aparência não exige aprovar o roteiro de novo: as cenas já criadas recebem a chave nova e ficam
pendentes de render.
"""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.types import utcnow
from app.models.animations import AnimationProject
from app.services.studio import jobs, scenery
from app.services.studio import story as st
from app.services.studio.catalog import CHARACTERS
from app.studio_art import character_image, looks

logger = logging.getLogger(__name__)

PREVIEW_EMOTIONS = tuple(st.EMOTION_LABELS)


def _story(p: AnimationProject) -> dict:
    story = (p.script_json or {}).get("story")
    if not story:
        raise AppError("not_story", "Crie a história primeiro.", 409)
    return story


def _member(story: dict, key: str) -> dict:
    member = next((c for c in story.get("cast") or [] if c.get("key") == key), None)
    if member is None:
        raise AppError("not_found", "Personagem não encontrado.", 404)
    return member


def member_gender(member: dict) -> str:
    """Gênero do personagem: do look, se houver; senão pela voz (as vozes são separadas por gênero)."""
    if looks.is_look(member.get("character")):
        return looks.decode(member["character"])["g"]
    return "m" if member.get("voice") in st.VOICE_BY_GENDER["m"] else "f"


def member_view(member: dict) -> dict:
    """Personagem para a tela: aparência legível (quando é montado) ou o desenho pronto do catálogo."""
    character = member.get("character") or ""
    custom = looks.is_look(character)
    return {
        "key": member["key"],
        "name": member.get("name"),
        "description": member.get("description") or "",
        "custom": custom,
        "look": looks.describe(looks.decode(character)) if custom else None,
        "label": "Personagem montado" if custom else CHARACTERS.get(character, {}).get("label", character),
    }


def cast_view(p: AnimationProject) -> list[dict]:
    story = (p.script_json or {}).get("story") or {}
    return [member_view(c) for c in story.get("cast") or []]


def preview_file(db: Session, project_id: str, key: str, emotion: str = "neutral") -> Path:
    """PNG do personagem (guardado pela chave do desenho, então muda sozinho ao redesenhar)."""
    p = jobs._get(db, project_id)
    member = _member(_story(p), key)
    emotion = emotion if emotion in PREVIEW_EMOTIONS else "neutral"
    character = member.get("character") or "presenter"
    digest = hashlib.sha256(f"{character}|{emotion}".encode()).hexdigest()[:16]
    dest = jobs.animation_dir(p.id) / "cast" / f"{digest}.png"
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        character_image(character, 300, False, emotion, False).save(dest)
    return dest


def _swap_in_scenes(p: AnimationProject, old: str, new: str, name: str) -> int:
    """Troca a chave do personagem nas cenas já criadas (só onde o nome confere, porque dois
    personagens podem usar o mesmo desenho pronto). Devolve quantas cenas mudaram."""
    changed = 0
    name_of = {"character": "name", "partner": "partner_name"}
    for scene in p.scenes:
        reqs = list(scene.asset_requirements_json or [])
        found = {kind: value for kind, _, value in (str(r).partition(":") for r in reqs)}
        out = [
            f"{kind}:{new}" if kind in name_of and value == old and found.get(name_of[kind]) == name else r
            for r in reqs
            for kind, _, value in [str(r).partition(":")]
        ]
        if out != reqs:
            scene.asset_requirements_json = out
            scene.render_status = "pending"
            changed += 1
    return changed


def _new_look(member: dict, story: dict) -> str:
    """Aparência nova: pela IA (descrição), senão sorteada; nunca igual à atual."""
    gender = member_gender(member)
    description = member.get("description") or ""
    name = member.get("name") or member["key"]
    current = member.get("character")
    others = [
        c["character"]
        for c in story.get("cast") or []
        if c is not member and looks.is_look(c.get("character"))
    ]
    if scenery.ai_ready():
        try:
            key = st.gemini_look(name=name, description=description, gender=gender, avoid=[*others, current])
            if key != current:
                return key
        except Exception as exc:  # cota, rede, resposta fora do esquema...
            logger.warning("Look pela IA falhou: %s", type(exc).__name__)
    age = looks.decode(current)["a"] if looks.is_look(current) else looks.guess_age(description)
    for n in range(1, 50):
        key = looks.encode(looks.random_look(f"{name}#{n}#{current}", gender=gender, age=age))
        if key != current and key not in others:
            return key
    return current or "presenter"


def update_member(
    db: Session,
    project_id: str,
    key: str,
    *,
    look: dict | None = None,
    redraw: bool = False,
    description: str | None = None,
) -> AnimationProject:
    """Muda a aparência de um personagem: ``look`` (editor), ``redraw`` (nova pela IA/sorteio) ou só a descrição."""
    p = jobs._get(db, project_id)
    if p.render_status in jobs.RENDER_ACTIVE:
        raise AppError("render_active", "Espere o vídeo terminar para mudar o personagem.", 409)
    story = _story(p)
    cast = [dict(c) for c in story.get("cast") or []]
    member = _member({"cast": cast}, key)
    if description is not None:
        clean = " ".join(str(description).split())[:200]
        if clean:
            member["description"] = clean
        else:
            member.pop("description", None)
    old = member.get("character") or ""
    if look is not None:
        base = looks.describe(looks.decode(old)) if looks.is_look(old) else {"gender": member_gender(member)}
        member["character"] = looks.encode({**base, **look})
    elif redraw:
        member["character"] = _new_look(member, {"cast": cast})
    new = member["character"]
    p.script_json = {
        **(p.script_json or {}),
        "story": {**story, "cast": cast},
        "edited_at": utcnow().isoformat(),  # o editor recarrega a história com o elenco novo
    }
    if new != old:
        _swap_in_scenes(p, old, new, member.get("name") or member["key"])
    db.commit()
    return p
