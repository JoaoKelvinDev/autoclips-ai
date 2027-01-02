"""Studio — render do vídeo em background (Fase 0.7B).

O estado do render fica na própria ``animation_projects`` (status, progresso, mensagem, erro e
pedido de cancelamento). O job roda no worker local (thread) ou no Celery, como os demais.
"""

from __future__ import annotations

import hashlib
import logging
import re
import shutil
import threading
import time
import unicodedata
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.errors import AppError
from app.core.types import utcnow
from app.media.errors import CancelledError
from app.media.subtitles import STYLE_LABELS, STYLES
from app.models.animations import AnimationProject
from app.services.studio import render as studio_render
from app.services.studio import tts
from app.services.studio.catalog import cast_world
from app.studio_art import sound
from app.studio_art.scenery import has_art, is_indoor, scene_key
from app.studio_art.themes import THEMES, resolve_theme
from app.studio_art.worlds import LOCATION_LABELS, WORLDS, pick_locations, public_worlds
from app.workers.dispatcher import get_dispatcher

log = logging.getLogger(__name__)

RENDER_TASK = "studio.render"
RENDER_ACTIVE = ("queued", "rendering")
DEFAULT_CAPTION = "bold"
BRICK_GAIN = {"low": 0.55, "medium": 1.0, "high": 1.5}  # volume da trilha do boneco 3D


def animation_dir(project_id: str) -> Path:
    if not re.fullmatch(r"[0-9a-fA-F-]{36}", project_id):
        raise AppError("invalid_id", "Identificador inválido.", 422)
    path = get_settings().storage_path / "animation_projects" / project_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def delete_files(project_id: str) -> None:
    path = get_settings().storage_path / "animation_projects" / project_id
    if path.exists():
        shutil.rmtree(path, ignore_errors=True)


def _get(db: Session, project_id: str) -> AnimationProject:
    p = db.get(AnimationProject, project_id)
    if p is None:
        raise AppError("not_found", "Projeto de animação não encontrado.", 404)
    return p


def project_theme(p: AnimationProject) -> tuple[str, str]:
    """(escolhido, efetivo): "auto" usa o assunto do título e da narração."""
    selected = (p.style_guide_json or {}).get("theme") or "auto"
    narration = " ".join(s.narration_text or "" for s in p.scenes) or " ".join(
        b.get("narration") or "" for b in (p.script_json or {}).get("blocks") or []
    )
    return selected, resolve_theme(selected, f"{p.title} {narration}")


def world_of(theme: str | None) -> str | None:
    """Mundo ilustrado do tema efetivo (``medieval``) ou ``None`` para os fundos com padrão."""
    return theme if theme in public_worlds() else None


def project_world(p: AnimationProject) -> str | None:
    return world_of(project_theme(p)[1])


def theme_options() -> list[dict]:
    opts = [{"value": k, "label": t.label, "group": "theme"} for k, t in THEMES.items()]
    opts += [
        {"value": k, "label": w["label"], "group": "world"} for k, w in WORLDS.items() if k in public_worlds()
    ]
    return opts


def recast_project(p: AnimationProject) -> None:
    """Refaz personagem/objeto das cenas para o elenco do mundo atual (ou do mundo “moderno”)."""
    from app.services.studio.storyboard import recast_scenes

    if (p.script_json or {}).get("kind") == "story":
        return  # na história, cada cena já tem o elenco e o lugar definidos pelo usuário
    roles = {b.get("id"): b.get("role") for b in (p.script_json or {}).get("blocks") or []}
    ordered = sorted(p.scenes, key=lambda x: x.scene_index)
    new = recast_scenes(
        [
            {
                "layout": s.layout,
                "narration_text": s.narration_text,
                "on_screen_text": s.on_screen_text,
                "visual_description": s.visual_description,
                "role": roles.get(s.block_id) or ("hook" if s.scene_index == 0 else "body"),
            }
            for s in ordered
        ],
        world=project_world(p),
        news_mode=p.input_type == "news_cluster",
    )
    for s, n in zip(ordered, new, strict=True):
        s.asset_requirements_json = n["asset_requirements"]
        s.visual_description = n["visual_description"]


def set_theme(db: Session, project_id: str, theme: str) -> AnimationProject:
    p = _get(db, project_id)
    if theme != "auto" and theme not in THEMES and theme not in public_worlds():
        raise AppError("invalid_theme", "Cenário inválido.", 422)
    if p.render_status in RENDER_ACTIVE:
        raise AppError("render_active", "Espere o vídeo terminar para trocar o cenário.", 409)
    before = cast_world(project_world(p))
    p.style_guide_json = {**(p.style_guide_json or {}), "theme": theme}
    if cast_world(project_world(p)) != before:
        recast_project(p)  # o elenco mudou de época (ex.: moderno ↔ medieval); a cidade usa o moderno
    for s in p.scenes:
        s.render_status = "pending"  # o vídeo atual fica desatualizado
    db.commit()
    return p


def diorama_settings() -> dict:
    """Voz, legenda e trilha que combinam com a maquete 3D (a pessoa pode trocar)."""
    from app.services.studio import diorama  # noqa: PLC0415

    voice = diorama.DEFAULT_VOICE
    return {
        "caption_style": "dynamic",
        "speed": diorama.DEFAULT_SPEED,
        "music": "upbeat",
        **({"voice": voice} if tts.voice_available(voice) else {}),
    }


def diorama_script(p: AnimationProject) -> dict | None:
    script = p.script_json or {}
    return script.get("diorama") if script.get("kind") == "diorama" else None


def brick_script(p: AnimationProject) -> dict | None:
    script = p.script_json or {}
    return script.get("brick") if script.get("kind") == "brick" else None


def novela_script(p: AnimationProject) -> dict | None:
    script = p.script_json or {}
    return script.get("novela") if script.get("kind") == "novela" else None


def diorama_preview_file(db: Session, project_id: str, index: int) -> Path:
    """Quadro de uma cena da maquete (todas são desenhadas juntas, uma vez por versão do roteiro)."""
    from app.services.studio import diorama  # noqa: PLC0415

    p = _get(db, project_id)
    script = diorama_script(p)
    if script is None or not 0 <= index < len(script["scenes"]):
        raise AppError("not_found", "Cena não encontrada.", 404)
    if p.render_status in RENDER_ACTIVE:
        raise AppError("render_active", "A placa de vídeo está gerando o vídeo; a prévia volta depois.", 409)
    return diorama.stills(script, animation_dir(p.id) / "previews")[index]


def diorama_place_file(db: Session, project_id: str, key: str) -> Path:
    """Volta de câmera num lugar da maquete ou na ``paisagem`` (refeita só quando o desenho muda)."""
    import json  # noqa: PLC0415

    from app.services.studio import diorama  # noqa: PLC0415

    p = _get(db, project_id)
    raw = diorama_script(p)
    if raw is None:
        raise AppError("not_found", "Este projeto não é uma maquete 3D.", 404)
    script = diorama.normalize(raw)
    plots = [s for s in script["scenes"] if s["type"] == "pedaco"]
    if key != "paisagem" and not (key.isdecimal() and 1 <= int(key) <= len(plots)):
        raise AppError("not_found", "Lugar não encontrado.", 404)
    shown = plots if key == "paisagem" else plots[int(key) - 1]
    mark = json.dumps([script.get("world"), script.get("scenery"), shown], sort_keys=True)
    folder = animation_dir(p.id) / "previews"
    dest = folder / f"lugar_{key}_{hashlib.sha256(mark.encode()).hexdigest()[:12]}.webp"
    if not dest.exists():
        if p.render_status in RENDER_ACTIVE:
            raise AppError(
                "render_active", "A placa de vídeo está gerando o vídeo; a prévia volta depois.", 409
            )
        for old in folder.glob(f"lugar_{key}_*.webp"):
            old.unlink(missing_ok=True)
        diorama.tour(script, key, dest)
    return dest


def diorama_portrait_file(db: Session, project_id: str, key: str) -> Path:
    """Retrato animado de um personagem da maquete (refeito só quando o visual muda)."""
    import json  # noqa: PLC0415

    from app.services.studio import diorama  # noqa: PLC0415

    p = _get(db, project_id)
    script = diorama_script(p)
    cast = diorama.normalize(script)["cast"] if script else []
    body = next((c["body"] for c in cast if c["id"] == key), None)
    if body is None:
        raise AppError("not_found", "Personagem não encontrado.", 404)
    digest = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:12]
    folder = animation_dir(p.id) / "previews"
    dest = folder / f"elenco_{key}_{digest}.webp"
    if not dest.exists():
        if p.render_status in RENDER_ACTIVE:
            raise AppError(
                "render_active", "A placa de vídeo está gerando o vídeo; a prévia volta depois.", 409
            )
        for old in folder.glob(f"elenco_{key}_*.webp"):
            if old.stem.rsplit("_", 1)[0] == f"elenco_{key}":
                old.unlink(missing_ok=True)
        diorama.portrait(body, dest)
    return dest


def project_voice(p: AnimationProject) -> tuple[str, float]:
    cfg = p.render_settings_json or {}
    voice = cfg.get("voice") or get_settings().piper_voice
    speed = float(cfg.get("speed") or get_settings().piper_length_scale)
    return voice, speed


def _validate_voice(voice: str | None, speed: float | None) -> None:
    if voice is not None:
        if voice not in tts.VOICES:
            raise AppError("invalid_voice", "Voz inválida.", 422)
        if not tts.voice_available(voice):
            raise AppError("voice_unavailable", "Esta voz não está disponível neste computador.", 422)
    if speed is not None and speed not in {s["value"] for s in tts.SPEEDS}:
        raise AppError("invalid_speed", "Velocidade inválida.", 422)


def voice_preview_file(
    db: Session, project_id: str, voice: str, speed: float, text: str | None = None
) -> Path:
    """Amostra curta da narração (primeira cena ou roteiro) com a voz e a velocidade escolhidas."""
    p = _get(db, project_id)
    _validate_voice(voice, speed)
    texts = [" ".join((text or "").split())]
    texts += [s.narration_text for s in sorted(p.scenes, key=lambda x: x.scene_index) if s.narration_text]
    texts += [b.get("narration") or "" for b in (p.script_json or {}).get("blocks") or []]
    words = (next((t for t in texts if t.strip()), "") or "Olá! Esta é a voz do seu vídeo.").split()
    sample = " ".join(words[:28])
    folder = animation_dir(p.id) / "previews"
    key = re.sub(r"[^A-Za-z0-9_-]", "", f"{voice}_{speed}")
    digest = hashlib.sha1(sample.encode()).hexdigest()[:10]  # noqa: S324
    dest = folder / f"voice_{key}_{digest}.wav"
    if not dest.exists():
        try:
            tts.synthesize(sample, dest, voice=voice, length_scale=speed)
        except tts.TTSError as exc:
            raise AppError("tts_failed", str(exc), 502) from exc
    return dest


# --- som (Fase 0.7C-5) --------------------------------------------------------------------------------
DEFAULT_MUSIC = "calm"
USER_MUSIC_PREFIX = "user:"
MUSIC_EXTENSIONS = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac"}


def music_dir() -> Path:
    """Pasta onde o usuário coloca as próprias músicas (só arquivos que ele tem direito de usar)."""
    path = get_settings().storage_path / "music"
    path.mkdir(parents=True, exist_ok=True)
    return path


def user_music_files() -> list[str]:
    return sorted(
        f.name for f in music_dir().iterdir() if f.is_file() and f.suffix.lower() in MUSIC_EXTENSIONS
    )


def music_options() -> list[dict]:
    opts = [{"value": "none", "label": "Sem trilha"}]
    opts += [{"value": k, "label": v} for k, v in sound.MUSIC_PRESETS.items()]
    opts += [{"value": f"{USER_MUSIC_PREFIX}{n}", "label": f"Minha: {n}"} for n in user_music_files()]
    return opts


def resolve_music(value: str | None) -> str | None:
    """Valor salvo → preset, caminho do arquivo do usuário ou ``None``. Bloqueia caminhos fora da pasta."""
    if not value or value == "none":
        return None
    if value in sound.MUSIC_PRESETS:
        return value
    if value.startswith(USER_MUSIC_PREFIX):
        name = value[len(USER_MUSIC_PREFIX) :]
        if name in user_music_files():
            return str(music_dir() / name)
    raise AppError("invalid_music", "Trilha inválida ou arquivo não encontrado na pasta de músicas.", 422)


def project_audio(p: AnimationProject) -> tuple[str, str, bool]:
    cfg = p.render_settings_json or {}
    return (
        cfg.get("music", DEFAULT_MUSIC),
        cfg.get("music_volume", "low"),
        bool(cfg.get("sfx", True)),
    )


def music_preview_file(value: str) -> Path:
    resolved = resolve_music(value)
    if resolved is None:
        raise AppError("invalid_music", "Escolha uma trilha para ouvir.", 422)
    if resolved not in sound.MUSIC_PRESETS:
        return Path(resolved)
    dest = get_settings().storage_path / "models" / "music" / f"preview_{resolved}.wav"
    if not dest.exists():
        sound.write_wav(sound.music_track(resolved, 12), dest)
    return dest


def _asset(s, kind: str) -> str | None:  # noqa: ANN001
    return next(
        (a.split(":", 1)[1] for a in s.asset_requirements_json or [] if a.startswith(f"{kind}:")), None
    )


def scene_themes(p: AnimationProject) -> list[str]:
    """Cenário de cada cena: o tema do projeto ou, num mundo, uma locação por cena (``medieval/castle``).

    No modo história, a cena já traz a locação escolhida (``location:city/square``) e ela vence; e se a
    cena aponta para um lugar da história que a IA já desenhou (``place:l1``), o desenho vence tudo, com a
    hora e o clima da cena (``gen:<arte>:night:rain``).
    """
    theme = project_theme(p)[1]
    ordered = sorted(p.scenes, key=lambda x: x.scene_index)
    world = world_of(theme)
    if world is None:
        auto = [theme] * len(ordered)
    else:
        auto = pick_locations(world, [f"{s.on_screen_text or ''} {s.narration_text or ''}" for s in ordered])
    arts = _place_arts(p)
    indoor = _indoor_places(p)
    out = []
    for s, a in zip(ordered, auto, strict=True):
        place = _asset(s, "place") or ""
        art = arts.get(place)
        if art:
            weather = _asset(s, "weather") or "clear"
            if weather == "rain" and place in indoor:
                weather = "rain_in"
            out.append(scene_key(art, _asset(s, "time") or "day", weather))
        else:
            out.append(_asset(s, "location") or a)
    return out


def _place_arts(p: AnimationProject) -> dict[str, str]:
    """Lugar da história → chave do desenho pronto (só os que já foram desenhados)."""
    from app.services.studio.scenery import place_art, story_of  # noqa: PLC0415

    out = {}
    for pl in (story_of(p) or {}).get("places") or []:
        key = place_art(pl)
        if has_art(key):
            out[pl["id"]] = key
    return out


def _indoor_places(p: AnimationProject) -> set[str]:
    from app.services.studio.scenery import story_of  # noqa: PLC0415

    return {
        pl["id"]
        for pl in (story_of(p) or {}).get("places") or []
        if is_indoor(pl.get("name") or "", pl.get("description") or "")
    }


def place_preview_file(db: Session, project_id: str, place_id: str) -> Path:
    """PNG do desenho do lugar (dia, tempo bom), guardado junto do desenho."""
    from app.services.studio.scenery import place_art, story_of  # noqa: PLC0415
    from app.studio_art.scenery import scenery_dir, scenery_location  # noqa: PLC0415

    p = _get(db, project_id)
    place = next((x for x in (story_of(p) or {}).get("places") or [] if x["id"] == place_id), None)
    if place is None:
        raise AppError("not_found", "Lugar não encontrado.", 404)
    art = place_art(place)
    dest = scenery_dir() / f"{art}.preview.png"
    if not dest.exists():
        loc = scenery_location(scene_key(art), 540, 960)
        if loc is None:
            raise AppError("not_ready", "O desenho deste lugar ainda não está pronto.", 404)
        loc.frame(0.0).save(dest)
    return dest


def location_label(key: str) -> str | None:
    if key.startswith("gen:"):
        return "Cenário desenhado"
    return LOCATION_LABELS.get(key)


def scene_dicts(p: AnimationProject) -> list[dict]:
    voice, speed = project_voice(p)
    ordered = sorted(p.scenes, key=lambda x: x.scene_index)
    return [
        {
            "layout": s.layout,
            "narration_text": s.narration_text,
            "on_screen_text": s.on_screen_text,
            "transition": s.transition,
            "asset_requirements": list(s.asset_requirements_json or []),
            "duration_seconds": s.duration_seconds,
            "theme": theme,
            "voice": _asset(s, "voice") if _asset(s, "voice") in tts.VOICES else voice,
            "speed": speed,
        }
        for s, theme in zip(ordered, scene_themes(p), strict=True)
    ]


def source_lines(p: AnimationProject) -> list[str]:
    lines = []
    for s in p.sources:
        if s.kind == "user_text":
            lines.append("Texto fornecido pelo usuário")
            continue
        parts = [x for x in (s.publisher, s.title) if x]
        line = " — ".join(parts) or (s.url or "Fonte")
        if s.published_at:
            line += f" ({s.published_at:%d/%m/%Y})"
        lines.append(line)
    return lines


def render_options() -> dict:
    return {
        "caption_styles": [{"key": k, "label": STYLE_LABELS[k]} for k in STYLES],
        "default_caption_style": DEFAULT_CAPTION,
        "themes": theme_options(),
        "voices": tts.voice_options(),
        "speeds": list(tts.SPEEDS),
        "default_voice": get_settings().piper_voice,
        "musics": music_options(),
        "music_volumes": [
            {"value": "low", "label": "Baixo"},
            {"value": "medium", "label": "Médio"},
            {"value": "high", "label": "Alto"},
        ],
        "default_music": DEFAULT_MUSIC,
        "music_folder": str(music_dir()),
    }


def render_view(p: AnimationProject) -> dict:
    outdated = bool(p.video_storage_key) and any(s.render_status != "rendered" for s in p.scenes)
    selected, resolved = project_theme(p)
    voice, speed = project_voice(p)
    music, music_volume, sfx = project_audio(p)
    return {
        "voice": voice,
        "speed": speed,
        "music": music,
        "music_volume": music_volume,
        "sfx": sfx,
        "theme": selected,
        "theme_resolved": resolved,
        "world": world_of(resolved),
        "status": p.render_status,
        "progress": round(p.render_progress or 0, 1),
        "message": p.render_message,
        "error": p.render_error,
        "caption_style": (p.render_settings_json or {}).get("caption_style", DEFAULT_CAPTION),
        "has_video": bool(p.video_storage_key),
        "video_duration_seconds": p.video_duration_seconds,
        "rendered_at": p.rendered_at,
        "outdated": outdated,
    }


# --- ações ---------------------------------------------------------------------------------------


def request_render(
    db: Session,
    project_id: str,
    caption_style: str | None = None,
    voice: str | None = None,
    speed: float | None = None,
    music: str | None = None,
    music_volume: str | None = None,
    sfx: bool | None = None,
) -> AnimationProject:
    p = _get(db, project_id)
    if p.render_status in RENDER_ACTIVE:
        raise AppError("render_active", "O vídeo já está sendo gerado.", 409)
    if (brick_script(p) or novela_script(p)) and p.link_status in ("queued", "running"):
        raise AppError("creation_active", "A IA ainda está criando. Espere terminar ou cancele.", 409)
    if novela_script(p):
        from app.services.studio import novela_render, novela_studio  # noqa: PLC0415

        if novela_render.missing(novela_script(p), novela_studio.folder_of(p.id))["clips"]:
            novela_studio.need_flow()
    if not p.scenes:
        raise AppError("no_storyboard", "Crie o storyboard antes de gerar o vídeo.", 409)
    missing = [
        s.scene_index + 1
        for s in p.scenes
        if s.layout != "sources_end" and not (s.narration_text or "").strip()
    ]
    if missing:
        raise AppError(
            "scene_without_narration", f"Cena(s) sem narração: {', '.join(map(str, missing))}.", 422
        )
    style = caption_style or (p.render_settings_json or {}).get("caption_style") or DEFAULT_CAPTION
    if style not in STYLES:
        raise AppError("invalid_settings", "Estilo de legenda inválido.", 422)
    _validate_voice(voice, speed)
    cfg = {**(p.render_settings_json or {}), "caption_style": style}
    if voice is not None:
        cfg["voice"] = voice
    if speed is not None:
        cfg["speed"] = speed
    if music is not None:
        resolve_music(music)  # valida
        cfg["music"] = music
    if music_volume is not None:
        if music_volume not in studio_render.MUSIC_VOLUMES:
            raise AppError("invalid_settings", "Volume da trilha inválido.", 422)
        cfg["music_volume"] = music_volume
    if sfx is not None:
        cfg["sfx"] = bool(sfx)
    p.render_settings_json = cfg
    p.render_status = "queued"
    p.render_progress = 0.0
    p.render_message = "Na fila"
    p.render_error = None
    p.render_cancel_requested = False
    p.status = "rendering"
    db.commit()
    get_dispatcher().enqueue(RENDER_TASK, p.id)
    return p


def cancel_render(db: Session, project_id: str) -> AnimationProject:
    p = _get(db, project_id)
    if p.render_status not in RENDER_ACTIVE:
        raise AppError("render_not_active", "Não há render em andamento.", 409)
    p.render_cancel_requested = True
    p.render_message = "Cancelando…"
    db.commit()
    return p


def video_file(db: Session, project_id: str) -> tuple[Path, str]:
    p = _get(db, project_id)
    if not p.video_storage_key:
        raise AppError("no_video", "O vídeo ainda não foi gerado.", 404)
    path = get_settings().storage_path / p.video_storage_key
    if not path.is_file():
        raise AppError("no_video", "O arquivo do vídeo não foi encontrado.", 404)
    return path, f"{_slug(p.title)}.mp4"


def scene_preview_file(db: Session, project_id: str, scene_id: str) -> Path:
    p = _get(db, project_id)
    scene = next((s for s in p.scenes if s.id == scene_id), None)
    if scene is None:
        raise AppError("not_found", "Cena não encontrada.", 404)
    idx = sorted(p.scenes, key=lambda x: x.scene_index).index(scene)
    if diorama_script(p):
        return diorama_preview_file(db, project_id, idx)
    if brick_script(p):
        from app.services.studio import brick_studio  # noqa: PLC0415

        return brick_studio.line_file(db, project_id, idx)
    if novela_script(p):
        raise AppError("not_found", "As imagens desta história aparecem nas cenas dela.", 404)
    data = scene_dicts(p)[idx]
    dest = animation_dir(p.id) / "previews" / f"{scene.id}.png"
    return studio_render.scene_preview(data, idx, dest, sources=source_lines(p), size=(540, 960))


def _slug(text: str) -> str:
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    t = re.sub(r"[^A-Za-z0-9]+", "-", t).strip("-").lower()
    return t[:60] or "animacao"


# --- job -------------------------------------------------------------------------------------------


class _Control:
    """Grava progresso no banco (no máx. 1x/s) e lê o pedido de cancelamento (no máx. 2x/s)."""

    def __init__(self, project_id: str) -> None:
        self.project_id = project_id
        self._last_write = 0.0
        self._last_read = 0.0
        self._cancelled = False
        self._lock = threading.Lock()

    def progress(self, value: float, message: str) -> None:
        now = time.monotonic()
        if now - self._last_write < 1 and value < 100:
            return
        self._last_write = now
        with self._lock, SessionLocal() as db:
            p = db.get(AnimationProject, self.project_id)
            if p is not None:
                p.render_progress = value
                p.render_message = message
                db.commit()

    def cancelled(self) -> bool:
        now = time.monotonic()
        if self._cancelled or now - self._last_read < 0.5:
            return self._cancelled
        self._last_read = now
        with SessionLocal() as db:
            p = db.get(AnimationProject, self.project_id)
            self._cancelled = p is None or p.render_cancel_requested
        return self._cancelled


def _draw_missing_scenery(db: Session, p: AnimationProject) -> None:
    """Antes do render, desenha os lugares da história que ainda não têm desenho (quando a IA está ligada)."""
    from app.services.studio import scenery  # noqa: PLC0415

    def on_place(i: int, n: int, place: dict) -> None:
        p.render_message = f"Desenhando o cenário {i + 1} de {n}: {place.get('name')}"[:200]
        db.commit()

    try:
        scenery.ensure_project(p.id, on_place)
    except Exception as exc:  # noqa: BLE001 - sem desenho, a cena usa o cenário pronto
        log.warning("Cenários não desenhados antes do render: %s", exc)
    db.refresh(p)


def run_render(project_id: str) -> None:
    control = _Control(project_id)
    with SessionLocal() as db:
        p = db.get(AnimationProject, project_id)
        if p is None or p.render_status != "queued":
            return
        p.render_status = "rendering"
        p.render_message = "Preparando"
        db.commit()
        maquete, boneco, novela = diorama_script(p), brick_script(p), novela_script(p)
        if not (maquete or boneco or novela):
            _draw_missing_scenery(db, p)
        scenes = [] if maquete or boneco or novela else scene_dicts(p)
        voice, speed = project_voice(p)
        sources = source_lines(p)
        style = (p.render_settings_json or {}).get("caption_style", DEFAULT_CAPTION)
        music_value, music_volume, sfx = project_audio(p)
        work_dir = animation_dir(p.id) / "render"
        storage_root = get_settings().storage_path

    outcome, error = "completed", None
    result = None
    try:
        common = {
            "caption_style": style,
            "music": resolve_music(music_value),
            "music_volume": music_volume,
            "sfx": sfx,
            "on_progress": control.progress,
            "is_cancelled": control.cancelled,
        }
        if maquete:
            from app.services.studio import diorama  # noqa: PLC0415 - carrega o 3D só quando usado

            result = diorama.render(maquete, work_dir, voice=voice, speed=speed, **common)
        elif boneco:  # vozes, trilha, efeitos e legenda já nascem da história
            from app.services.studio import brick  # noqa: PLC0415

            result = brick.render(
                boneco,
                work_dir,
                music_gain=BRICK_GAIN.get(music_volume, 1.0) if music_value != "none" else 0.0,
                on_progress=control.progress,
                is_cancelled=control.cancelled,
            )
        elif novela:  # as vozes vêm do próprio clipe; aqui entram os cortes e a trilha
            from app.services.studio import novela_render, novela_studio  # noqa: PLC0415

            result = novela_render.render(
                novela,
                novela_studio.folder_of(project_id),
                work_dir,
                music_gain=BRICK_GAIN.get(music_volume, 1.0) if music_value != "none" else 0.0,
                on_progress=control.progress,
                is_cancelled=control.cancelled,
            )
        else:
            result = studio_render.render_video(scenes, work_dir, sources=sources, **common)
    except CancelledError:
        outcome = "cancelled"
    except studio_render.StudioRenderError as exc:
        outcome, error = "failed", exc.message
    except Exception:
        log.exception("Falha inesperada no render da animação %s", project_id)
        outcome, error = "failed", "Erro interno ao gerar o vídeo."

    with SessionLocal() as db:
        p = db.get(AnimationProject, project_id)
        if p is None:  # projeto apagado durante o render
            return
        p.render_status = outcome
        p.render_cancel_requested = False
        if result is not None:
            p.video_storage_key = result.path.relative_to(storage_root).as_posix()
            p.video_duration_seconds = round(result.duration, 2)
            p.rendered_at = utcnow()
            p.render_progress = 100.0
            p.render_message = "Pronto"
            p.status = "review"
            for s in p.scenes:
                s.render_status = "rendered"
        else:
            p.render_message = "Cancelado" if outcome == "cancelled" else "Falhou"
            p.render_error = error
            p.status = "review" if p.video_storage_key else "storyboard_ready"
        db.commit()
        if outcome == "completed":  # o vídeo pronto entra sozinho na agenda do TikTok (se ligado)
            from app.services.publishing.service import auto_schedule_animation  # noqa: PLC0415

            auto_schedule_animation(db, project_id)


def recover_interrupted_renders() -> int:
    """No modo local, renders 'ativos' após reiniciar a API foram interrompidos."""
    with SessionLocal() as db:
        rows = db.scalars(
            select(AnimationProject).where(AnimationProject.render_status.in_(RENDER_ACTIVE))
        ).all()
        for p in rows:
            p.render_status = "failed"
            p.render_message = "Interrompido"
            p.render_error = "O render foi interrompido (a API reiniciou). Tente novamente."
            p.render_cancel_requested = False
            p.status = "review" if p.video_storage_key else "storyboard_ready"
        db.commit()
        return len(rows)
