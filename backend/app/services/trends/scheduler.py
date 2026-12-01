"""Atualização automática do Radar em background (modo local, sem Redis).

Só reatualiza consultas do gráfico "Populares" (1 unidade de quota cada) que alguém
abriu nas últimas 24h. Buscas por tema (100 unidades) só atualizam por ação manual.
É isso que gera o histórico de snapshots usado no "crescimento observado".
"""

from __future__ import annotations

import logging
import threading

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.types import utcnow
from app.models.trends import TrendSource
from app.services.trends import service
from app.workers.dispatcher import get_dispatcher

logger = logging.getLogger(__name__)

CHECK_EVERY_SECONDS = 60


class TrendAutoRefresher:
    def __init__(self) -> None:
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._loop, name="trend-auto-refresh", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.wait(CHECK_EVERY_SECONDS):
            try:
                self.tick()
            except Exception:  # nunca derruba a API por falha do Radar
                logger.exception("Falha na atualização automática do Radar")

    def tick(self) -> int:
        settings = get_settings()
        now = utcnow()
        enqueued = 0
        with SessionLocal() as db:
            sources = service.ensure_sources(db)
            youtube: TrendSource = sources["youtube"]
            view = service.source_view(youtube, now)
            if view["status"] != "active":
                return 0
            used = view["quota"]["units_used_today"]
            for query in service.auto_refresh_candidates(db, now):
                if used + 1 > settings.youtube_daily_quota_units:
                    break
                query.status = "running"
                query.requested_at = now
                db.commit()
                get_dispatcher().enqueue(service.REFRESH_TASK, query.id)
                used += 1
                enqueued += 1
        return enqueued
