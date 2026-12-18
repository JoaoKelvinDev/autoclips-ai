from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.v1 import api_router
from app.core.config import get_settings
from app.core.database import init_db
from app.core.errors import register_error_handlers


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    logging.basicConfig(level=settings.log_level.upper())
    # Evita registrar URLs de requisições externas nos logs.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    settings.storage_path.mkdir(parents=True, exist_ok=True)
    init_db()
    # Registra as tarefas para o worker local (no modo celery o worker importa por conta própria).
    import app.tasks  # noqa: F401

    if settings.job_backend == "local":
        # Worker em thread morre junto com a API: jobs "ativos" de antes foram interrompidos.
        from app.services.projects import recover_interrupted_jobs

        recover_interrupted_jobs()
        from app.services.studio.jobs import recover_interrupted_renders

        recover_interrupted_renders()
        from app.services.studio.video_link import recover_interrupted_links

        recover_interrupted_links()

    refreshers: list = []
    if settings.app_env != "test":
        if settings.trend_auto_refresh_enabled:
            from app.services.trends.scheduler import TrendAutoRefresher

            refreshers.append(TrendAutoRefresher())
        if settings.news_auto_refresh_enabled:
            from app.services.news.scheduler import NewsAutoRefresher

            refreshers.append(NewsAutoRefresher())
        from app.services.publishing.scheduler import PublishScheduler

        refreshers.append(PublishScheduler())  # agenda do TikTok: precisa do app aberto na hora
        if settings.share_lan_enabled or settings.mobile_tunnel_enabled:
            # páginas do celular num servidor à parte (só elas vão para a rede local / para o túnel)
            from app.share_server import ShareServer

            refreshers.append(ShareServer())
        if settings.mobile_tunnel_enabled:
            from app.services.publishing.tunnel import get_tunnel

            refreshers.append(get_tunnel())
    for r in refreshers:
        r.start()

    yield

    for r in refreshers:
        r.stop()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="AutoClips AI API", version=__version__, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.app_base_url],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_error_handlers(app)
    app.include_router(api_router)
    return app


app = create_app()
