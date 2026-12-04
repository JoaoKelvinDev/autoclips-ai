"""Chamada ao Gemini (camada gratuita) com modelo reserva.

O modelo principal (``GEMINI_MODEL``) às vezes fica sobrecarregado no Google (HTTP 503 ou resposta que
não chega). Nesses casos tentamos os modelos de ``GEMINI_FALLBACK_MODELS`` na ordem, antes de desistir;
quem chama volta para o método local se tudo falhar.
"""

from __future__ import annotations

import logging

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
# Sobrecarga, modelo indisponível para a chave, cota do modelo: vale tentar outro modelo.
RETRY_STATUS = {404, 429, 500, 502, 503, 504}


class GeminiError(RuntimeError):
    """kind: auth (chave recusada) | quota (cota esgotada em todos) | unavailable | bad_response."""

    def __init__(self, kind: str, detail: str = "") -> None:
        super().__init__(kind)
        self.kind = kind
        self.detail = detail


def models() -> list[str]:
    s = get_settings()
    extra = [m.strip() for m in (s.gemini_fallback_models or "").split(",") if m.strip()]
    return list(dict.fromkeys([s.gemini_model, *extra]))


def generate_text(body: dict, transport: httpx.BaseTransport | None = None) -> tuple[str, str]:
    """Texto da 1ª resposta e o modelo que respondeu. Levanta ``GeminiError`` se nenhum modelo servir."""
    s = get_settings()
    key = s.gemini_api_key.get_secret_value()
    if not key:
        raise GeminiError("auth", "GEMINI_API_KEY vazia")
    last = GeminiError("unavailable")
    with httpx.Client(transport=transport, timeout=s.gemini_timeout_seconds) as client:
        for model in models():
            try:
                res = client.post(API.format(model=model), json=body, headers={"x-goog-api-key": key})
            except httpx.TimeoutException:
                logger.warning("Gemini %s não respondeu a tempo; tentando o próximo modelo.", model)
                last = GeminiError("unavailable", f"{model}: tempo esgotado")
                continue
            except httpx.HTTPError as exc:
                raise GeminiError("unavailable", type(exc).__name__) from exc
            if res.status_code in (401, 403):
                raise GeminiError("auth", f"HTTP {res.status_code}")
            if res.status_code in RETRY_STATUS:
                code = res.status_code
                logger.warning("Gemini %s devolveu HTTP %s; tentando o próximo modelo.", model, code)
                last = GeminiError("quota" if code == 429 else "unavailable", f"{model}: {code}")
                continue
            if res.status_code >= 400:
                raise GeminiError("bad_response", f"HTTP {res.status_code}")
            try:
                text = res.json()["candidates"][0]["content"]["parts"][0]["text"]
            except (ValueError, KeyError, IndexError) as exc:
                last = GeminiError("bad_response", f"{model}: resposta sem texto")
                logger.warning("Gemini %s respondeu sem texto (%s).", model, type(exc).__name__)
                continue
            return text, model
    raise last
