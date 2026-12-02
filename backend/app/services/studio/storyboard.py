"""Storyboard (spec §24.3 Etapa E): blocos do roteiro → cenas de até ~7 s, cada uma com uma ideia
visual: layout, personagem/objeto, texto na tela, transição e fontes."""

from __future__ import annotations

import re

from app.services.news.text import fold, tokens
from app.services.studio.catalog import CHARACTERS, LAYOUTS, PROPS, TRANSITIONS, WORDS_PER_SECOND

MAX_SCENE_WORDS = 18
MIN_SCENE_SECONDS = 2.5
END_SCENE_SECONDS = 4.0
_SPLIT = re.compile(r"(?<=[.!?…;])\s+")
_NUMBER = re.compile(r"\d[\d.,]*\s*%?|\b(?:mil|milhões|milhoes|bilhões|bilhoes)\b", re.IGNORECASE)


def _match(text_folded: str, keywords: tuple[str, ...]) -> int:
    padded = f" {text_folded} "
    return sum(1 for k in keywords if k in padded)


# Quando nada no texto indica personagem/objeto, alterna entre estes (sem repetir o anterior).
NEUTRAL_CHARACTERS = ("presenter", "thinking", "happy")
NEUTRAL_PROPS = ("lightbulb", "megaphone", "question", "newspaper")


def pick_character(text: str, role: str, avoid: str | None = None) -> str:
    f = fold(text)
    ranked = sorted(
        (k for k in CHARACTERS if k != "presenter"),
        key=lambda k: _match(f, CHARACTERS[k]["keywords"]),
        reverse=True,
    )
    for k in ranked:
        if not _match(f, CHARACTERS[k]["keywords"]):
            break
        if k != avoid:
            return k
    if ranked and _match(f, CHARACTERS[ranked[0]]["keywords"]) and avoid is None:
        return ranked[0]
    preferred = "thinking" if role == "hook" and "?" in text else "presenter"
    if preferred != avoid:
        return preferred
    return next(k for k in NEUTRAL_CHARACTERS if k != avoid)


def pick_prop(text: str, fallback: str, avoid: str | None = None) -> str:
    f = fold(text)
    scores = {k: _match(f, v["keywords"]) for k, v in PROPS.items()}
    for k in sorted(scores, key=lambda k: scores[k], reverse=True):
        if not scores[k]:
            break
        if k != avoid:
            return k
    if not fallback or fallback != avoid:
        return fallback
    return next(k for k in NEUTRAL_PROPS if k != avoid)


_DATE = re.compile(r"\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b|\b\d{1,2}h\d{0,2}\b")
_NUMBER_PHRASE = re.compile(
    r"(\d[\d.,]*\s*%|\d[\d.,]*(?:\s+(?:milhões|milhoes|bilhões|bilhoes|mil))?(?:\s+[A-Za-zÀ-ÿ]{3,})?)"
)
_ATTRIBUTION = re.compile(
    r"\b(?:segundo|de acordo com|conforme)\s+[^:,.]{1,40}[:,]|publicada por\s+[^.]{1,40}?\s+em\b",
    re.IGNORECASE,
)
# Palavras que não dizem nada sozinhas na tela.
_GENERIC = {
    "disso",
    "isso",
    "voce",
    "fonte",
    "fontes",
    "link",
    "links",
    "video",
    "final",
    "noticia",
    "segundo",
    "publicada",
    "assunto",
    "veiculos",
    "diferentes",
    "informacao",
    "enquanto",
    "ainda",
    "acha",
}


def keyword(
    text: str, exclude: tuple[str, ...] = (), avoid: set[str] | frozenset[str] = frozenset()
) -> str | None:
    """Palavra (ou número + palavra) forte para a tela, no estilo “SENHA.” / “80%” / “40 ANOS”.

    ``avoid`` (palavras já usadas, em ``fold``) faz escolher a próxima candidata, para a mesma palavra
    não aparecer em duas cenas do vídeo.
    """
    for cand in keyword_candidates(text, exclude):
        if fold(cand) not in avoid:
            return cand
    return None


def keyword_candidates(text: str, exclude: tuple[str, ...] = ()) -> list[str]:
    """Candidatas em ordem de preferência: número, nome próprio, palavra mais longa."""
    out: list[str] = []

    def add(word: str) -> None:
        w = word.upper()[:24]
        if w and w not in out:
            out.append(w)

    clean = _DATE.sub(" ", text)
    # Atribuição (“Segundo X:”, “publicada por X em”) e nomes de veículos não são o assunto.
    clean = _ATTRIBUTION.sub(" ", clean)
    for name in exclude:
        clean = re.sub(re.escape(name), " ", clean, flags=re.IGNORECASE)
    for num in _NUMBER_PHRASE.finditer(clean):
        if num.group(0).strip():
            add(num.group(0).strip())
    words = re.findall(r"[\wÀ-ÿ]+", clean)
    # Nome próprio (maiúscula fora do início da frase) costuma ser o assunto.
    for w in words[1:]:
        prev_end = clean.find(w) - 2
        if (
            w[:1].isupper()
            and len(w) >= 4
            and fold(w) not in _GENERIC
            and clean[max(prev_end, 0)] not in ".!?"
        ):
            add(w)
    toks = [t for t in sorted(tokens(clean), key=len, reverse=True) if t not in _GENERIC]
    for tok in toks[:6]:
        original = next((w for w in words if fold(w).startswith(tok[:6])), tok)
        add(original)
    return out


def split_scenes(narration: str) -> list[str]:
    sentences = [s.strip() for s in _SPLIT.split(" ".join(narration.split())) if s.strip()]
    scenes: list[str] = []
    current: list[str] = []
    for s in sentences:
        if current and len(" ".join([*current, s]).split()) > MAX_SCENE_WORDS:
            scenes.append(" ".join(current))
            current = []
        current.append(s)
    if current:
        scenes.append(" ".join(current))
    return scenes


def build_scenes(script: dict, *, news_mode: bool, publishers: tuple[str, ...] = ()) -> list[dict]:
    scenes: list[dict] = []
    fallback_prop = "newspaper" if news_mode else "lightbulb"
    used_words: set[str] = set()
    prev_character: str | None = None
    prev_prop: str | None = None
    character_run = 0  # cenas seguidas com personagem + objeto
    for block in script.get("blocks") or []:
        ids = sorted({i for c in block.get("claims") or [] for i in c.get("source_reference_ids") or []})
        for j, text in enumerate(split_scenes(block.get("narration") or "")):
            words = len(text.split())
            duration = round(max(MIN_SCENE_SECONDS, words / WORDS_PER_SECOND + 0.4), 1)
            first_of_hook = block["role"] == "hook" and j == 0
            on_screen = (block.get("on_screen_text") if j == 0 else None) or (
                "E VOCÊ?"
                if block["role"] == "closing" and "?" in text and "e voce?" not in used_words
                else keyword(text, publishers, used_words)
            )
            if on_screen:
                used_words.add(fold(on_screen))
            character = pick_character(text, block["role"], prev_character)
            # O objeto que combina com a palavra da tela tem prioridade (“CELULAR” → celular).
            word_prop = pick_prop(on_screen or "", "", prev_prop) if on_screen else ""
            prop = word_prop or pick_prop(text, fallback_prop, prev_prop)
            if first_of_hook:
                layout = "title_card"
            elif on_screen and any(ch.isdigit() for ch in on_screen):
                layout = "big_text"
            elif character_run >= 2:
                layout = "prop_focus"  # quebra a sequência de personagem + objeto
            else:
                layout = "character_prop"
            character_run = character_run + 1 if layout in ("character_prop", "title_card") else 0
            if layout in ("character_prop", "title_card"):
                prev_character = character
            prev_prop = prop
            assets = (
                [f"character:{character}", f"prop:{prop}"]
                if layout in ("character_prop", "title_card")
                else [f"prop:{prop}"]
            )
            visual = {
                "title_card": f"Abertura: “{on_screen}” em destaque com {PROPS[prop]['label'].lower()} e "
                f"{CHARACTERS[character]['label'].lower()}.",
                "big_text": f"“{on_screen}” grande no centro, com {PROPS[prop]['label'].lower()} ao lado.",
                "character_prop": f"{CHARACTERS[character]['label']} ao lado de {PROPS[prop]['label'].lower()}.",
                "prop_focus": f"{PROPS[prop]['label']} em destaque"
                + (f", com “{on_screen}” acima." if on_screen else "."),
            }[layout]
            scenes.append(
                {
                    "block_id": block["id"],
                    "duration_seconds": duration,
                    "narration_text": text,
                    "visual_description": visual,
                    "on_screen_text": (on_screen or "")[:40] or None,
                    "transition": TRANSITIONS[len(scenes) % len(TRANSITIONS)],
                    "layout": layout,
                    "asset_requirements": assets,
                    "source_reference_ids": ids,
                }
            )
    scenes.append(
        {
            "block_id": None,
            "duration_seconds": END_SCENE_SECONDS,
            "narration_text": "",
            "visual_description": "Tela final com a lista de fontes e o aviso de conteúdo ilustrativo/animado.",
            "on_screen_text": "FONTES",
            "transition": "pop",
            "layout": "sources_end",
            "asset_requirements": [],
            "source_reference_ids": [],
        }
    )
    return scenes


def validate_scenes(scenes: list[dict], *, target_seconds: int) -> list[str]:
    """Validações automáticas (spec §24.6)."""
    problems = []
    for i, s in enumerate(scenes, start=1):
        if s["duration_seconds"] <= 0:
            problems.append(f"Cena {i}: duração inválida.")
        if s["layout"] not in LAYOUTS:
            problems.append(f"Cena {i}: layout desconhecido.")
        if s["layout"] != "sources_end":
            if not (s["narration_text"] or "").strip():
                problems.append(f"Cena {i}: sem narração.")
            need = len((s["narration_text"] or "").split()) / WORDS_PER_SECOND
            if need > s["duration_seconds"] + 0.3:
                problems.append(
                    f"Cena {i}: a narração ({need:.1f} s) não cabe na duração ({s['duration_seconds']} s)."
                )
    total = sum(s["duration_seconds"] for s in scenes)
    if total > target_seconds * 1.5 + 5:
        problems.append(f"Duração total ({total:.0f} s) bem acima do alvo ({target_seconds} s).")
    return problems
