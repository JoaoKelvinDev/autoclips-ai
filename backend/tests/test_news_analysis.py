from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.services.news.analysis import (
    ArticleRef,
    ClusterRef,
    MemberInfo,
    assign_clusters,
    coverage_stats,
    extractive_summary,
    score_clusters,
    similarity,
)
from app.services.news.text import canonicalize_url, content_hash, excerpt, strip_html, tokens

NOW = datetime(2026, 12, 1, 15, 0, tzinfo=UTC)


def test_canonicalize_url_removes_tracking_and_fragment() -> None:
    url = "http://www.G1.globo.com/economia/noticia.ghtml/?utm_source=x&id=7&fbclid=abc#topo"
    assert canonicalize_url(url) == "https://g1.globo.com/economia/noticia.ghtml?id=7"
    assert canonicalize_url("javascript:alert(1)") is None
    assert canonicalize_url("ftp://x.com/a") is None


def test_strip_html_and_excerpt_limit() -> None:
    assert strip_html("<p>Olá &amp; <b>mundo</b></p>") == "Olá & mundo"
    long = "palavra " * 100
    cut = excerpt(long, limit=50)
    assert cut is not None and len(cut) <= 51 and cut.endswith("…")


def test_tokens_fold_accents_and_drop_stopwords() -> None:
    assert tokens("Aneel prorroga prazo para regularizar benefício na conta de luz") == frozenset(
        {"aneel", "prorroga", "prazo", "regularizar", "beneficio", "conta", "luz"}
    )


def test_similarity_requires_shared_terms() -> None:
    a = tokens("PGR pede complementação em relatórios de ministros citados no caso Master")
    b = tokens("PGR pede complementação de relatórios sobre ministros e Vorcaro")
    c = tokens("Morre Michael Caine, ator de Batman, aos 93 anos")
    assert similarity(a, b) > 0
    assert similarity(a, c) == 0


def _ref(i: str, title: str, minutes: int, h: str | None = None, detached: bool = False) -> ArticleRef:
    return ArticleRef(
        id=i, tokens=tokens(title), content_hash=h, at=NOW - timedelta(minutes=minutes), detached=detached
    )


def test_assign_clusters_groups_same_subject_and_splits_others() -> None:
    arts = [
        _ref("1", "Aneel prorroga prazo para regularizar benefício na conta de luz", 30),
        _ref("2", "Tarifa Social: Aneel prorroga para abril prazo para regularizar benefício", 20),
        _ref("3", "Oxford elege slopaganda como a palavra do ano", 10),
    ]
    result = assign_clusters([], arts)
    assert result["1"] == result["2"]
    assert result["3"] != result["1"]


def test_assign_clusters_joins_existing_cluster_and_republication() -> None:
    existing = ClusterRef(
        id="c1",
        members=[_ref("old", "Galípolo diz que escolha de Trabuco sinaliza pragmatismo", 60, "h1")],
        last_seen=NOW - timedelta(minutes=60),
    )
    arts = [
        _ref("rep", "Texto totalmente diferente republicado", 5, "h1"),  # mesmo hash = republicação
        _ref("new", "Galípolo elogia escolha de Trabuco e vê pragmatismo em Lula", 3),
    ]
    result = assign_clusters([existing], arts)
    assert result == {"rep": "c1", "new": "c1"}


def test_detached_article_stays_alone() -> None:
    arts = [
        _ref("1", "Aneel prorroga prazo para regularizar benefício na conta de luz", 30),
        _ref("2", "Aneel prorroga prazo para regularizar benefício", 20, detached=True),
    ]
    result = assign_clusters([], arts)
    assert result["1"] != result["2"]


def _member(i: str, title: str, pub: str, minutes: int, h: str | None = None) -> MemberInfo:
    return MemberInfo(
        id=i,
        title=title,
        publisher=pub,
        content_hash=h or i,
        at=NOW - timedelta(minutes=minutes),
        tokens=tokens(title),
    )


def test_coverage_counts_republications_once() -> None:
    members = [
        _member("1", "Brasil registra queda de casos de Aids", "Agência Brasil", 200, "same"),
        _member("2", "Brasil registra queda de casos de Aids", "Portal X", 100, "same"),  # republicou o texto
        _member("3", "Brasil tem queda simultânea em casos de HIV e Aids", "Poder360", 60),
    ]
    s = coverage_stats(members, NOW)
    assert s.article_count == 3 and s.independent_count == 2 and s.republication_count == 1
    assert s.publisher_count == 2  # "Portal X" só republicou: não é fonte independente
    assert s.recent_count == 1 and s.previous_count == 1


def test_score_explanation_only_claims_supported_numbers() -> None:
    hot = [_member(str(i), f"Assunto quente número {i} explode", f"Veículo {i}", 30) for i in range(4)]
    cold = [_member("c", "Assunto frio antigo", "Veículo A", 20 * 60)]
    stats = {"hot": coverage_stats(hot, NOW), "cold": coverage_stats(cold, NOW)}
    scores = score_clusters(stats, {"hot": 1, "cold": 3}, NOW)
    assert scores["hot"].score > scores["cold"].score
    assert "4 veículos diferentes publicaram 4 matérias" in scores["hot"].explanation
    assert "aumentou nas últimas 3 horas (4 matéria(s), contra 0" in scores["hot"].explanation
    assert scores["hot"].trend_label == "Cobertura em alta"
    assert "aumentou" not in scores["cold"].explanation
    assert "persistence" in scores["cold"].signals_used and "persistence" not in scores["hot"].signals_used
    assert "não mede veracidade" in scores["hot"].explanation


def test_extractive_summary_uses_only_real_headlines_with_sources() -> None:
    members = [
        _member("1", "Aneel prorroga prazo para regularizar benefício na conta de luz", "Poder360", 30),
        _member("2", "Tarifa Social: Aneel prorroga prazo para regularizar benefício", "g1", 20),
    ]
    s = extractive_summary(members, NOW).to_json()
    titles = {m.title for m in members}
    assert any(t in s["summary"] for t in titles)
    for claim in s["key_claims"]:
        assert any(t in claim["claim"] for t in titles)
        assert claim["source_reference_ids"]
    assert s["key_claims"][0]["confidence_label"] == "corroborated"
    assert s["last_verified_at"] is None  # sem revisão humana
    single = extractive_summary(members[:1], NOW).to_json()
    assert single["key_claims"][0]["confidence_label"] == "single_source"
    assert any("apenas um veículo" in u for u in single["known_unknowns"])


def test_content_hash_ignores_word_order_but_not_text() -> None:
    assert content_hash("Lula sanciona lei", "x") == content_hash("lei sanciona Lula", "x")
    assert content_hash("Lula sanciona lei", "x") != content_hash("Lula veta lei", "x")
