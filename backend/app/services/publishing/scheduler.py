"""Agendador da publicação em segundo plano (thread junto da API, como o Radar).

A cada ``CHECK_EVERY_SECONDS`` move os posts cuja hora chegou. O TikTok não agenda pela API, então o
AutoClips precisa estar aberto no horário; se estava fechado (mais de 30 min de atraso), o post é
remarcado para o próximo horário livre assim que o app abre, com um aviso na Agenda.
"""

from __future__ import annotations

import logging
import threading

from app.core.database import SessionLocal
from app.services.publishing import buffer, service, youtube_posts

logger = logging.getLogger(__name__)

CHECK_EVERY_SECONDS = 30
POLL_EVERY_TICKS = 20  # status dos rascunhos a cada ~10 min


class PublishScheduler:
    def __init__(self) -> None:
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._ticks = 0

    def start(self) -> None:
        if self._thread is not None:
            return
        self.tick()  # posts que venceram com o app fechado
        self._thread = threading.Thread(target=self._loop, name="publish-scheduler", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.wait(CHECK_EVERY_SECONDS):
            self.tick()

    def tick(self) -> int:
        try:
            with SessionLocal() as db:
                sent = service.run_due(db)
                self._ticks += 1
                buffer.poll(db)  # só consulta os que já passaram da hora
                sent += youtube_posts.run(db)
                youtube_posts.poll(db)
                if self._ticks % POLL_EVERY_TICKS == 0:
                    service.poll_sent(db)
                return sent
        except Exception:  # nunca derruba a API por falha da agenda
            logger.exception("Falha no agendador de publicação")
            return 0
