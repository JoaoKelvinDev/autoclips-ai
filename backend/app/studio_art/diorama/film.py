"""Roteiro + tempos da narração → o que existe no mundo, onde a câmera está e quais textos aparecem.

O roteiro (já validado) é uma lista de cenas:

* ``gancho``   — do rosto do protagonista até o mapa visto de cima, título em até 4 linhas;
* ``pedaco``   — a câmera desce num lugar, os itens brotam e o ganho entra no placar na deixa;
* ``momento``  — trecho de história: câmera perto do protagonista (com ou sem ganho/prejuízo);
* ``total``    — vista de cima, soma contando e os descontos aparecendo um a um;
* ``pergunta`` — vista de cima com a pergunta para os comentários.

"Deixas" são as barras ``|`` da narração: o instante em que a palavra seguinte é falada.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

import numpy as np

from app.studio_art.diorama import hud, sets
from app.studio_art.diorama.acting import MOVES, SPEED, blend, effects, matrices, pose
from app.studio_art.diorama.bodies import Body
from app.studio_art.diorama.kinds import KINDS, Plot, Stage
from app.studio_art.diorama.worlds import WORLDS, falling, light, surroundings

SLOT_COLORS = ("#3FAE49", "#D39A2B", "#8E4FA8", "#94602F", "#2F86C5", "#D2504A")
PLOT_W, PLOT_D = 20.0, 17.0
FRONT = 6.6  # distância do centro do lugar até a faixa onde o elenco atua
MOVE = 1.05  # segundos do voo da câmera entre as cenas
COUNT = 0.8  # segundos do placar contando
TURN = 0.28  # segundos para trocar de pose ou virar o corpo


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


@dataclass(slots=True)
class Place:
    """Lugar da história no mapa: centro e giro."""

    x: float
    z: float
    turn: float

    def at(self, dx: float, dz: float) -> tuple[float, float]:
        """Ponto do mapa a partir do centro do lugar (``dz`` positivo = na frente dele)."""
        c, s = math.cos(self.turn), math.sin(self.turn)
        return self.x + c * dx + s * dz, self.z - s * dx + c * dz


@dataclass(slots=True)
class Segment:
    """Um trecho da atuação: o que faz, o que sente e o caminho (se anda)."""

    start: float
    end: float
    do: str
    feel: str
    origin: tuple[float, float]
    goal: tuple[float, float]


@dataclass(slots=True)
class Track:
    who: str
    segs: list[Segment]
    partner: tuple[float, float] | None


def back_out(x: float) -> float:
    x = max(0.0, min(1.0, x)) - 1
    return 1 + 2.7 * x**3 + 1.7 * x**2


def mix(a: str, b: str, k: float) -> str:
    """Mistura duas cores ``#RRGGBB``."""
    pair = ((int(a[i : i + 2], 16), int(b[i : i + 2], 16)) for i in (1, 3, 5))
    return "#" + "".join(f"{round(p + (q - p) * k):02X}" for p, q in pair)


def smooth(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * x * (x * (6 * x - 15) + 10)


class Film:
    def __init__(self, script: dict, beats: list[Beat], size: tuple[int, int]) -> None:
        self.script, self.beats, self.size = script, beats, size
        self.w, self.h = size
        self.k = self.w / 1080
        self.duration = beats[-1].end
        # o mapa muda de história para história, mas é sempre o mesmo para o mesmo roteiro
        mark = f"{script.get('seed', 7)}{script['title']}{[b.scene.get('kind') for b in beats]}"
        self.rng = random.Random(mark)  # noqa: S311 - só decoração
        self.plots = [b for b in beats if b.scene["type"] == "pedaco"]
        self.places = self._layout()
        self.start = (self.rng.uniform(-9, 9), 20.0 if self.places else 0.0)
        self.trail = self._trail()
        side = self.rng.choice((-1, 1))
        self.field_spot = (self.start[0] + side * 15.0, self.start[1] - 1.0)
        self.gains = self._gains()
        self.world = WORLDS[script["world"]]
        self.skies = [light(b.scene["time"], b.scene["weather"]) for b in beats]
        self.bodies = {c["id"]: Body(c["body"]) for c in script["cast"]}
        self.stage = Stage()
        if script.get("scenery"):
            self.world = sets.world_of(self.stage, script["scenery"])
        self._build()
        self.tracks = [self._tracks(b) for b in beats]
        self.shots = [self._shot(b) for b in beats]

    # ------------------------------------------------------------------------------- mapa
    def _layout(self) -> list[Place]:
        """Espalha os lugares pelo mundo, sem grade: cada história tem o seu mapa."""
        places: list[Place] = []
        for i in range(len(self.plots)):
            turn = self.rng.uniform(-0.38, 0.38)
            if not i:
                places.append(Place(self.rng.uniform(-4, 4), 0.0, turn))
                continue
            options, reach = [], 22.0
            while len(options) < 5:
                a, r = self.rng.uniform(-0.35, math.pi + 0.35), self.rng.uniform(reach, reach + 7)
                x, z = places[-1].x + r * math.cos(a), places[-1].z - r * math.sin(a)
                if all(math.hypot(x - p.x, z - p.z) > 21.5 for p in places):
                    options.append((x, z))
                reach += 0.05  # cercado de vizinhos: procura mais longe
            mx, mz = (sum(v) / len(places) for v in zip(*((p.x, p.z) for p in places), strict=True))
            x, z = min(options, key=lambda o: math.hypot(o[0] - mx, (o[1] - mz) * 0.8))  # mapa compacto
            places.append(Place(x, z, turn))
        return places

    def _trail(self) -> list[tuple[float, float]]:
        """Trilha sinuosa: do começo da história até o último lugar."""
        stops = [self.start, *(p.at(0.0, FRONT) for p in self.places)]
        out = [stops[0]]
        for (x0, z0), (x1, z1) in zip(stops, stops[1:], strict=False):
            far = math.hypot(x1 - x0, z1 - z0)
            bend = self.rng.choice((-1, 1)) * self.rng.uniform(0.12, 0.24) * far
            mx, mz = (x0 + x1) / 2 - (z1 - z0) / far * bend, (z0 + z1) / 2 + (x1 - x0) / far * bend
            n = max(2, round(far / 1.3))
            for i in range(1, n + 1):
                k = i / n
                a, b, c = (1 - k) ** 2, 2 * k * (1 - k), k * k
                out.append((a * x0 + b * mx + c * x1, a * z0 + b * mz + c * z1))
        return out

    def _build(self) -> None:
        s, world, rng = self.stage, self.world, self.rng
        s.add(f"slab:{world.ground}", 0, 0, y=-1.0, scale=(900, 0.98, 900))
        xs, zs = zip(*((p.x, p.z) for p in self.places), self.start, strict=True)
        self.middle = ((min(xs) + max(xs)) / 2, (min(zs) + max(zs)) / 2)
        self.extent = (max(xs) - min(xs) + 22, max(zs) - min(zs) + 20)
        for _ in range(26):  # manchas claras: o chão não é uma placa lisa
            x = self.middle[0] + rng.uniform(-60, 60)
            z = self.middle[1] + rng.uniform(-45, 45)
            r = rng.uniform(4, 12)
            tone = mix(world.ground, world.field, rng.uniform(0.25, 0.6))
            s.add(
                f"blob:{tone}",
                x,
                z,
                y=-0.02,
                yaw=rng.uniform(0, 6),
                scale=(r, rng.uniform(0.02, 0.04), r * 0.7),
            )
        for x, z in self.trail:
            r = world.trail * rng.uniform(0.85, 1.15)
            s.add(f"blob:{world.path}", x, z, y=0.0, yaw=rng.uniform(0, 6), scale=(r, 0.055, r))

        hook = next((b for b in self.beats if b.scene["type"] == "gancho"), None)
        for i, beat in enumerate(self.plots):
            place = self.places[i]
            _, ground, build = KINDS[beat.scene["kind"]]
            project = beat.scene.get("set")
            if project:
                ground = project["ground"]
            else:
                ground = mix(ground, world.ground, max(0.35, world.tint))
            for dx, dz, w, d in ((0, -1, 10.5, 7.5), (-4, 1.5, 6.5, 5.5), (4.5, -3, 6.5, 5.5)):
                x, z = place.at(dx, dz)
                s.add(f"blob:{ground}", x, z, y=0.0, yaw=place.turn, scale=(w, 0.045, d))
            # os prédios já estão no mapa desde a abertura; os detalhes brotam na cena do lugar.
            # Em história de dinheiro, tudo nasce na hora do ganho.
            early = None
            if not self.gains:
                early = -10.0 if hook is None else hook.start + (hook.end - hook.start) * 0.35 + 0.25 * i
            grow = min(5.5, max(1.5, (beat.cue(0, 0.75) - beat.start) * 0.92))
            x, z = place.at(0, -1.5)  # a faixa da frente fica livre para o elenco
            opens = self._opens(i, beat)
            plot = Plot(s, x, z, PLOT_W - 1.4, PLOT_D - 4.2, opens, grow, rng, place.turn, early)
            if project:
                sets.plant(plot, project)
            else:
                build(plot)
        # a câmera da abertura começa rente ao chão: nada pode ficar entre ela e o protagonista
        view = [(self.start[0] + 0.25 * k, self.start[1] + k) for k in range(4, 22, 4)]
        spots = [*self.trail, self.field_spot, *view]
        surroundings(s, world, rng, [(p.x, p.z) for p in self.places], spots)
        self._weather()

    def _opens(self, i: int, plot: Beat) -> float:
        """Quando o lugar aparece: na cena dele ou antes, se um momento da história já acontece ali."""
        early = [b.start for b in self.beats if b.scene["type"] == "momento" and b.scene["place"] == i + 1]
        return min([plot.start + 0.45, *(t - 1.5 for t in early)])

    def _weather(self) -> None:
        """Junta as cenas seguidas com o mesmo clima, para a chuva não recomeçar a cada corte."""
        spans: list[list] = []
        for b in self.beats:
            if spans and spans[-1][0] == b.scene["weather"]:
                spans[-1][2] = b.end
            else:
                spans.append([b.scene["weather"], b.start, b.end])
        for weather, start, end in spans:
            falling(self.stage, weather, start, end + 0.3, self.rng)

    def light(self, t: float) -> tuple[float, ...]:
        """Luz do instante: muda aos poucos enquanto a câmera voa para a próxima cena."""
        i = next((k for k, b in enumerate(self.beats) if t < b.end), len(self.beats) - 1)
        k = smooth((t - self.beats[i].start) / MOVE)
        return tuple(a + (b - a) * k for a, b in zip(self.skies[max(0, i - 1)], self.skies[i], strict=True))

    def _clearing(self, beat: Beat, shot: tuple) -> tuple[float, float, float]:
        """(distância, meia largura, 1 ou 0): some o que fica entre a câmera e a cena filmada."""
        kind = beat.scene["type"]
        if kind == "pedaco":
            return 9.5, 11.0, 1.0
        if kind in ("momento", "pergunta") and len(self.beats) > 1:
            return 0.165 * shot[2] + 2.2, 8.0, 1.0
        return 12.0, 11.0, 0.0  # vista de cima: nada precisa sumir

    def hide(self, t: float) -> tuple[float, float, float]:
        i = next((k for k, b in enumerate(self.beats) if t < b.end), len(self.beats) - 1)
        k = smooth((t - self.beats[i].start) / MOVE)
        a = self._clearing(self.beats[max(0, i - 1)], self.shots[max(0, i - 1)])
        b = self._clearing(self.beats[i], self.shots[i])
        return tuple(p + (q - p) * k for p, q in zip(a, b, strict=True))

    # ------------------------------------------------------------------------------- personagens
    def _spot(self, beat: Beat) -> tuple[float, float]:
        """Onde o elenco fica em cada cena."""
        kind, where = beat.scene["type"], beat.scene.get("place")
        if kind == "pedaco":
            return self.places[self.plots.index(beat)].at(-3.6, FRONT)
        if kind == "momento" and isinstance(where, int) and 1 <= where <= len(self.places):
            return self.places[where - 1].at(0.0, FRONT)
        if kind == "momento" and where == "campo":
            return self.field_spot
        if kind == "momento" and where == "estrada":
            return self.trail[len(self.trail) // (2 * max(1, len(self.places)))]
        if kind == "pergunta":  # a despedida é onde a história terminou
            before = [
                b for b in self.beats[: self.beats.index(beat)] if b.scene["type"] in ("pedaco", "momento")
            ]
            if before and before[-1].scene["type"] == "momento":
                return self._spot(before[-1])
            if before:
                return self.places[self.plots.index(before[-1])].at(0.0, FRONT)
        return self.start

    def _width(self, who: str) -> float:
        """Espaço que o personagem ocupa de lado."""
        body = self.bodies[who]
        side = 1.1 + 0.8 * body.spec["torso"] if body.spec["rig"] == "bicho" else 0.8
        return max(body.scale * max(side, 0.75 * body.spec["build"]), 0.8 * body.girth)

    def _tracks(self, beat: Beat) -> list[Track]:
        """Marca o lugar de cada um e o que faz em cada trecho da cena."""
        acts = beat.scene["acts"]
        names = list(dict.fromkeys(a["who"] for a in acts))
        x, z = self._spot(beat)
        gap, spread = 0.45, [self._width(n) for n in names]
        left = (
            -(sum(spread) + gap * (len(names) - 1)) / 2 if beat.scene["type"] != "pedaco" else -spread[0] / 2
        )
        homes = {}
        for i, name in enumerate(names):
            homes[name] = (x + left + spread[i] / 2, z + (0.5 if i % 2 else 0.0))
            left += spread[i] + gap
        tracks = []
        for i, name in enumerate(names):
            mine = [a for a in acts if a["who"] == name]
            starts = [self._part(beat, a["part"], len(mine)) for a in mine]
            here, segs = homes[name], []
            others = [n for n in names if n != name]
            partner = homes[others[0]] if others else None
            for k, act in enumerate(mine):
                t0 = beat.start if k == 0 else max(starts[k], segs[-1].start + 0.4)
                t1 = beat.end if k == len(mine) - 1 else max(starts[k + 1], t0 + 0.4)
                do, start, goal = act["do"], here, here
                if do in MOVES:
                    speed = SPEED[do] * (0.7 + 0.3 * self.bodies[name].spec["energy"])
                    far = min(speed * 1.7, speed * (t1 - t0) * 0.8)
                    if do == "sai":
                        goal = (here[0] + (1 if i or len(names) == 1 else -1) * 14, here[1])
                    elif k == 0:  # entra em cena; quem está à direita vem da direita
                        start = (here[0] + (far if i % 2 else -far), here[1] - 0.4)
                    else:
                        away = -1 if here[0] > homes[name][0] + 0.1 else 1
                        goal = (here[0] + away * min(far, 4.5), here[1])
                elif do == "abraca" and partner:
                    near = (self._width(name) + self._width(others[0])) * 0.43
                    away = 1 if here[0] > partner[0] else -1
                    mutual = any(a["who"] == others[0] and a["do"] == "abraca" for a in acts)
                    middle = (homes[name][0] + partner[0]) / 2 + away * near / 2
                    goal = (middle if mutual else partner[0] + away * near, partner[1])
                segs.append(Segment(t0, t1, do, act["feel"], start, goal))
                here = goal
            tracks.append(Track(name, segs, partner))
        return tracks

    @staticmethod
    def _part(beat: Beat, part: int, count: int) -> float:
        """Começo do trecho ``part`` da narração (os trechos são separados por ``|``)."""
        return beat.start if part <= 1 else beat.cue(part - 2, (part - 1) / max(part, count))

    def actors(self, t: float, cam_yaw: float) -> list[tuple[str, np.ndarray]]:
        """[(malha, matrizes dos ossos)] de quem está em cena, e os efeitos (lágrima, poeira...)."""
        i = next((k for k, b in enumerate(self.beats) if t < b.end), len(self.beats) - 1)
        beat, out = self.beats[i], []
        for n, track in enumerate(self.tracks[i]):
            body = self.bodies[track.who]
            born = beat.start + 0.05 + 0.12 * n
            size = back_out((t - born) / 0.4) * max(0.0, min(1.0, (beat.end - t) / 0.2))
            if t < born or size < 0.02:
                continue
            k = max(j for j, s in enumerate(track.segs) if j == 0 or t >= s.start)
            now = self._moment(body, track, k, t, cam_yaw)
            if k:
                before = self._moment(body, track, k - 1, t, cam_yaw)
                mixed = smooth((t - track.segs[k].start) / TURN)
                turn = (now[1] - before[1] + math.pi) % (2 * math.pi) - math.pi
                now = (blend(before[0], now[0], mixed), before[1] + turn * mixed, *now[2:])
            pose_, yaw, at, moving = now
            bones = matrices(body, pose_, at, yaw, size)
            out.append((f"body:{track.who}", bones))
            seg, scale = track.segs[k], min(1.4, body.scale * 0.7)
            out += effects(seg.do, seg.feel, t - seg.start, bones, cam_yaw, scale, moving)
        return out

    @staticmethod
    def _moment(body: Body, track: Track, k: int, t: float, cam_yaw: float) -> tuple:
        """(pose, giro, posição, andando) do trecho ``k`` no instante ``t``."""
        seg = track.segs[k]
        dx, dz = seg.goal[0] - seg.origin[0], seg.goal[1] - seg.origin[1]
        far = math.hypot(dx, dz)
        speed = SPEED.get(seg.do, 4.0) * (0.7 + 0.3 * body.spec["energy"])
        age = max(0.0, t - seg.start)
        done = min(1.0, age * speed / far) if far > 0.01 else 1.0
        at = (seg.origin[0] + dx * done, seg.origin[1] + dz * done)
        reach = 4 * body.leg * body.scale * (0.75 if seg.do == "corre" else 0.5)
        phase = 2 * math.pi * far * done / reach  # o passo combina com a distância: o pé não patina
        stop = smooth((age - far / speed) / TURN) if far > 0.01 else 1.0
        rest = seg.do if seg.do not in MOVES else ("carrega_parado" if seg.do == "carrega" else "parado")
        face = cam_yaw
        if track.partner:  # vira um pouco para o outro, sem dar as costas para a câmera
            side = math.pi / 2 if track.partner[0] > at[0] else -math.pi / 2
            face += (side - cam_yaw) * (0.62 if seg.do == "abraca" else 0.36)
        elif body.spec["rig"] == "bicho":
            face += 0.7
        still = pose(body, rest, seg.feel, max(0.0, age - far / speed), 0.0, t)
        if stop >= 1:
            return still, face, at, False
        gait = seg.do if seg.do in MOVES else "anda"
        walk = pose(body, gait, seg.feel, age, phase, t)
        way = math.atan2(dx, dz)
        turn = (face - way + math.pi) % (2 * math.pi) - math.pi
        return blend(walk, still, stop), way + turn * stop, at, stop <= 0

    # ------------------------------------------------------------------------------- câmera
    def _shot(self, beat: Beat) -> tuple[float, float, float, float, float]:
        kind = beat.scene["type"]
        if kind == "pedaco":
            i = self.plots.index(beat)
            place = self.places[i]
            yaw, pitch, dist = ((-0.2, 0.74, 49), (0.22, 0.62, 46), (-0.08, 0.82, 51), (0.3, 0.7, 48))[i % 4]
            if project := beat.scene.get("set"):
                dist *= 1 + 0.04 * max(0.0, sets.height(project) - 8)
            return *place.at(0, 0.6), dist, place.turn + yaw, pitch
        if kind == "momento":
            x, z = self._spot(beat)
            return self._close_up(beat, x, z)
        if kind == "pergunta" and len(self.beats) > 1:  # o elenco se despede de perto
            x, z = self._spot(beat)
            return self._close_up(beat, x, z)
        size = max(self.extent[0], self.extent[1] * 0.72)
        return *self.middle, min(150.0, 36 + size * 1.7), self.rng.uniform(-0.35, 0.35), 0.80

    def _close_up(self, beat: Beat, x: float, z: float) -> tuple[float, float, float, float, float]:
        """Plano de cena: cabe o grupo todo; sozinho e emocionado, chega mais perto. O ângulo varia."""
        i = self.beats.index(beat)
        tracks = self.tracks[i]
        wide = sum(self._width(tr.who) + 0.45 for tr in tracks)
        tall = max(self.bodies[tr.who].spec["height"] for tr in tracks)
        tall = 4.5 * (tall / 1.7) ** 0.75
        dist = max(18.0, 3.4 * wide + 6, 3.8 * tall + 2.5)
        yaw, pitch = ((0.24, 0.40), (-0.26, 0.34), (0.06, 0.30), (0.36, 0.46))[i % 4]
        back = 0.165 * dist
        where = beat.scene.get("place")
        if isinstance(where, int) and 1 <= where <= len(self.places):
            yaw += 0.8 * self.places[where - 1].turn  # de frente para o prédio
        return x - back * math.sin(yaw), z - back * math.cos(yaw), dist, yaw, pitch

    def _opening(self, i: int) -> tuple | None:
        beat = self.beats[i]
        return self._close_up(beat, *self._spot(beat)) if beat.scene["type"] == "gancho" else None

    def _follow(self, i: int, t: float) -> float:
        """Desvio da câmera para acompanhar o grupo (menos quem vai embora)."""
        beat = self.beats[i]
        if beat.scene["type"] not in ("momento", "pergunta"):
            return 0.0
        places = []
        for track in self.tracks[i]:
            k = max(j for j, s in enumerate(track.segs) if j == 0 or t >= s.start)
            if track.segs[k].do != "sai":
                places.append(self._moment(self.bodies[track.who], track, k, min(t, beat.end), 0.0)[2][0])
        middle = sum(places) / len(places) if places else self._spot(beat)[0]
        return max(-4.5, min(4.5, 0.85 * (middle - self._spot(beat)[0])))

    def camera(self, t: float) -> tuple[float, float, float, float, float]:
        i = next((k for k, b in enumerate(self.beats) if t < b.end), len(self.beats) - 1)
        beat, shot = self.beats[i], self.shots[i]
        k = smooth((t - beat.start) / MOVE) if i else 1.0
        a = self._drift(self.shots[i - 1], self.beats[i - 1], t, self._opening(i - 1)) if i else shot
        b = self._drift(shot, beat, t, self._opening(i))
        x, z, dist, yaw, pitch = (p + (q - p) * k for p, q in zip(a, b, strict=True))
        x += self._follow(i, t) * k + (self._follow(i - 1, t) * (1 - k) if i else 0.0)
        if i and self.beats[i - 1].scene["type"] == beat.scene["type"] == "pedaco":
            dist += 9 * math.sin(math.pi * k)  # sobe um pouco no caminho entre dois lugares
        return x, z, dist, yaw, pitch

    @staticmethod
    def _drift(shot: tuple, beat: Beat, t: float, near: tuple | None = None) -> tuple:
        """A câmera nunca fica parada: aproxima e gira bem devagar."""
        p = min(1.3, max(0.0, (t - beat.start) / max(1.0, beat.end - beat.start)))
        if near is not None:  # abertura: começa no rosto do protagonista e sobe até ver tudo
            k = smooth((p - 0.3) / 0.5)
            shot = tuple(a + (b - a) * k for a, b in zip(near, shot, strict=True))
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
        number = i + 1 if self.gains else 0  # sem dinheiro na história, é só o nome do lugar
        tag = hud.plot_tag(
            number, s["name"].upper(), s.get("detail") or "", SLOT_COLORS[i % 6], self.k, round(self.w * 0.9)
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
        for tracks in self.tracks:
            for seg in (s for tr in tracks for s in tr.segs):
                if sound_ := {"assusta": "stinger", "cai": "pop", "comemora": "pop"}.get(seg.do):
                    events.append((seg.start + (0.5 if seg.do == "cai" else 0.05), sound_))
        return sorted(events)
