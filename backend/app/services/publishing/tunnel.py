"""Fase M: túnel HTTPS grátis da Cloudflare ("quick tunnel") para a página do celular.

``cloudflared tunnel --url http://127.0.0.1:<porta>`` cria um endereço ``https://<nome>.trycloudflare.com``
que aponta SÓ para o servidor do celular (``app.share_server``), nunca para a API. Sem conta e sem custo;
o endereço muda a cada vez que a API sobe (os QR codes são gerados na hora, então isso não atrapalha).

O HTTPS é obrigatório: sem ele o Chrome do Android desliga o compartilhamento de arquivos (Web Share) e a
área de transferência.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import threading
from pathlib import Path

from app.core.config import get_settings

logger = logging.getLogger(__name__)

URL_RE = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
WINDOWS_PATHS = (
    Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "cloudflared" / "cloudflared.exe",
    Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "cloudflared" / "cloudflared.exe",
)
INSTALL_HINT = "Instale com: winget install Cloudflare.cloudflared (e reinicie a API)."


def find_cloudflared() -> str | None:
    configured = get_settings().cloudflared_path
    if configured:
        return configured if Path(configured).exists() else None
    found = shutil.which("cloudflared")
    if found:
        return found
    return next((str(p) for p in WINDOWS_PATHS if p.exists()), None)


def parse_url(line: str) -> str | None:
    m = URL_RE.search(line)
    return m.group(0) if m else None


class MobileTunnel:
    """Processo do cloudflared com estado: off, starting, ready, missing ou failed."""

    def __init__(self, popen=subprocess.Popen) -> None:  # noqa: ANN001 - trocável nos testes
        self._popen = popen
        self._proc = None
        self._lock = threading.Lock()
        self.state = "off"
        self.url: str | None = None
        self.message: str | None = None

    def start(self) -> None:
        exe = find_cloudflared()
        if exe is None:
            self.state, self.message = "missing", f"cloudflared não encontrado. {INSTALL_HINT}"
            logger.warning("Túnel do celular: %s", self.message)
            return
        port = get_settings().share_lan_port
        self.state, self.message = "starting", "Abrindo o túnel HTTPS…"
        try:
            self._proc = self._popen(
                [exe, "tunnel", "--url", f"http://127.0.0.1:{port}", "--no-autoupdate"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                stdin=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except OSError as exc:
            self.state, self.message = "failed", f"Não foi possível abrir o cloudflared: {exc}"
            return
        threading.Thread(target=self._read, name="mobile-tunnel", daemon=True).start()

    def _read(self) -> None:
        proc = self._proc
        for line in proc.stderr:  # o cloudflared escreve o endereço no log (stderr)
            url = parse_url(line)
            if url and self.url is None:
                with self._lock:
                    self.url, self.state, self.message = url, "ready", None
                logger.info("Túnel do celular pronto: %s", url)
        proc.wait()
        with self._lock:
            if self.state != "off":
                self.state, self.url = "failed", None
                self.message = "O túnel caiu. Reinicie a API para abrir outro."

    def stop(self) -> None:
        with self._lock:
            self.state = "off"
        if self._proc is not None and self._proc.poll() is None:
            self._proc.terminate()

    def status(self) -> dict:
        return {"state": self.state, "url": self.url, "message": self.message}


_tunnel: MobileTunnel | None = None


def get_tunnel() -> MobileTunnel:
    global _tunnel  # noqa: PLW0603
    if _tunnel is None:
        _tunnel = MobileTunnel()
    return _tunnel


def status() -> dict:
    if not get_settings().mobile_tunnel_enabled:
        return {
            "state": "disabled",
            "url": None,
            "message": (
                "Para publicar pelo celular, coloque MOBILE_TUNNEL_ENABLED=true no .env e reinicie a API."
            ),
        }
    return get_tunnel().status()
