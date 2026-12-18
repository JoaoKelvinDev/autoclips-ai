"""Storyboard (spec §24.3 Etapa E): blocos do roteiro → cenas de até ~7 s, cada uma com uma ideia
visual: layout, personagem/objeto, texto na tela, transição e fontes."""

from __future__ import annotations

import re

from app.services.news.text import fold, tokens
from app.services.studio.catalog import (
    CHARACTERS,
    LAYOUTS,
    PROPS,
    TRANSITIONS,
    WORDS_PER_SECOND,
    WORLD_CASTS,
    cast_world,
    characters_for,
    props_for,
)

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


def pick_character(text: str, role: str, avoid: str | None = None, world: str | None = None) -> str:
    cast = WORLD_CASTS.get(world or "")
    presenter = cast["presenter"] if cast else "presenter"
    thinker = cast["thinker"] if cast else "thinking"
    neutral = cast["neutral_characters"] if cast else NEUTRAL_CHARACTERS
    f = fold(text)
    ranked = sorted(
        (k for k in characters_for(world) if k != "presenter"),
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
    preferred = thinker if role == "hook" and "?" in text else presenter
    if preferred != avoid:
        return preferred
    return next(k for k in neutral if k != avoid)


def pick_prop(text: str, fallback: str, avoid: str | None = None, world: str | None = None) -> str:
    cast = WORLD_CASTS.get(world or "")
    neutral = cast["neutral_props"] if cast else NEUTRAL_PROPS
    f = fold(text)
    scores = {k: _match(f, PROPS[k]["keywords"]) for k in props_for(world)}
    for k in sorted(scores, key=lambda k: scores[k], reverse=True):
        if not scores[k]:
            break
        if k != avoid:
            return k
    if not fallback or fallback != avoid:
        return fallback
    return next(k for k in neutral if k != avoid)


def fallback_prop(world: str | None, news_mode: bool) -> str:
    if world in WORLD_CASTS:
        return WORLD_CASTS[world]["fallback_prop"]
    return "newspaper" if news_mode else "lightbulb"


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
    text: str,
    exclude: tuple[str, ...] = (),
    avoid: set[str] | frozenset[str] = frozenset(),
    prefer: frozenset[str] = frozenset(),
) -> str | None:
    """Palavra (ou número + palavra) forte para a tela, no estilo “SENHA.” / “80%” / “40 ANOS”.

    ``avoid`` (palavras já usadas, em ``fold``) faz escolher a próxima candidata, para a mesma palavra
    não aparecer em duas cenas do vídeo. ``prefer`` (radicais em ``fold``, ex.: as palavras de um mundo)
    passa na frente dos nomes próprios e das palavras longas.
    """
    cands = keyword_candidates(text, exclude)
    if prefer:
        cands = [*preferred_words(text, prefer), *cands]
    for cand in cands:
        if fold(cand) not in avoid:
            return cand
    return None


def world_stems(world: str | None) -> frozenset[str]:
    """Radicais (sem acento) das palavras do mundo e do seu elenco, para a palavra da tela."""
    from app.studio_art.worlds import CITY_PLACES, WORLD_KEYWORDS

    if world == "city":  # na cidade, os nomes de lugar (“AVENIDA”, “ESCOLA”, “CIDADE”)
        words = [w for ws in CITY_PLACES.values() for w in ws] + ["cidade"]
        return frozenset(w for w in (re.sub(r"[^a-z ]", "", x).strip() for x in words) if len(w) >= 3)
    if world not in WORLD_CASTS:
        return frozenset()

    cast = WORLD_CASTS[world]
    words = [*WORLD_KEYWORDS.get(world, ())]
    for k in cast["characters"]:
        words += CHARACTERS[k]["keywords"]
    for k in cast["props"]:
        if PROPS[k].get("world") == world:
            words += PROPS[k]["keywords"]
    return frozenset(w for w in (re.sub(r"[^a-z ]", "", x).strip() for x in words) if len(w) >= 3)


def preferred_words(text: str, stems: frozenset[str]) -> list[str]:
    """Palavras (ou pares, como “Idade Média”) do texto que começam por um dos radicais, na ordem."""
    words = re.findall(r"[\wÀ-ÿ]+", text)
    folded = [fold(w) for w in words]
    out: list[str] = []
    multi = [s for s in stems if " " in s]
    single = [s for s in stems if " " not in s]
    i = 0
    while i < len(words):
        pair = f"{folded[i]} {folded[i + 1]}" if i + 1 < len(words) else ""
        if pair and any(pair.startswith(s) for s in multi):
            out.append(f"{words[i]} {words[i + 1]}".upper())
            i += 2
            continue
        if len(folded[i]) >= 3 and any(folded[i].startswith(s) for s in single):
            out.append(words[i].upper()[:24])
        i += 1
    return list(dict.fromkeys(out))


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


WITH_CHARACTER = ("character_prop", "title_card")


def _visual(layout: str, character: str, prop: str, on_screen: str | None) -> str:
    return {
        "title_card": f"Abertura: “{on_screen}” em destaque com {PROPS[prop]['label'].lower()} e "
        f"{CHARACTERS[character]['label'].lower()}.",
        "big_text": f"“{on_screen}” grande no centro, com {PROPS[prop]['label'].lower()} ao lado.",
        "character_prop": f"{CHARACTERS[character]['label']} ao lado de {PROPS[prop]['label'].lower()}.",
        "prop_focus": f"{PROPS[prop]['label']} em destaque"
        + (f", com “{on_screen}” acima." if on_screen else "."),
    }.get(layout, "")


class _Caster:
    """Escolhe personagem e objeto cena a cena, sem repetir o anterior, dentro do elenco do mundo."""

    def __init__(self, world: str | None, fallback: str) -> None:
        self.world, self.fallback = world, fallback
        self.prev_character: str | None = None
        self.prev_prop: str | None = None

    def cast(self, text: str, role: str, on_screen: str | None) -> tuple[str, str]:
        character = pick_character(text, role, self.prev_character, self.world)
        # O objeto que combina com a palavra da tela tem prioridade (“CELULAR” → celular).
        word_prop = pick_prop(on_screen or "", "", self.prev_prop, self.world) if on_screen else ""
        prop = word_prop or pick_prop(text, self.fallback, self.prev_prop, self.world)
        return character, prop

    def commit(self, layout: str, character: str, prop: str) -> list[str]:
        if layout in WITH_CHARACTER:
            self.prev_character = character
        self.prev_prop = prop
        if layout in WITH_CHARACTER:
            return [f"character:{character}", f"prop:{prop}"]
        return [f"prop:{prop}"]


def build_scenes(
    script: dict, *, news_mode: bool, publishers: tuple[str, ...] = (), world: str | None = None
) -> list[dict]:
    scenes: list[dict] = []
    prefer = world_stems(world)  # antes de trocar a cidade pelo elenco moderno
    world = cast_world(world)  # a cidade usa o elenco moderno
    caster = _Caster(world, fallback_prop(world, news_mode))
    used_words: set[str] = set()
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
                else keyword(text, publishers, used_words, prefer)
            )
            if on_screen:
                used_words.add(fold(on_screen))
            character, prop = caster.cast(text, block["role"], on_screen)
            if first_of_hook:
                layout = "title_card"
            elif on_screen and any(ch.isdigit() for ch in on_screen):
                layout = "big_text"
            elif character_run >= 2:
                layout = "prop_focus"  # quebra a sequência de personagem + objeto
            else:
                layout = "character_prop"
            character_run = character_run + 1 if layout in WITH_CHARACTER else 0
            assets = caster.commit(layout, character, prop)
            scenes.append(
                {
                    "block_id": block["id"],
                    "duration_seconds": duration,
                    "narration_text": text,
                    "visual_description": _visual(layout, character, prop, on_screen),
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


def recast_scenes(scenes: list[dict], *, world: str | None, news_mode: bool) -> list[dict]:
    """Troca personagem/objeto das cenas para o elenco de outro mundo, mantendo layout, texto e tempo.

    Cada cena tem ``layout``, ``narration_text``, ``on_screen_text`` e ``role`` (papel do bloco). Devolve
    ``[{"asset_requirements": [...], "visual_description": "..."}]`` na mesma ordem; a tela final não muda.
    """
    world = cast_world(world)
    caster = _Caster(world, fallback_prop(world, news_mode))
    out = []
    for s in scenes:
        if s["layout"] == "sources_end":
            out.append({"asset_requirements": [], "visual_description": s.get("visual_description") or ""})
            continue
        text = s.get("narration_text") or ""
        character, prop = caster.cast(text, s.get("role") or "body", s.get("on_screen_text"))
        assets = caster.commit(s["layout"], character, prop)
        out.append(
            {
                "asset_requirements": assets,
                "visual_description": _visual(s["layout"], character, prop, s.get("on_screen_text"))
                or s.get("visual_description")
                or "",
            }
        )
    return out


# --- modo história (Fase 0.7F) --------------------------------------------------------------------
EMOTION_KEYS = ("neutral", "happy", "worried", "sad", "shocked", "angry", "suspicious")
NARRATOR = "narrator"


def story_line_scene(
    story: dict, line: dict, location: str | None, index: int, beat: dict | None = None
) -> dict:
    """Uma fala da história vira uma cena: diálogo (2 pessoas), solo ou objeto em destaque.

    A cena leva no ``asset_requirements`` tudo que o render precisa: quem está à esquerda/direita,
    quem fala, expressões, nomes, a locação e a voz da fala.
    """
    cast = {c["key"]: c for c in story.get("cast") or []}
    order = [c["key"] for c in story.get("cast") or []][:2]
    speaker = line.get("speaker") or NARRATOR
    present = [k for k in (line.get("show") or order) if k in cast][:2]
    if speaker in cast and speaker not in present:
        present = [speaker, *present][:2]
    # quem estiver em ``order`` primeiro fica à esquerda (a Ana sempre à esquerda, o Léo à direita)
    present.sort(key=lambda k: order.index(k) if k in order else 9)
    emotions = line.get("emotions") or {}
    text = " ".join((line.get("text") or "").split())
    voice = cast[speaker].get("voice") if speaker in cast else story.get("narrator_voice")
    assets: list[str] = []
    layout = line.get("layout") or "dialogue"
    if layout == "prop_focus":
        assets.append(f"prop:{line.get('prop') or 'phone'}")
    elif layout == "phone_message":
        assets.append(f"message:{' '.join(str(line.get('message') or text).split())}")
        for key in ("contact", "clock", "photo"):
            if line.get(key):
                assets.append(f"{key}:{line[key]}")
    elif layout in ("episode_open", "continue_card"):
        for key in ("series", "episode", "title", "next", "cta", "credit"):
            if line.get(key):
                assets.append(f"{key}:{' '.join(str(line[key]).split())}")
    elif present:
        left = cast[present[0]]
        assets += [f"character:{left['character']}", f"name:{left.get('name') or left['key']}"]
        assets.append(f"emotion:{emotions.get(present[0], 'neutral')}")
        if len(present) > 1:
            right = cast[present[1]]
            assets += [f"partner:{right['character']}", f"partner_name:{right.get('name') or right['key']}"]
            assets.append(f"partner_emotion:{emotions.get(present[1], 'neutral')}")
        side = "left" if speaker == present[0] else "right" if speaker in present else "none"
        assets.append(f"speaker:{side}")
    if location:
        assets.append(f"location:{location}")
    if beat and beat.get("place"):  # lugar desenhado pela IA (Fase V-1): vence o cenário pronto quando existe
        assets += [f"place:{beat['place']}", f"time:{beat.get('time') or 'day'}"]
        assets.append(f"weather:{beat.get('weather') or 'clear'}")
    if voice:
        assets.append(f"voice:{voice}")
    sfx = line.get("sfx") or []
    for name in [sfx] if isinstance(sfx, str) else sfx:
        assets.append(f"sfx:{name}")
    who = cast[speaker].get("name") if speaker in cast else "Narrador"
    return {
        "block_id": line.get("beat_id"),
        "duration_seconds": round(max(MIN_SCENE_SECONDS, len(text.split()) / WORDS_PER_SECOND + 0.5), 1),
        "narration_text": text,
        "visual_description": f"{who}: “{text[:80]}”" if text else "",
        "on_screen_text": (line.get("on_screen") or "")[:40] or None,
        "transition": line.get("transition") or TRANSITIONS[index % len(TRANSITIONS)],
        "layout": layout,
        "asset_requirements": assets,
        "source_reference_ids": [],
    }


def episode_lines(story: dict) -> tuple[dict | None, dict | None]:
    """Abertura e encerramento do episódio (``story["episode"]``), narrados pelo narrador."""
    ep = story.get("episode")
    if not ep:
        return None, None
    number = ep.get("number")
    label = f"Episódio {number}" if number else ""
    title = ep.get("title") or ""
    series = story.get("series") or ""
    opening = {
        "speaker": NARRATOR,
        "layout": "episode_open",
        "series": series,
        "episode": label,
        "title": title,
        "text": ep.get("open_text") or ". ".join(x for x in (series, label, title) if x) + ".",
        "transition": "zoom",
        "sfx": ["stinger"],
    }
    closing = {
        "speaker": NARRATOR,
        "layout": "continue_card",
        "next": ep.get("next") or "",
        "cta": ep.get("cta") or "",
        "credit": ep.get("credit") or "",
        "text": ep.get("end_text") or "Continua...",
        "transition": "zoom",
        "sfx": ["stinger"],
    }
    return opening, closing


def _people(scene: dict) -> dict[str, str]:
    """Quem aparece na cena: nome → lado ("left"/"right"). Só falas com personagens em cena."""
    if scene["layout"] != "dialogue":
        return {}
    found = {k: v for k, _, v in (str(r).partition(":") for r in scene["asset_requirements"])}
    out = {}
    if found.get("character"):
        out[found.get("name") or "?left"] = "left"
    if found.get("partner"):
        out[found.get("partner_name") or "?right"] = "right"
    return out


def add_continuity(scenes: list[dict]) -> list[dict]:
    """Fase V-3: entre falas seguidas no mesmo lugar, quem já estava fica (sem pular de novo na tela),
    quem chega entra andando e quem não está na próxima fala sai andando."""
    for i, scene in enumerate(scenes):
        now = _people(scene)
        if not now:
            continue
        block = scene.get("block_id")
        prev = scenes[i - 1] if i > 0 and scenes[i - 1].get("block_id") == block else None
        nxt = scenes[i + 1] if i + 1 < len(scenes) and scenes[i + 1].get("block_id") == block else None
        before = _people(prev) if prev else {}
        after = _people(nxt) if nxt else {}
        motion = {
            # fica parado só quem continua no mesmo lugar da tela (sozinho no centro ≠ lado esquerdo)
            "stay": [
                side for name, side in now.items() if before.get(name) == side and len(before) == len(now)
            ],
            "enter": [side for name, side in now.items() if prev and before and name not in before],
            "exit": [side for name, side in now.items() if nxt and after and name not in after],
            # mudou de lugar na tela (ex.: estava sozinho no centro e o outro chegou): anda até o novo lugar
            "move": [
                f"{side}={'center' if len(before) == 1 else before[name]}"
                for name, side in now.items()
                if name in before and not (before[name] == side and len(before) == len(now))
            ],
        }
        for kind, sides in motion.items():
            if sides:
                scene["asset_requirements"].append(f"{kind}:{'+'.join(sorted(sides))}")
    return scenes


def build_story_scenes(story: dict) -> list[dict]:
    """História → cenas (uma por fala), cada bloco (“beat”) com sua locação.

    Com ``story["episode"]``, o episódio ganha abertura (série, número e título) e a tela “CONTINUA…”.
    """
    scenes: list[dict] = []
    beats = story.get("beats") or []
    opening, closing = episode_lines(story)
    if opening and beats:
        scenes.append(
            story_line_scene(story, {**opening, "beat_id": "abertura"}, beats[0].get("location"), 0, beats[0])
        )
    for beat in beats:
        for line in beat.get("lines") or []:
            scenes.append(
                story_line_scene(
                    story, {**line, "beat_id": beat.get("id")}, beat.get("location"), len(scenes), beat
                )
            )
    if closing and beats:
        scenes.append(
            story_line_scene(
                story, {**closing, "beat_id": "continua"}, beats[-1].get("location"), len(scenes), beats[-1]
            )
        )
    return add_continuity(scenes)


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
