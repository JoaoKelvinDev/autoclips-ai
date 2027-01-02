"""Studio — link de vídeo → história animada (Fase H-2).

Pipeline do job ``studio.video_link`` (estado próprio em ``link_*``, separado do render):

1. baixar (mesmos adaptadores dos Cortes: link direto com proteção SSRF ou yt-dlp, se ligado);
2. extrair o áudio e transcrever (faster-whisper local, idioma detectado);
3. tirar quadros espalhados pelo vídeo;
4. a IA (Gemini) olha a transcrição + quadros e descreve o vídeo (resumo, personagens, lugar, eventos);
5. a descrição vira a premissa do fluxo normal de história (``story.write_story``: analisar →
   escrever → ampliar), no modo ``retell`` (recontar) ou ``inspired`` (história nova inspirada);
6. a história fica em ``script_json`` para o usuário revisar e aprovar (o render continua manual);
   a tela final ganha o crédito do vídeo de origem.

O vídeo baixado é apagado no fim: só ficam a transcrição e o crédito em ``input_data_json``.
"""

from __future__ import annotations

import base64
import json
import logging
import shutil
import subprocess
import threading
import time
from pathlib import Path

import httpx

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.errors import AppError
from app.media.adapters import DownloadContext, pick_adapter
from app.media.audio import extract_audio
from app.media.errors import CancelledError, SourceError
from app.media.probe import ffprobe
from app.models.animations import AnimationProject
from app.providers.gemini_client import generate_text
from app.providers.transcription.base import TranscriptionCancelled, TranscriptionError
from app.services import transcription
from app.services.studio import diorama_writer
from app.services.studio import story as st
from app.services.studio.catalog import BRICK_STYLE, DIORAMA_STYLE, FRUIT_STYLE

logger = logging.getLogger(__name__)

LINK_TASK = "studio.video_link"
LINK_ACTIVE = ("queued", "running")
MODES = ("retell", "inspired")
MAX_SOURCE_SECONDS = 30 * 60  # vídeos mais longos que isso não viram um episódio curto
FRAMES = 6
TRANSCRIPT_CHARS = 12_000


class _Cancelled(Exception):
    pass


def link_dir(project_id: str) -> Path:
    from app.services.studio.jobs import animation_dir  # noqa: PLC0415

    path = animation_dir(project_id) / "link"
    path.mkdir(parents=True, exist_ok=True)
    return path


def link_view(p: AnimationProject) -> dict | None:
    if p.input_type != "video_link":
        return None
    data = p.input_data_json or {}
    return {
        "status": p.link_status,
        "progress": round(p.link_progress or 0, 1),
        "message": p.link_message,
        "error": p.link_error,
        "url": data.get("video_url"),
        "mode": data.get("video_mode") or "retell",
        "source_title": data.get("source_title"),
        "source_channel": data.get("source_channel"),
        "source_duration": data.get("source_duration"),
        "has_transcript": bool(data.get("transcript")),
        "summary": (data.get("video_analysis") or {}).get("summary"),
    }


def start(db, project_id: str, mode: str | None = None) -> AnimationProject:  # noqa: ANN001
    """Põe a análise do link na fila (também serve para refazer com outro modo)."""
    from app.workers.dispatcher import get_dispatcher  # noqa: PLC0415

    p = db.get(AnimationProject, project_id)
    if p is None:
        raise AppError("not_found", "Projeto de animação não encontrado.", 404)
    if p.input_type != "video_link":
        raise AppError("not_video_link", "Este projeto não veio de um link de vídeo.", 409)
    if p.link_status in LINK_ACTIVE:
        raise AppError("link_active", "O vídeo já está sendo analisado.", 409)
    if p.render_status in ("queued", "rendering"):
        raise AppError("render_active", "Espere o render terminar ou cancele antes.", 409)
    if mode is not None:
        if mode not in MODES:
            raise AppError("invalid_mode", "Modo inválido.", 422)
        p.input_data_json = {**(p.input_data_json or {}), "video_mode": mode}
    p.link_status = "queued"
    p.link_progress = 0
    p.link_message = "Na fila"
    p.link_error = None
    p.link_cancel_requested = False
    db.commit()
    get_dispatcher().enqueue(LINK_TASK, p.id)
    return p


def cancel(db, project_id: str) -> AnimationProject:  # noqa: ANN001
    p = db.get(AnimationProject, project_id)
    if p is None:
        raise AppError("not_found", "Projeto de animação não encontrado.", 404)
    if p.link_status not in LINK_ACTIVE:
        raise AppError("link_idle", "Não há análise em andamento.", 409)
    if p.link_status == "queued":
        p.link_status = "cancelled"
        p.link_message = "Cancelado"
    else:
        p.link_cancel_requested = True
        p.link_message = "Cancelando..."
    db.commit()
    return p


def recover_interrupted_links() -> int:
    """Na subida da API: análises que estavam rodando morreram junto com o processo."""
    from sqlalchemy import select  # noqa: PLC0415

    with SessionLocal() as db:
        rows = db.scalars(select(AnimationProject).where(AnimationProject.link_status.in_(LINK_ACTIVE))).all()
        for p in rows:
            p.link_status = "failed"
            p.link_message = "Interrompido"
            p.link_error = "O trabalho foi interrompido (a API reiniciou). Tente de novo."
            p.link_cancel_requested = False
        db.commit()
        return len(rows)


# --- etapas ----------------------------------------------------------------------------------------


class _Control:
    """Progresso no banco (no máx. 1x/s) e leitura do cancelamento (no máx. 2x/s)."""

    def __init__(self, project_id: str) -> None:
        self.project_id = project_id
        self._last_write = 0.0
        self._last_read = 0.0
        self._cancelled = False
        self._lock = threading.Lock()

    def set(self, progress: float, message: str, *, force: bool = True) -> None:
        now = time.monotonic()
        with self._lock:
            if not force and now - self._last_write < 1:
                return
            self._last_write = now
        with SessionLocal() as db:
            p = db.get(AnimationProject, self.project_id)
            if p is not None:
                p.link_progress = round(max(p.link_progress or 0, min(progress, 99)), 1)
                p.link_message = message[:200]
                db.commit()

    def cancelled(self) -> bool:
        now = time.monotonic()
        with self._lock:
            if self._cancelled or now - self._last_read < 0.5:
                return self._cancelled
            self._last_read = now
        with SessionLocal() as db:
            p = db.get(AnimationProject, self.project_id)
            self._cancelled = bool(p is None or p.link_cancel_requested)
        return self._cancelled

    def check(self) -> None:
        if self.cancelled():
            raise _Cancelled


def extract_frames(video: Path, dest: Path, duration: float, count: int = FRAMES) -> list[Path]:
    """Quadros espalhados (evita o começo e o fim), 512 px de largura, JPEG."""
    dest.mkdir(parents=True, exist_ok=True)
    frames: list[Path] = []
    if duration <= 0:
        return frames
    for i in range(count):
        at = duration * (i + 0.5) / count
        out = dest / f"frame_{i:02d}.jpg"
        cmd = [
            "ffmpeg", "-y", "-loglevel", "error", "-ss", f"{at:.2f}", "-i", str(video),
            "-frames:v", "1", "-vf", "scale=512:-2", "-q:v", "4", str(out),
        ]  # fmt: skip
        try:
            subprocess.run(cmd, capture_output=True, timeout=60, check=False)  # noqa: S603 - argumentos em lista, sem shell
        except (OSError, subprocess.TimeoutExpired) as exc:
            logger.warning("Quadro %s não saiu: %s", i, type(exc).__name__)
            continue
        if out.exists() and out.stat().st_size > 0:
            frames.append(out)
    return frames


_VIDEO_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "title": {"type": "STRING"},
        "summary": {"type": "STRING"},
        "genre": {"type": "STRING"},
        "mood": {"type": "STRING"},
        "setting": {"type": "STRING"},
        "characters": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "name": {"type": "STRING"},
                    "gender": {"type": "STRING", "enum": ["f", "m"]},
                    "description": {"type": "STRING"},
                },
                "required": ["name", "gender", "description"],
            },
        },
        "events": {"type": "ARRAY", "items": {"type": "STRING"}},
        "ending": {"type": "STRING"},
        "visual_notes": {"type": "STRING"},
    },
    "required": ["title", "summary", "setting", "characters", "events"],
}


def _clip(value: object, n: int) -> str:
    return " ".join(str(value or "").split())[:n]


def describe_video(
    *, transcript: str, frames: list[Path], source_title: str | None, transport: httpx.BaseTransport | None
) -> dict:
    """A IA descreve o vídeo (o que acontece, quem aparece, onde) a partir da fala e dos quadros."""
    prompt = (
        "Você vai receber a transcrição e alguns quadros de um vídeo. Descreva o vídeo em português do "
        "Brasil para um roteirista: título curto, resumo do que acontece, gênero, clima, onde se passa "
        "(lugares e época), quem aparece (no máximo 3 personagens principais, com gênero f/m e jeito/"
        "aparência), os eventos em ordem e como termina. Em visual_notes, descreva cores, ambiente e "
        "objetos que se destacam nos quadros. Pessoas reais, famosos e marcas: descreva o papel deles "
        '(ex.: "um apresentador"), sem nomes.\n'
        + (f"Título original: {source_title}\n" if source_title else "")
        + "TRANSCRIÇÃO:\n"
        + (transcript[:TRANSCRIPT_CHARS] or "(o vídeo não tem fala; use só os quadros)")
    )
    parts: list[dict] = [{"text": prompt}]
    for f in frames:
        parts.append(
            {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(f.read_bytes()).decode()}}
        )
    body = {
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {
            "temperature": 0.4,
            "responseMimeType": "application/json",
            "responseSchema": _VIDEO_SCHEMA,
        },
    }
    text, _ = generate_text(body, transport)
    data = json.loads(text)
    return {
        "title": _clip(data.get("title"), 120),
        "summary": _clip(data.get("summary"), 1200),
        "genre": _clip(data.get("genre"), 60),
        "mood": _clip(data.get("mood"), 60),
        "setting": _clip(data.get("setting"), 300),
        "characters": [
            {
                "name": _clip(c.get("name"), 30),
                "gender": c.get("gender") if c.get("gender") in ("f", "m") else "f",
                "description": _clip(c.get("description"), 200),
            }
            for c in (data.get("characters") or [])[: st.MAX_CAST]
            if _clip(c.get("name"), 30)
        ],
        "events": [_clip(e, 200) for e in (data.get("events") or [])[:15] if _clip(e, 200)],
        "ending": _clip(data.get("ending"), 300),
        "visual_notes": _clip(data.get("visual_notes"), 500),
    }


def build_premise(mode: str, analysis: dict | None, transcript: str) -> str:
    """Premissa para o ``write_story``: recontar fiel ou criar uma história nova inspirada."""
    a = analysis or {}
    desc = ""
    if a:
        chars = "; ".join(
            f"{c['name']} ({c['gender']}): {c['description']}" for c in a.get("characters") or []
        )
        desc = (
            f"Resumo do vídeo: {a.get('summary')}\nGênero/clima: {a.get('genre') or '-'} / {a.get('mood') or '-'}\n"
            f"Onde: {a.get('setting') or '-'}\nPersonagens: {chars or '-'}\n"
            "Eventos:\n"
            + "\n".join(f"- {e}" for e in a.get("events") or [])
            + (f"\nFinal: {a['ending']}" if a.get("ending") else "")
            + (f"\nVisual: {a['visual_notes']}" if a.get("visual_notes") else "")
            + "\n"
        )
    if mode == "inspired":
        return (
            "CRIE UMA HISTÓRIA NOVA INSPIRADA neste vídeo: aproveite o tema, o clima e o tipo de lugar, mas "
            "invente personagens, nomes, conflito e final próprios. Não copie falas nem a sequência de eventos.\n"
            + desc
        )
    return (
        "RECONTE A HISTÓRIA DESTE VÍDEO como episódio animado, fiel aos eventos, aos personagens e ao final. "
        "Pode dar nomes fictícios, juntar falas e criar diálogos curtos que contem o que acontece. Pessoas "
        "reais viram personagens fictícios.\n"
        + desc
        + ("Trechos da fala original (referência):\n" + transcript[:3000] + "\n" if transcript else "")
    )


def credit_line(data: dict) -> str:
    title = _clip(data.get("source_title"), 50)
    channel = _clip(data.get("source_channel"), 30)
    if not (title or channel):
        return ""
    label = "Inspirado em" if data.get("video_mode") == "inspired" else "Baseado em"
    who = f"{title} ({channel})" if title and channel else (title or channel)
    return f"{label}: {who}"[:80]


def saved_premise(p: AnimationProject) -> str:
    """Premissa a partir do que já foi analisado (para melhorar de novo sem baixar o vídeo outra vez)."""
    data = p.input_data_json or {}
    analysis, transcript = data.get("video_analysis"), data.get("transcript") or ""
    if not (analysis or transcript):
        return ""
    return build_premise(data.get("video_mode") or "retell", analysis, transcript)


def _inspect(url: str) -> tuple[str | None, str | None]:
    """Título e canal do vídeo (yt-dlp); link direto devolve o que der."""
    try:
        info = pick_adapter(url).inspect(url)
    except Exception:  # noqa: BLE001 - o título é só para o crédito
        return None, None
    channel = None
    for note in info.notes or []:
        if note.startswith("canal:"):
            channel = note.split(":", 1)[1].strip()
    return info.title, channel


# --- job -------------------------------------------------------------------------------------------


def run_link(project_id: str) -> None:
    from app.services.studio import brick_studio, novela_studio, scenery, service  # noqa: PLC0415 - evita import circular

    control = _Control(project_id)
    with SessionLocal() as db:
        p = db.get(AnimationProject, project_id)
        if p is None or p.link_status != "queued":
            return
        p.link_status = "running"
        p.link_progress = 0
        db.commit()
        data = dict(p.input_data_json or {})
        title, tone, target = p.title, p.tone, p.target_duration_seconds
        maquete, boneco = p.visual_style == DIORAMA_STYLE, p.visual_style == BRICK_STYLE
        frutas = p.visual_style == FRUIT_STYLE
    url = data.get("video_url") or ""
    mode = data.get("video_mode") if data.get("video_mode") in MODES else "retell"
    folder = link_dir(project_id)
    settings = get_settings()
    outcome, error = "completed", None
    try:
        control.set(1, "Lendo o link")
        if not data.get("source_title"):
            data["source_title"], data["source_channel"] = _inspect(url)
        control.check()

        control.set(3, "Baixando o vídeo")
        ctx = DownloadContext(
            on_progress=lambda pct: control.set(3 + (pct or 0) * 0.22, "Baixando o vídeo", force=False),
            is_cancelled=control.cancelled,
        )
        video = pick_adapter(url).download(url, folder, ctx)
        info = ffprobe(video)
        duration = float(info.duration_seconds or 0)
        if duration > MAX_SOURCE_SECONDS:
            raise SourceError("too_long", f"O vídeo tem mais de {MAX_SOURCE_SECONDS // 60} min.")
        data["source_duration"] = round(duration, 1)
        control.check()

        transcript = ""
        if info.has_audio is not False:
            control.set(26, "Separando o áudio")
            audio = extract_audio(video, folder / "audio.wav")
            control.set(30, "Transcrevendo a fala")
            try:
                result = transcription.provider_factory().transcribe(
                    audio,
                    language=None,
                    on_progress=lambda pct: control.set(30 + pct * 0.3, "Transcrevendo a fala", force=False),
                    is_cancelled=control.cancelled,
                )
            finally:
                if settings.whisper_unload_after_job:
                    transcription.unload_model()
            transcript = " ".join(s.text.strip() for s in result.segments).strip()
            data["transcript_language"] = result.language
        data["transcript"] = transcript[:TRANSCRIPT_CHARS]
        control.check()

        control.set(62, "Olhando as cenas do vídeo")
        frames = extract_frames(video, folder / "frames", duration)
        control.check()

        ai = service._ai_ready()  # noqa: SLF001
        notes: list[str] = []
        analysis = None
        if ai:
            control.set(68, "A IA está entendendo o vídeo")
            try:
                analysis = describe_video(
                    transcript=transcript,
                    frames=frames,
                    source_title=data.get("source_title"),
                    transport=service.http_transport,
                )
            except Exception as exc:  # noqa: BLE001 - segue só com a transcrição
                logger.warning("Descrição do vídeo falhou: %s", type(exc).__name__)
                notes.append("A IA não conseguiu olhar os quadros; a história usou só a fala do vídeo.")
        data["video_analysis"] = analysis
        if not (transcript or analysis):
            raise SourceError("no_content", "O vídeo não tem fala e a IA não conseguiu descrevê-lo.")
        control.check()

        if maquete:  # maquete 3D: o roteirista próprio melhora a história e cria o ambiente
            control.set(78, "Melhorando a história e criando o ambiente")
            fallback = transcript or (analysis or {}).get("summary") or ""
            result = diorama_writer.compose(
                title=(analysis or {}).get("title") or data.get("source_title") or title,
                text=build_premise(mode, analysis, transcript) if ai else fallback,
                tone=tone,
                target_seconds=target,
                use_ai=ai,
                transport=service.http_transport,
                fallback_text=fallback,
            )
            credit = credit_line({**data, "video_mode": mode})
            result["notes"] += notes + ([credit] if credit else [])
            control.check()
            with SessionLocal() as db:
                p = db.get(AnimationProject, project_id)
                if p is None:
                    return
                p.input_data_json = data
                service.apply_diorama(db, p, result)
                db.commit()
        elif boneco:  # boneco 3D: a IA cria a história, o mundo, o elenco e o gigante
            if not ai:
                raise AppError("ai_not_configured", "O estilo Boneco 3D precisa da IA configurada.", 409)
            with SessionLocal() as db:
                avoid = brick_studio.told_before(db, project_id)
            result = brick_studio.create(
                project_id,
                build_premise(mode, analysis, transcript),
                target,
                avoid,
                lambda pct, text: control.set(72 + pct * 0.27, text),
                control.cancelled,
            )
            credit = credit_line({**data, "video_mode": mode})
            control.check()
            with SessionLocal() as db:
                p = db.get(AnimationProject, project_id)
                if p is None:
                    return
                p.input_data_json = data
                brick_studio.apply(db, p, result, notes + ([credit] if credit else []))
                db.commit()
        elif frutas:
            if not ai:
                raise AppError("ai_not_configured", "O estilo Frutas realistas precisa da IA configurada.", 409)
            control.set(75, "A IA está escrevendo a história")
            with SessionLocal() as db:
                avoid = novela_studio.told_before(db, project_id)
            novela = novela_studio.create(build_premise(mode, analysis, transcript), target, avoid)
            credit = credit_line({**data, "video_mode": mode})
            control.check()
            with SessionLocal() as db:
                p = db.get(AnimationProject, project_id)
                if p is None:
                    return
                p.input_data_json = data
                novela_studio.apply(db, p, novela, notes + ([credit] if credit else []))
                db.commit()
        else:
            premise = build_premise(mode, analysis, transcript)
            story = analysis_story = None
            provider = "template"
            if ai:
                control.set(78, "Escrevendo a história")
                try:
                    story, analysis_story, more = st.write_story(
                        title=(analysis or {}).get("title") or title,
                        premise=premise,
                        tone=tone,
                        target_seconds=target,
                        transport=service.http_transport,
                    )
                    notes = more + notes
                    provider = "gemini"
                except Exception as exc:  # noqa: BLE001
                    logger.warning("História do vídeo falhou: %s", type(exc).__name__)
                    notes.append("A IA não escreveu a história: a fala do vídeo virou a narração da 1ª cena.")
            if story is None:
                story = st.template_story(title, transcript[:2000] or (analysis or {}).get("summary"))
            credit = credit_line({**data, "video_mode": mode})
            if credit and story.get("episode"):
                story = {**story, "episode": {**story["episode"], "credit": credit}}
            story = st.normalize_story(story)
            control.check()

            with SessionLocal() as db:
                p = db.get(AnimationProject, project_id)
                if p is None:
                    return
                if analysis and (p.title or "").startswith("Vídeo:"):
                    p.title = f"Vídeo: {analysis['title']}"[:300]
                p.input_data_json = data
                p.script_json = service._story_script(story, provider, p.title, notes, analysis_story)  # noqa: SLF001
                p.script_approved_at = None
                service._clear_storyboard(db, p)  # noqa: SLF001
                p.status = "script_ready"
                db.commit()
                scenery.request_scenery(p)
    except (_Cancelled, CancelledError, TranscriptionCancelled):
        outcome = "cancelled"
    except SourceError as exc:
        outcome, error = "failed", exc.message
    except TranscriptionError as exc:
        outcome, error = "failed", exc.message
    except AppError as exc:
        outcome, error = "failed", exc.message
    except Exception as exc:  # noqa: BLE001
        logger.exception("Falha na análise do link %s", project_id)
        outcome, error = "failed", f"Erro inesperado ({type(exc).__name__})."
    finally:
        for f in folder.glob("original.*"):  # o vídeo baixado não fica guardado
            f.unlink(missing_ok=True)
        (folder / "audio.wav").unlink(missing_ok=True)
        shutil.rmtree(folder / "frames", ignore_errors=True)

    with SessionLocal() as db:
        p = db.get(AnimationProject, project_id)
        if p is None:
            return
        if outcome != "completed":
            p.input_data_json = {
                **(p.input_data_json or {}),
                **{k: data[k] for k in ("source_title", "source_channel") if data.get(k)},
            }
        p.link_status = outcome
        p.link_cancel_requested = False
        p.link_progress = 100 if outcome == "completed" else p.link_progress
        p.link_message = {"completed": "História pronta", "cancelled": "Cancelado"}.get(outcome, "Falhou")
        p.link_error = error
        db.commit()
