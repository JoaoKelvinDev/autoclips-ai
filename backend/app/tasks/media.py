"""Tarefas do Motor de Cortes (Fase 1: ingestão)."""

from __future__ import annotations

from app.services import clips, projects, transcription
from app.workers.dispatcher import task


@task(projects.INGEST_TASK)
def ingest_media(job_id: str) -> None:
    projects.run_ingest(job_id)


@task(transcription.TRANSCRIBE_TASK)
def transcribe_media(job_id: str) -> None:
    transcription.run_transcription(job_id)


@task(clips.SELECT_TASK)
def select_clips(job_id: str) -> None:
    clips.run_selection(job_id)
