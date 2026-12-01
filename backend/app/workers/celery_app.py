"""Aplicação Celery (usada apenas com JOB_BACKEND=celery).

Executar o worker:
    celery -A app.workers.celery_app worker --loglevel=INFO --concurrency=1
No Windows, acrescentar ``--pool=solo``.
"""

from __future__ import annotations

from celery import Celery

from app.core.config import get_settings
from app.workers.dispatcher import TASKS

settings = get_settings()

celery_app = Celery("autoclips", broker=settings.redis_url, backend=settings.redis_url)
celery_app.conf.update(
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_time_limit=60 * 60 * 3,
    task_soft_time_limit=60 * 60 * 3 - 60,
    task_default_retry_delay=30,
)

# Importa os módulos de tarefas para popular TASKS e registra cada uma no Celery.
import app.tasks  # noqa: E402,F401

for _name, _fn in TASKS.items():
    celery_app.task(name=_name)(_fn)
