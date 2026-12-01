"""Tarefas do Radar de Tendências."""

from __future__ import annotations

from app.services.trends import service
from app.workers.dispatcher import task


@task(service.REFRESH_TASK)
def refresh_trend_query(query_id: str) -> None:
    service.run_refresh(query_id)
