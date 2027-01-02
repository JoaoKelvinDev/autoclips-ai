"""Tarefas do Studio (Fase 0.7B: render do vídeo)."""

from __future__ import annotations

from app.services.studio import brick_studio, jobs, novela_studio, scenery, video_link
from app.workers.dispatcher import task


@task(jobs.RENDER_TASK)
def render_animation(project_id: str) -> None:
    jobs.run_render(project_id)


@task(scenery.SCENERY_TASK)
def draw_scenery(project_id: str) -> None:
    scenery.run_scenery(project_id)


@task(brick_studio.BRICK_TASK)
def create_brick(project_id: str, part: str | None = None, wish: str = "") -> None:
    brick_studio.run(project_id, part, wish)


@task(novela_studio.NOVELA_TASK)
def create_novela(project_id: str, part: str | None = None, wish: str = "") -> None:
    novela_studio.run(project_id, part, wish)


@task(video_link.LINK_TASK)
def analyze_video_link(project_id: str) -> None:
    video_link.run_link(project_id)
