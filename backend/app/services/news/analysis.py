"""Agrupamento, score de cobertura e resumo extrativo (spec §23.3–23.5). Funções puras.

Agrupamento (heurística local, sem IA paga):
  duas manchetes tratam do mesmo assunto quando compartilham ≥2 termos significativos e
  (Jaccard ≥ 0,30 ou sobreposição ≥ 0,60), dentro de uma janela de 48 h. Matérias com o
  mesmo ``content_hash`` (texto republicado) sempre ficam juntas, mas contam como UMA fonte.

Score de cobertura: atenção editorial, não veracidade nem audiência.

Resumo: extrativo — usa apenas manchetes reais com atribuição ao veículo; não cria nomes,
números, datas ou citações.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from statistics import median

CLUSTER_WINDOW = timedelta(hours=48)
MIN_SHARED_TERMS = 2
JACCARD_THRESHOLD = 0.30
OVERLAP_THRESHOLD = 0.60
ACCEL_WINDOW = timedelta(hours=3)

WEIGHTS: dict[str, float] = {
    "acceleration": 0.35,
    "publishers": 0.30,
    "recency": 0.20,
    "persistence": 0.15,
}
SIGNAL_LABELS = {
    "acceleration": "aceleração da cobertura (últimas 3 h vs. 3 h anteriores)",
    "publishers": "número de veículos independentes",
    "recency": "recência da última matéria",
    "persistence": "persistência entre coletas",
}


def similarity(a: frozenset[str], b: frozenset[str]) -> float:
    """0 quando não há termos suficientes em comum; senão o maior entre Jaccard e sobreposição ajustada."""
    if not a or not b:
        return 0.0
    shared = len(a & b)
    if shared < MIN_SHARED_TERMS:
        return 0.0
    jaccard = shared / len(a | b)
    overlap = shared / min(len(a), len(b))
    if jaccard >= JACCARD_THRESHOLD or overlap >= OVERLAP_THRESHOLD:
        return max(jaccard, overlap * 0.75)
    return 0.0


# --------------------------------------------------------------------------- agrupamento
@dataclass(slots=True)
class ArticleRef:
    id: str
    tokens: frozenset[str]
    content_hash: str | None
    at: datetime
    cluster_id: str | None = None
    detached: bool = False


@dataclass(slots=True)
class ClusterRef:
    id: str
    members: list[ArticleRef]
    last_seen: datetime

    def hashes(self) -> set[str]:
        return {m.content_hash for m in self.members if m.content_hash}


def assign_clusters(clusters: list[ClusterRef], new_articles: list[ArticleRef]) -> dict[str, str]:
    """Devolve {article_id: cluster_id}. Clusters novos recebem ids ``new:<article_id>``.

    Matérias separadas manualmente (``detached``) sempre formam assunto próprio.
    """
    result: dict[str, str] = {}
    pool = list(clusters)
    for art in sorted(new_articles, key=lambda a: a.at):
        best: ClusterRef | None = None
        best_score = 0.0
        if not art.detached:
            for cluster in pool:
                if abs(art.at - cluster.last_seen) > CLUSTER_WINDOW:
                    continue
                if art.content_hash and art.content_hash in cluster.hashes():
                    best, best_score = cluster, 2.0  # republicação: mesmo assunto com certeza
                    break
                score = max(
                    (similarity(art.tokens, m.tokens) for m in cluster.members if not m.detached), default=0
                )
                if score > best_score:
                    best, best_score = cluster, score
        if best is None or best_score == 0:
            best = ClusterRef(id=f"new:{art.id}", members=[], last_seen=art.at)
            pool.append(best)
        best.members.append(art)
        best.last_seen = max(best.last_seen, art.at)
        result[art.id] = best.id
    return result


# --------------------------------------------------------------------------- cobertura
@dataclass(slots=True)
class MemberInfo:
    id: str
    title: str
    publisher: str
    content_hash: str | None
    at: datetime
    tokens: frozenset[str]


@dataclass(slots=True)
class CoverageStats:
    article_count: int
    independent_count: int
    republication_count: int
    publisher_count: int
    publishers: list[str]
    recent_count: int
    previous_count: int
    last_at: datetime
    first_at: datetime


def independent_members(members: list[MemberInfo]) -> list[MemberInfo]:
    """Uma matéria por texto (content_hash): republicações não contam como fonte nova."""
    seen: set[str] = set()
    result = []
    for m in sorted(members, key=lambda x: x.at):
        key = m.content_hash or m.id
        if key in seen:
            continue
        seen.add(key)
        result.append(m)
    return result


def coverage_stats(members: list[MemberInfo], now: datetime) -> CoverageStats:
    indep = independent_members(members)
    publishers = sorted({m.publisher for m in indep})
    recent = sum(1 for m in indep if now - m.at <= ACCEL_WINDOW)
    previous = sum(1 for m in indep if ACCEL_WINDOW < now - m.at <= 2 * ACCEL_WINDOW)
    return CoverageStats(
        article_count=len(members),
        independent_count=len(indep),
        republication_count=len(members) - len(indep),
        publisher_count=len(publishers),
        publishers=publishers,
        recent_count=recent,
        previous_count=previous,
        last_at=max(m.at for m in members),
        first_at=min(m.at for m in members),
    )


@dataclass(slots=True)
class CoverageScore:
    score: float
    signals_used: list[str]
    weights_applied: dict[str, float]
    explanation: str
    trend_label: str


def _percentiles(values: dict[str, float]) -> dict[str, float]:
    if not values:
        return {}
    ordered = sorted(values.items(), key=lambda kv: kv[1])
    if len(ordered) == 1:
        return {ordered[0][0]: 1.0}
    n = len(ordered) - 1
    last_index = {v: i for i, (_, v) in enumerate(ordered)}
    return {k: last_index[v] / n for k, v in ordered}


def score_clusters(
    stats: dict[str, CoverageStats], snapshot_counts: dict[str, int], now: datetime
) -> dict[str, CoverageScore]:
    accel = {k: float(s.recent_count - s.previous_count) for k, s in stats.items()}
    pubs = {k: float(s.publisher_count) for k, s in stats.items()}
    accel_pct = _percentiles(accel)
    pubs_pct = _percentiles(pubs)
    pub_median = median(pubs.values()) if pubs else 0

    result: dict[str, CoverageScore] = {}
    for key, s in stats.items():
        signals: dict[str, float] = {
            "acceleration": accel_pct[key],
            "publishers": pubs_pct[key],
            "recency": max(0.0, 1 - (now - s.last_at).total_seconds() / (24 * 3600)),
        }
        snaps = snapshot_counts.get(key, 0)
        if snaps >= 2:
            signals["persistence"] = min(snaps, 6) / 6
        total_w = sum(WEIGHTS[k] for k in signals)
        applied = {k: round(WEIGHTS[k] / total_w, 4) for k in signals}
        score = round(100 * sum(signals[k] * WEIGHTS[k] for k in signals) / total_w, 1)

        sentences = [
            f"{s.publisher_count} veículo{'s' if s.publisher_count != 1 else ''} "
            f"{'diferentes publicaram' if s.publisher_count != 1 else 'publicou'} "
            f"{s.independent_count} matéria{'s' if s.independent_count != 1 else ''} independente"
            f"{'s' if s.independent_count != 1 else ''} sobre o assunto."
        ]
        if s.recent_count > s.previous_count:
            sentences.append(
                f"A cobertura aumentou nas últimas 3 horas ({s.recent_count} matéria(s), contra "
                f"{s.previous_count} nas 3 horas anteriores)."
            )
            label = "Cobertura em alta"
        elif s.recent_count == 0 and s.previous_count == 0:
            label = "Cobertura estável"
        else:
            label = "Cobertura em andamento"
        if s.republication_count:
            sentences.append(
                f"{s.republication_count} republicação(ões) do mesmo texto não contaram como fonte nova."
            )
        if s.publisher_count > pub_median:
            sentences.append("Mais veículos que a mediana dos assuntos desta lista.")
        parts = "; ".join(f"{SIGNAL_LABELS[k]} ({round(applied[k] * 100)}%)" for k in applied)
        explanation = (
            " ".join(sentences)
            + " Score interno 0–100 de atenção editorial (não mede veracidade nem audiência)."
            + f" Sinais: {parts}."
        )
        result[key] = CoverageScore(score, list(signals), applied, explanation, label)
    return result


# --------------------------------------------------------------------------- resumo
@dataclass(slots=True)
class KeyClaim:
    claim: str
    source_reference_ids: list[str]
    confidence_label: str  # corroborated | single_source | conflicting | unverified


@dataclass(slots=True)
class ExtractiveSummary:
    summary: str
    key_claims: list[KeyClaim]
    known_unknowns: list[str] = field(default_factory=list)
    method: str = "extractive_headlines"
    generated_at: datetime | None = None
    last_verified_at: datetime | None = None  # só preenchido após revisão humana

    def to_json(self) -> dict:
        return {
            "summary": self.summary,
            "key_claims": [
                {
                    "claim": c.claim,
                    "source_reference_ids": c.source_reference_ids,
                    "confidence_label": c.confidence_label,
                }
                for c in self.key_claims
            ],
            "known_unknowns": self.known_unknowns,
            "method": self.method,
            "generated_at": self.generated_at.isoformat() if self.generated_at else None,
            "last_verified_at": self.last_verified_at.isoformat() if self.last_verified_at else None,
        }


def representative(members: list[MemberInfo]) -> MemberInfo:
    """Manchete mais parecida com as demais (medoide); empate → a mais antiga."""
    if len(members) <= 2:
        return min(members, key=lambda m: m.at)

    def centrality(m: MemberInfo) -> float:
        return sum(similarity(m.tokens, o.tokens) for o in members if o.id != m.id)

    return max(sorted(members, key=lambda m: m.at), key=centrality)


def extractive_summary(members: list[MemberInfo], now: datetime, max_claims: int = 4) -> ExtractiveSummary:
    indep = independent_members(members)
    rep = representative(indep)
    publishers = {m.publisher for m in indep}

    claims: list[KeyClaim] = []
    used: list[frozenset[str]] = []
    for m in sorted(indep, key=lambda x: (x.id != rep.id, x.at)):
        if any(similarity(m.tokens, t) >= 0.6 for t in used):
            continue
        used.append(m.tokens)
        supporting = [o for o in members if o.id == m.id or similarity(m.tokens, o.tokens) >= 0.5]
        supporting_pubs = {o.publisher for o in independent_members(supporting)}
        claims.append(
            KeyClaim(
                claim=f"{m.publisher} noticiou: “{m.title}”",
                source_reference_ids=[o.id for o in supporting],
                confidence_label="corroborated" if len(supporting_pubs) >= 2 else "single_source",
            )
        )
        if len(claims) >= max_claims:
            break

    unknowns = [
        "Resumo automático montado só com manchetes dos veículos; as matérias completas não foram lidas "
        "e não houve revisão humana."
    ]
    if len(publishers) == 1:
        unknowns.append("Até agora apenas um veículo noticiou o assunto: sem confirmação independente.")

    return ExtractiveSummary(
        summary=f"{rep.title} (manchete de {rep.publisher}).",
        key_claims=claims,
        known_unknowns=unknowns,
        generated_at=now,
    )
