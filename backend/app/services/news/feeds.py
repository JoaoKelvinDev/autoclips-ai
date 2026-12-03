"""Feeds RSS públicos usados por padrão (todos verificados em 01/12/2026).

Exibimos apenas metadados do feed: manchete, veículo, data, link e um trecho curto.
Os termos de uso de cada veículo devem ser revisados antes de uso comercial/produção;
``terms_checked_at`` fica vazio até essa revisão (a UI mostra isso).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class FeedConfig:
    key: str
    publisher: str
    url: str
    language: str = "pt"
    country: str = "BR"


DEFAULT_FEEDS: tuple[FeedConfig, ...] = (
    FeedConfig(
        "agencia-brasil", "Agência Brasil", "https://agenciabrasil.ebc.com.br/rss/ultimasnoticias/feed.xml"
    ),
    FeedConfig("g1", "g1", "https://g1.globo.com/rss/g1/"),
    FeedConfig("folha", "Folha de S.Paulo", "https://feeds.folha.uol.com.br/emcimadahora/rss091.xml"),
    FeedConfig("bbc-brasil", "BBC News Brasil", "https://feeds.bbci.co.uk/portuguese/rss.xml"),
    FeedConfig("cnn-brasil", "CNN Brasil", "https://www.cnnbrasil.com.br/feed/"),
    FeedConfig("poder360", "Poder360", "https://www.poder360.com.br/feed/"),
    FeedConfig("uol", "UOL", "https://rss.uol.com.br/feed/noticias.xml"),
    FeedConfig(
        "estadao", "Estadão", "https://www.estadao.com.br/arc/outboundfeeds/feeds/rss/sections/ultimas/"
    ),
)
