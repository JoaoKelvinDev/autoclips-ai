"""Motor de Cortes — Fase 2: extração de áudio e transcrição local.

``POST /projects/{id}/process`` cria um job ``process`` (hoje: áudio + transcrição; nas fases 3–4 o
mesmo job seguirá para análise e render). Tudo roda no worker; o request só enfileira.
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.errors import AppError
from app.core.types import utcnow
from app.media import storage
from app.media.audio import extract_audio
from app.media.errors import SourceError
from app.models.projects import JOB_ACTIVE, MediaAsset, ProcessingJob, Project
from app.models.transcripts import Transcript
from app.providers.transcription.base import (
    TranscriptionCancelled,
    TranscriptionError,
    TranscriptionProvider,
    TranscriptResult,
)
from app.services import captions
from app.services import clips as clips_service
from app.services.projects import _JobControl, get_project
from app.workers.dispatcher import get_dispatcher

logger = logging.getLogger(__name__)

TRANSCRIBE_TASK = "media.transcribe"
LANGUAGES = {"auto": None, "pt": "pt", "en": "en", "es": "es", "fr": "fr", "it": "it", "de": "de"}


def default_provider_factory() -> TranscriptionProvider:
    from app.providers.transcription.faster_whisper import FasterWhisperProvider  # noqa: PLC0415

    return FasterWhisperProvider()


def default_unload() -> None:
    from app.providers.transcription.faster_whisper import unload_model  # noqa: PLC0415

    unload_model()


# Substituíveis nos testes (não carregar o modelo real em testes).
provider_factory: Callable[[], TranscriptionProvider] = default_provider_factory
unload_model: Callable[[], None] = default_unload


def request_transcription(db: Session, project_id: str, language: str) -> ProcessingJob:
    if language not in LANGUAGES:
        raise AppError("invalid_language", "Idioma não suportado.", 422)
    project = get_project(db, project_id)
    if any(j.status in JOB_ACTIVE for j in project.jobs):
        raise AppError("job_active", "Já existe um processamento em andamento neste projeto.", 409)
    if project.status not in ("ready", "transcribed", "clips_ready"):
        raise AppError("not_ready", "O vídeo ainda não está pronto para transcrição.", 409)
    original = next((a for a in project.assets if a.asset_type == "original"), None)
    if original is None:
        raise AppError("not_ready", "O vídeo de origem não foi encontrado.", 409)
    if original.metadata_json.get("has_audio") is False:
        raise AppError("no_audio", "O vídeo não tem áudio para transcrever.", 422)

    job = ProcessingJob(project_id=project.id, job_type="process", status="queued", current_stage="queued")
    project.jobs.append(job)
    project.status = "transcribing"
    project.settings_json = {**project.settings_json, "caption_language": language}
    db.commit()
    get_dispatcher().enqueue(TRANSCRIBE_TASK, job.id)
    return job


def _stage(db: Session, job: ProcessingJob, status: str, stage: str) -> None:
    job.status = status
    job.current_stage = stage
    job.progress = None
    db.commit()


def _word_count(result: TranscriptResult) -> int:
    return sum(len(s.words) if s.words else len(s.text.split()) for s in result.segments)


def run_transcription(job_id: str) -> None:
    settings = get_settings()
    control = _JobControl(job_id)
    with SessionLocal() as db:
        job = db.get(ProcessingJob, job_id)
        if job is None or job.status != "queued":
            return
        project = db.get(Project, job.project_id)
        assert project is not None
        job.started_at = utcnow()
        folder = storage.project_dir(project.id)
        project_id = project.id
        finished = False
        try:
            if job.cancel_requested:
                raise TranscriptionCancelled
            original = next((a for a in project.assets if a.asset_type == "original"), None)
            if original is None:
                raise SourceError("missing_file", "O vídeo de origem não foi encontrado.")

            _stage(db, job, "transcribing", "extracting_audio")
            audio_path = extract_audio(storage.resolve_key(original.storage_key), folder / "audio.wav")
            for asset in [a for a in project.assets if a.asset_type == "audio"]:
                db.delete(asset)
            db.add(
                MediaAsset(
                    project_id=project.id,
                    asset_type="audio",
                    storage_key=storage.storage_key_for(audio_path),
                    mime_type="audio/wav",
                    size_bytes=audio_path.stat().st_size,
                    duration_seconds=original.duration_seconds,
                    metadata_json={"sample_rate": 16000, "channels": 1},
                )
            )
            db.commit()

            if control.cancelled():
                raise TranscriptionCancelled
            _stage(db, job, "transcribing", "transcribing")
            lang = LANGUAGES.get(str(project.settings_json.get("caption_language", "auto")))
            result = provider_factory().transcribe(
                audio_path, language=lang, on_progress=control.progress, is_cancelled=control.cancelled
            )

            segments = [
                {
                    "id": s.id,
                    "start": s.start,
                    "end": s.end,
                    "text": s.text,
                    "avg_logprob": s.avg_logprob,
                    "no_speech_prob": s.no_speech_prob,
                    "words": [
                        {"start": w.start, "end": w.end, "word": w.word, "probability": w.probability}
                        for w in s.words
                    ],
                }
                for s in result.segments
            ]
            db.execute(delete(Transcript).where(Transcript.project_id == project.id))
            db.add(
                Transcript(
                    project_id=project.id,
                    language=result.language,
                    language_probability=result.language_probability,
                    full_text=" ".join(s.text for s in result.segments).strip(),
                    segments_json=segments,
                    word_count=_word_count(result),
                    audio_duration_seconds=result.duration_seconds,
                    provider=settings.transcription_provider,
                    model_name=result.model_name,
                    params_json={**result.params, "requested_language": lang or "auto"},
                )
            )
            project.status = "transcribed"
            db.commit()

            # Fase 3: o mesmo job segue para a escolha dos melhores trechos.
            _stage(db, job, "analyzing", "analyzing")
            try:
                db.refresh(project)
                clips_service.analyze(db, project)
            except Exception:
                logger.exception("Seleção de trechos falhou após a transcrição %s", job_id)
                db.rollback()
                project = db.get(Project, job.project_id)
                job = db.get(ProcessingJob, job_id)
                assert project is not None and job is not None
                project.status = "transcribed"
            job.status = "completed"
            job.current_stage = "completed"
            job.progress = 100.0
            job.finished_at = utcnow()
            db.commit()
            finished = True
        except TranscriptionCancelled:
            db.rollback()
            _finish(db, job_id, "cancelled", None, None)
        except (SourceError, TranscriptionError) as exc:
            db.rollback()
            _finish(db, job_id, "failed", exc.code, exc.message)
        except Exception:
            logger.exception("Falha inesperada na transcrição %s", job_id)
            db.rollback()
            _finish(db, job_id, "failed", "internal_error", "Erro interno na transcrição.")
        finally:
            if settings.whisper_unload_after_job:
                unload_model()
        if finished:
            # Depois de liberar o Whisper da memória: gera os vídeos legendados, prontos para postar.
            clips_service.auto_render(db, project_id)


def _finish(db: Session, job_id: str, status: str, code: str | None, message: str | None) -> None:
    job = db.get(ProcessingJob, job_id)
    if job is None:
        return
    job.status = status
    job.current_stage = status
    job.error_code = code
    job.error_message = message
    job.finished_at = utcnow()
    project = db.get(Project, job.project_id)
    if project is not None:
        # O vídeo continua válido: volta ao estado anterior para permitir nova tentativa.
        project.status = "clips_ready" if project.clips else "transcribed" if project.transcripts else "ready"
    db.commit()


def get_transcript(db: Session, project_id: str) -> Transcript:
    project = get_project(db, project_id)
    if not project.transcripts:
        raise AppError("not_found", "Este projeto ainda não foi transcrito.", 404)
    return project.transcripts[-1]


def transcript_view(tr: Transcript) -> dict:
    return {
        "id": tr.id,
        "project_id": tr.project_id,
        "language": tr.language,
        "language_probability": tr.language_probability,
        "full_text": tr.full_text,
        "word_count": tr.word_count,
        "audio_duration_seconds": tr.audio_duration_seconds,
        "provider": tr.provider,
        "model_name": tr.model_name,
        "params": tr.params_json,
        "segments": tr.segments_json,
        "created_at": tr.created_at,
    }


EXPORTS = {
    "srt": (captions.to_srt, "application/x-subrip"),
    "vtt": (captions.to_vtt, "text/vtt"),
    "txt": (captions.to_txt, "text/plain"),
}


def export_transcript(db: Session, project_id: str, fmt: str) -> tuple[str, str, str]:
    tr = get_transcript(db, project_id)
    fn, mime = EXPORTS[fmt]
    project = get_project(db, project_id)
    safe = "".join(c for c in project.title if c.isalnum() or c in " -_").strip()[:60] or "transcricao"
    return fn(tr.segments_json), mime, f"{safe}.{fmt}"
