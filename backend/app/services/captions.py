"""Exportação de transcrição/legenda: SRT, WebVTT e texto puro (reutilizado na Fase 4)."""

from __future__ import annotations


def _ts(seconds: float, sep: str) -> str:
    ms_total = max(0, round(seconds * 1000))
    h, rem = divmod(ms_total, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def to_srt(segments: list[dict]) -> str:
    blocks = []
    n = 0
    for seg in segments:
        text = (seg.get("text") or "").strip()
        if not text:
            continue
        n += 1
        blocks.append(f"{n}\n{_ts(seg['start'], ',')} --> {_ts(seg['end'], ',')}\n{text}\n")
    return "\n".join(blocks)


def to_vtt(segments: list[dict]) -> str:
    lines = ["WEBVTT", ""]
    for seg in segments:
        text = (seg.get("text") or "").strip()
        if not text:
            continue
        lines.append(f"{_ts(seg['start'], '.')} --> {_ts(seg['end'], '.')}")
        lines.append(text)
        lines.append("")
    return "\n".join(lines)


def to_txt(segments: list[dict]) -> str:
    return (
        "\n".join((seg.get("text") or "").strip() for seg in segments if (seg.get("text") or "").strip())
        + "\n"
    )
