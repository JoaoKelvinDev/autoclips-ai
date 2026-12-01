"""Leitor de feeds RSS 2.0 / RSS 0.91 / Atom de veículos.

* XML externo é lido com ``defusedxml`` (bloqueia entidades maliciosas).
* GET condicional (ETag / Last-Modified) para não baixar o feed inteiro sem necessidade.
* Limite de tamanho de resposta para proteger memória.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from xml.etree.ElementTree import Element

import httpx
from defusedxml import ElementTree as SafeET
from defusedxml.common import DefusedXmlException

from app.providers.news.base import NewsItem, NewsProviderError, NewsSourcePage
from app.services.news.feeds import FeedConfig
from app.services.news.text import excerpt, strip_html

logger = logging.getLogger(__name__)

MAX_FEED_BYTES = 5 * 1024 * 1024
USER_AGENT = "AutoClipsAI/0.1 (leitor RSS self-hosted)"
_ATOM = "{http://www.w3.org/2005/Atom}"
_DC = "{http://purl.org/dc/elements/1.1/}"


def parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    value = value.strip()
    try:
        dt = parsedate_to_datetime(value)  # RFC 822 (RSS)
    except (TypeError, ValueError, IndexError):
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))  # ISO 8601 (Atom)
        except ValueError:
            return None
    if dt.tzinfo is None:
        return None  # sem fuso: não dá para afirmar o horário real
    return dt.astimezone(UTC)


def _text(el: Element | None) -> str | None:
    if el is None or el.text is None:
        return None
    return el.text.strip() or None


def _normalize_encoding(content: bytes, http_charset: str | None) -> bytes:
    """Sem declaração ``<?xml encoding=...?>`` o parser assume UTF-8; respeita o charset do HTTP."""
    if not http_charset or http_charset.lower().replace("_", "-") in ("utf-8", "utf8"):
        return content
    if content.lstrip().startswith(b"<?xml"):
        return content  # a declaração do próprio XML prevalece
    try:
        return content.decode(http_charset, errors="replace").encode("utf-8")
    except LookupError:
        return content


def parse_feed(content: bytes, feed: FeedConfig, http_charset: str | None = None) -> list[NewsItem]:
    content = _normalize_encoding(content, http_charset)
    try:
        root = SafeET.fromstring(content)
    except (SafeET.ParseError, DefusedXmlException) as exc:
        raise NewsProviderError("invalid_feed", f"O feed de {feed.publisher} não é um XML válido.") from exc

    items: list[NewsItem] = []
    if root.tag == f"{_ATOM}feed":
        for entry in root.findall(f"{_ATOM}entry"):
            link = None
            for el in entry.findall(f"{_ATOM}link"):
                if el.get("rel", "alternate") == "alternate" and el.get("href"):
                    link = el.get("href")
                    break
            title = strip_html(_text(entry.find(f"{_ATOM}title")))
            if not link or not title:
                continue
            author = entry.find(f"{_ATOM}author")
            items.append(
                NewsItem(
                    url=link,
                    title=title,
                    publisher_name=feed.publisher,
                    published_at=parse_date(
                        _text(entry.find(f"{_ATOM}published")) or _text(entry.find(f"{_ATOM}updated"))
                    ),
                    excerpt=excerpt(_text(entry.find(f"{_ATOM}summary"))),
                    author_name=_text(author.find(f"{_ATOM}name")) if author is not None else None,
                    external_id=_text(entry.find(f"{_ATOM}id")),
                    language=feed.language,
                    country_code=feed.country,
                )
            )
        return items

    for item in root.iter("item"):
        link = _text(item.find("link"))
        guid = _text(item.find("guid"))
        if not link and guid and guid.startswith("http"):
            link = guid
        title = strip_html(_text(item.find("title")))
        if not link or not title:
            continue
        items.append(
            NewsItem(
                url=link,
                title=title,
                publisher_name=feed.publisher,
                published_at=parse_date(_text(item.find("pubDate")) or _text(item.find(f"{_DC}date"))),
                excerpt=excerpt(_text(item.find("description"))),
                author_name=_text(item.find(f"{_DC}creator")) or _text(item.find("author")),
                external_id=guid,
                language=feed.language,
                country_code=feed.country,
            )
        )
    return items


class RssNewsProvider:
    provider_name = "publisher_rss"

    def __init__(self, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport

    async def fetch(
        self, feed: FeedConfig, *, etag: str | None = None, last_modified: str | None = None
    ) -> NewsSourcePage:
        headers = {"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/xml, text/xml, */*"}
        if etag:
            headers["If-None-Match"] = etag
        if last_modified:
            headers["If-Modified-Since"] = last_modified
        fetched_at = datetime.now(UTC)
        try:
            async with httpx.AsyncClient(
                transport=self._transport, timeout=httpx.Timeout(20.0), follow_redirects=True, headers=headers
            ) as client:
                res = await client.get(feed.url)
        except httpx.TimeoutException as exc:
            raise NewsProviderError(
                "source_timeout", f"{feed.publisher} demorou demais para responder."
            ) from exc
        except httpx.HTTPError as exc:
            raise NewsProviderError(
                "source_unavailable", f"Não foi possível acessar o feed de {feed.publisher}."
            ) from exc

        if res.status_code == 304:
            return NewsSourcePage(
                items=[],
                source_name=feed.publisher,
                fetched_at=fetched_at,
                not_modified=True,
                etag=etag,
                last_modified=last_modified,
            )
        if res.status_code == 429:
            retry = res.headers.get("Retry-After")
            raise NewsProviderError(
                "rate_limited",
                f"{feed.publisher} pediu para reduzir a frequência de acesso.",
                retry_after_seconds=int(retry) if retry and retry.isdigit() else None,
            )
        if res.status_code in (401, 403):
            raise NewsProviderError("source_forbidden", f"{feed.publisher} recusou o acesso ao feed.")
        if res.status_code != 200:
            raise NewsProviderError(
                "source_error", f"Feed de {feed.publisher} respondeu HTTP {res.status_code}."
            )
        if len(res.content) > MAX_FEED_BYTES:
            raise NewsProviderError("feed_too_large", f"Feed de {feed.publisher} excede o tamanho máximo.")

        return NewsSourcePage(
            items=parse_feed(res.content, feed, res.charset_encoding),
            source_name=feed.publisher,
            fetched_at=fetched_at,
            etag=res.headers.get("ETag"),
            last_modified=res.headers.get("Last-Modified"),
        )
