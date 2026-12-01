"""Score interno de tendência (spec §22.6). Funções puras, sem banco nem HTTP.

O score é **relativo à consulta** (mesma plataforma, região, tema e janela): nunca compara
visualizações absolutas entre plataformas e não é probabilidade de viralizar.

Pesos iniciais: crescimento 35%, posição na fonte 25%, engajamento 20%, recência 15%,
consistência 5%. Sinais indisponíveis saem do cálculo e os pesos são renormalizados.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from statistics import median

WEIGHTS: dict[str, float] = {
    "growth": 0.35,
    "source_rank": 0.25,
    "engagement": 0.20,
    "recency": 0.15,
    "consistency": 0.05,
}

SIGNAL_LABELS: dict[str, str] = {
    "growth": "crescimento de visualizações entre coletas",
    "source_rank": "posição na lista da fonte",
    "engagement": "engajamento (curtidas + comentários / visualizações)",
    "recency": "recência da publicação",
    "consistency": "consistência do crescimento entre coletas",
}

# Intervalo mínimo entre duas coletas para medir crescimento (evita ruído de segundos).
MIN_GROWTH_INTERVAL_SECONDS = 15 * 60


@dataclass(slots=True)
class SnapshotPoint:
    captured_at: datetime
    views: int | None


@dataclass(slots=True)
class ScoreInput:
    key: str
    source_rank: int | None
    views: int | None
    likes: int | None
    comments: int | None
    published_at: datetime | None
    snapshots: list[SnapshotPoint]


@dataclass(slots=True)
class ScoreResult:
    score: float
    signals_used: list[str]
    weights_applied: dict[str, float]
    badge: str
    explanation: str
    views_per_hour: float | None = None
    relative_growth: float | None = None
    engagement_rate: float | None = None
    growth_vs_median: str | None = None
    notes: list[str] = field(default_factory=list)


@dataclass(slots=True)
class GrowthStats:
    views_per_hour: float | None
    relative_growth: float | None
    consistency: float | None
    decreased: bool


def growth_stats(snapshots: list[SnapshotPoint]) -> GrowthStats:
    """Crescimento entre a coleta mais recente e a anterior com intervalo suficiente."""
    points = sorted((s for s in snapshots if s.views is not None), key=lambda s: s.captured_at)
    if len(points) < 2:
        return GrowthStats(None, None, None, False)

    last = points[-1]
    prev = next(
        (
            p
            for p in reversed(points[:-1])
            if (last.captured_at - p.captured_at).total_seconds() >= MIN_GROWTH_INTERVAL_SECONDS
        ),
        None,
    )
    vph: float | None = None
    rel: float | None = None
    decreased = False
    if prev is not None:
        hours = (last.captured_at - prev.captured_at).total_seconds() / 3600
        delta = (last.views or 0) - (prev.views or 0)  # ambos não-nulos pelo filtro acima
        if delta < 0:
            # Contador corrigido/reduzido pela plataforma: não inventa crescimento negativo.
            decreased = True
            delta = 0
        vph = delta / hours
        if prev.views:
            rel = delta / prev.views

    consistency: float | None = None
    if len(points) >= 3:
        diffs = [b.views - a.views for a, b in zip(points, points[1:], strict=False)]  # type: ignore[operator]
        consistency = sum(1 for d in diffs if d > 0) / len(diffs)

    return GrowthStats(vph, rel, consistency, decreased)


def engagement_rate(views: int | None, likes: int | None, comments: int | None) -> float | None:
    """Só calcula quando todos os campos existem e há visualizações."""
    if views is None or likes is None or comments is None or views <= 0:
        return None
    return (likes + comments) / views


def _percentiles(values: dict[str, float]) -> dict[str, float]:
    """Posição relativa 0..1 dentro da consulta (maior valor = 1)."""
    if not values:
        return {}
    ordered = sorted(values.items(), key=lambda kv: kv[1])
    if len(ordered) == 1:
        return {ordered[0][0]: 1.0}
    n = len(ordered) - 1
    # Empates recebem a mesma posição (a mais alta do grupo).
    last_index = {value: idx for idx, (_, value) in enumerate(ordered)}
    return {key: last_index[value] / n for key, value in ordered}


def score_items(
    items: list[ScoreInput], *, window_hours: int, now: datetime, discovery_mode: str
) -> dict[str, ScoreResult]:
    """Calcula o score de cada item relativo aos demais da mesma consulta."""
    total = len(items)
    growth: dict[str, GrowthStats] = {i.key: growth_stats(i.snapshots) for i in items}
    eng: dict[str, float] = {}
    for i in items:
        rate = engagement_rate(i.views, i.likes, i.comments)
        if rate is not None:
            eng[i.key] = rate
    vph_values = {k: g.views_per_hour for k, g in growth.items() if g.views_per_hour is not None}
    vph_pct = _percentiles(vph_values)  # type: ignore[arg-type]
    eng_pct = _percentiles(eng)
    vph_median = median(vph_values.values()) if vph_values else None

    results: dict[str, ScoreResult] = {}
    for item in items:
        g = growth[item.key]
        signals: dict[str, float] = {}
        notes: list[str] = []

        if item.key in vph_pct:
            signals["growth"] = vph_pct[item.key]
        if item.source_rank is not None and total > 0:
            signals["source_rank"] = 1 - (item.source_rank - 1) / max(total - 1, 1)
        if item.key in eng_pct:
            signals["engagement"] = eng_pct[item.key]
        if item.published_at is not None:
            age_h = max((now - item.published_at).total_seconds() / 3600, 0)
            signals["recency"] = max(0.0, 1 - age_h / window_hours)
        if g.consistency is not None:
            signals["consistency"] = g.consistency

        weight_sum = sum(WEIGHTS[s] for s in signals)
        if weight_sum == 0:
            score = 0.0
            applied: dict[str, float] = {}
        else:
            applied = {s: round(WEIGHTS[s] / weight_sum, 4) for s in signals}
            score = round(100 * sum(signals[s] * WEIGHTS[s] for s in signals) / weight_sum, 1)

        if "growth" not in signals:
            notes.append(
                "Sem crescimento calculado: é preciso pelo menos duas coletas com 15 min de intervalo."
            )
        if "engagement" not in signals:
            notes.append("Engajamento indisponível (curtidas/comentários ocultos ou sem visualizações).")
        if g.decreased:
            notes.append("O contador de visualizações diminuiu entre coletas (ajuste da plataforma).")

        growth_vs_median: str | None = None
        if g.views_per_hour is not None and vph_median is not None and len(vph_values) > 1:
            growth_vs_median = "acima" if g.views_per_hour > vph_median else "abaixo ou igual"

        if "growth" in signals:
            badge = "Crescimento observado"
        elif discovery_mode == "chart":
            badge = "Popular na fonte"
        else:
            badge = "Popularidade observada"

        parts = [f"{SIGNAL_LABELS[s]} ({round(applied[s] * 100)}%)" for s in applied]
        explanation = "Score interno 0–100, relativo aos vídeos desta consulta (não é métrica oficial). "
        explanation += "Sinais usados: " + ("; ".join(parts) if parts else "nenhum") + "."
        if growth_vs_median:
            explanation += f" Crescimento de visualizações {growth_vs_median} da mediana desta consulta."

        results[item.key] = ScoreResult(
            score=score,
            signals_used=list(signals),
            weights_applied=applied,
            badge=badge,
            explanation=explanation,
            views_per_hour=None if g.views_per_hour is None else round(g.views_per_hour, 2),
            relative_growth=None if g.relative_growth is None else round(g.relative_growth, 6),
            engagement_rate=None if item.key not in eng else round(eng[item.key], 6),
            growth_vs_median=growth_vs_median,
            notes=notes,
        )
    return results
