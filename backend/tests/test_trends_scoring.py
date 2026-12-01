from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.services.trends.scoring import (
    WEIGHTS,
    ScoreInput,
    SnapshotPoint,
    engagement_rate,
    growth_stats,
    score_items,
)

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


def _snap(minutes_ago: int, views: int | None) -> SnapshotPoint:
    return SnapshotPoint(NOW - timedelta(minutes=minutes_ago), views)


def test_single_snapshot_has_no_growth() -> None:
    g = growth_stats([_snap(0, 1000)])
    assert g.views_per_hour is None and g.relative_growth is None and g.consistency is None


def test_growth_uses_real_elapsed_time() -> None:
    g = growth_stats([_snap(120, 1000), _snap(0, 3000)])
    assert g.views_per_hour == 1000  # 2000 views em 2 horas
    assert g.relative_growth == 2.0


def test_growth_ignores_snapshots_too_close() -> None:
    g = growth_stats([_snap(5, 1000), _snap(0, 1100)])
    assert g.views_per_hour is None


def test_decreased_counter_is_not_negative_growth() -> None:
    g = growth_stats([_snap(60, 1000), _snap(0, 900)])
    assert g.views_per_hour == 0 and g.decreased


def test_missing_views_are_ignored_not_zero() -> None:
    g = growth_stats([_snap(60, None), _snap(0, 900)])
    assert g.views_per_hour is None


def test_engagement_requires_all_fields() -> None:
    assert engagement_rate(1000, None, 5) is None  # curtidas ocultas
    assert engagement_rate(0, 1, 1) is None
    assert engagement_rate(1000, 40, 10) == 0.05


def _item(key: str, rank: int, **kw) -> ScoreInput:  # noqa: ANN003
    base = dict(views=1000, likes=50, comments=5, published_at=NOW - timedelta(hours=10), snapshots=[])
    base.update(kw)
    return ScoreInput(key=key, source_rank=rank, **base)  # type: ignore[arg-type]


def test_weights_renormalized_without_growth() -> None:
    res = score_items([_item("a", 1), _item("b", 2)], window_hours=168, now=NOW, discovery_mode="chart")
    a = res["a"]
    assert "growth" not in a.signals_used and "consistency" not in a.signals_used
    assert abs(sum(a.weights_applied.values()) - 1) < 0.001
    expected = WEIGHTS["source_rank"] / (WEIGHTS["source_rank"] + WEIGHTS["engagement"] + WEIGHTS["recency"])
    assert abs(a.weights_applied["source_rank"] - expected) < 0.001
    assert a.badge == "Popular na fonte"
    assert res["a"].score > res["b"].score  # mesma métrica, melhor posição na fonte


def test_growth_badge_and_median_explanation() -> None:
    fast = _item("fast", 2, snapshots=[_snap(60, 1000), _snap(0, 5000)])
    slow = _item("slow", 1, snapshots=[_snap(60, 1000), _snap(0, 1100)])
    res = score_items([slow, fast], window_hours=168, now=NOW, discovery_mode="search")
    assert res["fast"].badge == "Crescimento observado"
    assert res["fast"].growth_vs_median == "acima"
    assert "mediana" in res["fast"].explanation
    assert res["fast"].score > res["slow"].score


def test_search_without_growth_is_labelled_observed_popularity() -> None:
    res = score_items([_item("a", 1)], window_hours=24, now=NOW, discovery_mode="search")
    assert res["a"].badge == "Popularidade observada"
    assert "não é métrica oficial" in res["a"].explanation


def test_hidden_metrics_do_not_count_as_zero() -> None:
    res = score_items(
        [_item("hidden", 1, likes=None), _item("open", 2)], window_hours=168, now=NOW, discovery_mode="chart"
    )
    assert res["hidden"].engagement_rate is None
    assert "engagement" not in res["hidden"].signals_used
