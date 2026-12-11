"""K-2: servidor da rede local só com a página do post para o celular (``SHARE_LAN_ENABLED=true``).

A API principal continua ouvindo só neste PC. Este servidor separado entrega apenas
``/api/v1/publishing/share/<post>/<token>`` (página, vídeo), sempre com o token assinado do post, então
quem está no mesmo Wi-Fi não alcança o resto do AutoClips.
"""

from __future__ import annotations

import logging
import threading

import uvicorn
from fastapi import APIRouter, FastAPI

from app.api.v1 import share
from app.core.config import get_settings
from app.core.errors import register_error_handlers

logger = logging.getLogger(__name__)


def create_share_app() -> FastAPI:
    app = FastAPI(title="AutoClips: celular", docs_url=None, redoc_url=None, openapi_url=None)
    register_error_handlers(app)
    router = APIRouter(prefix="/api/v1")
    router.include_router(share.router)
    app.include_router(router)
    return app


class ShareServer:
    def __init__(self) -> None:
        s = get_settings()
        config = uvicorn.Config(
            create_share_app(),
            # na rede só com SHARE_LAN_ENABLED; para o túnel basta ouvir neste PC
            host="0.0.0.0" if s.share_lan_enabled else "127.0.0.1",  # noqa: S104 - só as páginas do celular
            port=s.share_lan_port,
            log_level="warning",
            lifespan="off",
        )
        self._server = uvicorn.Server(config)
        self._server.install_signal_handlers = lambda: None  # a API principal cuida dos sinais
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._server.run, name="share-server", daemon=True)
        self._thread.start()
        logger.info("Página do celular na rede local, porta %s", get_settings().share_lan_port)

    def stop(self) -> None:
        self._server.should_exit = True
