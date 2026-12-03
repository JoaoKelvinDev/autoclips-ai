"""Contrato dos provedores de transcrição. O domínio não depende do faster-whisper."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol


@dataclass(slots=True)
class Word:
    start: float
    end: float
    word: str
    probability: float | None = None


@dataclass(slots=True)
class Segment:
    id: int
    start: float
    end: float
    text: str
    words: list[Word] = field(default_factory=list)
    avg_logprob: float | None = None
    no_speech_prob: float | None = None


@dataclass(slots=True)
class TranscriptResult:
    language: str
    language_probability: float | None
    segments: list[Segment]
    duration_seconds: float | None
    model_name: str
    params: dict = field(default_factory=dict)


class TranscriptionCancelled(Exception):
    pass


class TranscriptionError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class TranscriptionProvider(Protocol):
    name: str

    def transcribe(
        self,
        audio_path: Path,
        *,
        language: str | None,
        on_progress: Callable[[float], None],
        is_cancelled: Callable[[], bool],
    ) -> TranscriptResult: ...
