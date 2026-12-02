"""Som do Studio gerado pelo próprio app (sem arquivos de terceiros, sem risco de direitos autorais).

* Efeitos curtos: ``pop`` (entrada de elemento) e ``whoosh`` (transição deslizando).
* Trilhas de fundo sintetizadas: ``calm`` (pads suaves), ``upbeat`` (arpejo + batida leve) e
  ``tense`` (tom menor com pulsos). Progressões simples, em loop, com fade no início e no fim.

Tudo com numpy, em 44,1 kHz mono 16 bits. O FFmpeg mistura com a narração e abaixa a trilha
enquanto alguém fala (sidechain), ver ``app.services.studio.render``.
"""

from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

RATE = 44_100

MUSIC_PRESETS = {
    "calm": "Calma (pads suaves)",
    "upbeat": "Animada (arpejo e batida)",
    "tense": "Tensa (suspense)",
}


def _t(seconds: float) -> np.ndarray:
    return np.arange(int(seconds * RATE)) / RATE


def _env(n: int, attack: float, release: float) -> np.ndarray:
    a = max(1, int(attack * RATE))
    r = max(1, int(release * RATE))
    env = np.ones(n)
    env[:a] = np.linspace(0, 1, min(a, n))[: min(a, n)]
    if r < n:
        env[-r:] *= np.linspace(1, 0, r)
    return env


def _midi(note: float) -> float:
    return 440.0 * 2 ** ((note - 69) / 12)


# --- efeitos -----------------------------------------------------------------------------------------


def sfx_pop() -> np.ndarray:
    t = _t(0.14)
    freq = 380 + 900 * (t / t[-1])  # sobe rápido: “pop”
    phase = 2 * np.pi * np.cumsum(freq) / RATE
    return (np.sin(phase) * np.exp(-t * 32) * 0.55).astype(np.float32)


def sfx_whoosh() -> np.ndarray:
    rng = np.random.default_rng(7)
    n = int(0.38 * RATE)
    noise = rng.standard_normal(n)
    # ruído filtrado com corte que sobe e desce: sensação de passagem
    t = np.linspace(0, 1, n)
    out = np.empty(n)
    acc = 0.0
    for i in range(n):
        cutoff = 300 + 2600 * np.sin(np.pi * t[i])
        alpha = 1 - np.exp(-2 * np.pi * cutoff / RATE)
        acc += alpha * (noise[i] - acc)
        out[i] = acc
    out *= np.sin(np.pi * t) ** 2
    return (out / (np.abs(out).max() or 1) * 0.35).astype(np.float32)


SFX = {"pop": sfx_pop, "whoosh": sfx_whoosh}


def sfx_track(events: list[tuple[float, str]], duration: float) -> np.ndarray:
    """Faixa do tamanho do vídeo com os efeitos em ``(segundo, nome)``."""
    track = np.zeros(int(duration * RATE) + 1, dtype=np.float32)
    cache = {k: fn() for k, fn in SFX.items()}
    for at, name in events:
        clip = cache.get(name)
        if clip is None:
            continue
        start = int(max(0.0, at) * RATE)
        end = min(len(track), start + len(clip))
        if end > start:
            track[start:end] += clip[: end - start]
    return np.clip(track, -1, 1)


# --- trilhas -------------------------------------------------------------------------------------------

# Progressões (graus em semitons a partir da tônica) e andamento.
_PRESETS = {
    "calm": {
        "root": 57,
        "bpm": 76,
        "chords": [(0, 4, 7), (-3, 0, 4), (-7, -3, 0), (-5, -1, 2)],
    },  # A: I vi IV V
    "upbeat": {
        "root": 60,
        "bpm": 112,
        "chords": [(0, 4, 7), (7, 11, 14), (9, 12, 16), (5, 9, 12)],
    },  # C: I V vi IV
    "tense": {
        "root": 50,
        "bpm": 92,
        "chords": [(0, 3, 7), (0, 3, 7), (-4, 0, 3), (-2, 2, 5)],
    },  # Dm: i i VI VII
}


def _pad(freqs: list[float], seconds: float) -> np.ndarray:
    t = _t(seconds)
    sig = np.zeros_like(t)
    for f in freqs:
        for detune in (-0.25, 0.25):  # leve desafinação = som mais “cheio”
            sig += np.sin(2 * np.pi * (f + detune) * t) + 0.25 * np.sin(2 * np.pi * 2 * (f + detune) * t)
    return sig * _env(len(t), 0.4, 0.5) / (len(freqs) * 2)


def _pluck(freq: float, seconds: float) -> np.ndarray:
    t = _t(seconds)
    return (np.sin(2 * np.pi * freq * t) + 0.4 * np.sin(2 * np.pi * 2 * freq * t)) * np.exp(-t * 9)


def _kick(seconds: float = 0.25) -> np.ndarray:
    t = _t(seconds)
    freq = 45 + 90 * np.exp(-t * 30)
    return np.sin(2 * np.pi * np.cumsum(freq) / RATE) * np.exp(-t * 14)


def _hat(seconds: float = 0.06) -> np.ndarray:
    rng = np.random.default_rng(3)
    n = int(seconds * RATE)
    noise = rng.standard_normal(n)
    noise = np.diff(noise, prepend=0)  # passa-altas simples
    return noise * np.exp(-np.arange(n) / RATE * 70) * 0.2


def _add(track: np.ndarray, clip: np.ndarray, at: float, gain: float = 1.0) -> None:
    start = int(at * RATE)
    end = min(len(track), start + len(clip))
    if end > start:
        track[start:end] += clip[: end - start] * gain


def music_loop(preset: str) -> np.ndarray:
    """Um ciclo da progressão (4 acordes x 2 compassos)."""
    cfg = _PRESETS[preset]
    beat = 60 / cfg["bpm"]
    bar = beat * 4
    chord_len = bar * 2
    total = chord_len * len(cfg["chords"])
    track = np.zeros(int(total * RATE) + RATE, dtype=np.float64)
    for ci, chord in enumerate(cfg["chords"]):
        t0 = ci * chord_len
        notes = [_midi(cfg["root"] + iv) for iv in chord]
        _add(track, _pad(notes, chord_len + 0.4), t0, 0.5 if preset != "tense" else 0.6)
        _add(track, _pad([notes[0] / 2], chord_len + 0.4), t0, 0.35)  # baixo
        beats = int(chord_len / beat)
        for b in range(beats):
            tb = t0 + b * beat
            if preset == "upbeat":
                _add(track, _kick(), tb, 0.55 if b % 2 == 0 else 0.35)
                _add(track, _hat(), tb + beat / 2, 0.8)
                for k, n in enumerate((notes + [notes[0] * 2])[:4]):
                    _add(track, _pluck(n * 2, beat / 2), tb + k * beat / 4 if k < 2 else tb + beat / 2, 0.12)
            elif preset == "calm":
                if b % 4 == 0:
                    _add(track, _kick(0.3), tb, 0.25)
                _add(track, _pluck(notes[b % 3] * 2, beat * 1.5), tb, 0.08)
            else:  # tense: pulso grave constante
                _add(track, _pad([notes[0] / 2], beat * 0.5), tb, 0.3)
                if b % 2 == 1:
                    _add(track, _hat(0.04), tb, 0.6)
    loop = track[: int(total * RATE)]
    return (loop / (np.abs(loop).max() or 1) * 0.6).astype(np.float32)


def music_track(preset: str, duration: float) -> np.ndarray:
    """Trilha do tamanho do vídeo (loop + fade de 1 s no início e 2 s no fim)."""
    loop = music_loop(preset)
    n = int(duration * RATE)
    reps = n // len(loop) + 1
    track = np.tile(loop, reps)[:n].copy()
    fade_in, fade_out = min(n, RATE), min(n, 2 * RATE)
    track[:fade_in] *= np.linspace(0, 1, fade_in)
    track[n - fade_out :] *= np.linspace(1, 0, fade_out)
    return track


def write_wav(samples: np.ndarray, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (np.clip(samples, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(RATE)
        wf.writeframes(data.tobytes())
    return path
