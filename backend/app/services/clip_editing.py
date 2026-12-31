"""Motor de Cortes — Fase 5: revisão e edição de cortes (spec §5.5 e §8.4).

* Ajuste de início/fim: os limites sempre "encaixam" nas palavras da transcrição (nunca cortam
  palavra no meio) e respeitam a duração do vídeo.
* Legenda editável em blocos. A versão editada vira a fonte do SRT/ASS/MP4 e é preservada ao
  mexer nos limites (só as palavras novas que entram no corte vêm da transcrição).
* Corte manual, exclusão de corte e avaliação de qualidade (§17.4).
* Qualquer edição em um corte já gerado o marca como ``outdated`` (vídeo antigo continua
  disponível até gerar de novo).
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.media.subtitles import chunk_words, clean_words
from app.models.clips import Clip
from app.models.projects import JOB_ACTIVE, Project
from app.services.clips import get_clip
from app.services.projects import get_project

MIN_CLIP_SECONDS = 3.0
MAX_CLIP_SECONDS = 180.0
PAD_START = 0.10
PAD_END = 0.25
REVIEW_FIELDS = ("useful", "standalone", "complete", "caption_quality", "framing_quality")


def _transcript_words(project: Project) -> list[dict]:
    if not project.transcripts:
        raise AppError("no_transcript", "Este projeto não tem transcrição.", 409)
    words: list[dict] = []
    for seg in project.transcripts[-1].segments_json:
        for w in seg.get("words") or []:
            if str(w.get("word", "")).strip():
                words.append(
                    {
                        "start": float(w["start"]),
                        "end": float(w["end"]),
                        "word": w["word"],
                        "probability": w.get("probability"),
                    }
                )
    words.sort(key=lambda w: w["start"])
    return words


def _media_duration(project: Project) -> float | None:
    original = next((a for a in project.assets if a.asset_type == "original"), None)
    return original.duration_seconds if original else None


def snap_bounds(
    start: float, end: float, words: list[dict], media_duration: float | None
) -> tuple[float, float]:
    """Move os limites para fora das palavras que eles cortariam e adiciona uma pequena margem."""
    if end <= start:
        raise AppError("invalid_range", "O fim precisa ser depois do início.", 422)
    s, e = start, end
    for w in words:
        if w["start"] < s < w["end"]:
            s = w["start"]  # início caía no meio da palavra: inclui a palavra inteira
        if w["start"] < e < w["end"]:
            e = w["end"]
    inside = [w for w in words if w["end"] > s and w["start"] < e]
    if inside:
        first, last = inside[0], inside[-1]
        prev_end = max((w["end"] for w in words if w["end"] <= first["start"]), default=0.0)
        next_start = min((w["start"] for w in words if w["start"] >= last["end"]), default=None)
        if s >= first["start"] - 0.01:
            floor = min(prev_end + 0.02, first["start"]) if prev_end else 0.0
            s = max(first["start"] - PAD_START, floor)
        if e <= last["end"] + 0.01:
            e = last["end"] + PAD_END
            if next_start is not None:
                e = min(e, max(last["end"], next_start - 0.02))
    s = max(0.0, s)
    if media_duration:
        e = min(e, media_duration)
    if e - s < MIN_CLIP_SECONDS:
        raise AppError("too_short", f"O corte precisa ter pelo menos {MIN_CLIP_SECONDS:.0f} segundos.", 422)
    if e - s > MAX_CLIP_SECONDS:
        raise AppError("too_long", f"O corte pode ter no máximo {MAX_CLIP_SECONDS:.0f} segundos.", 422)
    return round(s, 3), round(e, 3)


def _absolute(clip: Clip) -> list[dict]:
    return [
        {**w, "start": w["start"] + clip.start_seconds, "end": w["end"] + clip.start_seconds}
        for w in clip.words_json
    ]


def _relative(words: list[dict], start: float, end: float) -> list[dict]:
    return [
        {
            "start": round(w["start"] - start, 3),
            "end": round(w["end"] - start, 3),
            "word": w["word"],
            "probability": w.get("probability"),
        }
        for w in words
        if w["end"] > start and w["start"] < end
    ]


def _text(words: list[dict]) -> str:
    return "".join(w["word"] if w["word"][:1].isspace() else f" {w['word']}" for w in words).strip()


def _mark_outdated(clip: Clip) -> None:
    if clip.render_status in ("rendered", "outdated"):
        clip.render_status = "outdated"
    elif clip.render_status == "failed":
        clip.render_status = "pending"


def _ensure_idle(project: Project) -> None:
    if any(j.status in JOB_ACTIVE for j in project.jobs):
        raise AppError("job_active", "Aguarde o processamento atual terminar para editar.", 409)


def update_clip(
    db: Session, clip_id: str, *, start: float | None, end: float | None, title: str | None
) -> Clip:
    clip = get_clip(db, clip_id)
    project = get_project(db, clip.project_id)
    _ensure_idle(project)
    if title is not None:
        title = title.strip()
        if not title:
            raise AppError("invalid_title", "O título não pode ficar vazio.", 422)
        clip.suggested_title = title[:200]
    if start is not None or end is not None:
        transcript = _transcript_words(project)
        new_start, new_end = snap_bounds(
            clip.start_seconds if start is None else start,
            clip.end_seconds if end is None else end,
            transcript,
            _media_duration(project),
        )
        if clip.captions_edited:
            # Preserva as correções; só as palavras que entram no corte vêm da transcrição.
            edited = [w for w in _absolute(clip) if w["end"] > new_start and w["start"] < new_end]
            old_s, old_e = clip.start_seconds, clip.end_seconds
            extra = [
                w
                for w in transcript
                if (w["end"] <= old_s or w["start"] >= old_e)
                and w["end"] > new_start
                and w["start"] < new_end
            ]
            merged = sorted(edited + extra, key=lambda w: w["start"])
        else:
            merged = transcript
        clip.words_json = _relative(merged, new_start, new_end)
        clip.start_seconds, clip.end_seconds = new_start, new_end
        clip.duration_seconds = round(new_end - new_start, 3)
        clip.transcript_text = _text([w for w in merged if w["end"] > new_start and w["start"] < new_end])
        _mark_outdated(clip)
    elif title is not None:
        pass  # título não muda o vídeo gerado
    db.commit()
    return clip


# --------------------------------------------------------------------------- legenda
def caption_blocks(db: Session, clip_id: str) -> dict:
    clip = get_clip(db, clip_id)
    cw = clean_words(clip.words_json, clip.duration_seconds)
    blocks = chunk_words(cw, max_words=8, max_chars=42)
    return {
        "clip_id": clip.id,
        "captions_edited": clip.captions_edited,
        "blocks": [{"start": b.start, "end": b.end, "text": b.text} for b in blocks],
    }


def save_caption_blocks(db: Session, clip_id: str, blocks: list[dict]) -> Clip:
    """Substitui as palavras do corte pelos blocos editados.

    Dentro de cada bloco, o tempo é distribuído entre as palavras proporcionalmente ao tamanho,
    o que mantém a sincronia mesmo quando o número de palavras muda.
    """
    clip = get_clip(db, clip_id)
    _ensure_idle(get_project(db, clip.project_id))
    words: list[dict] = []
    last_end = 0.0
    for b in sorted(blocks, key=lambda x: x["start"]):
        start, end = float(b["start"]), float(b["end"])
        if not (0 <= start < end <= clip.duration_seconds + 0.5):
            raise AppError("invalid_block", "Bloco de legenda com tempo fora do corte.", 422)
        if start < last_end - 0.05:
            raise AppError("invalid_block", "Blocos de legenda sobrepostos.", 422)
        tokens = [t for t in str(b.get("text", "")).replace("\n", " ").split(" ") if t]
        if not tokens:
            continue  # bloco apagado = trecho sem legenda
        if len(" ".join(tokens)) > 200:
            raise AppError("invalid_block", "Bloco de legenda longo demais.", 422)
        weights = [max(len(t), 2) for t in tokens]
        total = sum(weights)
        cursor = start
        for tok, wgt in zip(tokens, weights, strict=True):
            dur = (end - start) * wgt / total
            words.append(
                {
                    "start": round(cursor, 3),
                    "end": round(cursor + dur, 3),
                    "word": f" {tok}",
                    "probability": None,
                }
            )
            cursor += dur
        last_end = end
    if not words:
        raise AppError(
            "empty_captions", "A legenda ficou vazia. Para não ter legenda, use o estilo 'Sem legenda'.", 422
        )
    clip.words_json = words
    clip.transcript_text = _text(words)
    clip.captions_edited = True
    _mark_outdated(clip)
    db.commit()
    return clip


def reset_captions(db: Session, clip_id: str) -> Clip:
    """Descarta as correções e volta à transcrição original."""
    clip = get_clip(db, clip_id)
    project = get_project(db, clip.project_id)
    _ensure_idle(project)
    transcript = _transcript_words(project)
    clip.words_json = _relative(transcript, clip.start_seconds, clip.end_seconds)
    clip.transcript_text = _text(
        [w for w in transcript if w["end"] > clip.start_seconds and w["start"] < clip.end_seconds]
    )
    clip.captions_edited = False
    _mark_outdated(clip)
    db.commit()
    return clip


# ------------------------------------------------------------- corte manual, exclusão, avaliação
def create_manual_clip(db: Session, project_id: str, start: float, end: float, title: str | None) -> Clip:
    project = get_project(db, project_id)
    _ensure_idle(project)
    transcript = _transcript_words(project)
    s, e = snap_bounds(start, end, transcript, _media_duration(project))
    words = [w for w in transcript if w["end"] > s and w["start"] < e]
    if not words:
        raise AppError("no_speech", "Não há fala transcrita nesse intervalo.", 422)
    text = _text(words)
    clip = Clip(
        project_id=project.id,
        transcript_id=project.transcripts[-1].id,
        rank=max((c.rank for c in project.clips), default=0) + 1,
        start_seconds=s,
        end_seconds=e,
        duration_seconds=round(e - s, 3),
        score=0.0,
        score_breakdown_json={
            "signals": {},
            "weights": {},
            "positives": ["Corte criado manualmente."],
            "warnings": [],
        },
        selection_reason="Corte criado manualmente.",
        suggested_title=(title or text[:80]).strip()[:200],
        transcript_text=text,
        words_json=_relative(words, s, e),
        intent=project.settings_json.get("intent", "balanced"),
        provider="manual",
        origin="manual",
    )
    project.clips.append(clip)
    if project.status == "transcribed":
        project.status = "clips_ready"
    db.commit()
    return clip


def delete_clip(db: Session, clip_id: str) -> None:
    from app.services import rendering  # noqa: PLC0415

    clip = get_clip(db, clip_id)
    project = get_project(db, clip.project_id)
    _ensure_idle(project)
    from app.services.publishing.service import forget  # noqa: PLC0415

    forget(db, clip_id=clip.id)  # antes dos arquivos: pode recusar (vídeo saindo pelo Buffer)
    rendering.remove_single_clip_files(db, project, clip)
    db.delete(clip)
    db.flush()
    remaining = sorted((c for c in project.clips if c.id != clip.id), key=lambda c: c.rank)
    for i, c in enumerate(remaining, start=1):
        c.rank = i
    if not remaining and project.status == "clips_ready":
        project.status = "transcribed"
    db.commit()


def save_review(db: Session, clip_id: str, review: dict) -> Clip:
    clip = get_clip(db, clip_id)
    data = {k: review.get(k) for k in REVIEW_FIELDS}
    data["note"] = (review.get("note") or "").strip()[:500] or None
    clip.review_json = data
    db.commit()
    return clip


def quality_summary(db: Session) -> dict:
    """Agrega as avaliações (spec §17.4) para calibrar os pesos da seleção."""
    clips = db.query(Clip).filter(Clip.review_json.is_not(None)).all()
    counts = {k: {"yes": 0, "no": 0} for k in REVIEW_FIELDS}
    by_intent: dict[str, dict] = {}
    for c in clips:
        for k in REVIEW_FIELDS:
            v = (c.review_json or {}).get(k)
            if v is True:
                counts[k]["yes"] += 1
            elif v is False:
                counts[k]["no"] += 1
        bucket = by_intent.setdefault(c.intent, {"reviewed": 0, "useful": 0})
        bucket["reviewed"] += 1
        bucket["useful"] += 1 if (c.review_json or {}).get("useful") else 0
    return {"reviewed_clips": len(clips), "fields": counts, "by_intent": by_intent}
