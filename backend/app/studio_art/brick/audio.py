"""Trilha e efeitos do estilo boneco 3D, sintetizados aqui (sem música de terceiros)."""

import numpy as np

SR = 44_100
_noise = np.random.RandomState(1)


def _tt(d: float) -> np.ndarray:
    return np.arange(int(d * SR)) / SR


def lowpass(x: np.ndarray, fc: float) -> np.ndarray:
    F, f = np.fft.rfft(x), np.fft.rfftfreq(len(x), 1 / SR)
    return np.fft.irfft(F / (1 + (f / fc) ** 4), len(x))


def _hiss(d: float, fc: float, low: float = 0) -> np.ndarray:
    x = _noise.randn(int(d * SR))
    y = lowpass(x, fc) - (lowpass(x, low) if low else 0)
    return y / np.abs(y).max()


hz = lambda m: 440 * 2 ** ((m - 69) / 12)


def pluck(m: float, d: float = 0.5) -> np.ndarray:
    t = _tt(d)
    return sum(
        np.sin(2 * np.pi * hz(m) * k * t) * np.exp(-t * (7 + 3 * k)) / k**1.3 for k in range(1, 7)
    ) * np.minimum(1, t / 0.003)


def bell(m: float, d: float = 1.4) -> np.ndarray:
    t = _tt(d)
    return sum(
        a * np.sin(2 * np.pi * hz(m) * k * t) * np.exp(-t * r)
        for k, a, r in ((1, 1, 2.6), (2.76, 0.5, 4), (5.4, 0.25, 7))
    ) * np.minimum(1, t / 0.002)


def pad(notes: list[float], d: float, bright: float = 900) -> np.ndarray:
    t = _tt(d)
    x = sum(
        np.sin(2 * np.pi * hz(m) * k * t * (1 + e)) / k
        for m in notes
        for k in range(1, 6)
        for e in (-0.002, 0.002)
    )
    return lowpass(x, bright) / (len(notes) * 3) * np.minimum(1, t / 0.35) * np.minimum(1, (d - t) / 0.4)


def bass(m: float, d: float) -> np.ndarray:
    t = _tt(d)
    return (
        (np.sin(2 * np.pi * hz(m) * t) + 0.4 * np.sin(4 * np.pi * hz(m) * t))
        * np.exp(-t * 3.2)
        * np.minimum(1, t / 0.005)
    )


def drum(kind: str) -> np.ndarray:
    if kind == "k":
        t = _tt(0.28)
        return np.sin(2 * np.pi * np.cumsum(45 + 110 * np.exp(-t * 34)) / SR) * np.exp(-t * 13)
    if kind == "s":
        t = _tt(0.18)
        return (_hiss(0.18, 6000, 900) * 0.8 + 0.4 * np.sin(2 * np.pi * 190 * t)) * np.exp(-t * 24)
    t = _tt(0.05)
    return _hiss(0.05, 14000, 6000) * np.exp(-t * 90)


# humor: (tempo em bpm, acordes, camadas)
_MOODS = {
    "travesso": (128, ((57, 60, 64), (57, 60, 64), (56, 59, 64), (57, 60, 64)), "pizz"),
    "misterio": (84, ((50, 53, 57), (49, 53, 56), (50, 53, 57), (46, 50, 53)), "pad bell"),
    "aventura": (132, ((50, 53, 57), (46, 50, 53), (53, 57, 60), (48, 52, 55)), "pad drums bass arp"),
    "festa": (126, ((60, 64, 67), (65, 69, 72), (67, 71, 74), (60, 64, 67)), "pizz drums bass"),
    "tensao": (96, ((45, 48, 51), (45, 48, 51), (44, 47, 50), (45, 48, 51)), "pad pulse"),
    "emocao": (76, ((60, 64, 67), (57, 60, 64), (65, 69, 72), (55, 59, 62)), "pad arp"),
    "espacial": (92, ((52, 59, 64), (48, 55, 64), (50, 57, 62), (47, 54, 62)), "pad bell arp"),
    "sertao": (118, ((62, 66, 69), (67, 71, 74), (69, 73, 76), (62, 66, 69)), "pizz bass tri"),
}


def music(mood: str, d: float) -> np.ndarray:
    bpm, chords, layers = _MOODS[mood]
    beat = 60 / bpm
    n = int(d * SR)
    out = np.zeros(n + SR * 3)
    layers = layers.split()

    def put(x: np.ndarray, t: float, g: float) -> None:
        i = int(t * SR)
        if i < n:
            m = min(len(x), len(out) - i)
            out[i : i + m] += x[:m] * g

    for bar in range(int(d / (beat * 4)) + 1):
        ch, t0 = chords[bar % 4], bar * beat * 4
        if "pad" in layers:
            put(pad([m - 0 for m in ch], beat * 4 + 0.3), t0, 0.16)
        if "bell" in layers:
            for q, m in ((0, ch[2] + 24), (2.5, ch[1] + 24)):
                put(bell(m), t0 + q * beat, 0.035)
        for i in range(8):
            t = t0 + i * beat / 2
            if "pizz" in layers:
                put(pluck(ch[0] - (0 if i % 4 == 0 else 5) if i % 2 == 0 else ch[1 + (i // 2) % 2]), t, 0.10)
                mel = (12, None, 15, 14, None, 11, None, 7, 12, None, 19, 17, 15, None, 14, None)[
                    (bar % 2) * 8 + i
                ]
                if mel is not None:
                    put(pluck(ch[0] + mel - (12 if ch[0] > 62 else 0), 0.45), t, 0.07)
            if "arp" in layers:
                put(pluck(ch[(i * 2) % 3] + 12 * (1 + (i // 3) % 2), 0.6), t, 0.05)
            if "pulse" in layers:
                put(bass(ch[0] - 12, 0.3), t, 0.16 if i % 2 == 0 else 0.08)
            if "bass" in layers and i in (0, 3, 6):
                put(bass(ch[0] - 24 if ch[0] > 55 else ch[0] - 12, 0.6), t, 0.20)
            if "drums" in layers:
                put(
                    drum("k" if i % 4 == 0 else "s" if i % 4 == 2 else "h"),
                    t,
                    0.16 if i % 4 == 0 else 0.07 if i % 4 == 2 else 0.05,
                )
            if "tri" in layers:
                put(drum("h"), t, 0.05)
                if i in (0, 3, 6):
                    put(drum("k"), t, 0.14)
    return out[:n]


def effect(kind: str) -> tuple[np.ndarray, float]:
    """(som, volume). Tudo curto, para pontuar o corte."""
    if kind in ("impacto", "queda"):
        t = _tt(1.5)
        x = np.sin(
            2
            * np.pi
            * np.cumsum(
                34 + (60 if kind == "impacto" else 190) * np.exp(-t * (9 if kind == "impacto" else 5))
            )
            / SR
        ) * np.exp(-t * 2.6)
        return x + 0.35 * _hiss(1.5, 900) * np.exp(-t * 7), 0.75
    if kind == "tremor":
        t = _tt(1.8)
        return _hiss(1.8, 110) * np.sin(np.pi * t / 1.8) ** 0.6 * (1 + 0.4 * np.sin(2 * np.pi * 9 * t)), 0.6
    if kind in ("brilho", "risada_magica"):
        out = np.zeros(int(1.6 * SR))
        for i, m in enumerate((84, 88, 91, 96, 100, 103)):
            x = bell(m, 1.0)
            a = int(i * 0.06 * SR)
            out[a : a + len(x)] += x * 0.6
        return out, 0.16
    if kind == "sino":
        return bell(62, 2.4) + 0.5 * bell(69, 2.4), 0.30
    if kind == "corneta":
        d = 1.0
        t = _tt(d)
        ph = (
            2
            * np.pi
            * np.cumsum(311 * (1 + 0.035 * np.exp(-t * 14) + 0.006 * np.sin(2 * np.pi * 7 * t)))
            / SR
        )
        return np.tanh(0.7 * sum(np.sin(k * ph) / k**0.75 for k in range(1, 16))) * np.minimum(
            1, t / 0.03
        ) * np.minimum(1, (d - t) / 0.09), 0.38
    if kind in ("trovao", "explosao"):
        t = _tt(2.0)
        return _hiss(2.0, 420 if kind == "trovao" else 1100) * np.exp(-t * 2.4) * (
            1 + 0.5 * np.sin(2 * np.pi * 5 * t)
        ) + 0.6 * np.sin(2 * np.pi * 42 * t) * np.exp(-t * 4), 0.6
    if kind == "vento":
        t = _tt(2.2)
        return _hiss(2.2, 700, 180) * np.sin(np.pi * t / 2.2) ** 2, 0.28
    if kind == "agua":
        out = np.zeros(int(1.3 * SR))
        for i in range(14):
            t = _tt(0.09)
            x = np.sin(2 * np.pi * (380 + 70 * (i * 7 % 11) + 3500 * t) * t) * np.sin(np.pi * t / 0.09)
            a = int(i * 0.08 * SR)
            out[a : a + len(x)] += x
        return out, 0.16
    if kind == "bipe":
        return np.concatenate(
            [
                np.concatenate([np.sign(np.sin(2 * np.pi * f * _tt(0.09))) * 0.5, np.zeros(1500)])
                for f in (880, 1320, 990)
            ]
        ), 0.14
    if kind in ("ronco", "rugido"):
        d = 1.6 if kind == "ronco" else 1.9
        t = _tt(d)
        f = 27 if kind == "ronco" else 46 - 10 * t
        x = (
            _hiss(d, 260 if kind == "ronco" else 850)
            * (1 + 0.8 * np.sign(np.sin(2 * np.pi * f * t)))
            * np.sin(np.pi * np.minimum(1, t / d)) ** (2 if kind == "ronco" else 0.7)
        )
        return x / np.abs(x).max(), 0.32 if kind == "ronco" else 0.75
    if kind == "porta":
        t = _tt(0.7)
        x = np.sin(
            2
            * np.pi
            * np.cumsum(260 + 130 * np.sin(2 * np.pi * 2.1 * t) + 60 * np.sign(np.sin(2 * np.pi * 31 * t)))
            / SR
        )
        return lowpass(x, 1500) * np.sin(np.pi * t / 0.7), 0.13
    if kind == "pop":
        t = _tt(0.12)
        return np.sin(2 * np.pi * (420 + 2600 * t) * t) * np.exp(-t * 26), 0.38
    if kind == "coracao":
        out = np.zeros(int(1.6 * SR))
        for a, g in ((0, 1), (0.16, 0.7), (0.8, 1), (0.96, 0.7)):
            t = _tt(0.25)
            out[int(a * SR) : int(a * SR) + len(t)] += (
                g * np.sin(2 * np.pi * (62 - 60 * t) * t) * np.exp(-t * 16)
            )
        return out, 0.75
    if kind == "martelo":
        out = np.zeros(int(1.1 * SR))
        for i in range(3):
            x = bell(79, 0.35) * 0.5 + np.pad(drum("k"), (0, int(0.35 * SR) - len(drum("k"))))
            out[int(i * 0.35 * SR) : int(i * 0.35 * SR) + len(x)] += x[: len(out) - int(i * 0.35 * SR)]
        return out, 0.30
    if kind == "motor":
        t = _tt(1.6)
        return lowpass(np.sign(np.sin(2 * np.pi * np.cumsum(48 + 40 * t) / SR)), 700) * np.sin(
            np.pi * t / 1.6
        ) ** 0.5, 0.20
    t = _tt(0.22)  # passagem entre planos
    return _hiss(0.22, 2600) * np.sin(np.pi * t / 0.22) ** 2, 0.05


def mixdown(
    voice: np.ndarray, shots: list[dict], mood: str, mood_end: str, duration: float, music_gain: float = 1.0
) -> np.ndarray:
    """Voz + trilha (baixa sob a voz, muda no terço final) + efeitos dos planos."""
    n = int(duration * SR)
    v = np.zeros(n)
    v[: min(n, len(voice))] = voice[:n]
    env = lowpass(np.abs(v), 3.0)
    duck = 1 - 0.45 * np.clip(env / (env.max() + 1e-9) * 2.2, 0, 1)
    turn = next((s["start"] for s in shots if s["start"] > duration * 0.64), duration * 0.66)
    bed = np.zeros(n)
    a = music(mood, turn)
    bed[: len(a)] = a
    b = music(mood_end, duration - turn)
    bed[len(a) : len(a) + len(b)] = b[: n - len(a)]
    k = int(0.12 * SR)
    if len(a) > k:
        bed[len(a) - k : len(a)] *= np.linspace(1, 0, k)
    bed[-int(0.9 * SR) :] *= np.linspace(1, 0, int(0.9 * SR))
    out = v * 0.85 + bed * duck * music_gain
    events = []
    for i, s in enumerate(shots):
        if i:
            events.append((s["start"] - 0.13, "corte"))
        if s["sound"] != "nenhum":
            events.append((s["start"] + 0.02, s["sound"]))
        if s["giant"] == "acorda":
            events += [(s["start"] + 0.42 * s["dur"], "impacto")]
        elif s["giant"] == "ruge" and s["sound"] != "rugido":
            events.append((s["start"] + 0.12, "rugido"))
        elif s["giant"] == "ergue" and s["sound"] != "tremor":
            events.append((s["start"], "tremor"))
    for t, kind in events:
        x, g = effect(kind)
        i = max(0, int(t * SR))
        m = min(len(x), n - i)
        if m > 0:
            out[i : i + m] += x[:m] * g / (np.abs(x).max() + 1e-9)
    out = np.tanh(out * 1.05)
    out *= 0.89 / (np.abs(out).max() + 1e-9)
    f = int(0.08 * SR)
    out[-f:] *= np.linspace(1, 0, f)
    return out


def envelope(voice: np.ndarray):  # noqa: ANN201
    """Abertura da boca (0 a 1) no tempo ``t``."""
    e = np.sqrt(np.maximum(lowpass(voice**2, 9.0), 0))
    top = float(np.percentile(e, 97)) or 1.0
    return lambda t: (
        float(min(1.0, e[int(t * SR)] / top * 1.05))
        if 0 <= t * SR < len(e) and e[int(t * SR)] / top > 0.10
        else 0.0
    )


__all__ = ["SR", "effect", "envelope", "mixdown", "music"]
