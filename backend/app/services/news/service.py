"""Regras do Radar de Notícias: coleta, deduplicação, agrupamento, cobertura e listagem.

Fluxo:
1. ``POST /trends/news/refresh`` → ``request_refresh``: cria uma execução e enfileira
   ``news.refresh`` no worker (a API nunca espera a rede externa).
2. Worker → ``run_refresh``: lê feeds RSS (GET condicional) e o GDELT (opcional), deduplica
   por URL canônica, agrupa por assunto, atualiza resumo extrativo e grava snapshots.
3. ``GET /trends/news`` → ``list_clusters``: assuntos do período com score relativo à lista.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from datetime import datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.errors import AppError
from app.core.types import utcnow
from app.models.news import NewsArticle, NewsCluster, NewsCoverageSnapshot, NewsRefreshRun, NewsSource
from app.providers.news.base import NewsProviderError, NewsSourcePage
from app.providers.news.gdelt import GdeltNewsProvider
from app.providers.news.rss import RssNewsProvider
from app.services.news import analysis
from app.services.news.feeds import DEFAULT_FEEDS, FeedConfig
from app.services.news.text import canonicalize_url, content_hash, domain_of, fold, tokens
from app.workers.dispatcher import get_dispatcher

logger = logging.getLogger(__name__)

REFRESH_TASK = "news.refresh"
STUCK_AFTER = timedelta(minutes=10)
CLUSTER_LOOKBACK = timedelta(hours=72)
DEFAULT_BLOCK = timedelta(minutes=15)
PERIOD_HOURS = {"6h": 6, "24h": 24, "72h": 72}
SORTS = {"coverage": "Cobertura (score)", "recent": "Mais recentes", "sources": "Mais veículos"}
GDELT_KEY = "gdelt"

# Substituíveis nos testes (nunca acessar a rede real em testes).
rss_provider_factory: Callable[[], RssNewsProvider] = RssNewsProvider
gdelt_provider_factory: Callable[[], GdeltNewsProvider] = GdeltNewsProvider
feeds_factory: Callable[[], tuple[FeedConfig, ...]] = lambda: DEFAULT_FEEDS  # noqa: E731


# --------------------------------------------------------------------------- fontes
def ensure_sources(db: Session) -> dict[str, NewsSource]:
    settings = get_settings()
    existing = {s.source_key: s for s in db.scalars(select(NewsSource))}
    wanted: dict[str, tuple[str, str, str | None, str, bool, dict]] = {}
    for feed in feeds_factory():
        wanted[f"rss:{feed.key}"] = (
            "publisher_rss",
            "rss",
            feed.publisher,
            feed.url,
            settings.news_rss_enabled,
            {"language": feed.language, "country": feed.country},
        )
    wanted[GDELT_KEY] = (
        "gdelt_doc",
        "aggregator",
        "GDELT",
        "https://api.gdeltproject.org/api/v2/doc/doc",
        settings.news_gdelt_enabled,
        {"country": settings.news_default_region},
    )
    for key, (provider, kind, publisher, url, enabled, config) in wanted.items():
        src = existing.get(key)
        status = "active" if enabled else "disabled"
        if src is None:
            src = NewsSource(
                source_key=key,
                provider_name=provider,
                source_kind=kind,
                publisher_name=publisher,
                base_url=url,
                status=status,
                configuration_json=config,
            )
            db.add(src)
            existing[key] = src
        else:
            src.base_url = url
            src.publisher_name = publisher
            if not enabled:
                src.status = "disabled"
            elif src.status == "disabled":
                src.status = "active"
    # Feeds removidos da configuração ficam desativados (histórico preservado).
    for key, src in existing.items():
        if key not in wanted:
            src.status = "disabled"
    db.commit()
    return {k: v for k, v in existing.items() if k in wanted}


def source_view(src: NewsSource, now: datetime) -> dict:
    status = src.status
    if status != "disabled" and src.blocked_until and src.blocked_until > now:
        status = "rate_limited"
    return {
        "key": src.source_key,
        "provider_name": src.provider_name,
        "source_kind": src.source_kind,
        "publisher_name": src.publisher_name,
        "status": status,
        "last_sync_at": src.last_sync_at,
        "last_error_code": src.last_error_code,
        "last_error_message": src.last_error_message,
        "blocked_until": src.blocked_until if status == "rate_limited" else None,
        "terms_checked_at": src.terms_checked_at,
    }


# --------------------------------------------------------------------------- refresh
def _latest_run(db: Session) -> NewsRefreshRun | None:
    return db.scalar(select(NewsRefreshRun).order_by(NewsRefreshRun.started_at.desc()).limit(1))


def _run_status(run: NewsRefreshRun, now: datetime) -> str:
    if run.status == "running" and now - run.started_at > STUCK_AFTER:
        return "interrupted"
    return run.status


def request_refresh(db: Session, *, trigger: str = "manual") -> NewsRefreshRun:
    settings = get_settings()
    now = utcnow()
    sources = ensure_sources(db)
    if not any(s.status == "active" for s in sources.values()):
        raise AppError("no_active_sources", "Nenhuma fonte de notícias está ativa (verifique o .env).", 409)

    last = _latest_run(db)
    if last is not None:
        status = _run_status(last, now)
        if status == "running":
            return last
        cooldown = timedelta(minutes=settings.news_manual_refresh_cooldown_minutes)
        if (
            trigger == "manual"
            and status in {"ok", "partial"}
            and last.finished_at
            and now - last.finished_at < cooldown
        ):
            wait = int((last.finished_at + cooldown - now).total_seconds()) + 1
            raise AppError(
                "refresh_cooldown",
                f"Notícias atualizadas há pouco. Aguarde {wait}s para atualizar de novo.",
                429,
            )

    run = NewsRefreshRun(status="running", trigger=trigger, started_at=now, errors_json={})
    db.add(run)
    db.commit()
    get_dispatcher().enqueue(REFRESH_TASK, run.id)
    return run


async def _collect(
    jobs: list[tuple[NewsSource, FeedConfig | None]], timespan_hours: int, limit: int
) -> list[tuple[NewsSource, NewsSourcePage | NewsProviderError]]:
    rss = rss_provider_factory()
    gdelt = gdelt_provider_factory()

    async def one(
        src: NewsSource, feed: FeedConfig | None
    ) -> tuple[NewsSource, NewsSourcePage | NewsProviderError]:
        try:
            if feed is not None:
                cfg = src.configuration_json or {}
                page = await rss.fetch(feed, etag=cfg.get("etag"), last_modified=cfg.get("last_modified"))
            else:
                page = await gdelt.search(
                    region=get_settings().news_default_region, timespan_hours=timespan_hours, limit=limit
                )
            return src, page
        except NewsProviderError as exc:
            return src, exc
        except Exception:  # fonte com defeito não derruba as demais
            logger.exception("Falha inesperada na fonte %s", src.source_key)
            return src, NewsProviderError("internal_error", "Erro interno ao ler a fonte.")

    return list(await asyncio.gather(*(one(s, f) for s, f in jobs)))


def run_refresh(run_id: str) -> None:
    settings = get_settings()
    with SessionLocal() as db:
        run = db.get(NewsRefreshRun, run_id)
        if run is None:
            return
        now = utcnow()
        try:
            sources = ensure_sources(db)
            feeds = {f"rss:{f.key}": f for f in feeds_factory()}
            jobs: list[tuple[NewsSource, FeedConfig | None]] = []
            for key, src in sources.items():
                if src.status == "disabled" or (src.blocked_until and src.blocked_until > now):
                    continue
                jobs.append((src, feeds.get(key)))
            results = asyncio.run(_collect(jobs, 24, settings.news_max_articles_per_query))

            errors: dict[str, dict] = {}
            new_articles: list[NewsArticle] = []
            seen = 0
            for src, outcome in results:
                if isinstance(outcome, NewsProviderError):
                    errors[src.source_key] = {"code": outcome.code, "message": outcome.message}
                    src.last_error_code = outcome.code
                    src.last_error_message = outcome.message
                    if outcome.code == "rate_limited":
                        retry = outcome.retry_after_seconds
                        src.blocked_until = now + (timedelta(seconds=retry) if retry else DEFAULT_BLOCK)
                    continue
                src.last_sync_at = outcome.fetched_at
                src.last_error_code = None
                src.last_error_message = None
                src.blocked_until = None
                if src.source_kind == "rss":
                    cfg = dict(src.configuration_json or {})
                    cfg["etag"], cfg["last_modified"] = outcome.etag, outcome.last_modified
                    src.configuration_json = cfg
                for item in outcome.items[: settings.news_max_articles_per_query]:
                    seen += 1
                    if (article := _upsert_article(db, src, item, now)) is not None:
                        new_articles.append(article)

            db.flush()
            _cluster_new_articles(db, new_articles, now)
            _refresh_clusters(db, now)
            _apply_retention(db, now)

            run.articles_seen = seen
            run.articles_new = len(new_articles)
            run.errors_json = errors
            run.status = "error" if jobs and len(errors) == len(jobs) else ("partial" if errors else "ok")
            run.finished_at = utcnow()
            db.commit()
        except Exception:
            logger.exception("Falha inesperada na coleta de notícias %s", run_id)
            db.rollback()
            run = db.get(NewsRefreshRun, run_id)
            if run is not None:
                run.status = "error"
                run.finished_at = utcnow()
                run.errors_json = {"_": {"code": "internal_error", "message": "Erro interno na coleta."}}
                db.commit()


def _upsert_article(db: Session, src: NewsSource, item, now: datetime) -> NewsArticle | None:  # noqa: ANN001
    url = canonicalize_url(item.url)
    if url is None:
        return None
    if db.scalar(select(NewsArticle.id).where(NewsArticle.canonical_url == url)):
        return None
    published = item.published_at
    if published is not None and published > now + timedelta(minutes=10):
        published = None  # data no futuro: feed com erro; não usamos como fato
    article = NewsArticle(
        source_id=src.id,
        external_id=(item.external_id or "")[:300] or None,
        canonical_url=url,
        title=item.title[:1000],
        publisher_name=item.publisher_name[:200],
        publisher_domain=domain_of(url),
        author_name=(item.author_name or "")[:200] or None,
        language=item.language,
        country_code=item.country_code,
        published_at=published,
        discovered_at=now,
        description_or_excerpt=item.excerpt,
        content_hash=content_hash(item.title, item.excerpt),
    )
    db.add(article)
    return article


def _article_time(a: NewsArticle) -> datetime:
    return a.published_at or a.discovered_at


def _ref(a: NewsArticle) -> analysis.ArticleRef:
    return analysis.ArticleRef(
        id=a.id,
        tokens=tokens(a.title),
        content_hash=a.content_hash,
        at=_article_time(a),
        cluster_id=a.cluster_id,
        detached=a.manually_detached,
    )


def _cluster_new_articles(db: Session, new_articles: list[NewsArticle], now: datetime) -> None:
    if not new_articles:
        return
    recent = db.scalars(
        select(NewsCluster)
        .where(NewsCluster.last_seen_at >= now - CLUSTER_LOOKBACK)
        .options(selectinload(NewsCluster.articles))
    ).all()
    refs = [
        analysis.ClusterRef(id=c.id, members=[_ref(a) for a in c.articles], last_seen=c.last_seen_at)
        for c in recent
        if c.articles
    ]
    assignment = analysis.assign_clusters(refs, [_ref(a) for a in new_articles])
    created: dict[str, NewsCluster] = {}
    by_id = {a.id: a for a in new_articles}
    for article_id, cluster_id in assignment.items():
        article = by_id[article_id]
        if cluster_id.startswith("new:"):
            cluster = created.get(cluster_id)
            if cluster is None:
                at = _article_time(article)
                cluster = NewsCluster(
                    canonical_topic=article.title,
                    country_code=article.country_code,
                    first_seen_at=at,
                    last_seen_at=at,
                )
                db.add(cluster)
                db.flush()
                created[cluster_id] = cluster
            article.cluster_id = cluster.id
        else:
            article.cluster_id = cluster_id
    db.flush()


def _members(cluster: NewsCluster) -> list[analysis.MemberInfo]:
    return [
        analysis.MemberInfo(
            id=a.id,
            title=a.title,
            publisher=a.publisher_name,
            content_hash=a.content_hash,
            at=_article_time(a),
            tokens=tokens(a.title),
        )
        for a in cluster.articles
    ]


def update_cluster_aggregate(cluster: NewsCluster, now: datetime) -> analysis.CoverageStats | None:
    members = _members(cluster)
    if not members:
        return None
    stats = analysis.coverage_stats(members, now)
    summary = analysis.extractive_summary(members, now)
    rep = analysis.representative(analysis.independent_members(members))
    cluster.canonical_topic = rep.title
    cluster.first_seen_at = stats.first_at
    cluster.last_seen_at = stats.last_at
    cluster.source_count = stats.publisher_count
    cluster.verification_status = "multi_source" if stats.publisher_count >= 2 else "single_source"
    cluster.summary_json = summary.to_json()
    return stats


def _refresh_clusters(db: Session, now: datetime) -> None:
    """Atualiza agregados e grava um snapshot de cobertura por assunto ativo."""
    active = db.scalars(
        select(NewsCluster)
        .where(NewsCluster.last_seen_at >= now - timedelta(hours=48))
        .options(selectinload(NewsCluster.articles))
    ).all()
    for cluster in active:
        stats = update_cluster_aggregate(cluster, now)
        if stats is None:
            continue
        db.add(
            NewsCoverageSnapshot(
                cluster_id=cluster.id,
                captured_at=now,
                article_count=stats.independent_count,
                distinct_publisher_count=stats.publisher_count,
                provider_volume_signal=None,
                metadata_json={"republications": stats.republication_count, "recent_3h": stats.recent_count},
            )
        )
    db.flush()


def _apply_retention(db: Session, now: datetime) -> None:
    cutoff = now - timedelta(days=get_settings().news_retention_days)
    db.execute(
        delete(NewsArticle).where(func.coalesce(NewsArticle.published_at, NewsArticle.discovered_at) < cutoff)
    )
    db.execute(delete(NewsCoverageSnapshot).where(NewsCoverageSnapshot.captured_at < cutoff))
    orphan = select(NewsArticle.id).where(NewsArticle.cluster_id == NewsCluster.id).exists()
    db.execute(delete(NewsCluster).where(~orphan))


# --------------------------------------------------------------------------- leitura
def _run_view(run: NewsRefreshRun | None, now: datetime) -> dict:
    settings = get_settings()
    if run is None:
        return {
            "id": None,
            "status": "never",
            "started_at": None,
            "finished_at": None,
            "articles_seen": 0,
            "articles_new": 0,
            "errors": {},
            "is_stale": True,
            "cache_ttl_minutes": settings.news_cache_ttl_minutes,
        }
    status = _run_status(run, now)
    return {
        "id": run.id,
        "status": status,
        "started_at": run.started_at,
        "finished_at": run.finished_at,
        "articles_seen": run.articles_seen,
        "articles_new": run.articles_new,
        "errors": run.errors_json,
        "is_stale": run.finished_at is None
        or now - run.finished_at > timedelta(minutes=settings.news_cache_ttl_minutes),
        "cache_ttl_minutes": settings.news_cache_ttl_minutes,
    }


def _last_successful_run(db: Session) -> NewsRefreshRun | None:
    return db.scalar(
        select(NewsRefreshRun)
        .where(NewsRefreshRun.status.in_(["ok", "partial"]))
        .order_by(NewsRefreshRun.finished_at.desc())
        .limit(1)
    )


def _article_view(a: NewsArticle, source_names: dict[str, str], republication: bool) -> dict:
    return {
        "id": a.id,
        "title": a.title,
        "publisher_name": a.publisher_name,
        "publisher_domain": a.publisher_domain,
        "canonical_url": a.canonical_url,
        "published_at": a.published_at,
        "discovered_at": a.discovered_at,
        "excerpt": a.description_or_excerpt,
        "author_name": a.author_name,
        "collected_via": source_names.get(a.source_id, "desconhecida"),
        "is_republication": republication,
    }


def _article_views(cluster: NewsCluster, source_names: dict[str, str]) -> list[dict]:
    ordered = sorted(cluster.articles, key=_article_time, reverse=True)
    first_by_hash: dict[str, str] = {}
    for a in sorted(cluster.articles, key=_article_time):
        if a.content_hash:
            first_by_hash.setdefault(a.content_hash, a.id)
    return [
        _article_view(a, source_names, bool(a.content_hash and first_by_hash[a.content_hash] != a.id))
        for a in ordered
    ]


def _source_names(db: Session) -> dict[str, str]:
    names = {}
    for s in db.scalars(select(NewsSource)):
        names[s.id] = "GDELT" if s.source_kind == "aggregator" else f"RSS {s.publisher_name}"
    return names


def list_clusters(
    db: Session, *, period: str, q: str | None, sort: str, min_sources: int, page: int, page_size: int
) -> dict:
    now = utcnow()
    # Lê a execução ANTES das fontes e dos assuntos: se ela já terminou, tudo o que vem
    # depois reflete o resultado dela (evita mostrar "concluída" com dados antigos).
    run_view = _run_view(_latest_run(db), now)
    last_ok = _last_successful_run(db)
    sources = ensure_sources(db)
    hours = PERIOD_HOURS.get(period, 24)
    clusters = db.scalars(
        select(NewsCluster)
        .where(NewsCluster.last_seen_at >= now - timedelta(hours=hours))
        .options(selectinload(NewsCluster.articles), selectinload(NewsCluster.snapshots))
    ).all()

    if q and q.strip():
        needle = fold(" ".join(q.split()))
        clusters = [c for c in clusters if any(needle in fold(a.title) for a in c.articles)]

    stats: dict[str, analysis.CoverageStats] = {}
    for c in clusters:
        members = _members(c)
        if members:
            stats[c.id] = analysis.coverage_stats(members, now)
    clusters = [c for c in clusters if c.id in stats and stats[c.id].publisher_count >= min_sources]
    stats = {c.id: stats[c.id] for c in clusters}
    scores = analysis.score_clusters(stats, {c.id: len(c.snapshots) for c in clusters}, now)

    names = _source_names(db)
    cards = []
    for c in clusters:
        s, sc = stats[c.id], scores[c.id]
        articles = _article_views(c, names)
        cards.append(
            {
                "id": c.id,
                "canonical_topic": c.canonical_topic,
                "summary": c.summary_json,
                "verification_status": c.verification_status,
                "first_seen_at": s.first_at,
                "last_seen_at": s.last_at,
                "article_count": s.article_count,
                "independent_article_count": s.independent_count,
                "republication_count": s.republication_count,
                "publisher_count": s.publisher_count,
                "publishers": s.publishers,
                "recent_3h": s.recent_count,
                "previous_3h": s.previous_count,
                "coverage_score": sc.score,
                "coverage_label": sc.trend_label,
                "coverage_explanation": sc.explanation,
                "signals_used": sc.signals_used,
                "snapshot_count": len(c.snapshots),
                "articles": articles[:5],
            }
        )

    key = {
        "coverage": lambda c: (c["coverage_score"], c["last_seen_at"]),
        "recent": lambda c: (c["last_seen_at"], c["coverage_score"]),
        "sources": lambda c: (c["publisher_count"], c["coverage_score"]),
    }.get(sort, lambda c: (c["coverage_score"], c["last_seen_at"]))
    cards.sort(key=key, reverse=True)

    start = (page - 1) * page_size
    return {
        "run": run_view,
        "last_success_at": last_ok.finished_at if last_ok else None,
        "sources": [source_view(s, now) for s in sources.values()],
        "items": cards[start : start + page_size],
        "total": len(cards),
        "page": page,
        "page_size": page_size,
    }


def cluster_detail(db: Session, cluster_id: str) -> dict:
    now = utcnow()
    cluster = db.scalar(
        select(NewsCluster)
        .where(NewsCluster.id == cluster_id)
        .options(selectinload(NewsCluster.articles), selectinload(NewsCluster.snapshots))
    )
    if cluster is None or not cluster.articles:
        raise AppError("not_found", "Assunto não encontrado.", 404)
    stats = analysis.coverage_stats(_members(cluster), now)
    return {
        "id": cluster.id,
        "canonical_topic": cluster.canonical_topic,
        "summary": cluster.summary_json,
        "verification_status": cluster.verification_status,
        "first_seen_at": stats.first_at,
        "last_seen_at": stats.last_at,
        "publisher_count": stats.publisher_count,
        "independent_article_count": stats.independent_count,
        "republication_count": stats.republication_count,
        "articles": _article_views(cluster, _source_names(db)),
        "snapshots": [
            {
                "captured_at": s.captured_at,
                "article_count": s.article_count,
                "distinct_publisher_count": s.distinct_publisher_count,
            }
            for s in cluster.snapshots
        ],
    }


def detach_article(db: Session, article_id: str) -> dict:
    """Separa uma matéria agrupada por engano em um assunto próprio."""
    now = utcnow()
    article = db.get(NewsArticle, article_id)
    if article is None:
        raise AppError("not_found", "Matéria não encontrada.", 404)
    old = db.get(NewsCluster, article.cluster_id) if article.cluster_id else None
    if old is not None and len(old.articles) <= 1:
        raise AppError("already_alone", "Esta matéria já é o único item do assunto.", 409)
    at = _article_time(article)
    new = NewsCluster(
        canonical_topic=article.title, country_code=article.country_code, first_seen_at=at, last_seen_at=at
    )
    db.add(new)
    db.flush()
    article.cluster_id = new.id
    article.manually_detached = True
    db.flush()
    db.refresh(new)
    update_cluster_aggregate(new, now)
    if old is not None:
        db.refresh(old)
        update_cluster_aggregate(old, now)
    db.commit()
    return {
        "article_id": article.id,
        "new_cluster_id": new.id,
        "previous_cluster_id": old.id if old else None,
    }


def auto_refresh_due(db: Session, now: datetime) -> bool:
    settings = get_settings()
    last = _latest_run(db)
    if last is None:
        return False  # primeira coleta acontece quando alguém abre a aba
    if _run_status(last, now) == "running":
        return False
    finished = last.finished_at or last.started_at
    return now - finished >= timedelta(minutes=settings.news_refresh_interval_minutes)
