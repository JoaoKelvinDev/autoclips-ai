"""Motor de Cortes — Fase 1: criação de projetos e ingestão da mídia de origem.

Fluxos:
* Upload: ``POST /projects`` (direitos confirmados) → ``PUT /projects/{id}/upload`` (corpo binário,
  gravado em streaming com limite de tamanho e verificação do formato real) → job ``ingest``.
* Link:   ``POST /projects`` com URL → validação anti-SSRF + adaptador → job ``ingest``
  (só começa após confirmação de direitos).
* Radar:  ``POST /trends/videos/{id}/create-project`` cria o projeto **sem** baixar nada; o
  download só começa quando o usuário confirma os direitos (``POST /projects/{id}/ingest``).

Job ``ingest``: downloading (links) → inspecting (ffprobe, limites, miniatura) → completed.
Nada de FFmpeg/download dentro do request HTTP.
"""

from __future__ import annotations

import hashlib
import logging
import re
import threading
import time
from collections.abc import AsyncIterator
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.errors import AppError
from app.core.types import utcnow
from app.media import adapters as media_adapters
from app.media import storage
from app.media.adapters import DownloadContext
from app.media.errors import CancelledError, SourceError
from app.media.probe import ALLOWED_EXTENSIONS, ffprobe, make_thumbnail, sniff_container, validate_limits
from app.media.url_safety import validate_public_url
from app.models.projects import JOB_ACTIVE, MediaAsset, ProcessingJob, Project
from app.models.trends import TrendingVideo
from app.workers.dispatcher import get_dispatcher

logger = logging.getLogger(__name__)

INGEST_TASK = "media.ingest"
_CONTAINER_GROUPS = {
    ".mp4": {"mp4", "mov"},
    ".m4v": {"mp4", "mov"},
    ".mov": {"mp4", "mov"},
    ".mkv": {"mkv", "webm"},
    ".webm": {"webm", "mkv"},
}
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")

STAGE_LABELS = {
    "queued": "Na fila",
    "downloading": "Obtendo mídia",
    "inspecting": "Extraindo metadados",
    "extracting_audio": "Extraindo áudio",
    "transcribing": "Transcrevendo",
    "analyzing": "Escolhendo os melhores trechos",
    "rendering": "Gerando os vídeos",
    "cover_style": "Analisando o estilo das capas",
    "completed": "Concluído",
    "failed": "Falhou",
    "cancelled": "Cancelado",
}


def _err(exc: SourceError) -> AppError:
    return AppError(exc.code, exc.message, exc.status_code)


def sanitize_filename(name: str | None) -> str | None:
    if not name:
        return None
    base = Path(name.replace("\\", "/")).name
    base = _CONTROL_RE.sub("", base).strip()
    return base[:200] or None


def default_settings() -> dict:
    """Preferências padrão de cortes (spec §5.2) — usadas a partir da Fase 3."""
    return {
        "clip_count": 5,
        "min_seconds": 30,  # cortes de 30–45 s, prontos para Reels/Shorts/TikTok
        "ideal_seconds": 38,
        "max_seconds": 45,
        "auto_render": True,  # gera os vídeos legendados logo após escolher os trechos
        "aspect_ratio": "9:16",
        "caption_language": "auto",
        "framing": "blur",
        "caption_mode": "dynamic",
        "caption_style": "high_contrast",
        "order": "potential",
    }


# --------------------------------------------------------------------------- criação
def validate_source(url: str) -> dict:
    """Valida o link e descreve como ele seria obtido (sem baixar o vídeo)."""
    try:
        url = validate_public_url(url)
        adapter = media_adapters.pick_adapter(url)
        info = adapter.inspect(url)
    except SourceError as exc:
        return {"supported": False, "adapter": None, "error_code": exc.code, "message": exc.message}
    return {
        "supported": True,
        "adapter": info.adapter,
        "title": info.title,
        "duration_seconds": info.duration_seconds,
        "size_bytes": info.size_bytes,
        "notes": info.notes,
        "error_code": None,
        "message": None,
    }


def _ensure_enabled(adapter_name: str) -> None:
    if adapter_name == "ytdlp" and not get_settings().source_ytdlp_enabled:
        raise AppError(
            "link_download_disabled",
            "Baixar vídeos por link de plataforma está desligado. Envie o arquivo do vídeo neste mesmo "
            "projeto, ou ative SOURCE_YTDLP_ENABLED (só para conteúdo seu ou autorizado).",
            409,
        )


def _active_job(project: Project) -> ProcessingJob | None:
    return next((j for j in project.jobs if j.status in JOB_ACTIVE), None)


def _start_ingest(db: Session, project: Project) -> ProcessingJob:
    if (job := _active_job(project)) is not None:
        return job
    job = ProcessingJob(project_id=project.id, job_type="ingest", status="queued", current_stage="queued")
    project.jobs.append(job)  # mantém a coleção em memória coerente (expire_on_commit=False)
    project.status = "ingesting"
    db.commit()
    get_dispatcher().enqueue(INGEST_TASK, job.id)
    return job


def create_project(
    db: Session, *, source_type: str, source_url: str | None, title: str | None, rights_confirmed: bool
) -> Project:
    now = utcnow()
    if source_type == "upload":
        project = Project(
            title=(title or "Vídeo enviado")[:300],
            source_type="upload",
            source_adapter="upload",
            rights_confirmed=rights_confirmed,
            rights_confirmed_at=now if rights_confirmed else None,
            status="awaiting_upload" if rights_confirmed else "awaiting_confirmation",
            settings_json=default_settings(),
        )
        db.add(project)
        db.commit()
        return project

    if not source_url:
        raise AppError("missing_url", "Informe o link do vídeo.", 422)
    try:
        url = validate_public_url(source_url)
        adapter = media_adapters.pick_adapter(url)
    except SourceError as exc:
        raise _err(exc) from exc
    _ensure_enabled(adapter.name)
    project = Project(
        title=(title or url)[:300],
        source_type="url",
        source_url=url,
        source_adapter=adapter.name,
        rights_confirmed=rights_confirmed,
        rights_confirmed_at=now if rights_confirmed else None,
        status="awaiting_confirmation",
        settings_json=default_settings(),
    )
    db.add(project)
    db.commit()
    if rights_confirmed:
        _start_ingest(db, project)
    return project


def create_from_trend(db: Session, trending_video_id: str) -> Project:
    video = db.get(TrendingVideo, trending_video_id)
    if video is None:
        raise AppError("not_found", "Vídeo não encontrado no Radar.", 404)
    # Revalida a URL canônica: aparecer no Radar não autoriza o download.
    try:
        url = validate_public_url(video.canonical_url)
    except SourceError as exc:
        raise _err(exc) from exc
    existing = db.scalar(
        select(Project).where(
            Project.trending_video_id == video.id,
            Project.status.in_(["awaiting_confirmation", "awaiting_upload"]),
        )
    )
    if existing is not None:
        return existing  # idempotente: não cria projetos duplicados para o mesmo card
    adapter_name: str | None
    try:
        adapter_name = media_adapters.pick_adapter(url).name
    except SourceError:
        adapter_name = None
    project = Project(
        title=video.title[:300],
        source_type="url",
        source_url=url,
        source_adapter=adapter_name,
        rights_confirmed=False,
        status="awaiting_confirmation",
        origin="radar",
        trending_video_id=video.id,
        settings_json=default_settings(),
    )
    db.add(project)
    db.commit()
    return project


def confirm_and_ingest(db: Session, project_id: str, rights_confirmed: bool) -> ProcessingJob:
    project = get_project(db, project_id)
    if not rights_confirmed:
        raise AppError("rights_required", "Confirme que você tem direito de usar este vídeo.", 422)
    if project.source_type != "url" or not project.source_url:
        raise AppError("upload_required", "Este projeto recebe o vídeo por upload.", 409)
    if project.status not in ("awaiting_confirmation", "failed", "cancelled"):
        if (job := _active_job(project)) is not None:
            return job
        raise AppError("invalid_state", "Este projeto já foi processado.", 409)
    try:
        adapter = media_adapters.pick_adapter(project.source_url)
    except SourceError as exc:
        raise _err(exc) from exc
    _ensure_enabled(adapter.name)
    project.source_adapter = adapter.name
    project.rights_confirmed = True
    project.rights_confirmed_at = utcnow()
    return _start_ingest(db, project)


async def receive_upload(
    db: Session, project_id: str, *, filename: str, rights_confirmed: bool, chunks: AsyncIterator[bytes]
) -> ProcessingJob:
    settings = get_settings()
    project = get_project(db, project_id)
    if _active_job(project) is not None or project.status in ("ingesting", "ready"):
        raise AppError("invalid_state", "Este projeto já tem um vídeo.", 409)
    if not (project.rights_confirmed or rights_confirmed):
        raise AppError("rights_required", "Confirme que você tem direito de usar este vídeo.", 422)
    clean = sanitize_filename(filename)
    ext = Path(clean or "").suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise AppError("unsupported_format", "Formatos aceitos: MP4, MOV, MKV e WebM.", 415)

    limit = settings.max_upload_size_mb * 1024 * 1024
    folder = storage.project_dir(project.id)
    part = folder / "upload.part"
    digest = hashlib.sha256()
    size = 0
    head = b""
    try:
        with part.open("wb") as fh:
            async for chunk in chunks:
                size += len(chunk)
                if size > limit:
                    raise AppError("too_large", f"O arquivo passa de {settings.max_upload_size_mb} MB.", 413)
                if len(head) < 64:
                    head += chunk[: 64 - len(head)]
                digest.update(chunk)
                fh.write(chunk)
        if size == 0:
            raise AppError("empty_upload", "O arquivo enviado está vazio.", 422)
        container = sniff_container(head)
        if container is None or container not in _CONTAINER_GROUPS[ext]:
            raise AppError(
                "not_a_video", "O conteúdo do arquivo não corresponde a um vídeo MP4/MOV/MKV/WebM.", 415
            )
    except BaseException:
        part.unlink(missing_ok=True)
        raise

    final = folder / f"original{ext}"
    part.replace(final)
    for old in folder.glob("original.*"):
        if old != final:
            old.unlink(missing_ok=True)
    now = utcnow()
    project.source_type = "upload"
    project.source_adapter = "upload"
    project.source_filename = clean
    if project.title in ("Vídeo enviado", "") and clean:
        project.title = Path(clean).stem[:300]
    if not project.rights_confirmed:
        project.rights_confirmed = True
        project.rights_confirmed_at = now
    project.settings_json = {**project.settings_json, "_upload_sha256": digest.hexdigest()}
    return _start_ingest(db, project)


# --------------------------------------------------------------------------- worker
class _JobControl:
    """Atualiza progresso no banco (no máx. 1x/s) e lê pedidos de cancelamento."""

    def __init__(self, job_id: str) -> None:
        self.job_id = job_id
        self._last = 0.0
        self._lock = threading.Lock()

    def progress(self, value: float | None) -> None:
        now = time.monotonic()
        if now - self._last < 1 and value not in (100.0,):
            return
        self._last = now
        with self._lock, SessionLocal() as db:
            job = db.get(ProcessingJob, self.job_id)
            if job is not None:
                job.progress = value
                db.commit()

    def cancelled(self) -> bool:
        with SessionLocal() as db:
            job = db.get(ProcessingJob, self.job_id)
            return job is None or job.cancel_requested


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _set_stage(db: Session, job: ProcessingJob, stage: str) -> None:
    job.status = stage
    job.current_stage = stage
    job.progress = None
    db.commit()


def run_ingest(job_id: str) -> None:
    control = _JobControl(job_id)
    with SessionLocal() as db:
        job = db.get(ProcessingJob, job_id)
        if job is None or job.status not in ("queued",):
            return
        project = db.get(Project, job.project_id)
        assert project is not None
        folder = storage.project_dir(project.id)
        job.started_at = utcnow()
        try:
            if job.cancel_requested:
                raise CancelledError
            original = next(iter(sorted(folder.glob("original.*"))), None)
            if project.source_type == "url":
                _set_stage(db, job, "downloading")
                for old in folder.glob("original.*"):
                    old.unlink(missing_ok=True)
                adapter = media_adapters.pick_adapter(project.source_url or "")
                original = adapter.download(
                    project.source_url or "",
                    folder,
                    DownloadContext(on_progress=control.progress, is_cancelled=control.cancelled),
                )
            if original is None:
                raise SourceError("missing_file", "O arquivo do vídeo não foi encontrado.")

            if control.cancelled():
                raise CancelledError
            _set_stage(db, job, "inspecting")
            info = ffprobe(original)
            validate_limits(info)
            checksum = project.settings_json.get("_upload_sha256") or _sha256(original)

            for asset in list(project.assets):
                if asset.asset_type in ("original", "thumbnail"):
                    db.delete(asset)
            db.add(
                MediaAsset(
                    project_id=project.id,
                    asset_type="original",
                    storage_key=storage.storage_key_for(original),
                    mime_type=ALLOWED_EXTENSIONS.get(original.suffix.lower(), "video/mp4"),
                    size_bytes=original.stat().st_size,
                    duration_seconds=info.duration_seconds,
                    metadata_json=info.to_json(),
                    checksum_sha256=checksum,
                )
            )
            thumb = folder / "thumbnail.jpg"
            if make_thumbnail(original, thumb, info.duration_seconds):
                db.add(
                    MediaAsset(
                        project_id=project.id,
                        asset_type="thumbnail",
                        storage_key=storage.storage_key_for(thumb),
                        mime_type="image/jpeg",
                        size_bytes=thumb.stat().st_size,
                    )
                )
            settings_json = dict(project.settings_json)
            settings_json.pop("_upload_sha256", None)
            project.settings_json = settings_json
            project.status = "ready"
            job.status = "completed"
            job.current_stage = "completed"
            job.progress = 100.0
            job.finished_at = utcnow()
            db.commit()
        except CancelledError:
            db.rollback()
            _finish_failed(db, job_id, "cancelled", None, None, cleanup=True)
        except SourceError as exc:
            db.rollback()
            _finish_failed(db, job_id, "failed", exc.code, exc.message, cleanup=project.source_type == "url")
        except Exception:
            logger.exception("Falha inesperada na ingestão %s", job_id)
            db.rollback()
            _finish_failed(
                db, job_id, "failed", "internal_error", "Erro interno ao preparar o vídeo.", cleanup=False
            )


def _finish_failed(
    db: Session, job_id: str, status: str, code: str | None, message: str | None, *, cleanup: bool
) -> None:
    job = db.get(ProcessingJob, job_id)
    if job is None:
        return
    project = db.get(Project, job.project_id)
    job.status = status
    job.current_stage = status
    job.error_code = code
    job.error_message = message
    job.finished_at = utcnow()
    if project is not None:
        project.status = "cancelled" if status == "cancelled" else "failed"
        if cleanup:
            folder = storage.project_dir(project.id)
            for f in list(folder.glob("original.*")) + list(folder.glob("*.part")):
                f.unlink(missing_ok=True)
    db.commit()


def recover_interrupted_jobs() -> int:
    """No modo local, jobs 'ativos' após reiniciar a API foram interrompidos."""
    with SessionLocal() as db:
        jobs = db.scalars(select(ProcessingJob).where(ProcessingJob.status.in_(JOB_ACTIVE))).all()
        for job in jobs:
            job.status = "failed"
            job.current_stage = "failed"
            job.error_code = "interrupted"
            job.error_message = "O processamento foi interrompido (a API reiniciou). Tente novamente."
            job.finished_at = utcnow()
            project = db.get(Project, job.project_id)
            if project is not None and project.status == "ingesting":
                project.status = "failed"
            elif project is not None and project.status == "rendering":
                project.status = "clips_ready"
                for clip in project.clips:
                    if clip.render_status in ("queued", "rendering"):
                        from app.services.rendering import restore_status  # noqa: PLC0415

                        clip.render_status = restore_status(clip)
            elif project is not None and project.status in ("transcribing", "analyzing"):
                # O vídeo continua válido: volta ao último estado consistente.
                project.status = (
                    "clips_ready" if project.clips else "transcribed" if project.transcripts else "ready"
                )
        db.commit()
        return len(jobs)


# --------------------------------------------------------------------------- leitura / ações
def get_project(db: Session, project_id: str) -> Project:
    project = db.scalar(
        select(Project)
        .where(Project.id == project_id)
        .options(
            selectinload(Project.assets),
            selectinload(Project.jobs),
            selectinload(Project.transcripts),
            selectinload(Project.clips),
        )
    )
    if project is None:
        raise AppError("not_found", "Projeto não encontrado.", 404)
    return project


def job_view(job: ProcessingJob) -> dict:
    return {
        "id": job.id,
        "project_id": job.project_id,
        "job_type": job.job_type,
        "status": job.status,
        "current_stage": job.current_stage,
        "stage_label": STAGE_LABELS.get(job.current_stage or "", job.current_stage),
        "progress": job.progress,
        "cancel_requested": job.cancel_requested,
        "error_code": job.error_code,
        "error_message": job.error_message,
        "created_at": job.created_at,
        "started_at": job.started_at,
        "finished_at": job.finished_at,
    }


def project_view(project: Project) -> dict:
    original = next((a for a in project.assets if a.asset_type == "original"), None)
    thumb = next((a for a in project.assets if a.asset_type == "thumbnail"), None)
    latest = project.jobs[-1] if project.jobs else None
    return {
        "id": project.id,
        "title": project.title,
        "status": project.status,
        "origin": project.origin,
        "source_type": project.source_type,
        "source_url": project.source_url,
        "source_adapter": project.source_adapter,
        "source_filename": project.source_filename,
        "rights_confirmed": project.rights_confirmed,
        "rights_confirmed_at": project.rights_confirmed_at,
        "trending_video_id": project.trending_video_id,
        "created_at": project.created_at,
        "updated_at": project.updated_at,
        "settings": {k: v for k, v in project.settings_json.items() if not k.startswith("_")},
        "media": (
            {
                "size_bytes": original.size_bytes,
                "duration_seconds": original.duration_seconds,
                "mime_type": original.mime_type,
                "checksum_sha256": original.checksum_sha256,
                **original.metadata_json,
            }
            if original
            else None
        ),
        "has_thumbnail": thumb is not None,
        "transcript": (
            {
                "id": tr.id,
                "language": tr.language,
                "word_count": tr.word_count,
                "segment_count": len(tr.segments_json),
                "model_name": tr.model_name,
                "created_at": tr.created_at,
            }
            if (tr := (project.transcripts[-1] if project.transcripts else None))
            else None
        ),
        "has_source_video": original is not None,
        "latest_job": job_view(latest) if latest else None,
        "clip_count": len(project.clips),
    }


def list_projects(db: Session, page: int, page_size: int) -> dict:
    total = db.scalar(select(func.count(Project.id))) or 0
    rows = db.scalars(
        select(Project)
        .options(
            selectinload(Project.assets),
            selectinload(Project.jobs),
            selectinload(Project.transcripts),
            selectinload(Project.clips),
        )
        .order_by(Project.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {"items": [project_view(p) for p in rows], "total": total, "page": page, "page_size": page_size}


def asset_path(db: Session, project_id: str, asset_type: str) -> tuple[Path, str]:
    project = get_project(db, project_id)
    asset = next((a for a in project.assets if a.asset_type == asset_type), None)
    if asset is None:
        raise AppError("not_found", "Arquivo não disponível.", 404)
    path = storage.resolve_key(asset.storage_key)
    if not path.exists():
        raise AppError("not_found", "Arquivo não disponível.", 404)
    return path, asset.mime_type


def get_job(db: Session, job_id: str) -> ProcessingJob:
    job = db.get(ProcessingJob, job_id)
    if job is None:
        raise AppError("not_found", "Job não encontrado.", 404)
    return job


def cancel_job(db: Session, job_id: str) -> ProcessingJob:
    job = get_job(db, job_id)
    if job.status not in JOB_ACTIVE:
        raise AppError("not_cancellable", "Este job já terminou.", 409)
    job.cancel_requested = True
    db.commit()
    return job


def delete_project(db: Session, project_id: str) -> None:
    project = get_project(db, project_id)
    if _active_job(project) is not None:
        raise AppError("job_active", "Cancele o processamento antes de excluir o projeto.", 409)
    from app.services.publishing.service import forget  # noqa: PLC0415

    forget(db, project_id=project.id)  # antes dos arquivos: pode recusar (vídeo saindo pelo Buffer)
    storage.delete_project_files(project.id)
    db.delete(project)
    db.commit()
