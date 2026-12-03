from __future__ import annotations

import asyncio

import httpx
import pytest

from app.providers.news.base import NewsProviderError
from app.providers.news.gdelt import GdeltNewsProvider
from app.providers.news.rss import RssNewsProvider, parse_feed
from app.services.news.feeds import FeedConfig

FEED = FeedConfig("teste", "Veículo Teste", "https://example.com/rss")

RSS = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:dc="http://purl.org/dc/elements/1.1/"><channel>
<item><title>Manchete &amp; um</title><link>https://example.com/a?utm_source=rss</link>
<pubDate>Tue, 01 Dec 2026 10:00:00 -0300</pubDate><description>&lt;p&gt;Resumo &lt;b&gt;curto&lt;/b&gt;&lt;/p&gt;</description>
<dc:creator>Fulana</dc:creator><guid>id-1</guid></item>
<item><title></title><link>https://example.com/sem-titulo</link></item>
<item><title>Sem data</title><guid>https://example.com/b</guid></item>
</channel></rss>"""

ATOM = b"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
<entry><title>Atom 1</title><link rel="alternate" href="https://example.com/atom1"/>
<published>2026-12-01T12:00:00Z</published><summary>Texto</summary><id>tag:1</id>
<author><name>Autor</name></author></entry>
</feed>"""


def test_parse_rss_items() -> None:
    items = parse_feed(RSS, FEED)
    assert [i.title for i in items] == ["Manchete & um", "Sem data"]
    first = items[0]
    assert first.excerpt == "Resumo curto"
    assert first.author_name == "Fulana"
    assert first.published_at is not None and first.published_at.hour == 13  # convertido para UTC
    assert items[1].url == "https://example.com/b" and items[1].published_at is None


def test_parse_atom() -> None:
    (item,) = parse_feed(ATOM, FEED)
    assert item.url == "https://example.com/atom1" and item.author_name == "Autor"


def test_http_charset_used_when_xml_has_no_declaration() -> None:
    latin = "<rss><channel><item><title>Últimas Notícias</title><link>https://e.com/x</link></item></channel></rss>"
    (item,) = parse_feed(latin.encode("iso-8859-1"), FEED, "ISO-8859-1")
    assert item.title == "Últimas Notícias"


def test_malicious_entities_are_rejected() -> None:
    bomb = b"""<?xml version="1.0"?><!DOCTYPE r [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;&a;">]>
    <rss><channel><item><title>&b;</title><link>https://e.com</link></item></channel></rss>"""
    with pytest.raises(NewsProviderError) as exc:
        parse_feed(bomb, FEED)
    assert exc.value.code == "invalid_feed"


def _fetch(handler, **kw):  # noqa: ANN001, ANN003, ANN202
    return asyncio.run(RssNewsProvider(transport=httpx.MockTransport(handler)).fetch(FEED, **kw))


def test_conditional_get_and_not_modified() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        assert req.headers["If-None-Match"] == '"abc"'
        return httpx.Response(304)

    page = _fetch(handler, etag='"abc"')
    assert page.not_modified and page.items == []


def test_rss_errors() -> None:
    with pytest.raises(NewsProviderError) as exc:
        _fetch(lambda req: httpx.Response(429, headers={"Retry-After": "120"}))
    assert exc.value.code == "rate_limited" and exc.value.retry_after_seconds == 120
    with pytest.raises(NewsProviderError) as exc:
        _fetch(lambda req: httpx.Response(500))
    assert exc.value.code == "source_error"


def test_gdelt_rate_limit_text_and_dates_not_invented() -> None:
    provider = GdeltNewsProvider(
        transport=httpx.MockTransport(
            lambda req: httpx.Response(200, text="Please limit requests to one every 5 seconds")
        ),
        throttle=False,
    )
    with pytest.raises(NewsProviderError) as exc:
        asyncio.run(provider.search(region="BR", timespan_hours=24, limit=10))
    assert exc.value.code == "rate_limited"

    def ok(req: httpx.Request) -> httpx.Response:
        assert "sourcecountry:brazil" in req.url.params["query"]
        return httpx.Response(
            200,
            json={
                "articles": [
                    {
                        "url": "https://x.com/n",
                        "title": "Título",
                        "seendate": "20261201T120000Z",
                        "domain": "x.com",
                        "language": "Portuguese",
                    }
                ]
            },
        )

    page = asyncio.run(
        GdeltNewsProvider(transport=httpx.MockTransport(ok), throttle=False).search(
            region="BR", timespan_hours=24, limit=10
        )
    )
    assert page.items[0].published_at is None  # seendate não é data de publicação
    assert page.items[0].publisher_name == "x.com"
