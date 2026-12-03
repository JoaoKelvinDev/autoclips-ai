"""Transcrição local com faster-whisper (CPU por padrão; GPU NVIDIA quando disponível).

* O modelo é baixado uma única vez do Hugging Face para ``storage/models`` e depois roda offline.
* ``device=auto``: tenta CUDA; se faltarem as bibliotecas da GPU, cai para CPU int8.
* Timestamps por palavra, VAD (pula trechos sem fala) e ``condition_on_previous_text=False``
  (evita repetições em áudios longos), conforme a spec §6 Etapa 4.
* O progresso é real: segundos de áudio já transcritos ÷ duração total.
"""

from __future__ import annotations

import gc
import logging
import threading
import time
from collections.abc import Callable
from pathlib import Path

from app.core.config import get_settings
from app.providers.transcription.base import (
    Segment,
    TranscriptionCancelled,
    TranscriptionError,
    TranscriptResult,
    Word,
)

logger = logging.getLogger(__name__)

_lock = threading.Lock()
_cached: tuple[tuple[str, str, str], object] | None = None
# Marcado quando a GPU falha em uso real (ex.: cuBLAS/cuDNN ausentes): passa a usar só CPU.
_cuda_broken = False


def _models_dir() -> Path:
    path = get_settings().storage_path / "models" / "whisper"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _load(model_name: str, device: str, compute_type: str, threads: int):  # noqa: ANN202
    from faster_whisper import WhisperModel  # noqa: PLC0415 - import pesado só quando usado

    return WhisperModel(
        model_name,
        device=device,
        compute_type=compute_type,
        cpu_threads=threads,
        download_root=str(_models_dir()),
    )


def get_model() -> tuple[object, str, str]:
    """Carrega (ou reaproveita) o modelo. Devolve (modelo, device, compute_type)."""
    global _cached
    s = get_settings()
    with _lock:
        candidates: list[tuple[str, str]] = []
        if s.whisper_device in ("auto", "cuda") and not _cuda_broken:
            candidates.append(
                ("cuda", "float16" if s.whisper_compute_type == "int8" else s.whisper_compute_type)
            )
        if s.whisper_device in ("auto", "cpu"):
            candidates.append(("cpu", s.whisper_compute_type))
        last_error: Exception | None = None
        for device, compute in candidates:
            key = (s.whisper_model, device, compute)
            if _cached and _cached[0] == key:
                return _cached[1], device, compute
            try:
                if device == "cuda":
                    import ctranslate2  # noqa: PLC0415

                    if ctranslate2.get_cuda_device_count() == 0:
                        continue
                model = _load(s.whisper_model, device, compute, s.whisper_cpu_threads)
                _cached = (key, model)
                return model, device, compute
            except Exception as exc:  # GPU sem CUDA/cuDNN, modelo inválido, sem internet no 1º uso...
                logger.warning("Falha ao carregar Whisper em %s/%s: %s", device, compute, type(exc).__name__)
                last_error = exc
        raise TranscriptionError(
            "model_load_failed",
            "Não foi possível carregar o modelo de transcrição. Na primeira vez é preciso internet para "
            f"baixar o modelo '{s.whisper_model}'.",
        ) from last_error


def load_wav_16k_mono(path: Path):  # noqa: ANN201
    """Lê o WAV PCM 16-bit mono 16 kHz gerado pelo FFmpeg como float32 em [-1, 1].

    Evita a decodificação via PyAV dentro do faster-whisper (incompatível com versões novas do av).
    """
    import wave  # noqa: PLC0415

    import numpy as np  # noqa: PLC0415

    with wave.open(str(path), "rb") as wav:
        if wav.getnchannels() != 1 or wav.getsampwidth() != 2 or wav.getframerate() != 16000:
            raise TranscriptionError("invalid_audio", "Formato de áudio inesperado para a transcrição.")
        frames = wav.readframes(wav.getnframes())
    return np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768.0


def unload_model() -> None:
    global _cached
    with _lock:
        _cached = None
    gc.collect()


class FasterWhisperProvider:
    name = "faster_whisper"

    def transcribe(
        self,
        audio_path: Path,
        *,
        language: str | None,
        on_progress: Callable[[float], None],
        is_cancelled: Callable[[], bool],
    ) -> TranscriptResult:
        global _cuda_broken
        started = time.monotonic()
        model, device, compute = get_model()
        try:
            return self._run(model, device, compute, audio_path, language, on_progress, is_cancelled, started)
        except TranscriptionError:
            if device != "cuda":
                raise
            # GPU detectada mas inutilizável (bibliotecas CUDA ausentes): refaz tudo na CPU.
            logger.warning("Transcrição na GPU falhou; repetindo na CPU")
            _cuda_broken = True
            unload_model()
            model, device, compute = get_model()
            return self._run(model, device, compute, audio_path, language, on_progress, is_cancelled, started)

    def _run(
        self,
        model: object,
        device: str,
        compute: str,
        audio_path: Path,
        language: str | None,
        on_progress: Callable[[float], None],
        is_cancelled: Callable[[], bool],
        started: float,
    ) -> TranscriptResult:
        params = {
            "language": language,
            "word_timestamps": True,
            "vad_filter": True,
            "condition_on_previous_text": False,
            "beam_size": 5,
        }
        try:
            audio = load_wav_16k_mono(audio_path)
            segments_iter, info = model.transcribe(audio, **params)  # type: ignore[attr-defined]
            total = float(info.duration or 0) or None
            segments: list[Segment] = []
            for idx, seg in enumerate(segments_iter):
                if is_cancelled():
                    raise TranscriptionCancelled
                words = [
                    Word(
                        start=round(float(w.start), 3),
                        end=round(float(w.end), 3),
                        word=w.word,
                        probability=round(float(w.probability), 4) if w.probability is not None else None,
                    )
                    for w in (seg.words or [])
                ]
                segments.append(
                    Segment(
                        id=idx,
                        start=round(float(seg.start), 3),
                        end=round(float(seg.end), 3),
                        text=seg.text.strip(),
                        words=words,
                        avg_logprob=round(float(seg.avg_logprob), 4) if seg.avg_logprob is not None else None,
                        no_speech_prob=round(float(seg.no_speech_prob), 4)
                        if seg.no_speech_prob is not None
                        else None,
                    )
                )
                if total:
                    on_progress(min(99.0, round(seg.end * 100 / total, 1)))
        except (TranscriptionCancelled, TranscriptionError):
            raise
        except Exception as exc:
            if device == "cuda":
                logger.warning("Transcrição na GPU indisponível (%s)", str(exc)[:200])
            else:
                logger.exception("Falha na transcrição (%s)", device)
            raise TranscriptionError(
                "transcription_failed", "A transcrição falhou durante o processamento."
            ) from exc

        return TranscriptResult(
            language=info.language,
            language_probability=round(float(info.language_probability), 4)
            if info.language_probability is not None
            else None,
            segments=segments,
            duration_seconds=float(info.duration) if info.duration else None,
            model_name=get_settings().whisper_model,
            params={
                **params,
                "device": device,
                "compute_type": compute,
                "processing_seconds": round(time.monotonic() - started, 1),
            },
        )
