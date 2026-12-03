"""Atualização automática das notícias (RSS é gratuito; respeita o intervalo configurado)."""

from __future__ import annotations

import logging
import threading

from app.core.database import SessionLocal
from app.core.errors import AppError
from app.core.types import utcnow
from app.services.news import service

logger = logging.getLogger(__name__)

CHECK_EVERY_SECONDS = 60


class NewsAutoRefresher:
    def __init__(self) -> None:
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._loop, name="news-auto-refresh", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.wait(CHECK_EVERY_SECONDS):
            try:
                self.tick()
            except Exception:
                logger.exception("Falha na atualização automática das notícias")

    def tick(self) -> bool:
        with SessionLocal() as db:
            if not service.auto_refresh_due(db, utcnow()):
                return False
            try:
                service.request_refresh(db, trigger="auto")
            except AppError:
                return False
            return True
