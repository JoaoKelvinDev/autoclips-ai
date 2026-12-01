"""Health checks.

* ``/health``        — liveness: o processo está de pé.
* ``/health/ready``  — readiness: banco, storage, fila e binários nativos.

FFmpeg/ffprobe aparecem como obrigatórios porque o Motor de Cortes e o Studio IA
dependem deles; a ausência deixa o status ``degraded`` (a API continua respondendo).
Não expõe caminhos locais, chaves ou stack traces.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter

from app import __version__
from app.core.config import get_settings
from app.core.database import check_database
from app.core.tools import binary_version
from app.schemas.health import ComponentCheck, LiveResponse, ReadyResponse
from app.workers.dispatcher import get_dispatcher

router = APIRouter(tags=["health"])


@router.get("/health", response_model=LiveResponse)
def live() -> LiveResponse:
    return LiveResponse(status="ok", service="autoclips-api", version=__version__)


def _check_storage() -> ComponentCheck:
    path = get_settings().storage_path
    probe = path / "temp" / f".probe-{uuid.uuid4().hex}"
    try:
        probe.parent.mkdir(parents=True, exist_ok=True)
        probe.write_bytes(b"ok")
        probe.unlink()
        return ComponentCheck(name="storage", ok=True, required=True, detail="leitura/escrita ok")
    except OSError as exc:
        return ComponentCheck(
            name="storage", ok=False, required=True, detail=f"sem escrita: {type(exc).__name__}"
        )


@router.get("/health/ready", response_model=ReadyResponse)
def ready() -> ReadyResponse:
    settings = get_settings()
    checks: list[ComponentCheck] = []

    try:
        check_database()
        checks.append(ComponentCheck(name="database", ok=True, required=True, detail="conectado"))
    except Exception as exc:
        checks.append(
            ComponentCheck(name="database", ok=False, required=True, detail=f"falha: {type(exc).__name__}")
        )

    checks.append(_check_storage())

    queue_ok, queue_detail = get_dispatcher().health()
    checks.append(ComponentCheck(name="job_queue", ok=queue_ok, required=True, detail=queue_detail))

    for name, binary in (("ffmpeg", settings.ffmpeg_binary), ("ffprobe", settings.ffprobe_binary)):
        ok, detail = binary_version(binary)
        checks.append(ComponentCheck(name=name, ok=ok, required=False, detail=detail))

    if any(not c.ok and c.required for c in checks):
        status = "error"
    elif any(not c.ok for c in checks):
        status = "degraded"
    else:
        status = "ok"

    url = settings.database_url
    db_kind = (
        "sqlite" if url.startswith("sqlite") else "postgresql" if url.startswith("postgres") else "other"
    )

    return ReadyResponse(
        status=status,
        environment=settings.app_env,
        database=db_kind,
        job_backend=get_dispatcher().backend_name,
        paid_generation_enabled=settings.animation_allow_paid_generation,
        checks=checks,
    )
