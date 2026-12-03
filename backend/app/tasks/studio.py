"""Tarefas do Studio (Fase 0.7B: render do vídeo)."""

from __future__ import annotations

from app.services.studio import jobs
from app.workers.dispatcher import task


@task(jobs.RENDER_TASK)
def render_animation(project_id: str) -> None:
    jobs.run_render(project_id)
