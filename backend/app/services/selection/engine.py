"""Seleção heurística dos melhores trechos (spec §6 Etapas 6–8 e §7). Funções puras.

1. ``segment_sentences``: transforma a transcrição (palavras com tempo) em frases, usando
   pontuação e pausas — a unidade é a ideia falada, não o minuto do vídeo.
2. ``generate_candidates``: junta frases consecutivas respeitando duração mínima/máxima.
3. ``score_candidate``: sinais 0–1 (gancho, contexto, completude, informação, reação, fluidez,
   intenção), pesos por intenção e justificativas em linguagem simples.
4. ``select_clips``: ordena, remove sobreposição/repetição e ajusta os limites às palavras.

O score é um ranking interno relativo ao vídeo, não chance de viralizar.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from app.services.news.text import fold, tokens
from app.services.selection import lexicon as lx

SENTENCE_END = re.compile(r"[.!?…]+[\"'”»)]*$")
_DIGIT = re.compile(r"\d")
_WORD_CLEAN = re.compile(r"[^\w]+")

PAUSE_SENTENCE = 0.8  # pausa que encerra uma frase mesmo sem pontuação
MAX_SENTENCE_WORDS = 45
PAD_START = 0.15
PAD_END = 0.30
MIN_GAP_BETWEEN_CLIPS = 0.0  # só proíbe sobreposição; trechos vizinhos com ideias diferentes valem
MAX_TEXT_SIMILARITY = 0.5


@dataclass(slots=True)
class W:
    start: float
    end: float
    text: str
    probability: float | None


@dataclass(slots=True)
class Sentence:
    index: int
    words: list[W]
    pause_before: float
    pause_after: float = 0.0

    @property
    def start(self) -> float:
        return self.words[0].start

    @property
    def end(self) -> float:
        return self.words[-1].end

    @property
    def text(self) -> str:
        return "".join(w.text for w in self.words).strip()


@dataclass(slots=True)
class Candidate:
    first: int
    last: int
    sentences: list[Sentence]

    @property
    def start(self) -> float:
        return self.sentences[0].start

    @property
    def end(self) -> float:
        return self.sentences[-1].end

    @property
    def duration(self) -> float:
        return self.end - self.start

    @property
    def words(self) -> list[W]:
        return [w for s in self.sentences for w in s.words]

    @property
    def text(self) -> str:
        return " ".join(s.text for s in self.sentences)


@dataclass(slots=True)
class Scored:
    candidate: Candidate
    score: float
    signals: dict[str, float]
    weights: dict[str, float]
    positives: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    duration_fit: float = 1.0
    provider: str = "heuristic"
    title_override: str | None = None
    llm: dict | None = None


@dataclass(slots=True)
class ClipResult:
    start: float
    end: float
    score: float
    signals: dict[str, float]
    weights: dict[str, float]
    positives: list[str]
    warnings: list[str]
    reason: str
    title: str
    text: str
    words: list[dict]
    hook_text: str
    provider: str = "heuristic"
    llm: dict | None = None


# --------------------------------------------------------------------------- frases
def _words_from_segments(segments: list[dict]) -> list[W]:
    words: list[W] = []
    for seg in segments:
        seg_words = seg.get("words") or []
        if seg_words:
            for w in seg_words:
                if str(w.get("word", "")).strip():
                    words.append(W(float(w["start"]), float(w["end"]), str(w["word"]), w.get("probability")))
        elif str(seg.get("text", "")).strip():
            # Sem tempo por palavra: o segmento inteiro vira uma "palavra".
            words.append(W(float(seg["start"]), float(seg["end"]), " " + str(seg["text"]).strip(), None))
    words.sort(key=lambda w: w.start)
    return words


def segment_sentences(segments: list[dict]) -> list[Sentence]:
    words = _words_from_segments(segments)
    sentences: list[Sentence] = []
    current: list[W] = []
    prev_end = 0.0
    for i, w in enumerate(words):
        current.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else None
        gap = (nxt.start - w.end) if nxt else 0.0
        if (
            nxt is None
            or SENTENCE_END.search(w.text.strip())
            or gap >= PAUSE_SENTENCE
            or len(current) >= MAX_SENTENCE_WORDS
        ):
            pause_before = current[0].start - prev_end if sentences else current[0].start
            sentences.append(Sentence(len(sentences), current, max(0.0, pause_before)))
            prev_end = current[-1].end
            current = []
    for a, b in zip(sentences, sentences[1:], strict=False):
        a.pause_after = max(0.0, b.start - a.end)
    if sentences:
        sentences[-1].pause_after = 2.0  # fim do áudio conta como pausa natural
    return sentences


# --------------------------------------------------------------------------- candidatos
def generate_candidates(sentences: list[Sentence], min_s: float, max_s: float) -> list[Candidate]:
    cands: list[Candidate] = []
    n = len(sentences)
    for i in range(n):
        for j in range(i, n):
            dur = sentences[j].end - sentences[i].start
            if dur > max_s:
                break
            if dur >= min_s:
                cands.append(Candidate(i, j, sentences[i : j + 1]))
    return cands


# --------------------------------------------------------------------------- sinais
def _clamp(v: float) -> float:
    return max(0.0, min(1.0, v))


def _has(text_folded: str, phrases: tuple[str, ...]) -> list[str]:
    padded = f" {text_folded} "
    return [p for p in phrases if f" {p.strip()} " in padded or (p.endswith(" ") and f" {p}" in padded)]


def _norm(text: str) -> str:
    return " ".join(_WORD_CLEAN.sub(" ", fold(text)).split())


def _first_word(text: str) -> str:
    n = _norm(text)
    return n.split(" ", 1)[0] if n else ""


def _starts_with(text: str, phrases: tuple[str, ...]) -> str | None:
    n = _norm(text)
    for p in phrases:
        if n == p or n.startswith(p + " "):
            return p
    return None


def _quote(text: str, limit: int = 70) -> str:
    t = text.strip()
    return f"“{t[:limit].rstrip()}…”" if len(t) > limit else f"“{t}”"


def score_candidate(
    cand: Candidate, *, intent: str, ideal_s: float, prev_sentence: Sentence | None = None
) -> Scored:
    first = cand.sentences[0]
    last = cand.sentences[-1]
    words = cand.words
    nwords = max(1, len(words))
    all_norm = _norm(cand.text)
    first_norm = _norm(first.text)
    last_norm = _norm(last.text)
    positives: list[str] = []
    warnings: list[str] = []

    probs = [w.probability for w in words if w.probability is not None]
    confidence = sum(probs) / len(probs) if probs else 0.85

    # Gancho
    is_question = first.text.rstrip().endswith("?")
    hook_hits = _has(" ".join(first_norm.split()[:14]), lx.HOOK_PHRASES)
    first_has_number = bool(_DIGIT.search(first.text)) or bool(_has(first_norm, lx.NUMBER_WORDS))
    short_punchy = len(first.words) <= 14 and first.text.rstrip()[-1:] in ".!"
    weak_start = (
        None if _starts_with(first.text, lx.GOOD_STARTS) else _starts_with(first.text, lx.ANAPHORIC_STARTS)
    )
    hook = _clamp(
        0.25
        + 0.35 * is_question
        + 0.3 * bool(hook_hits)
        + 0.15 * first_has_number
        + 0.1 * short_punchy
        - 0.35 * bool(weak_start)
    )
    if is_question:
        positives.append(f"Abre com uma pergunta: {_quote(first.text)}")
    elif hook_hits:
        positives.append(f"Abertura chamativa: {_quote(first.text)}")

    # Entende-se sem contexto
    pause_ok = first.pause_before >= 0.6 or first.index == 0
    fillers = sum(1 for w in words if _norm(w.text) in lx.FILLERS)
    filler_ratio = fillers / nwords
    standalone = _clamp(
        (0.6 + 0.2 * pause_ok - 0.45 * bool(weak_start) - min(filler_ratio * 5, 1) * 0.3)
        * (0.5 + 0.5 * confidence)
    )
    if weak_start:
        warnings.append(f"Começa com “{weak_start}”: pode depender do que foi dito antes.")
    if filler_ratio > 0.08:
        warnings.append("Muitas palavras de preenchimento (né, tipo, ahn…).")
    if prev_sentence is not None and prev_sentence.text.rstrip().endswith("?") and not is_question:
        warnings.append("A pergunta que motiva este trecho ficou antes do início.")
        standalone = _clamp(standalone - 0.2)

    # Ideia completa
    ends_terminal = bool(SENTENCE_END.search(last.text.strip()))
    ends_question = last.text.rstrip().endswith("?")
    pause_after_ok = last.pause_after >= 0.5
    conclusion = bool(_has(last_norm, lx.CONCLUSION_MARKERS))
    qa = any(s.text.rstrip().endswith("?") for s in cand.sentences[:-1]) and not ends_question
    # Assunto novo começando no meio do trecho = dois assuntos juntos.
    mixed = next((st for st in cand.sentences[1:] if _starts_with(st.text, lx.SECTION_OPENERS)), None)
    # Despedida/chamada do canal nas últimas frases.
    outro = next((st for st in cand.sentences[-2:] if _has(_norm(st.text), lx.OUTRO_MARKERS)), None)
    trailing = bool(_has(last_norm, lx.TRAILING_FILLERS)) and len(tokens(last.text)) <= 4
    completeness = _clamp(
        0.3
        + 0.3 * ends_terminal
        + 0.2 * pause_after_ok
        + 0.15 * conclusion
        + 0.2 * qa
        - 0.3 * ends_question
        - 0.35 * bool(mixed)
        - 0.4 * bool(outro)
        - 0.25 * bool(trailing)
    )
    if trailing:
        warnings.append("Termina com enrolação (“deixa eu ver”, “sei lá”…).")
    if mixed:
        warnings.append(f"Junta dois assuntos: {_quote(mixed.text, 50)} começa um tema novo.")
    if outro:
        warnings.append("Inclui despedida ou chamada do canal no final.")
    if qa:
        positives.append("Tem pergunta e resposta dentro do próprio trecho.")
    elif ends_terminal and pause_after_ok:
        positives.append("Termina em frase completa, com pausa natural.")
    if ends_question:
        warnings.append("Termina numa pergunta sem resposta no trecho.")
    if not ends_terminal and not pause_after_ok:
        warnings.append("O fim pode cortar a frase no meio.")

    # Informação concreta
    digits = len(_DIGIT.findall(cand.text))
    numbers = min(3, digits) + len(_has(all_norm, lx.NUMBER_WORDS))
    value_hits = _has(all_norm, lx.VALUE_MARKERS)
    content_ratio = len(tokens(cand.text)) / nwords
    specificity = _clamp(
        0.15 + min(numbers, 3) * 0.12 + min(len(value_hits), 3) * 0.12 + (content_ratio - 0.35) * 0.8
    )
    if numbers:
        positives.append("Traz números ou dados concretos.")
    if value_hits:
        positives.append(f"Tem conteúdo prático ({', '.join(sorted(set(value_hits))[:3])}).")

    # Reação / novidade
    contrast = _has(all_norm, lx.CONTRAST_MARKERS)
    exclamations = cand.text.count("!")
    laughs = _has(all_norm, lx.LAUGHTER)
    reaction = _clamp(0.1 + 0.25 * min(len(contrast), 2) + 0.08 * min(exclamations, 3) + 0.3 * bool(laughs))
    if contrast:
        positives.append("Traz contraste ou surpresa (“na verdade”, “só que”…).")
    if laughs:
        positives.append("Tem reação/risada registrada na fala.")

    # Fluidez (densidade de fala, silêncio interno, confiança da transcrição)
    speech = sum(w.end - w.start for w in words) or 0.001
    wps = nwords / max(cand.duration, 0.001)
    wps_score = 1.0 if 1.8 <= wps <= 3.8 else _clamp(1 - min(abs(wps - 1.8), abs(wps - 3.8)) / 2)
    gaps = [b.start - a.end for a, b in zip(words, words[1:], strict=False) if b.start - a.end > 0.5]
    silence_ratio = sum(gaps) / max(cand.duration, 0.001)
    fluency = _clamp(0.4 * wps_score + 0.3 * (1 - min(silence_ratio * 2, 1)) + 0.3 * confidence)
    if silence_ratio > 0.25:
        warnings.append("Tem silêncios longos no meio.")
    if confidence < 0.6:
        warnings.append("Transcrição com baixa confiança neste trecho (áudio difícil?).")
    del speech

    signals = {
        "hook": round(hook, 3),
        "standalone": round(standalone, 3),
        "completeness": round(completeness, 3),
        "specificity": round(specificity, 3),
        "reaction": round(reaction, 3),
        "fluency": round(fluency, 3),
    }
    if intent in lx.INTENT_MARKERS:
        hits = _has(all_norm, lx.INTENT_MARKERS[intent])
        signals["intent_match"] = round(_clamp(0.2 + 0.25 * min(len(hits), 3)), 3)
        if hits:
            positives.append(f"Combina com “{lx.INTENT_LABELS[intent]}”.")

    raw = lx.INTENT_WEIGHTS.get(intent, lx.INTENT_WEIGHTS["balanced"])
    used = {k: v for k, v in raw.items() if k in signals and v > 0}
    total_w = sum(used.values())
    weights = {k: round(v / total_w, 4) for k, v in used.items()}
    base = sum(signals[k] * weights[k] for k in weights)
    fit = math.exp(-(((cand.duration - ideal_s) / max(ideal_s * 0.6, 1)) ** 2))
    score = round(100 * base * (0.85 + 0.15 * fit), 1)
    return Scored(cand, score, signals, weights, positives, warnings, round(fit, 3))


# --------------------------------------------------------------------------- seleção
def _overlaps(a: Candidate, b: Candidate) -> bool:
    return a.start < b.end + MIN_GAP_BETWEEN_CLIPS and b.start < a.end + MIN_GAP_BETWEEN_CLIPS


def _similar(a: Candidate, b: Candidate) -> bool:
    ta, tb = tokens(a.text), tokens(b.text)
    if not ta or not tb:
        return False
    return len(ta & tb) / len(ta | tb) > MAX_TEXT_SIMILARITY


def _title(cand: Candidate) -> str:
    """Título derivado da própria fala (não inventa afirmações)."""
    question = next(
        (
            s.text
            for s in cand.sentences
            if s.text.rstrip().endswith("?") and len(s.text) <= 90 and len(s.words) >= 4
        ),
        None,
    )
    base = question or cand.sentences[0].text
    base = base.strip().strip("\"'“”")
    if len(base) > 80:
        cut = base[:80].rsplit(" ", 1)[0]
        base = cut.rstrip(",;:") + "…"
    elif not question:
        base = base.rstrip(".!…")
    return base[:1].upper() + base[1:]


def _boundaries(cand: Candidate, all_words: list[W], media_end: float | None) -> tuple[float, float]:
    first, last = cand.words[0], cand.words[-1]
    idx_first = next((i for i, w in enumerate(all_words) if w is first), None)
    idx_last = next((i for i, w in enumerate(all_words) if w is last), None)
    prev_end = all_words[idx_first - 1].end if idx_first else 0.0
    next_start = (
        all_words[idx_last + 1].start if idx_last is not None and idx_last + 1 < len(all_words) else None
    )
    # Margem antes da fala, sem invadir a palavra anterior nem a primeira palavra do corte
    # (palavras coladas: a anterior termina exatamente quando a primeira começa).
    floor = min(prev_end + 0.05, first.start) if idx_first else 0.0
    start = max(first.start - PAD_START, floor, 0.0)
    end = last.end + PAD_END
    if next_start is not None:
        end = min(end, max(last.end, next_start - 0.05))
    if media_end is not None:
        end = min(end, media_end)
    return round(start, 3), round(end, 3)


def diverse_top(scored: list[Scored], limit: int) -> list[Scored]:
    """Melhores candidatos sem sobreposição (para mandar ao LLM sem desperdiçar cota)."""
    out: list[Scored] = []
    for s in scored:
        if len(out) >= limit:
            break
        if any(_overlaps(s.candidate, p.candidate) for p in out):
            continue
        out.append(s)
    return out


def select_clips(
    segments: list[dict],
    *,
    intent: str = "balanced",
    clip_count: int = 5,
    min_seconds: float = 20,
    ideal_seconds: float = 40,
    max_seconds: float = 60,
    media_duration: float | None = None,
    rescorer=None,  # noqa: ANN001 - opcional: (list[Scored]) -> list[Scored] (ex.: LLM)
) -> tuple[list[ClipResult], list[str]]:
    """Devolve (cortes em ordem de score, observações gerais)."""
    notes: list[str] = []
    sentences = segment_sentences(segments)
    if not sentences:
        return [], ["Não há fala transcrita para escolher trechos."]
    cands = generate_candidates(sentences, min_seconds, max_seconds)
    if not cands:
        total = sentences[-1].end - sentences[0].start
        if total >= 5:
            cands = [Candidate(0, len(sentences) - 1, sentences)]
            notes.append(
                f"A fala dura só {total:.0f}s, menos que a duração mínima ({min_seconds:.0f}s): "
                "sugerimos o trecho inteiro."
            )
        else:
            return [], ["A fala é curta demais para gerar cortes."]

    scored = [
        score_candidate(
            c,
            intent=intent,
            ideal_s=ideal_seconds,
            prev_sentence=sentences[c.first - 1] if c.first > 0 else None,
        )
        for c in cands
    ]
    scored.sort(key=lambda s: s.score, reverse=True)
    if rescorer is not None:
        scored, extra = rescorer(scored)
        notes.extend(extra)

    picked: list[Scored] = []
    for s in scored:
        if len(picked) >= clip_count:
            break
        if any(_overlaps(s.candidate, p.candidate) or _similar(s.candidate, p.candidate) for p in picked):
            continue
        picked.append(s)
    if len(picked) < clip_count:
        notes.append(
            f"Foram encontrados {len(picked)} trecho(s) sem sobreposição dentro das durações escolhidas "
            f"(pedido: {clip_count})."
        )

    all_words = [w for s in sentences for w in s.words]
    results: list[ClipResult] = []
    for s in picked:
        start, end = _boundaries(s.candidate, all_words, media_duration)
        if end - start < 1.0:
            continue  # transcrição além do fim do vídeo (dados inconsistentes): descarta
        rel_words = [
            {
                "start": round(w.start - start, 3),
                "end": round(w.end - start, 3),
                "word": w.text,
                "probability": w.probability,
            }
            for w in s.candidate.words
        ]
        reason_parts = s.positives[:2] or ["Melhor equilíbrio entre duração e clareza neste vídeo."]
        results.append(
            ClipResult(
                start=start,
                end=end,
                score=s.score,
                signals=s.signals,
                weights=s.weights,
                positives=s.positives,
                warnings=s.warnings,
                reason=" ".join(reason_parts),
                title=s.title_override or _title(s.candidate),
                text=s.candidate.text,
                words=rel_words,
                hook_text=s.candidate.sentences[0].text,
                provider=s.provider,
                llm=s.llm,
            )
        )
    return results, notes
