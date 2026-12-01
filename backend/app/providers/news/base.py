"""Contrato dos conectores de notícias (spec §23.2)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(slots=True)
class NewsItem:
    url: str
    title: str
    publisher_name: str
    published_at: datetime | None
    excerpt: str | None = None
    author_name: str | None = None
    external_id: str | None = None
    language: str | None = None
    country_code: str | None = None


@dataclass(slots=True)
class NewsSourcePage:
    items: list[NewsItem]
    source_name: str
    fetched_at: datetime
    not_modified: bool = False
    etag: str | None = None
    last_modified: str | None = None
    notes: list[str] = field(default_factory=list)


class NewsProviderError(Exception):
    def __init__(self, code: str, message: str, *, retry_after_seconds: int | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retry_after_seconds = retry_after_seconds
