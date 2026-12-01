"""Opções de filtro do Radar: nichos, regiões, períodos, idiomas e ordenações.

Nichos com categoria do YouTube usam o gráfico da categoria (barato: 1 unidade). Nichos
sem categoria equivalente usam busca por palavra-chave (100 unidades).
IDs de categoria: https://developers.google.com/youtube/v3/docs/videoCategories/list
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Niche:
    key: str
    label: str
    youtube_category_id: str | None
    keywords: str


NICHES: dict[str, Niche] = {
    n.key: n
    for n in (
        Niche("all", "Todos", None, ""),
        Niche("tecnologia", "Tecnologia", "28", "tecnologia"),
        Niche("negocios", "Negócios", None, "negócios empreendedorismo"),
        Niche("humor", "Humor", "23", "humor"),
        Niche("podcast", "Podcast", None, "podcast"),
        Niche("games", "Games", "20", "games"),
        Niche("educacao", "Educação", "27", "educação"),
        Niche("noticias", "Notícias", "25", "notícias"),
        Niche("esportes", "Esportes", "17", "esportes"),
        Niche("beleza", "Beleza", "26", "beleza maquiagem"),
        Niche("lifestyle", "Lifestyle", "22", "lifestyle rotina"),
        Niche("entretenimento", "Entretenimento", "24", "entretenimento"),
        Niche("musica", "Música", "10", "música"),
    )
}

REGIONS: dict[str, str] = {
    "BR": "Brasil",
    "PT": "Portugal",
    "US": "Estados Unidos",
    "GB": "Reino Unido",
    "ES": "Espanha",
    "MX": "México",
    "AR": "Argentina",
    "CO": "Colômbia",
}

PERIOD_HOURS: dict[str, int] = {"24h": 24, "7d": 24 * 7, "30d": 24 * 30}
PERIOD_LABELS: dict[str, str] = {"24h": "Últimas 24 horas", "7d": "Últimos 7 dias", "30d": "Últimos 30 dias"}

LANGUAGES: dict[str, str] = {"pt": "Português", "en": "Inglês", "es": "Espanhol"}

SORTS: dict[str, str] = {
    "trend": "Tendência estimada",
    "growth": "Crescimento observado",
    "engagement": "Engajamento",
    "views": "Visualizações",
    "recent": "Mais recentes",
}

PLATFORMS: dict[str, str] = {"youtube": "YouTube", "tiktok": "TikTok", "instagram": "Instagram"}
