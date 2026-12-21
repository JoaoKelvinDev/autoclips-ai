"""Roteiro + tempos da narração → o que existe no terreno, onde a câmera está e quais textos aparecem.

O roteiro (já validado) é uma lista de cenas:

* ``gancho``   — terreno vazio visto de cima, título em até 4 linhas; o terreno se divide na última deixa;
* ``pedaco``   — a câmera desce num pedaço, os itens brotam e o ganho entra no placar na deixa;
* ``momento``  — trecho de história: câmera perto do protagonista (com ou sem ganho/prejuízo);
* ``total``    — vista de cima, soma contando e os descontos aparecendo um a um;
* ``pergunta`` — vista de cima com a pergunta para os comentários.

"Deixas" são as barras ``|`` da narração: o instante em que a palavra seguinte é falada.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

from app.studio_art.diorama import hud
from app.studio_art.diorama.kinds import DRIVE, IDLE, KINDS, SWAY, WALK, Plot, Stage

SLOT_COLORS = ("#3FAE49", "#D39A2B", "#8E4FA8", "#94602F", "#2F86C5", "#D2504A")
PLOT_W, PLOT_D = 20.0, 17.0
MOVE = 0.95  # segundos do voo da câmera entre as cenas
COUNT = 0.8  # segundos do placar contando
PERSON = 1.7


@dataclass(slots=True)
class Beat:
    """Cena com os tempos reais (segundos do vídeo)."""

    scene: dict
    start: float
    end: float
    cues: list[float] = field(default_factory=list)

    def cue(self, i: int, default: float) -> float:
        """Instante da i-ésima deixa ou, sem ela, uma fração da cena."""
        return self.cues[i] if i < len(self.cues) else self.start + (self.end - self.start) * default


def back_out(x: float) -> float:
    x = max(0.0, min(1.0, x)) - 1
    return 1 + 2.7 * x**3 + 1.7 * x**2


def smooth(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * x * (x * (6 * x - 15) + 10)


class Film:
    def __init__(self, script: dict, beats: list[Beat], size: tuple[int, int]) -> None:
        self.script, self.beats, self.size = script, beats, size
        self.w, self.h = size
        self.k = self.w / 1080
        self.duration = beats[-1].end
        self.rng = random.Random(script.get("seed", 7))  # noqa: S311 - só decoração
        self.plots = [b for b in beats if b.scene["type"] == "pedaco"]
        n = len(self.plots)
        cols, rows = (1 if n <= 1 else 2), max(1, math.ceil(n / 2))
        self.field_w, self.field_d = cols * PLOT_W, rows * PLOT_D
        self.cells = [self._cell(i, n) for i in range(max(1, n))]
        self.gate_x = 0.0
        self.gains = self._gains()
        self.stage = Stage()
        self._build()
        self.shots = [self._shot(b) for b in beats]

    # ------------------------------------------------------------------------------- terreno
    def _cell(self, i: int, n: int) -> tuple[float, float, float]:
        """(centro x, centro z, largura): começa perto da estrada; pedaço ímpar no fim ocupa a linha toda."""
        row, col = divmod(i, 2)
        z = self.field_d / 2 - PLOT_D * (row + 0.5)
        if n % 2 and i == n - 1:
            return 0.0, z, self.field_w
        return (col - 0.5) * PLOT_W, z, PLOT_W

    def _build(self) -> None:
        s, half_w, half_d = self.stage, self.field_w / 2, self.field_d / 2
        road = half_d + 6.5
        s.add("slab:#84CC4E", 0, 0, y=-1.0, scale=(700, 0.98, 700))
        s.add("slab:#A5DE68", 0, 0, y=-0.02, scale=(self.field_w, 0.05, self.field_d))
        s.add("slab:#D8AE6C", 0, road, y=-0.02, scale=(700, 0.06, 5.5))
        s.add("slab:#D8AE6C", self.gate_x, half_d + 2, y=-0.02, scale=(4, 0.055, 5))

        divide = self._divide_time()
        for i in range(int(self.field_w // 2)):
            x = -half_w + 1 + 2 * i
            s.add("fence", x, -half_d)
            if abs(x - self.gate_x) > 2:
                s.add("fence", x, half_d)
        for i in range(int(self.field_d // 2)):
            for x in (-half_w, half_w):
                s.add("fence", x, half_d - 1 - 2 * i, yaw=math.pi / 2)
        if len(self.plots) > 1:
            last_wide = len(self.plots) % 2 == 1
            depth = self.field_d - (PLOT_D if last_wide else 0)
            for i in range(int(depth // 2)):
                s.add("fence", 0, half_d - 1 - 2 * i, yaw=math.pi / 2, birth=divide + 0.6 * i / (depth / 2))
            for row in range(1, math.ceil(len(self.plots) / 2)):
                for i in range(int(self.field_w // 2)):
                    x = -half_w + 1 + 2 * i
                    s.add("fence", x, half_d - PLOT_D * row, birth=divide + 0.3 + abs(x) / half_w * 0.6)

        for i, beat in enumerate(self.plots):
            cx, cz, width = self.cells[i]
            _, ground, build = KINDS[beat.scene["kind"]]
            born = divide + 0.9 + 0.18 * i
            s.add(f"slab:{ground}", cx, cz, y=0.0, scale=(width - 0.3, 0.06, PLOT_D - 0.3), birth=born)
            grow = min(5.5, max(1.5, (beat.cue(0, 0.75) - beat.start) * 0.92))
            # a faixa da frente fica livre para o protagonista
            build(Plot(s, cx, cz - 1.5, width - 1.4, PLOT_D - 4.2, beat.start + 0.45, grow, self.rng))
        self._scatter(road)
        self._people()

        for beat in self.beats:  # um caminhão passa na estrada quando a câmera está no alto
            if beat.scene["type"] in ("total", "pergunta"):
                motion = (DRIVE, 0, 7.5, 0)
                s.add(
                    "truck",
                    -half_w - 6,
                    road,
                    yaw=math.pi / 2,
                    scale=1.5,
                    birth=beat.start + 0.3,
                    motion=motion,
                )
                break

    def _divide_time(self) -> float:
        hook = next((b for b in self.beats if b.scene["type"] == "gancho"), None)
        if hook is None:
            return -10.0
        return hook.cues[-1] if hook.cues else hook.cue(0, 0.5)

    def _scatter(self, road: float) -> None:
        half_w, half_d, placed = self.field_w / 2 + 4, self.field_d / 2 + 4, []
        for _ in range(900):
            x, z = self.rng.uniform(-75, 75), self.rng.uniform(-95, road + 45)
            if (abs(x) < half_w and abs(z) < half_d) or abs(z - road) < 6 or abs(x) < 4 and z > 0:
                continue
            if any((x - a) ** 2 + (z - b) ** 2 < 22 for a, b in placed):
                continue
            placed.append((x, z))
            mesh = self.rng.choice(("tree", "tree", "tree2", "bush"))
            motion = (SWAY, x + z, 0.012, 0)
            scale, yaw = self.rng.uniform(0.85, 1.45), self.rng.uniform(0, 6)
            self.stage.add(mesh, x, z, yaw=yaw, scale=scale, motion=motion)
            if len(placed) >= 170:
                break

    # ------------------------------------------------------------------------------- protagonista
    def _spot(self, beat: Beat) -> tuple[float, float]:
        """Onde o protagonista para em cada cena."""
        half_d, kind = self.field_d / 2, beat.scene["type"]
        if kind == "pedaco":
            cx, cz, width = self.cells[self.plots.index(beat)]
            return cx - width / 2 + 4.6, cz + PLOT_D / 2 - 1.9
        if kind == "momento":
            place = beat.scene.get("place", "porteira")
            if isinstance(place, int) and 1 <= place <= len(self.plots):
                cx, cz, _ = self.cells[place - 1]
                return cx, cz + PLOT_D / 2 - 1.9
            return {"estrada": (-5.0, half_d + 6.5), "campo": (3.6, half_d - 1.9)}.get(
                place, (self.gate_x, half_d + 2.2)
            )
        return self.gate_x + 0.5, half_d + 2.6

    def _people(self) -> None:
        who = self.script["protagonist"]
        mesh = "person:" + ",".join((who["shirt"], who["pants"], who["skin"], who["hat"], who["hair"]))
        for beat in self.beats:
            x, z = self._spot(beat)
            seconds = 1.5
            # chega andando pela esquerda; nas vistas de cima, sobe pela estrada até a porteira
            vx, vz = (0.0, -2.6) if beat.scene["type"] in ("gancho", "total", "pergunta") else (2.4, 0.5)
            self.stage.add(
                mesh,
                x - vx * seconds,
                z - vz * seconds,
                scale=PERSON,
                birth=beat.start + 0.05,
                death=beat.end,
                motion=(WALK, seconds, vx, vz),
            )
            friend = beat.scene.get("friend")
            if friend:
                look = ",".join(
                    (friend["shirt"], friend["pants"], friend["skin"], friend["hat"], friend["hair"])
                )
                self.stage.add(
                    f"person:{look}",
                    x + 3.4,
                    z,
                    yaw=-0.7,
                    scale=PERSON,
                    birth=beat.start + 0.5,
                    death=beat.end,
                    motion=(IDLE, 1.0, 0, 0),
                )

    # ------------------------------------------------------------------------------- câmera
    def _shot(self, beat: Beat) -> tuple[float, float, float, float, float]:
        kind = beat.scene["type"]
        if kind == "pedaco":
            cx, cz, width = self.cells[self.plots.index(beat)]
            return cx, cz + 0.6, 50.0 * max(1.0, width / PLOT_W * 0.75), -0.20, 0.78
        if kind == "momento":
            x, z = self._spot(beat)
            x += 1.2 if beat.scene.get("friend") else 0.0
            return x, z - 5.0, 30.0, 0.24, 0.42
        size = max(self.field_w, self.field_d * 0.72)
        return 0.0, 1.0, 36 + size * 2.05, -0.30, 0.86

    def camera(self, t: float) -> tuple[float, float, float, float, float]:
        i = next((k for k, b in enumerate(self.beats) if t < b.end), len(self.beats) - 1)
        beat, shot = self.beats[i], self.shots[i]
        k = smooth((t - beat.start) / MOVE) if i else 1.0
        a = self._drift(self.shots[i - 1], self.beats[i - 1], t) if i else shot
        b = self._drift(shot, beat, t)
        x, z, dist, yaw, pitch = (p + (q - p) * k for p, q in zip(a, b, strict=True))
        if i and self.beats[i - 1].scene["type"] == beat.scene["type"] == "pedaco":
            dist += 9 * math.sin(math.pi * k)  # sobe um pouco no caminho entre dois pedaços
        return x, z, dist, yaw, pitch

    @staticmethod
    def _drift(shot: tuple, beat: Beat, t: float) -> tuple:
        """A câmera nunca fica parada: aproxima e gira bem devagar."""
        p = min(1.3, max(0.0, (t - beat.start) / max(1.0, beat.end - beat.start)))
        x, z, dist, yaw, pitch = shot
        return x, z, dist * (1.04 - 0.09 * p), yaw + 0.10 * (p - 0.5), pitch

    # ------------------------------------------------------------------------------- placar e textos
    def _gains(self) -> list[tuple[float, float]]:
        """(instante, valor) de cada ganho ou prejuízo."""
        return [
            (b.cue(0, 0.75), float(b.scene["value"]))
            for b in self.beats
            if b.scene["type"] in ("pedaco", "momento") and b.scene.get("value")
        ]

    def total_at(self, t: float) -> float:
        return sum(v * smooth((t - at) / COUNT) for at, v in self.gains if t >= at)

    def sprites(self, t: float) -> list[tuple]:
        beat = next((b for b in self.beats if t < b.end), self.beats[-1])
        out = getattr(self, f"_hud_{beat.scene['type']}")(beat, t)
        return out + self._hud_score(t)

    def _pop(self, img, y: float, t: float, at: float, end: float | None = None) -> tuple:  # noqa: ANN001
        """Imagem centralizada em ``y`` (fração da altura) que salta em ``at`` e some em ``end``."""
        scale = back_out((t - at) / 0.32) if t >= at else 0.0
        if end is not None:
            scale *= max(0.0, min(1.0, (end - t) / 0.18))
        return img, self.w / 2, y * self.h, scale, 1.0

    def _stack(self, lines: list[dict], times: list[float], t: float, end: float, y: float = 0.085) -> list:
        out = []
        for line, at in zip(lines, times, strict=False):
            size = round((104 if line.get("big") else 64) * self.k)
            color = hud.TEXT_COLORS.get(line.get("color", "branco"), "#FFFFFF")
            img = hud.outlined(line["text"], size, color, round(self.w * 0.9))
            half = img.height / 2 / self.h
            out.append(self._pop(img, y + half, t, at, end))
            y += 2 * half + 0.006
        return out

    def _hud_gancho(self, beat: Beat, t: float) -> list:
        lines = beat.scene.get("lines") or []
        times = [beat.start + 0.15] + [beat.cue(i, 0.3 + 0.2 * i) for i in range(len(lines))]
        return self._stack(lines, times, t, beat.end)

    def _hud_momento(self, beat: Beat, t: float) -> list:
        lines = beat.scene.get("lines") or []
        # com ganho/prejuízo, a 1ª deixa é a do valor; as linhas seguem as deixas normalmente
        times = [beat.start + 0.3] + [beat.cue(i, 0.35 + 0.2 * i) for i in range(len(lines))]
        return self._stack(lines, times, t, beat.end) + self._hud_gain(beat, t, 0.20)

    def _hud_pedaco(self, beat: Beat, t: float) -> list:
        i, s = self.plots.index(beat), beat.scene
        tag = hud.plot_tag(
            i + 1, s["name"].upper(), s.get("detail") or "", SLOT_COLORS[i % 6], self.k, round(self.w * 0.9)
        )
        return [self._pop(tag, 0.115, t, beat.start + 0.5, beat.end)] + self._hud_gain(beat, t, 0.235)

    def _hud_gain(self, beat: Beat, t: float, y: float) -> list:
        value, at = beat.scene.get("value"), beat.cue(0, 0.75)
        if not value or not at <= t < at + 1.7:
            return []
        text = f"{'+ ' if value > 0 else ''}{hud.money(value, self.script['counter']['prefix'])}"
        fill = "#23A047" if value > 0 else "#E02D2D"
        img = hud.pill(text, round(64 * self.k), fill, "#FFFFFF", round(self.w * 0.8), "#FFFFFF")
        rise = 0.02 * (t - at)
        return [self._pop(img, y - rise, t, at, at + 1.7)]

    def _hud_total(self, beat: Beat, t: float) -> list:
        s, k = beat.scene, self.k
        final = self.total_at(beat.start)
        shown = final * smooth((t - beat.start - 0.4) / 1.3)
        value = hud.money(shown, self.script["counter"]["prefix"])
        color = "#FF3B30" if final < 0 else "#FFD21F"
        label = hud.outlined(self.script["counter"]["label"], round(52 * k), "#FFFFFF", round(self.w * 0.9))
        big = hud.outlined(value, round(118 * k), color, round(self.w * 0.9))
        out = [
            self._pop(label, 0.085, t, beat.start + 0.25, beat.end),
            self._pop(big, 0.14, t, beat.start + 0.35, beat.end),
        ]
        cue = 0
        if s.get("tag"):
            tag = hud.pill(s["tag"].upper(), round(44 * k), "#FFFFFF", hud.INK, round(self.w * 0.9))
            out.append(self._pop(tag, 0.202, t, beat.cue(0, 0.35), beat.end))
            cue = 1
        chips = [
            hud.pill(f"- {c}", round(38 * k), "#E02D2D", "#FFFFFF", round(self.w * 0.44))
            for c in s.get("chips") or []
        ]
        for j in range(0, len(chips), 2):  # duas por linha
            row = chips[j : j + 2]
            x = self.w / 2 - (sum(c.width for c in row) + 14 * k * (len(row) - 1)) / 2
            for m, chip in enumerate(row):
                at = beat.cue(cue + j + m, 0.5 + 0.1 * (j + m))
                scale = back_out((t - at) / 0.3) if t >= at else 0.0
                y = (0.252 + 0.043 * (j // 2)) * self.h
                out.append((chip, x + chip.width / 2, y, scale * min(1.0, (beat.end - t) / 0.18), 1.0))
                x += chip.width + 14 * k
        return out

    def _hud_pergunta(self, beat: Beat, t: float) -> list:
        limit = round(self.w * 0.9)
        img = hud.pill(beat.scene["text"], round(62 * self.k), "#E02D2D", "#FFFFFF", limit, "#FFFFFF")
        bounce = 1 + 0.025 * math.sin(t * 7)
        sprite = self._pop(img, 0.13, t, beat.start + 0.3)
        return [(*sprite[:3], sprite[3] * bounce, 1.0)]

    def _hud_score(self, t: float) -> list:
        first = min((b.start for b in self.beats if b.scene.get("value")), default=None)
        if first is None or t < first + 0.3:
            return []
        counter = self.script["counter"]
        slots = tuple(
            (hud.short(b.scene.get("value") or 0) if t >= b.cue(0, 0.75) else "", SLOT_COLORS[i % 6])
            for i, b in enumerate(self.plots)
        )
        total = self.total_at(t)
        text = hud.money(total, counter["prefix"])
        width = round(self.w * 0.86)
        note = counter.get("note") or ""
        img = hud.scoreboard(counter["label"], text, note, slots, width, self.k, total < 0)
        slide = 1 - smooth((t - first - 0.3) / 0.4)
        return [(img, self.w / 2 - 0.02 * self.w, (0.845 + 0.25 * slide) * self.h, 1.0, 1.0)]

    def sfx(self) -> list[tuple[float, str]]:
        events = [(b.start, "whoosh") for b in self.beats[1:]]
        events += [(at, "coin" if v > 0 else "stinger") for at, v in self.gains]
        for b in self.beats:
            if b.scene["type"] in ("gancho", "total"):
                events += [(c, "pop") for c in b.cues]
            elif b.scene["type"] == "pergunta":
                events.append((b.start + 0.3, "pop"))
        return sorted(events)
