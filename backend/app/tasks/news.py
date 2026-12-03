"""Tarefas do Radar de Notícias."""

from __future__ import annotations

from app.services.news import service
from app.workers.dispatcher import task


@task(service.REFRESH_TASK)
def refresh_news(run_id: str) -> None:
    service.run_refresh(run_id)
