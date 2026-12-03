"""Legendas dos cortes: blocos de palavras sincronizados → ASS estilizado e SRT (spec §8).

Estilos (todos com fonte Poppins, licença OFL, em ``backend/assets/fonts``):

* ``clean``   — branco, contorno escuro, até 2 linhas, sem animação.
* ``dynamic`` — 2–4 palavras por vez, MAIÚSCULAS; a palavra falada fica amarela e "salta".
* ``bold``    — 1–2 palavras por vez, bem grandes, amarelas com contorno preto (estilo dos
  vídeos virais de animação/explicação).
* ``none``    — sem legenda gravada (SRT continua disponível).

A legenda fica acima da área coberta pelos botões das plataformas (zona segura).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.services.captions import to_srt

STYLES = ("dynamic", "bold", "clean", "none")
STYLE_LABELS = {
    "dynamic": "Dinâmica (palavra atual em amarelo)",
    "bold": "Destaque (palavras grandes em amarelo)",
    "clean": "Simples (branca, 2 linhas)",
    "none": "Sem legenda no vídeo",
}

_END_PUNCT = re.compile(r"[.!?…]$")
# Não terminar bloco nessas palavras (separaria expressões: "de / casa", "o / carro").
_WEAK_ENDINGS = {
    "a",
    "o",
    "as",
    "os",
    "um",
    "uma",
    "de",
    "da",
    "do",
    "das",
    "dos",
    "em",
    "na",
    "no",
    "nas",
    "nos",
    "e",
    "que",
    "pra",
    "para",
    "por",
    "com",
    "sem",
    "se",
    "ao",
    "à",
    "the",
    "of",
    "to",
    "and",
    "el",
    "la",
}

YELLOW = "&H0000D7FF&"  # #FFD700 em BGR do ASS
WHITE = "&H00FFFFFF&"
BLACK = "&H00000000&"


@dataclass(slots=True)
class CaptionWord:
    start: float
    end: float
    text: str


@dataclass(slots=True)
class Chunk:
    words: list[CaptionWord]
    start: float
    end: float

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)


@dataclass(frozen=True, slots=True)
class StyleSpec:
    font: str
    size_ratio: float  # tamanho da fonte em relação à largura do vídeo
    max_words: int
    max_chars: int
    uppercase: bool
    outline_ratio: float
    primary: str
    highlight: str | None
    two_lines: bool


SPECS: dict[str, StyleSpec] = {
    "clean": StyleSpec("Poppins SemiBold", 0.055, 8, 36, False, 0.0045, WHITE, None, True),
    "dynamic": StyleSpec("Poppins ExtraBold", 0.082, 4, 18, True, 0.008, WHITE, YELLOW, False),
    "bold": StyleSpec("Poppins Black", 0.13, 2, 12, True, 0.012, YELLOW, None, False),
}


def clean_words(words: list[dict], clip_duration: float) -> list[CaptionWord]:
    """Palavras relativas ao corte, sem espaços extras, dentro dos limites do corte."""
    out: list[CaptionWord] = []
    for w in words:
        raw = str(w.get("word", ""))
        text = raw.strip()
        if not text:
            continue
        # O Whisper marca palavra nova com espaço inicial; sem espaço é continuação ("80" + "%").
        if out and not raw[:1].isspace() and float(w["start"]) - out[-1].end < 0.5:
            prev = out[-1]
            out[-1] = CaptionWord(
                prev.start, round(min(clip_duration, max(prev.end, float(w["end"]))), 3), prev.text + text
            )
            continue
        start = max(0.0, float(w["start"]))
        end = min(clip_duration, float(w["end"]))
        if start >= clip_duration or end <= 0:
            continue
        out.append(CaptionWord(round(start, 3), round(max(end, start + 0.05), 3), text))
    return out


def chunk_words(words: list[CaptionWord], max_words: int, max_chars: int) -> list[Chunk]:
    chunks: list[Chunk] = []
    current: list[CaptionWord] = []

    def flush() -> None:
        if current:
            chunks.append(Chunk(list(current), current[0].start, current[-1].end))
            current.clear()

    for i, w in enumerate(words):
        nxt = words[i + 1] if i + 1 < len(words) else None
        candidate_len = len(" ".join(x.text for x in [*current, w]))
        if current and (len(current) >= max_words or candidate_len > max_chars):
            # Evita deixar artigo/preposição sozinho no fim do bloco.
            if len(current) > 1 and current[-1].text.lower().strip(",;:") in _WEAK_ENDINGS:
                carry = current.pop()
                flush()
                current.append(carry)
            else:
                flush()
        current.append(w)
        long_gap = nxt is not None and nxt.start - w.end > 0.6
        if _END_PUNCT.search(w.text) or long_gap:
            flush()
    flush()

    # Cada bloco fica na tela até o próximo começar (sem piscar), com no máximo +0,4 s de sobra.
    for a, b in zip(chunks, chunks[1:], strict=False):
        a.end = round(min(b.start, a.end + 0.4), 3)
    if chunks:
        chunks[-1].end = round(chunks[-1].end + 0.3, 3)
    for c in chunks:
        if c.end - c.start < 0.3:
            c.end = round(c.start + 0.3, 3)
    return chunks


def _ts(seconds: float) -> str:
    cs = max(0, round(seconds * 100))
    h, rem = divmod(cs, 360000)
    m, rem = divmod(rem, 6000)
    s, cs = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _escape(text: str) -> str:
    # Chaves e barra invertida têm significado no ASS.
    return text.replace("\\", "/").replace("{", "(").replace("}", ")")


def _split_two_lines(text: str, max_chars: int) -> str:
    if len(text) <= max_chars // 2 + 4:
        return text
    words = text.split(" ")
    best, best_diff = text, 10**9
    for i in range(1, len(words)):
        a, b = " ".join(words[:i]), " ".join(words[i:])
        diff = abs(len(a) - len(b))
        if diff < best_diff:
            best, best_diff = f"{a}\\N{b}", diff
    return best


def build_ass(
    words: list[dict],
    *,
    clip_duration: float,
    style: str,
    width: int,
    height: int,
    margin_v_ratio: float | None = None,
) -> str | None:
    """Gera o .ass; ``None`` quando o estilo é 'none' ou não há palavras.

    ``margin_v_ratio`` muda a distância da legenda ao fundo (fração da altura); o Studio usa um valor
    menor para a legenda não cobrir os pés do personagem.
    """
    if style == "none":
        return None
    spec = SPECS.get(style, SPECS["dynamic"])
    cw = clean_words(words, clip_duration)
    if not cw:
        return None
    chunks = chunk_words(cw, spec.max_words, spec.max_chars)

    font_size = round(width * spec.size_ratio)
    outline = max(2, round(width * spec.outline_ratio))
    shadow = max(1, round(outline / 2))
    portrait = height > width
    # Zona segura: em vídeo vertical, a legenda fica a ~27% do fundo (acima dos botões/descrição).
    margin_v = round(
        height * (margin_v_ratio if margin_v_ratio is not None else (0.27 if portrait else 0.08))
    )
    margin_l = round(width * 0.08)
    margin_r = round(width * (0.14 if portrait else 0.08))  # coluna de ícones à direita

    header = (
        "[Script Info]\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {width}\nPlayResY: {height}\n"
        "WrapStyle: 0\nScaledBorderAndShadow: yes\nYCbCr Matrix: TV.709\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, "
        "Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Main,{spec.font},{font_size},{spec.primary},{spec.primary},{BLACK},&H80000000&,0,0,0,0,"
        f"100,100,0,0,1,{outline},{shadow},2,{margin_l},{margin_r},{margin_v},1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )

    lines: list[str] = []
    for chunk in chunks:
        texts = [w.text.upper() if spec.uppercase else w.text for w in chunk.words]
        if spec.highlight is None:
            body = " ".join(_escape(t) for t in texts)
            if spec.two_lines:
                body = _split_two_lines(body, spec.max_chars)
            pop = r"{\fscx92\fscy92\t(0,90,\fscx100\fscy100)}" if style == "bold" else ""
            lines.append(f"Dialogue: 0,{_ts(chunk.start)},{_ts(chunk.end)},Main,,0,0,0,,{pop}{body}")
            continue
        # Dinâmica: um evento por palavra, com a palavra atual em destaque e leve "salto".
        for i, w in enumerate(chunk.words):
            start = w.start if i else chunk.start
            end = chunk.words[i + 1].start if i + 1 < len(chunk.words) else chunk.end
            if end <= start:
                continue
            parts = []
            for j, t in enumerate(texts):
                if j == i:
                    parts.append(
                        rf"{{\c{spec.highlight}\fscx108\fscy108\t(0,80,\fscx100\fscy100)}}{_escape(t)}{{\r}}"
                    )
                else:
                    parts.append(_escape(t))
            lines.append(f"Dialogue: 0,{_ts(start)},{_ts(end)},Main,,0,0,0,,{' '.join(parts)}")
    return header + "\n".join(lines) + "\n"


def build_srt(words: list[dict], *, clip_duration: float) -> str:
    """SRT para download: blocos de até 2 linhas (~42 caracteres por linha)."""
    cw = clean_words(words, clip_duration)
    chunks = chunk_words(cw, max_words=12, max_chars=80)
    segments = []
    for c in chunks:
        text = c.text
        if len(text) > 42:
            text = _split_two_lines(text, 84).replace("\\N", "\n")
        segments.append({"start": c.start, "end": c.end, "text": text})
    return to_srt(segments)
