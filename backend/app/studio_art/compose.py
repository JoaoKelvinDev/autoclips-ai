"""Compositor do Studio: desenha cada quadro de uma cena com Pillow (1080×1920).

Estilo 2D chapado: fundo azul-marinho com pontos, "chão" em elipse, personagem próprio que mexe a
boca enquanto a narração toca, objeto flutuando e palavra de tela em Poppins. Os quadros saem como
RGB bruto para o FFmpeg (ver ``app.services.studio.render``); a legenda é aplicada depois via ASS.

Tudo que não muda dentro da cena (fundo, sprites, textos) é rasterizado uma vez e reaproveitado:
por quadro só há colagens e, durante a entrada (≈0,4 s), um redimensionamento.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from app.studio_art import character_image, prop_image
from app.studio_art.cards import continue_card, episode_card, phone_screen
from app.studio_art.themes import DEFAULT_THEME, THEMES, theme_background
from app.studio_art.worlds import location_for, world_keys

FONTS_DIR = Path(__file__).resolve().parents[2] / "assets" / "fonts"

GROUND = (5, 10, 26)
YELLOW = (255, 215, 0)
WHITE = (255, 255, 255)
INK = (27, 27, 27)

ENTRY_SECONDS = 0.4
MOUTH_FLAP_SECONDS = 0.11

DIALOGUE_KEYS = ("partner", "speaker", "emotion", "partner_emotion", "name", "partner_name")
# Fase V-3: continuidade entre falas da mesma cena ("left", "right" ou "left+right")
MOTION_KEYS = ("enter", "exit", "stay", "move")
MOVE_SECONDS = 0.6
WALK_SECONDS = 0.75  # entrar/sair andando
BLINK_SECONDS = 0.13
GESTURE_SECONDS = 0.9  # quem fala alterna a pose a cada ~0,9 s
REACTION_SECONDS = 0.7
GESTURE_EMOTIONS = ("neutral", "happy", "suspicious", "worried")
# Modo história (0.7F-2): mensagem no celular e telas de abertura/“continua”.
STORY_KEYS = ("message", "contact", "photo", "clock", "series", "episode", "title", "next", "cta", "credit")
DISCLAIMER = "Conteúdo ilustrativo/animado. Personagens fictícios; fatos atribuídos às fontes acima."


@dataclass(slots=True)
class SceneSpec:
    layout: str
    duration: float
    on_screen_text: str | None = None
    character: str | None = None
    prop: str | None = None
    transition: str = "pop"
    words: list[dict] = field(default_factory=list)  # tempos da fala (relativos à cena)
    sources: list[str] = field(default_factory=list)  # só no layout sources_end
    index: int = 0
    theme: str = DEFAULT_THEME  # cenário (app.studio_art.themes)
    # Diálogo (modo história): ``character`` fica à esquerda, ``partner`` à direita, de frente um
    # para o outro. ``speaker`` = "left" | "right" | None (narrador: ninguém mexe a boca).
    partner: str | None = None
    speaker: str | None = None
    emotion: str | None = None
    partner_emotion: str | None = None
    name: str | None = None
    partner_name: str | None = None
    motion: dict[str, str] = field(default_factory=dict)  # MOTION_KEYS presentes na cena
    story: dict[str, str] = field(default_factory=dict)  # STORY_KEYS presentes na cena

    @classmethod
    def from_scene(
        cls,
        scene: dict,
        *,
        duration: float,
        words: list[dict] | None = None,
        sources: list[str] | None = None,
        index: int = 0,
    ) -> SceneSpec:
        character = prop = None
        extra: dict[str, str] = {}
        for req in scene.get("asset_requirements") or []:
            kind, _, key = str(req).partition(":")
            if kind == "character" and not character:
                character = key
            elif kind == "prop" and not prop:
                prop = key
            elif kind in DIALOGUE_KEYS and key:
                extra.setdefault(kind, key)
            elif kind in MOTION_KEYS and key:
                extra.setdefault(kind, key)
            elif kind in STORY_KEYS and key:
                extra.setdefault(kind, key)
        speaker = extra.get("speaker")
        return cls(
            partner=extra.get("partner"),
            speaker=speaker if speaker in ("left", "right") else None,
            emotion=extra.get("emotion"),
            partner_emotion=extra.get("partner_emotion"),
            name=extra.get("name"),
            partner_name=extra.get("partner_name"),
            motion={k: extra[k] for k in MOTION_KEYS if k in extra},
            story={k: extra[k] for k in STORY_KEYS if k in extra},
            layout=scene.get("layout") or "character_prop",
            duration=duration,
            on_screen_text=scene.get("on_screen_text"),
            character=character,
            prop=prop,
            transition=scene.get("transition") or "pop",
            words=words or [],
            sources=sources or [],
            index=index,
            theme=scene.get("theme")
            if scene.get("theme") in THEMES
            or scene.get("theme") in world_keys()
            or str(scene.get("theme") or "").startswith("gen:")
            else DEFAULT_THEME,
        )


# --- utilidades ---------------------------------------------------------------------------------


def _ease_out_back(x: float) -> float:
    c1, c3 = 1.70158, 2.70158
    x = min(1.0, max(0.0, x))
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def _ease_out_cubic(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


@lru_cache(maxsize=32)
def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS_DIR / f"Poppins-{name}.ttf"), size)


def background(width: int, height: int, theme: str = DEFAULT_THEME) -> Image.Image:
    """Fundo do cenário (degradê + padrão), em cache por tema e tamanho."""
    return theme_background(theme, width, height)


def _ground(rx: int, color: tuple[int, int, int] = GROUND) -> Image.Image:
    layer = Image.new("RGBA", (rx * 2 + 40, rx // 2 + 40), (0, 0, 0, 0))
    ImageDraw.Draw(layer).ellipse([20, 20, 20 + rx * 2, 20 + rx // 2], fill=(*color, 170))
    return layer.filter(ImageFilter.GaussianBlur(6))


def _fit_font(text: str, name: str, max_width: int, start: int, minimum: int) -> ImageFont.FreeTypeFont:
    size = start
    while size > minimum:
        font = _font(name, size)
        if font.getlength(text) <= max_width:
            return font
        size -= 6
    return _font(name, minimum)


def _wrap(text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    lines: list[str] = []
    for word in text.split():
        if lines and font.getlength(f"{lines[-1]} {word}") <= max_width:
            lines[-1] = f"{lines[-1]} {word}"
        else:
            lines.append(word)
    return lines


@lru_cache(maxsize=64)
def text_block(
    text: str,
    width: int,
    *,
    color: tuple[int, int, int] = YELLOW,
    font_name: str = "Black",
    start_ratio: float = 0.13,
    max_lines: int = 2,
    plate: bool = False,
) -> Image.Image:
    """Texto grande com contorno escuro (e placa opcional), quebrado em até ``max_lines`` linhas."""
    max_w = round(width * 0.84)
    size = round(width * start_ratio)
    minimum = round(width * 0.05)
    while True:
        font = _font(font_name, size)
        lines = _wrap(text, font, max_w)
        if (len(lines) <= max_lines and all(font.getlength(ln) <= max_w for ln in lines)) or size <= minimum:
            break
        size -= 6
    stroke = max(4, round(size * 0.09))
    ascent, descent = font.getmetrics()
    line_h = ascent + descent
    w = max(round(font.getlength(ln)) for ln in lines) + stroke * 2
    h = line_h * len(lines) + stroke * 2
    pad = round(size * 0.28) if plate else 0
    img = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    if plate:
        draw.rounded_rectangle(
            [0, 0, img.width - 1, img.height - 1],
            radius=pad,
            fill=(*INK, 235),
            outline=(*YELLOW, 255),
            width=max(4, stroke // 2),
        )
    for i, ln in enumerate(lines):
        lw = font.getlength(ln)
        draw.text(
            (pad + (w - lw) / 2, pad + stroke + i * line_h),
            ln,
            font=font,
            fill=(*color, 255),
            stroke_width=stroke,
            stroke_fill=(*INK, 255),
        )
    return img


@lru_cache(maxsize=4)
def _solid(size: tuple[int, int], rgb: tuple[int, int, int]) -> Image.Image:
    return Image.new("RGB", size, rgb)


@lru_cache(maxsize=32)
def name_tag(name: str, width: int) -> Image.Image:
    """Plaquinha com o nome de quem está falando (fundo escuro, texto branco)."""
    font = _font("ExtraBold", round(width * 0.05))
    pad_x, pad_y = round(width * 0.025), round(width * 0.012)
    tw = round(font.getlength(name))
    ascent, descent = font.getmetrics()
    img = Image.new("RGBA", (tw + pad_x * 2, ascent + descent + pad_y * 2), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle(
        [0, 0, img.width - 1, img.height - 1],
        radius=img.height // 2,
        fill=(*INK, 230),
        outline=(*WHITE, 255),
        width=4,
    )
    draw.text((pad_x, pad_y), name, font=font, fill=(*WHITE, 255))
    return img


def _sources_block(sources: list[str], width: int) -> Image.Image:
    max_w = round(width * 0.8)
    title = _font("Black", round(width * 0.075))
    body = _font("SemiBold", round(width * 0.04))
    small = _font("SemiBold", round(width * 0.03))
    rows: list[tuple[str, ImageFont.FreeTypeFont, tuple[int, int, int]]] = [("FONTES", title, YELLOW)]
    items = sources[:6] or ["Texto fornecido pelo usuário"]
    for s in items:
        for i, ln in enumerate(_wrap(s, body, max_w)[:2]):
            rows.append(((("• " if i == 0 else "  ") + ln), body, WHITE))
    if len(sources) > 6:
        rows.append((f"+ {len(sources) - 6} outras", body, WHITE))
    rows.append(("", body, WHITE))
    for ln in _wrap(DISCLAIMER, small, max_w):
        rows.append((ln, small, (190, 200, 225)))
    gap = round(width * 0.012)
    heights = [sum(f.getmetrics()) + gap for _, f, _ in rows]
    pad = round(width * 0.05)
    img = Image.new("RGBA", (max_w + pad * 2, sum(heights) + pad * 2), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle(
        [0, 0, img.width - 1, img.height - 1], radius=pad, fill=(*INK, 215), outline=(*YELLOW, 255), width=6
    )
    y = pad
    for (text, font, color), h in zip(rows, heights, strict=True):
        x = pad if font is not title else (img.width - font.getlength(text)) / 2
        draw.text((x, y), text, font=font, fill=(*color, 255))
        y += h
    return img


# --- cena -----------------------------------------------------------------------------------------


@dataclass(slots=True)
class _Sprite:
    image: Image.Image
    cx: float  # centro horizontal
    bottom: float  # base (para personagem) ou centro vertical (demais)
    anchor_bottom: bool = False
    bob: float = 0.0  # amplitude da flutuação em px
    bob_period: float = 2.2
    delay: float = 0.0  # atraso da entrada
    entry: str = "pop"
    mouth: tuple[Image.Image, Image.Image] | None = None  # (fechada, aberta) para personagem
    actor: _Actor | None = None  # personagem animado (V-3): imagem e movimento mudam a cada quadro


@dataclass(slots=True)
class _Actor:
    """Personagem vivo: pisca, gesticula ao falar, reage à emoção da fala e entra/sai andando."""

    kind: str
    size: int
    emotion: str | None
    flip: bool
    talking: bool
    seed: float  # desencontra o piscar de cada personagem
    side: str = "left"
    enter: bool = False  # entra andando pela lateral
    exit: bool = False  # sai andando no fim da cena
    stay: bool = False  # já estava na fala anterior: não faz a entrada de novo
    move_dx: float = 0.0  # mudou de lugar na tela: começa ``move_dx`` px ao lado e anda até o lugar novo

    def image(self, t: float, mouth_open: bool, speaking: bool) -> Image.Image:
        period = 3.1 + (self.seed % 1.0) * 1.6
        blink = (t + self.seed * 2.3) % period < BLINK_SECONDS
        pose = None
        if self.talking and speaking and (self.emotion or "neutral") in GESTURE_EMOTIONS:
            if int(t / GESTURE_SECONDS) % 2 == 1:
                pose = "explain"
        return character_image(self.kind, self.size, mouth_open, self.emotion, self.flip, blink, pose)

    def offset(self, t: float, duration: float, width: int) -> tuple[float, float]:
        """(dx, dy) do personagem no instante ``t``: andar, reação e saída."""
        dx = dy = 0.0
        out = -1 if self.side == "left" else 1  # para que lado fica a borda mais perto
        step = self.size * 0.035
        if self.enter and t < WALK_SECONDS:
            p = t / WALK_SECONDS
            dx = out * (1 - _ease_out_cubic(p)) * width * 0.62
            dy = -abs(math.sin(p * math.pi * 3)) * step
        if self.exit and t > duration - WALK_SECONDS:
            p = (t - (duration - WALK_SECONDS)) / WALK_SECONDS
            dx += out * (p**2) * width * 0.62
            dy -= abs(math.sin(p * math.pi * 3)) * step
        if self.move_dx and t < MOVE_SECONDS:
            p = t / MOVE_SECONDS
            dx += self.move_dx * (1 - _ease_out_cubic(p))
            dy -= abs(math.sin(p * math.pi * 2)) * step
        start = WALK_SECONDS if self.enter else 0.0
        r = (t - start) / REACTION_SECONDS
        if 0 <= r <= 1:  # reage à emoção da fala (quem escuta também)
            emotion = self.emotion or "neutral"
            if emotion == "shocked":  # pulinho de susto
                dy -= math.sin(r * math.pi) * self.size * 0.12
            elif emotion == "angry":  # treme de raiva
                dx += math.sin(r * 55) * self.size * 0.025 * (1 - r)
            elif emotion == "happy":  # dois quiques
                dy -= abs(math.sin(r * math.pi * 2)) * self.size * 0.05
            elif emotion == "worried":  # arrepio
                dx += math.sin(r * 80) * self.size * 0.01 * (1 - r)
        if (self.emotion or "") == "sad":  # murcha e fica mais baixo
            dy += min(1.0, max(0.0, (t - start) / 0.6)) * self.size * 0.03
        return dx, dy


class SceneRenderer:
    """Monta a cena uma vez e desenha qualquer instante ``t`` (segundos desde o início da cena)."""

    def __init__(self, spec: SceneSpec, width: int = 1080, height: int = 1920) -> None:
        self.spec = spec
        self.width = width
        self.height = height
        # Mundo ilustrado: cenário redesenhado por quadro (câmera + animações); tema: fundo fixo.
        self.location = location_for(spec.theme, width, height)
        self.base = self.location.frame(0) if self.location else background(width, height, spec.theme).copy()
        self.sprites: list[_Sprite] = []
        self.dim = 0.0  # escurece o cenário por trás (telas de abertura / continua)
        self._speech = [(float(w["start"]), float(w["end"])) for w in spec.words]
        self._walkers: list[tuple[_Sprite, _Actor]] = []  # sombras que acompanham quem anda
        self.focus: tuple[float, float] | None = None  # ponto para onde a câmera se aproxima
        self._build()

    # Layouts ----------------------------------------------------------------------------------
    def _build(self) -> None:
        w, h = self.width, self.height
        ground_y = round(h * 0.68)  # pés do personagem; legenda fica abaixo (zona de ~27% do fundo)
        s = self.spec
        layout = s.layout if s.layout != "checklist" else "prop_focus"
        text = (s.on_screen_text or "").strip()

        if layout == "sources_end":
            block = _sources_block(s.sources, w)
            self.sprites.append(_Sprite(block, w / 2, h * 0.42, entry="pop"))
            return

        if layout == "dialogue":
            self._dialogue(ground_y, text)
            return

        if layout == "phone_message":
            phone = phone_screen(
                s.story.get("message") or text or "...",
                s.story.get("contact") or "Número desconhecido",
                s.story.get("clock") or "",
                s.story.get("photo") or "",
                w,
            )
            self.sprites.append(_Sprite(phone, w / 2, h * 0.4, entry="shake"))
            return

        if layout == "episode_open":
            card = episode_card(
                s.story.get("series") or "", s.story.get("episode") or "", s.story.get("title") or text, w
            )
            self.dim = 0.72
            self.sprites.append(_Sprite(card, w / 2, h * 0.4, entry="zoom", bob=3))
            return

        if layout == "continue_card":
            card = continue_card(
                s.story.get("next") or text, s.story.get("cta") or "", w, credit=s.story.get("credit") or ""
            )
            self.dim = 0.7
            self.sprites.append(_Sprite(card, w / 2, h * 0.4, entry="zoom", bob=3))
            return

        if layout == "title_card":
            if text:
                self.sprites.append(
                    _Sprite(
                        text_block(text, w, plate=True, start_ratio=0.1), w / 2, h * 0.15, entry="pop", bob=4
                    )
                )
            self._character(w * 0.32, ground_y, round(w * 0.44), delay=0.15)
            self._prop(w * 0.73, ground_y - h * 0.2, round(w * 0.38), delay=0.3)
        elif layout == "big_text":
            self.sprites.append(
                _Sprite(
                    text_block(text or "?", w, start_ratio=0.2, max_lines=2),
                    w / 2,
                    h * 0.3,
                    entry="zoom",
                    bob=6,
                )
            )
            self._prop(w / 2, h * 0.5, round(w * 0.46), delay=0.25, bob=14)
        elif layout == "prop_focus":
            if text:
                self.sprites.append(
                    _Sprite(text_block(text, w, start_ratio=0.1), w / 2, h * 0.17, entry="pop")
                )
            self._prop(w / 2, h * 0.43, round(w * 0.6), delay=0.1, bob=16)
        else:  # character_prop
            if text:
                self.sprites.append(
                    _Sprite(text_block(text, w, start_ratio=0.1), w / 2, h * 0.15, entry="pop", delay=0.1)
                )
            left = s.index % 2 == 0  # alterna o lado do personagem a cada cena
            self._character(w * (0.31 if left else 0.69), ground_y, round(w * 0.46))
            self._prop(w * (0.74 if left else 0.26), ground_y - h * 0.21, round(w * 0.38), delay=0.2, bob=14)

    def _dialogue(self, ground_y: float, text: str) -> None:
        """Dois personagens frente a frente; quem fala mexe a boca e ganha o nome em destaque."""
        w, h = self.width, self.height
        s = self.spec
        if text:
            self.sprites.append(_Sprite(text_block(text, w, start_ratio=0.1), w / 2, h * 0.15, entry="pop"))
        size = round(w * 0.42)
        solo = not s.partner  # um personagem só: fica no centro
        people = [
            ("left", s.character, s.emotion, s.name, w * (0.5 if solo else 0.27), False),
            ("right", s.partner, s.partner_emotion, s.partner_name, w * 0.73, True),
        ]
        entry = {"slide": "slide", "zoom": "pop"}.get(s.transition, "pop")
        shade = self.location.shade if self.location is not None else (24, 56, 32)
        motion = {k: set((v or "").split("+")) for k, v in s.motion.items() if k != "move"}
        moves = dict(m.split("=", 1) for m in (s.motion.get("move") or "").split("+") if "=" in m)
        spots = {"center": w * 0.5, "left": w * 0.27, "right": w * 0.73}
        for side, kind, emotion, name, cx, flip in people:
            if not kind:
                continue
            talking = s.speaker == side
            actor = _Actor(
                kind,
                size,
                emotion,
                flip,
                talking,
                seed=(sum(map(ord, name or kind)) % 97) / 9.7,
                side="right" if side == "right" else "left",
                enter=side in motion.get("enter", ()),
                exit=side in motion.get("exit", ()),
                stay=side in motion.get("stay", ()),
                move_dx=spots[moves[side]] - cx if moves.get(side) in spots else 0.0,
            )
            own = "none" if (actor.stay or actor.enter or actor.move_dx) else entry
            closed = character_image(kind, size, False, emotion, flip)
            bottom = ground_y + closed.height * (520 - 487) / 520
            shadow = _Sprite(_ground(round(size * 0.42), shade), cx, ground_y, entry=own)
            body = _Sprite(
                closed,
                cx,
                bottom,
                anchor_bottom=True,
                bob=6 if talking else 2,
                bob_period=1.3 if talking else 2.4,
                entry=own,
                actor=actor,
            )
            self.sprites.append(shadow)
            self.sprites.append(body)
            if actor.enter or actor.exit or actor.move_dx:
                self._walkers.append((shadow, actor))
            if talking and name:
                tag = name_tag(name, w)
                self.sprites.append(
                    _Sprite(
                        tag,
                        cx,
                        bottom - closed.height - tag.height * 0.2,
                        entry="pop",
                        delay=WALK_SECONDS if actor.enter else 0.1,
                    )
                )
        focus = next((p for p in people if p[1] and s.speaker == p[0]), None)
        if focus is not None:  # a câmera chega devagar em quem fala
            self.focus = (focus[4], ground_y - size * 0.9)

    def _character(self, cx: float, foot_y: float, width: int, delay: float = 0.0) -> None:
        if not self.spec.character:
            return
        closed = character_image(self.spec.character, width, mouth_open=False)
        opened = character_image(self.spec.character, width, mouth_open=True)
        # O pé do SVG fica em y≈487 de 520: compensa a margem para apoiar no chão.
        bottom = foot_y + closed.height * (520 - 487) / 520
        if self.location is not None:
            shade = self.location.shade
        else:
            shade = THEMES[self.spec.theme].ground if self.spec.theme in THEMES else (24, 56, 32)
        g = _ground(round(width * 0.42), shade)
        entry = {"slide": "slide", "zoom": "pop"}.get(self.spec.transition, "pop")
        # A sombra entra junto com o personagem (não aparece antes dele no chão).
        self.sprites.append(_Sprite(g, cx, foot_y, delay=delay, entry=entry))
        actor = _Actor(self.spec.character, width, None, False, True, seed=self.spec.index * 0.7)
        self.sprites.append(
            _Sprite(
                closed,
                cx,
                bottom,
                anchor_bottom=True,
                bob=4,
                bob_period=1.6,
                delay=delay,
                entry=entry,
                mouth=(closed, opened),
                actor=actor,
            )
        )

    def _prop(self, cx: float, cy: float, size: int, *, delay: float = 0.0, bob: float = 12) -> None:
        if not self.spec.prop:
            return
        img = prop_image(self.spec.prop, size)
        entry = "zoom" if self.spec.transition == "zoom" else "pop"
        self.sprites.append(_Sprite(img, cx, cy, bob=bob, delay=delay, entry=entry))

    # Desenho ---------------------------------------------------------------------------------
    def speaking(self, t: float) -> bool:
        return any(a <= t < b for a, b in self._speech)

    def mouth_open(self, t: float) -> bool:
        return self.speaking(t) and int(t / MOUTH_FLAP_SECONDS) % 2 == 0

    def frame(self, t: float) -> Image.Image:
        if self.location is not None:
            canvas = self.location.frame(t, 1 if self.spec.index % 2 == 0 else -1)
        else:
            canvas = self.base.copy()
        if self.dim:  # tela de abertura/continua: cenário escurecido por trás do cartão
            if self.location is not None:
                canvas = self.location.finish(canvas, t)
            canvas = Image.blend(canvas, _solid(canvas.size, INK), self.dim)
        for i, sp in enumerate(self.sprites):
            local = t - sp.delay
            if local < 0:
                continue
            img = sp.image
            ax = ay = 0.0
            if sp.actor is not None:
                img = sp.actor.image(t, sp.actor.talking and self.mouth_open(t), self.speaking(t))
                ax, ay = sp.actor.offset(t, self.spec.duration, self.width)
            elif sp.mouth is not None:
                img = sp.mouth[1] if self.mouth_open(t) else sp.mouth[0]
            else:
                walker = next((a for sh, a in self._walkers if sh is sp), None)
                if walker is not None:  # a sombra anda junto (sem pular)
                    ax = walker.offset(t, self.spec.duration, self.width)[0]
            p = local / ENTRY_SECONDS if sp.entry != "none" else 1.0
            scale, alpha, dx = 1.0, 1.0, 0.0
            if p < 1:
                if sp.entry == "pop":
                    scale = max(0.05, _ease_out_back(p))
                elif sp.entry == "zoom":
                    scale = 1.35 - 0.35 * _ease_out_cubic(p)
                    alpha = _ease_out_cubic(p)
                elif sp.entry == "slide":
                    direction = -1 if sp.cx < self.width / 2 else 1
                    dx = direction * (1 - _ease_out_cubic(p)) * self.width * 0.6
            bob = sp.bob * math.sin(2 * math.pi * (t + i * 0.37) / sp.bob_period) if sp.bob else 0.0
            if scale != 1.0:
                img = img.resize(
                    (max(1, round(img.width * scale)), max(1, round(img.height * scale))), Image.BILINEAR
                )
            if alpha < 1.0:
                img = img.copy()
                img.putalpha(img.getchannel("A").point(lambda v, a=alpha: round(v * a)))
            x = sp.cx + dx + ax - img.width / 2
            y = ((sp.bottom - img.height) if sp.anchor_bottom else (sp.bottom - img.height / 2)) + ay
            if sp.entry == "shake" and local < 1.0:  # celular vibrando
                x += math.sin(local * 70) * self.width * 0.012 * (1 - local)
            canvas.paste(img, (round(x), round(y + bob)), img)
        if self.location is not None and not self.dim:
            canvas = self.location.finish(canvas, t)  # noite/relâmpago cobrem também os personagens
        return self._camera(canvas, t)

    def zoom(self, t: float) -> float:
        """Câmera (V-3): aproximação lenta em quem fala; susto/raiva dão um “punch-in” rápido."""
        if self.focus is None:
            return 1.0
        z = 1.0 + 0.06 * _ease_out_cubic(t / max(self.spec.duration, 0.1))
        emotion = (
            self.spec.emotion if self.spec.speaker == "left" else self.spec.partner_emotion
        ) or "neutral"
        if emotion in ("shocked", "angry"):
            r = (t - 0.25) / 0.5
            if 0 <= r:
                z += 0.08 * (_ease_out_cubic(min(1.0, r)) if r < 1 else 1.0)
        return z

    def _camera(self, canvas: Image.Image, t: float) -> Image.Image:
        z = self.zoom(t)
        if z <= 1.001 or self.focus is None:
            return canvas
        w, h = canvas.size
        cw, ch = w / z, h / z
        fx, fy = self.focus
        # vai do centro do quadro até o foco, junto com o zoom (sem pular)
        k = min(1.0, (z - 1.0) / 0.06)
        cx = w / 2 + (fx - w / 2) * 0.55 * k
        cy = h / 2 + (fy - h / 2) * 0.35 * k
        left = min(max(cx - cw / 2, 0), w - cw)
        top = min(max(cy - ch / 2, 0), h - ch)
        box = (round(left), round(top), round(left + cw), round(top + ch))
        return canvas.crop(box).resize((w, h), Image.BILINEAR)


def preview_png(
    spec: SceneSpec, dest: Path, *, at: float | None = None, width: int = 1080, height: int = 1920
) -> Path:
    """Quadro estático da cena (padrão: logo após as entradas, com a boca aberta se houver fala)."""
    renderer = SceneRenderer(spec, width, height)
    if at is None:
        at = min(spec.duration, ENTRY_SECONDS + 0.45)
        for a, b in renderer._speech:  # noqa: SLF001 - escolhe um instante "falando"
            if b > at:
                at = max(at, a)
                break
    dest.parent.mkdir(parents=True, exist_ok=True)
    renderer.frame(at).save(dest, "PNG")
    return dest
