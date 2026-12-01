"""Despacho de jobs em background.

Dois backends intercambiáveis, escolhidos por JOB_BACKEND:

* ``local``  — ThreadPoolExecutor dentro do processo da API. Gratuito, sem Redis,
  ideal para rodar no Windows/notebook. Concorrência limitada por MAX_CONCURRENT_JOBS.
* ``celery`` — Celery + Redis (docker-compose), para separar API e worker.

O código de domínio só conhece ``JobDispatcher``; nunca chama Celery diretamente.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from typing import Any, Protocol

from app.core.config import get_settings

logger = logging.getLogger(__name__)

# Registro de tarefas: nome -> função. Preenchido pelos módulos em app/tasks.
TASKS: dict[str, Callable[..., Any]] = {}


def task(name: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
        TASKS[name] = fn
        return fn

    return decorator


class JobDispatcher(Protocol):
    backend_name: str

    def enqueue(self, task_name: str, *args: Any) -> None: ...

    def health(self) -> tuple[bool, str]: ...


class LocalThreadDispatcher:
    backend_name = "local"

    def __init__(self, max_workers: int) -> None:
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="autoclips-job")
        self._max_workers = max_workers

    def enqueue(self, task_name: str, *args: Any) -> None:
        fn = TASKS.get(task_name)
        if fn is None:
            raise KeyError(f"Tarefa não registrada: {task_name}")

        def run() -> None:
            try:
                fn(*args)
            except Exception:  # registrado; o status do job é atualizado pela própria tarefa
                logger.exception("Falha na tarefa %s", task_name)

        self._executor.submit(run)

    def health(self) -> tuple[bool, str]:
        return True, f"worker local em thread (máx. {self._max_workers} job(s) simultâneo(s))"


class CeleryDispatcher:
    backend_name = "celery"

    def __init__(self) -> None:
        from app.workers.celery_app import celery_app

        self._app = celery_app

    def enqueue(self, task_name: str, *args: Any) -> None:
        self._app.send_task(task_name, args=list(args))

    def health(self) -> tuple[bool, str]:
        try:
            with self._app.connection_for_write() as conn:
                conn.ensure_connection(max_retries=1, timeout=2)
            return True, "broker Redis acessível"
        except Exception as exc:  # pragma: no cover - depende de Redis externo
            return False, f"broker indisponível: {type(exc).__name__}"


@lru_cache
def get_dispatcher() -> JobDispatcher:
    settings = get_settings()
    if settings.job_backend == "celery":
        return CeleryDispatcher()
    return LocalThreadDispatcher(max_workers=settings.max_concurrent_jobs)
