"""Tarefas de background. Cada módulo registra suas tarefas com ``@task(nome)``.

As tarefas do pipeline (download, transcrição, análise, render) entram a partir da Fase 1.
"""

from app.tasks import media, news, trends  # noqa: F401
