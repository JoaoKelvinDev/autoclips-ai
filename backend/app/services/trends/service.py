"""Regras do Radar de Tendências: planejamento de consultas, cache, quota e atualização.

Fluxo:
1. ``GET /trends/videos`` → ``list_videos``: devolve o cache da consulta e o frescor.
2. ``POST /trends/refresh`` → ``request_refresh``: valida cooldown/quota/credencial e
   enfileira ``trends.refresh`` no worker (nunca chama a API externa dentro do request).
3. Worker → ``run_refresh``: consulta a fonte, deduplica vídeos, grava snapshots,
   calcula o score e registra o consumo de quota.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings, get_settings
from app.core.database import SessionLocal
from app.core.errors import AppError
from app.core.types import utcnow
from app.models.trends import TrendingVideo, TrendMetricSnapshot, TrendQuery, TrendSource
from app.providers.trends.base import (
    DiscoveryRequest,
    TrendProviderError,
    TrendSourcePage,
    TrendSourceProvider,
)
from app.providers.trends.youtube import COST_SEARCH_LIST, COST_VIDEOS_LIST, YouTubeTrendProvider
from app.services.trends.catalog import NICHES, PERIOD_HOURS
from app.services.trends.scoring import ScoreInput, ScoreResult, SnapshotPoint, score_items
from app.workers.dispatcher import get_dispatcher

logger = logging.getLogger(__name__)

REFRESH_TASK = "trends.refresh"
# Uma atualização "running" há mais tempo que isso é considerada interrompida (ex.: API reiniciada).
STUCK_AFTER = timedelta(minutes=5)
# A quota do YouTube reinicia à meia-noite do horário do Pacífico. Aproximação fixa (UTC-8)
# para não depender do pacote tzdata no Windows; o console do Google é a fonte da verdade.
_PACIFIC = timezone(timedelta(hours=-8))

EXTERNAL_LINKS = {
    "tiktok": "https://ads.tiktok.com/business/creativecenter/",
    "instagram": "https://www.instagram.com/explore/",
}


# --------------------------------------------------------------------------- filtros
@dataclass(slots=True)
class TrendFilters:
    platform: str = "youtube"
    region: str = "BR"
    niche: str = "all"
    q: str | None = None
    period: str = "7d"
    language: str | None = None
    sort: str = "trend"
    page: int = 1
    page_size: int = 24


@dataclass(slots=True)
class QueryPlan:
    key: str
    mode: str  # chart | search
    region: str
    niche: str
    search_text: str | None
    period: str
    language: str | None
    category_id: str | None
    estimated_cost: int
    notes: list[str] = field(default_factory=list)


def _normalize_text(q: str | None) -> str | None:
    if q is None:
        return None
    text = " ".join(q.split())[:200]
    return text or None


def plan_query(filters: TrendFilters) -> QueryPlan:
    niche = NICHES.get(filters.niche, NICHES["all"])
    text = _normalize_text(filters.q)
    notes: list[str] = []

    if text is None and niche.key != "all" and niche.youtube_category_id is None:
        # Nicho sem categoria no YouTube: vira busca por palavra-chave.
        text = niche.keywords
        notes.append(f"O YouTube não tem categoria para “{niche.label}”; usamos busca por palavra-chave.")

    if text is None:
        mode = "chart"
        notes.append(
            "Gráfico ‘Populares’ do YouTube para a região: período e idioma não se aplicam a este gráfico."
        )
        if niche.youtube_category_id:
            notes.append(f"Categoria do YouTube aplicada: {niche.label}.")
        period = "-"
        language = None
        cost = COST_VIDEOS_LIST
    else:
        mode = "search"
        notes.append(
            "Busca ordenada por visualizações dentro do período escolhido; "
            "não cobre todos os vídeos do YouTube."
        )
        period = filters.period if filters.period in PERIOD_HOURS else "7d"
        language = filters.language or None
        cost = COST_SEARCH_LIST + COST_VIDEOS_LIST

    key = "|".join(
        [
            filters.region,
            mode,
            niche.key,
            (text or "").casefold(),
            period,
            language or "-",
        ]
    )
    return QueryPlan(
        key=key,
        mode=mode,
        region=filters.region,
        niche=niche.key,
        search_text=text,
        period=period,
        language=language,
        category_id=niche.youtube_category_id,
        estimated_cost=cost,
        notes=notes,
    )


# --------------------------------------------------------------------------- quota
def quota_day(now: datetime) -> date:
    return now.astimezone(_PACIFIC).date()


def next_quota_reset(now: datetime) -> datetime:
    local = now.astimezone(_PACIFIC)
    midnight = datetime.combine(local.date() + timedelta(days=1), datetime.min.time(), tzinfo=_PACIFIC)
    return midnight.astimezone(UTC)


def _quota_used_today(source: TrendSource, now: datetime) -> int:
    return source.quota_units_used if source.quota_day == quota_day(now) else 0


def _add_quota(source: TrendSource, units: int, now: datetime) -> None:
    today = quota_day(now)
    if source.quota_day != today:
        source.quota_day = today
        source.quota_units_used = 0
    source.quota_units_used += units


# --------------------------------------------------------------------------- fontes
ProviderFactory = Callable[[str], TrendSourceProvider]


def default_provider_factory(platform: str) -> TrendSourceProvider:
    if platform != "youtube":
        raise TrendProviderError("source_unavailable", f"Não há conector automático para {platform}.")
    return YouTubeTrendProvider(get_settings().youtube_data_api_key.get_secret_value())


# Substituível nos testes (nunca chamar a API real em testes).
provider_factory: ProviderFactory = default_provider_factory


def _youtube_status(settings: Settings, source: TrendSource | None) -> str:
    if not settings.youtube_data_api_key.get_secret_value():
        return "needs_credentials"
    if source and source.last_error_code in {"invalid_credentials", "api_not_enabled", "source_forbidden"}:
        return "error"
    return "active"


def ensure_sources(db: Session) -> dict[str, TrendSource]:
    """Cria/atualiza as linhas de ``trend_sources`` conforme a configuração atual."""
    settings = get_settings()
    existing = {s.platform: s for s in db.scalars(select(TrendSource))}
    specs = {
        "youtube": ("youtube_data_api", _youtube_status(settings, existing.get("youtube"))),
        # Conectores condicionais: sem conector implementado/aprovado ficam restritos.
        "tiktok": ("tiktok_discovery_api", "restricted"),
        "instagram": ("instagram_graph_api", "restricted"),
    }
    for platform, (provider_name, status) in specs.items():
        src = existing.get(platform)
        if src is None:
            src = TrendSource(
                platform=platform,
                provider_name=provider_name,
                status=status,
                region_code=settings.trend_default_region,
                configuration_json={},
            )
            db.add(src)
            existing[platform] = src
        elif src.status != status:
            src.status = status
    db.commit()
    return existing


def source_view(source: TrendSource, now: datetime) -> dict:
    settings = get_settings()
    status = source.status
    message: str
    if source.platform == "youtube":
        if status == "needs_credentials":
            message = "Configure YOUTUBE_DATA_API_KEY no .env (chave gratuita do Google Cloud)."
        elif source.quota_exhausted_until and source.quota_exhausted_until > now:
            status = "quota_exceeded"
            message = (
                "Quota diária gratuita esgotada; o YouTube libera novamente após a meia-noite (Pacífico)."
            )
        elif status == "error":
            message = {
                "invalid_credentials": "A chave do YouTube é inválida. Gere outra no Google Cloud.",
                "api_not_enabled": "Ative a YouTube Data API v3 no projeto do Google Cloud.",
            }.get(source.last_error_code or "", "O YouTube recusou o acesso com a chave atual.")
        else:
            message = "Coleta automática via YouTube Data API v3."
    elif source.platform == "tiktok":
        message = (
            "Coleta automática depende de aprovação na Discovery API do TikTok for Business. "
            "Use o Creative Center e cole o link manualmente."
            if not settings.tiktok_discovery_enabled
            else "Credenciais informadas, mas o conector TikTok ainda não foi implementado."
        )
    else:
        message = (
            "A API do Instagram não oferece feed global de Reels em alta. Explore pelo app e cole o link."
            if not settings.instagram_graph_enabled
            else "Credenciais informadas, mas o conector Instagram ainda não foi implementado."
        )

    used = _quota_used_today(source, now) if source.platform == "youtube" else None
    return {
        "platform": source.platform,
        "provider_name": source.provider_name,
        "status": status,
        "automatic": source.platform == "youtube",
        "message": message,
        "last_sync_at": source.last_sync_at,
        "last_error_code": source.last_error_code,
        "external_url": EXTERNAL_LINKS.get(source.platform),
        "quota": (
            {
                "units_used_today": used,
                "daily_limit": settings.youtube_daily_quota_units,
                "resets_at": next_quota_reset(now),
                "is_local_estimate": True,
            }
            if source.platform == "youtube"
            else None
        ),
    }


# --------------------------------------------------------------------------- refresh
def _get_query(db: Session, source: TrendSource, plan: QueryPlan) -> TrendQuery | None:
    return db.scalar(
        select(TrendQuery).where(TrendQuery.source_id == source.id, TrendQuery.query_key == plan.key)
    )


def _effective_status(query: TrendQuery, now: datetime) -> str:
    if query.status == "running" and query.requested_at and now - query.requested_at > STUCK_AFTER:
        return "interrupted"
    return query.status


def request_refresh(db: Session, filters: TrendFilters) -> TrendQuery:
    if filters.platform != "youtube":
        raise AppError("source_unavailable", "Esta plataforma não tem coleta automática habilitada.", 409)

    settings = get_settings()
    now = utcnow()
    sources = ensure_sources(db)
    source = sources["youtube"]
    view = source_view(source, now)
    if view["status"] == "needs_credentials":
        raise AppError("missing_credentials", view["message"], 409)
    if view["status"] == "quota_exceeded":
        raise AppError("quota_exceeded", view["message"], 429)

    plan = plan_query(filters)
    query = _get_query(db, source, plan)
    if query is None:
        query = TrendQuery(
            source_id=source.id,
            query_key=plan.key,
            region_code=plan.region,
            niche=plan.niche,
            search_text=plan.search_text,
            period=plan.period,
            language=plan.language,
            mode=plan.mode,
            status="never",
            result_video_ids=[],
            filters_applied_json={},
        )
        db.add(query)
        db.flush()

    if _effective_status(query, now) == "running":
        return query  # já em andamento: não duplica o job

    cooldown = timedelta(minutes=settings.trend_manual_refresh_cooldown_minutes)
    if query.fetched_at and query.status == "ok" and now - query.fetched_at < cooldown:
        wait = int((query.fetched_at + cooldown - now).total_seconds()) + 1
        raise AppError(
            "refresh_cooldown",
            f"Dados atualizados há pouco. Aguarde {wait}s para atualizar de novo (protege a quota).",
            429,
        )

    used = _quota_used_today(source, now)
    if used + plan.estimated_cost > settings.youtube_daily_quota_units:
        raise AppError(
            "quota_budget_reached",
            "Esta atualização ultrapassaria a quota diária gratuita estimada do YouTube. "
            "Tente amanhã ou use o gráfico Populares (custa 1 unidade).",
            429,
        )

    query.status = "running"
    query.requested_at = now
    query.last_error_code = None
    query.last_error_message = None
    db.commit()
    get_dispatcher().enqueue(REFRESH_TASK, query.id)
    return query


def _discovery_request(query: TrendQuery, limit: int, now: datetime) -> DiscoveryRequest:
    niche = NICHES.get(query.niche or "all", NICHES["all"])
    published_after = None
    if query.mode == "search" and query.period in PERIOD_HOURS:
        published_after = now - timedelta(hours=PERIOD_HOURS[query.period])
    return DiscoveryRequest(
        region=query.region_code,
        mode=query.mode,
        limit=limit,
        category_id=niche.youtube_category_id,
        search_text=query.search_text,
        published_after=published_after,
        language=query.language,
    )


def _fetch(
    provider: TrendSourceProvider, query: TrendQuery, limit: int, now: datetime
) -> tuple[TrendSourcePage, int, list[str]]:
    """Executa a consulta; se a categoria não tiver gráfico na região, cai para busca."""
    request = _discovery_request(query, limit, now)
    try:
        page = asyncio.run(provider.get_trending_videos(request))
        return page, page.quota_cost or 0, []
    except TrendProviderError as exc:
        if exc.code != "category_unavailable" or query.mode != "chart":
            raise
    niche = NICHES.get(query.niche or "all", NICHES["all"])
    request.mode = "search"
    request.search_text = niche.keywords
    request.published_after = now - timedelta(hours=PERIOD_HOURS["7d"])
    page = asyncio.run(provider.get_trending_videos(request))
    note = (
        f"O YouTube não oferece o gráfico de “{niche.label}” nesta região; "
        "usamos busca por palavra-chave nos últimos 7 dias."
    )
    return page, COST_VIDEOS_LIST + (page.quota_cost or 0), [note]


def run_refresh(query_id: str) -> None:
    """Executado no worker. Nunca deixa exceção da fonte derrubar o processo."""
    settings = get_settings()
    with SessionLocal() as db:
        query = db.get(TrendQuery, query_id)
        if query is None:
            return
        source = db.get(TrendSource, query.source_id)
        assert source is not None
        now = utcnow()
        cost = 0
        try:
            provider = provider_factory(source.platform)
            page, cost, extra_notes = _fetch(provider, query, settings.trend_max_results_per_source, now)
        except TrendProviderError as exc:
            _register_failure(db, query, source, exc, now)
            return
        except Exception:
            logger.exception("Falha inesperada ao atualizar a consulta %s", query_id)
            query.status = "error"
            query.last_error_code = "internal_error"
            query.last_error_message = "Erro interno ao atualizar o Radar."
            db.commit()
            return

        video_ids: list[str] = []
        for item in page.items:
            video = db.scalar(
                select(TrendingVideo).where(
                    TrendingVideo.source_id == source.id,
                    TrendingVideo.platform_video_id == item.platform_video_id,
                )
            )
            if video is None:
                video = TrendingVideo(
                    source_id=source.id,
                    platform_video_id=item.platform_video_id,
                    first_seen_at=page.fetched_at,
                    available_metrics_json={},
                )
                db.add(video)
            video.canonical_url = item.canonical_url
            video.title = item.title
            video.description = item.description
            video.creator_name = item.creator_name
            video.creator_id = item.creator_id
            video.thumbnail_url = item.thumbnail_url
            video.published_at = item.published_at
            video.duration_seconds = item.duration_seconds
            video.region_code = page.region_applied
            video.category_or_topic = item.category_or_topic
            video.source_rank = item.source_rank
            video.last_seen_at = page.fetched_at
            video.last_metrics_at = page.fetched_at
            m = item.metrics
            # Só métricas realmente retornadas pela fonte.
            video.available_metrics_json = {
                k: v
                for k, v in {
                    "views": m.views,
                    "likes": m.likes,
                    "comments": m.comments,
                    "shares": m.shares,
                }.items()
                if v is not None
            }
            db.flush()
            db.add(
                TrendMetricSnapshot(
                    trending_video_id=video.id,
                    captured_at=page.fetched_at,
                    views=m.views,
                    likes=m.likes,
                    comments=m.comments,
                    shares=m.shares,
                    other_metrics_json=m.other,
                )
            )
            video_ids.append(video.id)

        query.result_video_ids = video_ids
        query.status = "ok"
        query.fetched_at = page.fetched_at
        query.quota_cost = cost
        query.filters_applied_json = {
            **page.filters_applied,
            "source_name": page.source_name,
            "fallback_notes": extra_notes,
        }
        _add_quota(source, cost, now)
        source.last_sync_at = page.fetched_at
        source.last_error_code = None
        source.quota_exhausted_until = None
        source.status = "active"

        retention = now - timedelta(days=settings.trend_snapshot_retention_days)
        db.execute(delete(TrendMetricSnapshot).where(TrendMetricSnapshot.captured_at < retention))
        db.commit()

        # Persiste o score calculado nesta consulta para auditoria.
        videos = _load_videos(db, video_ids)
        scores = _score(videos, query, now)
        for v in videos:
            if res := scores.get(v.id):
                v.trend_score = res.score
                v.trend_score_explanation = res.explanation
        db.commit()


def _register_failure(
    db: Session, query: TrendQuery, source: TrendSource, exc: TrendProviderError, now: datetime
) -> None:
    query.status = "error"
    query.last_error_code = exc.code
    query.last_error_message = exc.message
    source.last_error_code = exc.code
    if exc.code == "quota_exceeded":
        source.quota_exhausted_until = next_quota_reset(now)
    if exc.code in {"invalid_credentials", "api_not_enabled", "source_forbidden"}:
        source.status = "error"
    db.commit()


# --------------------------------------------------------------------------- leitura
def _load_videos(db: Session, ids: list[str]) -> list[TrendingVideo]:
    if not ids:
        return []
    rows = db.scalars(
        select(TrendingVideo).where(TrendingVideo.id.in_(ids)).options(selectinload(TrendingVideo.snapshots))
    ).all()
    by_id = {v.id: v for v in rows}
    return [by_id[i] for i in ids if i in by_id]


def _score(videos: list[TrendingVideo], query: TrendQuery, now: datetime) -> dict[str, ScoreResult]:
    window = PERIOD_HOURS.get(query.period, PERIOD_HOURS["7d"])
    inputs = []
    for rank, v in enumerate(videos, start=1):
        last = v.snapshots[-1] if v.snapshots else None
        inputs.append(
            ScoreInput(
                key=v.id,
                source_rank=rank,
                views=last.views if last else None,
                likes=last.likes if last else None,
                comments=last.comments if last else None,
                published_at=v.published_at,
                snapshots=[SnapshotPoint(s.captured_at, s.views) for s in v.snapshots],
            )
        )
    return score_items(inputs, window_hours=window, now=now, discovery_mode=query.mode)


def _query_view(query: TrendQuery | None, plan: QueryPlan, now: datetime) -> dict:
    settings = get_settings()
    ttl = timedelta(minutes=settings.trend_cache_ttl_minutes)
    if query is None:
        return {
            "id": None,
            "status": "never",
            "mode": plan.mode,
            "fetched_at": None,
            "is_stale": True,
            "cache_ttl_minutes": settings.trend_cache_ttl_minutes,
            "next_refresh_allowed_at": None,
            "error_code": None,
            "error_message": None,
            "estimated_quota_cost": plan.estimated_cost,
            "last_quota_cost": None,
            "filters_applied": {},
            "notes": plan.notes,
        }
    status = _effective_status(query, now)
    cooldown = timedelta(minutes=settings.trend_manual_refresh_cooldown_minutes)
    fallback = list(query.filters_applied_json.get("fallback_notes") or [])
    return {
        "id": query.id,
        "status": status,
        "mode": query.mode,
        "fetched_at": query.fetched_at,
        "is_stale": query.fetched_at is None or now - query.fetched_at > ttl,
        "cache_ttl_minutes": settings.trend_cache_ttl_minutes,
        "next_refresh_allowed_at": (query.fetched_at + cooldown) if query.fetched_at else None,
        "error_code": "interrupted" if status == "interrupted" else query.last_error_code,
        "error_message": (
            "A atualização anterior foi interrompida. Tente novamente."
            if status == "interrupted"
            else query.last_error_message
        ),
        "estimated_quota_cost": plan.estimated_cost,
        "last_quota_cost": query.quota_cost,
        "filters_applied": {k: v for k, v in query.filters_applied_json.items() if k != "fallback_notes"},
        "notes": plan.notes + fallback,
    }


def _video_card(v: TrendingVideo, res: ScoreResult | None, platform: str) -> dict:
    last = v.snapshots[-1] if v.snapshots else None
    metrics = {
        "views": last.views if last else None,
        "likes": last.likes if last else None,
        "comments": last.comments if last else None,
        "shares": last.shares if last else None,
    }
    return {
        "id": v.id,
        "platform": platform,
        "platform_video_id": v.platform_video_id,
        "canonical_url": v.canonical_url,
        "title": v.title,
        "creator_name": v.creator_name,
        "thumbnail_url": v.thumbnail_url,
        "published_at": v.published_at,
        "duration_seconds": v.duration_seconds,
        "discovery_origin": v.category_or_topic,
        "source_rank": v.source_rank,
        "metrics": metrics,
        "live_now": bool(last and last.other_metrics_json.get("live_now")),
        "views_per_hour": res.views_per_hour if res else None,
        "relative_growth": res.relative_growth if res else None,
        "engagement_rate": res.engagement_rate if res else None,
        "trend_score": res.score if res else None,
        "score_explanation": res.explanation if res else None,
        "signals_used": res.signals_used if res else [],
        "badge": res.badge if res else "Popular na fonte",
        "score_notes": res.notes if res else [],
        "snapshot_count": len(v.snapshots),
        "first_seen_at": v.first_seen_at,
        "last_metrics_at": v.last_metrics_at,
    }


_SORT_KEYS: dict[str, Callable[[dict], float | None]] = {
    "trend": lambda c: c["trend_score"],
    "growth": lambda c: c["views_per_hour"],
    "engagement": lambda c: c["engagement_rate"],
    "views": lambda c: c["metrics"]["views"],
    "recent": lambda c: c["published_at"].timestamp() if c["published_at"] else None,
}


def sort_cards(cards: list[dict], sort: str) -> list[dict]:
    """Ordena decrescente; valores ausentes vão para o fim (nunca tratados como zero)."""
    key = _SORT_KEYS.get(sort, _SORT_KEYS["trend"])
    present = [c for c in cards if key(c) is not None]
    missing = [c for c in cards if key(c) is None]
    present.sort(key=lambda c: key(c), reverse=True)  # type: ignore[arg-type,return-value]
    return present + missing


def list_videos(db: Session, filters: TrendFilters) -> dict:
    now = utcnow()
    plan = plan_query(filters)
    sources = ensure_sources(db)

    if filters.platform != "youtube":
        src = sources.get(filters.platform)
        view = source_view(src, now) if src else None
        return {
            "query": {
                **_query_view(None, plan, now),
                "status": "source_unavailable",
                "error_code": "source_unavailable",
                "error_message": view["message"] if view else "Plataforma desconhecida.",
                "notes": [],
            },
            "items": [],
            "total": 0,
            "page": filters.page,
            "page_size": filters.page_size,
        }

    source = sources["youtube"]
    query = _get_query(db, source, plan)
    items: list[dict] = []
    if query is not None:
        query.last_viewed_at = now
        db.commit()
        videos = _load_videos(db, list(query.result_video_ids))
        scores = _score(videos, query, now)
        items = sort_cards([_video_card(v, scores.get(v.id), "youtube") for v in videos], filters.sort)

    start = (filters.page - 1) * filters.page_size
    return {
        "query": _query_view(query, plan, now),
        "items": items[start : start + filters.page_size],
        "total": len(items),
        "page": filters.page,
        "page_size": filters.page_size,
    }


def video_detail(db: Session, video_id: str) -> dict:
    video = db.scalar(
        select(TrendingVideo)
        .where(TrendingVideo.id == video_id)
        .options(selectinload(TrendingVideo.snapshots))
    )
    if video is None:
        raise AppError("not_found", "Vídeo não encontrado no Radar.", 404)
    source = db.get(TrendSource, video.source_id)
    platform = source.platform if source else "youtube"
    card = _video_card(video, None, platform)
    card["trend_score"] = video.trend_score
    card["score_explanation"] = video.trend_score_explanation
    card["description"] = video.description
    card["available_metrics"] = sorted(video.available_metrics_json)
    card["snapshots"] = [
        {
            "captured_at": s.captured_at,
            "views": s.views,
            "likes": s.likes,
            "comments": s.comments,
            "shares": s.shares,
        }
        for s in video.snapshots
    ]
    return card


def auto_refresh_candidates(db: Session, now: datetime) -> list[TrendQuery]:
    """Consultas baratas (gráfico) vistas nas últimas 24h e mais velhas que o intervalo."""
    settings = get_settings()
    interval = timedelta(minutes=settings.trend_refresh_interval_minutes)
    rows = db.scalars(
        select(TrendQuery).where(
            TrendQuery.mode == "chart", TrendQuery.last_viewed_at >= now - timedelta(hours=24)
        )
    ).all()
    return [
        q
        for q in rows
        if _effective_status(q, now) != "running" and (q.fetched_at is None or now - q.fetched_at >= interval)
    ]
