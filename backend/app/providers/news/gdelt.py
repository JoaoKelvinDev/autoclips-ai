"""GDELT DOC 2.0 API (gratuita, sem chave) — fonte opcional e complementar.

Regras do serviço: no máximo 1 requisição a cada 5 segundos. Em 01/12/2026 a API
respondeu 429 até para a primeira chamada a partir desta máquina; por isso ela é
complementar ao RSS e entra em espera (``blocked_until``) quando limita o acesso.

O campo ``seendate`` é quando o GDELT viu a matéria, não a data de publicação: não
substituímos uma data pela outra (``published_at`` fica vazio).
"""

from __future__ import annotations

import asyncio
import threading
import time
from datetime import UTC, datetime

import httpx

from app.providers.news.base import NewsItem, NewsProviderError, NewsSourcePage
from app.services.news.text import domain_of, strip_html

API_URL = "https://api.gdeltproject.org/api/v2/doc/doc"
MIN_INTERVAL_SECONDS = 6.0
_COUNTRY_NAMES = {"BR": "brazil", "PT": "portugal"}

_lock = threading.Lock()
_last_call = 0.0


def _reserve_slot() -> float:
    """Quanto esperar para respeitar o intervalo mínimo entre chamadas (processo inteiro)."""
    global _last_call
    with _lock:
        now = time.monotonic()
        wait = max(0.0, _last_call + MIN_INTERVAL_SECONDS - now)
        _last_call = now + wait
        return wait


class GdeltNewsProvider:
    provider_name = "gdelt_doc"

    def __init__(self, *, transport: httpx.AsyncBaseTransport | None = None, throttle: bool = True) -> None:
        self._transport = transport
        self._throttle = throttle

    async def search(
        self, *, region: str, timespan_hours: int, limit: int, query: str | None = None
    ) -> NewsSourcePage:
        terms = [query.strip()] if query and query.strip() else []
        country = _COUNTRY_NAMES.get(region.upper())
        if country:
            terms.append(f"sourcecountry:{country}")
        terms.append("sourcelang:portuguese")
        params = {
            "query": " ".join(terms),
            "mode": "artlist",
            "format": "json",
            "maxrecords": str(max(1, min(limit, 250))),
            "timespan": f"{max(1, timespan_hours)}h",
            "sort": "datedesc",
        }
        if self._throttle and (wait := _reserve_slot()):
            await asyncio.sleep(wait)
        fetched_at = datetime.now(UTC)
        try:
            async with httpx.AsyncClient(transport=self._transport, timeout=httpx.Timeout(30.0)) as client:
                res = await client.get(API_URL, params=params, headers={"User-Agent": "AutoClipsAI/0.1"})
        except httpx.TimeoutException as exc:
            raise NewsProviderError("source_timeout", "O GDELT demorou demais para responder.") from exc
        except httpx.HTTPError as exc:
            raise NewsProviderError("source_unavailable", "Não foi possível acessar o GDELT.") from exc

        body = res.text
        if res.status_code == 429 or "limit requests to one every" in body:
            raise NewsProviderError(
                "rate_limited",
                "O GDELT limitou o acesso (máx. 1 consulta a cada 5 s).",
                retry_after_seconds=900,
            )
        if res.status_code != 200:
            raise NewsProviderError("source_error", f"GDELT respondeu HTTP {res.status_code}.")
        try:
            data = res.json() if body.strip() else {}
        except ValueError as exc:
            raise NewsProviderError("invalid_response", "Resposta do GDELT em formato inesperado.") from exc

        items: list[NewsItem] = []
        for art in data.get("articles") or []:
            url = art.get("url")
            title = strip_html(art.get("title"))
            if not url or not title:
                continue
            domain = art.get("domain") or domain_of(url) or "desconhecido"
            items.append(
                NewsItem(
                    url=url,
                    title=title,
                    publisher_name=domain,
                    published_at=None,
                    excerpt=None,
                    language="pt" if str(art.get("language", "")).lower() == "portuguese" else None,
                    country_code=region.upper() if country else None,
                )
            )
        return NewsSourcePage(items=items, source_name="GDELT DOC API", fetched_at=fetched_at)
