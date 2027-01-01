"""Novela das frutas: planos com diálogo, várias locações, vozes, som ambiente e render em paralelo.

``python -m app.studio_art.brick.fruit_film <história> folha|teste|video <pasta>``
"""

import json
import math
import os
import subprocess  # noqa: S404 - lista de argumentos, sem shell
import sys
import wave
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from app.studio_art.brick import acting, audio, fruit, fruit_sets, people
from app.studio_art.brick.engine import Engine, bounds, casting, visible
from app.studio_art.brick.film import Particles, climate
from app.studio_art.brick.mesh import RX, RY, RZ, Batch, S, T, box, cylinder, tube
from app.studio_art.brick.parts import BALL, FONTS

FPS, SIZE = 30, (1080, 1920)
LEAD, TAIL = 0.14, 0.20
_v = lambda *a: np.array(a, float)
s_, ease = math.sin, acting.ease


# ------------------------------------------------------------------------------- objetos na mão
@lru_cache(None)
def prop(name: str) -> Batch:
    L = Batch()
    if name == "camisa":
        L.add(box(0.46, 0.50, 0.10, 0.05), T(0, 0, 0), "#1d62c9", 1)
        for s in (-1, 1):
            L.add(box(0.18, 0.20, 0.09, 0.04), T(s * 0.28, 0.15, 0) @ RZ(s * 0.5), "#1d62c9", 1)
        L.add(fruit._number("10"), T(0, 0.0, 0.055) @ S(0.24), "#fff8e6", 1)
    elif name == "medalha":
        L.add(tube(((-0.10, 0.22, 0), (0, 0, 0.01), (0.10, 0.22, 0)), 0.018, 6), np.eye(4), "#d8261f", 1)
        L.add(cylinder(0.085, 0.03, 0.01, 24), T(0, -0.06, 0) @ RX(math.pi / 2), "#f0bf3a", 12)
    elif name == "esfregao":
        L.add(cylinder(0.022, 1.65, 0.005, 10), T(0, -1.05, 0), "#c9a26a", 4)
        for i in range(14):
            a = i * 0.449
            L.add(
                box(0.05, 0.26, 0.05, 0.02, 1),
                T(math.sin(a) * 0.09, -1.16, math.cos(a) * 0.09)
                @ RZ(-0.35 * math.sin(a))
                @ RX(-0.35 * math.cos(a)),
                "#e9edf0",
                26,
            )
    elif name == "foto":
        L.add(box(0.30, 0.36, 0.015, 0.006, 1), np.eye(4), "#fbf7ee", 0)
        L.add(box(0.25, 0.25, 0.017, 0.004, 1), T(0, 0.03, 0), "#8fc4e6", 0)
        L.add(BALL, T(0, 0.015, 0.010) @ S(0.15, 0.17, 0.02), "#5da03c", 37)
        for i in range(7):
            L.add(
                tube(
                    ((0, 0, 0), (math.sin(i - 3) * 0.05, 0.05, 0), (math.sin((i - 3) * 0.5) * 0.10, 0.03, 0)),
                    0.006,
                    4,
                ),
                T(0, 0.095, 0.014),
                "#2f7a2a",
                8,
            )
    elif name == "prancheta":
        L.add(box(0.32, 0.42, 0.03, 0.01, 1), np.eye(4), "#8a5a34", 4)
        L.add(box(0.27, 0.35, 0.034, 0.004, 1), T(0, -0.02, 0), "#ffffff", 0)
    elif name == "bola":
        L.add(BALL, S(0.34), "#f7f7f2", 16)
    return L


def pose(a: dict, t: float, dur: float, speaking: bool, voice: float) -> dict:
    """Pose da atuação, com as ações próprias da novela."""
    do, f, feel = a["do"], a["f"], a["feel"]
    base = {
        "sentado": "senta", "bracos_cruzados": "parado", "caminha": "parado", "chuta": "parado", "deitado": "parado", "mopa": "parado",
        "peito": "parado", "estende": "parado", "tosse": "parado", "aplaude": "parado", "continencia": "parado", "discreto": "parado", "prancheta": "segura",
    }.get(do, do)  # fmt: skip
    p = acting.pose(base, t, f, feel, dur)
    p.pop("dz", None)
    up = p.update
    talk = voice if speaking else 0.0
    if do == "caminha":
        w = 7.4
        up(
            {
                **acting._step(t, w, 0.24, f),
                "me": (0.42, 0.78, 0.08 - 0.26 * s_(t * w + f)),
                "md": (-0.42, 0.78, 0.08 + 0.26 * s_(t * w + f)),
                "tronco": (0.05, 0.08 * s_(t * w + f), 0),
                "quadril": (0, 0.02 * abs(s_(t * w + f)), 0),
            }
        )
    elif do in ("sentado", "bracos_cruzados"):
        if do == "sentado":
            up({"quadril": (0, -0.36, 0), "pe": (0.18, -0.20, 0.44), "pd": (-0.18, -0.20, 0.44)})
        cru = {
            "me": (-0.13, 1.00 - (0.30 if do == "sentado" else 0), 0.36),
            "md": (0.13, 1.08 - (0.30 if do == "sentado" else 0), 0.38),
            "rme": RZ(-1.35) @ RX(-0.4),
            "rmd": RZ(1.35) @ RX(-0.4),
        }
        if speaking:
            cru["md"] = (-0.30, 0.86 + 0.10 * s_(t * 6), 0.50)
            cru["rmd"] = RX(-1.75 + 0.25 * s_(t * 8))
        up(cru)
    elif do == "chuta":
        k, q = ease(t / 0.75), (t - 0.75) / 0.30
        if t < 0.75:
            up({**acting._step(t, 12, 0.32, 0, 0, 0.26), "tronco": (0.22, 0, 0)})
        else:
            z = -0.55 + 1.35 * ease(q)
            up(
                {
                    "pd": (-0.12, 0.10 + 0.32 * ease(q), z),
                    "ppd": 0.5 - 0.9 * ease(q),
                    "pe": (0.14, 0, -0.02),
                    "tronco": (0.10 - 0.32 * ease(q), 0.2, 0),
                    "me": (0.62, 1.25, 0.25),
                    "md": (-0.55, 1.0, -0.30),
                }
            )
        up({"brava": 0.25, "sorri": -1, "_anda": k})
    elif do == "deitado":
        up(
            {
                "me": (0.36, 0.80, 0.22),
                "md": (-0.12, 0.92, 0.32),
                "cabeca": (0.30, 0.10 * s_(t * 0.7), 0.05),
                "pe": (0.13, 0, 0),
                "pd": (-0.13, 0, 0),
            }
        )
    elif do == "mopa":
        a_ = s_(t * 3.4)
        up(
            {
                "me": (0.16 + 0.10 * a_, 1.20, 0.42),
                "md": (-0.04 + 0.14 * a_, 0.92, 0.46),
                "rme": RX(-1.5) @ RY(-1.2),
                "rmd": RX(-1.5) @ RY(1.2),
                "prop": T(0.07 + 0.12 * a_, 1.12, 0.46) @ RZ(0.14 + 0.10 * a_) @ RX(-0.16),
                "tronco": (0.10, 0.10 * a_, 0),
            }
        )
    elif do == "peito":
        up(
            {
                "me": (-0.02, 1.08, 0.30),
                "md": (0.03, 1.00, 0.31),
                "rme": RX(-1.6) @ RY(-1.3),
                "rmd": RX(-1.6) @ RY(1.3),
                "tronco": (0.28 + 0.02 * s_(t * 17), 0, 0.05),
                "cabeca": (0.05, 0, 0.10 + 0.02 * s_(t * 21)),
                "pisca": min(p["pisca"], 0.55),
                "brava": -0.35,
            }
        )
    elif do == "estende":
        k = ease(t / 0.4)
        up(
            {
                "md": (-0.40 + 0.14 * k, 0.72 + 0.42 * k, 0.10 + 0.52 * k),
                "rmd": RX(-1.5) @ RY(0.8) if k > 0.4 else None,
                "tronco": (0.16 * k, 0.12 * k, 0),
            }
        )
    elif do == "tosse":
        c = max(0.0, s_(t * 9)) ** 3
        up(
            {
                "md": (-0.06, 1.36, 0.46),
                "rmd": RX(math.pi - 0.6),
                "tronco": (0.20 + 0.10 * c, 0, 0),
                "cabeca": (0.10 + 0.12 * c, 0, 0.05),
                "pisca": min(p["pisca"], 0.6),
                "brava": -0.35,
            }
        )
    elif do == "aplaude":
        a_ = abs(s_(t * 9 + f))
        up(
            {
                "me": (0.05 + 0.14 * a_, 1.22, 0.42),
                "md": (-0.05 - 0.14 * a_, 1.22, 0.42),
                "rme": RX(math.pi - 0.9) @ RY(-1.3),
                "rmd": RX(math.pi - 0.9) @ RY(1.3),
            }
        )
    elif do == "continencia":
        up({"md": (-0.26, 1.74, 0.30), "rmd": RZ(-1.0) @ RX(math.pi - 0.3), "tronco": (-0.05, 0, 0)})
    if do in ("grita", "reza", "comemora", "estende", "oferece", "mostra"):  # olhos abertos (só pisca)
        up({"pisca": acting.pose("parado", t, f, feel, dur)["pisca"]})
    if do in ("fala", "briga", "aponta", "cochicha", "grita", "aponta_cima") and not speaking:
        up({"boca": 0.0})
    if speaking:
        up(
            {
                "boca": max(talk * (1.0 if do != "grita" else 1.25), 0.0),
                "boca_l": 0.86 + 0.22 * s_(t * 13 + f),
                "sobr": p.get("sobr", 0) + 0.35 * talk,
            }
        )
        x, y, z = p.get("cabeca", (0, 0, 0))
        p["cabeca"] = (x + 0.05 * talk * s_(t * 5), y + 0.04 * s_(t * 2.3 + f), z + 0.035 * s_(t * 3.1 + f))
    if a.get("olhar"):
        p["olhar"] = a["olhar"]
    if a.get("cabeca_giro"):
        x, y, z = p.get("cabeca", (0, 0, 0))
        p["cabeca"] = (x + a["cabeca_giro"][1], y + a["cabeca_giro"][0], z)
    if a.get("prop") and p.get("prop") is None:
        x, y, z = p.get("md", (-0.42, 0.72, 0.10))
        p["prop"] = T(x, y - 0.02, z + 0.12)
    return p


# deitado: pé para +x, rosto para cima
LYING = np.array([[0, -1.0, 0, 0], [0, 0, 1.0, 0], [-1.0, 0, 0, 0], [0, 0, 0, 1.0]])


class Film:
    def __init__(self, story: dict, timing: list[dict], size=SIZE, voice=None, samples: int = 0) -> None:  # noqa: ANN001
        self.story, self.shots, self.size, self.samples = story, timing, size, samples
        self.voice = voice or (lambda t: abs(s_(t * 9)) * 0.6)
        self.gpu = None
        self.place_key = None
        self._parts: dict = {}
        self._card: dict = {}

    def _enter(self, key: str) -> None:
        """Troca de locação: monta o cenário e o carrega na placa de vídeo."""
        if key == self.place_key:
            return
        name, *arg = key.split(":")
        p = self.place = getattr(fruit_sets, name)(*[{"noite": True, "dia": False}.get(a, a) for a in arg])
        if self.gpu:
            self.gpu.c.release()
        self.gpu = Engine(*self.size, p.signs.image, self.samples or 20)
        self.lim, self.place_key, self._parts = bounds(p.batch), key, {}
        self.climate = climate(p.look, p.closed)
        self.climate["expo"] *= p.expo
        if p.fire:
            self.gpu.load("fogo", fruit_sets.flame_batch(p))

    def open(self, i: int) -> None:
        s = self.s = self.shots[i]
        self.i, q = i, self.story["shots"][i]
        self.q = q
        self._enter(q["set"])
        self.actors = []
        J, n = Batch(), 0
        for k, a in enumerate([*q["actors"], *q.get("crowd", ())]):
            d = self.story["cast"][a["who"]] if isinstance(a["who"], str) else a["who"]
            a = {"feel": "calmo", "yaw": 0.0, "y": 0.0, "f": (i * 1.7 + k * 2.3) % 6, **a, "d": d}
            self.actors.append(a)
            L = fruit.build(
                d,
                "aponta"
                if a["do"] == "aponta"
                else {
                    "bracos_cruzados": "puxa",
                    "caminha": "parado",
                    "continencia": "comemora",
                    "estende": "comemora",
                    "aplaude": "comemora",
                    "mopa": "puxa",
                    "tosse": "puxa",
                }.get(a["do"], a["do"]),
            )
            if a.get("prop"):
                for m, M, c, kk, _ in prop(a["prop"]).p:
                    L.p.append((m, M, c, kk, people.PROP))
            for m, M, c, kk, o in L.p:
                J.p.append((m, M, c, kk, o + n))
            n += people.NB
        self.gpu.load("gente", J)
        if q.get("bola"):
            self.gpu.load("bola", Batch().add(BALL, S(0.36), "#f7f7f2", 16, 0))
        self.cam = self._camera(q["cam"])
        cams = [self._mix(u, u, u * s["dur"], u * s["dur"]) for u in np.linspace(0, 1, 6)]
        C, R = self.lim
        self.gpu.load("cv", self.place.batch, visible(C, R, cams, self.size[0] / self.size[1]))
        self.gpu.load("cs", self.place.batch, casting(C, R, cams) & ~np.array(self.place.ghost))
        kind = q.get("particles", self.place.particles)
        self.part = None
        if (
            kind == "confete" and q["cam"][0] != "livre"
        ):  # no close, o papel passaria borrado na frente do rosto
            kind = "nenhuma"
        if kind != "nenhuma":
            self.part = self._parts.setdefault(kind, Particles(kind))
            self.gpu.load("part", self.part.batch)
        self.names = [
            "cv",
            "gente",
            *(["bola"] if q.get("bola") else []),
            *(["fogo"] if self.place.fire else []),
            *(["part"] if self.part else []),
        ]
        self.shadows = ["cs", "gente", *(["bola"] if q.get("bola") else [])]
        near = cams[3]["alvo0"]
        self.lights = sorted(self.place.lights, key=lambda k: np.linalg.norm(np.array(k[0]) - near))[:14]

    # ------------------------------------------------------------------------------- câmera
    def _where(self, a: dict, t: float) -> tuple[np.ndarray, float]:
        x, z, yaw = a["x"], a["z"], a["yaw"]
        if a.get("to"):
            t0, t1 = a.get("when", (0.0, self.s["dur"]))
            k = min(1.0, max(0.0, (t - t0) / max(0.1, t1 - t0)))
            k = k if a.get("linear", True) else ease(k)
            x, z = x + (a["to"][0] - x) * k, z + (a["to"][1] - z) * k
        return _v(x, a["y"], z), yaw

    def _camera(self, c):  # noqa: ANN001, ANN202
        if c[0] == "livre":
            _, e0, a0, e1, a1, fov, *more = c
            e0, a0, e1, a1 = (_v(*q) for q in (e0, a0, e1, a1))
            follow = None
            main = [
                q
                for q in self.actors[: len(self.q["actors"])]
                if abs(q["z"]) < 1.2 and q["y"] < 0.5 and q["do"] != "deitado"
            ]
            if self.q.get("say") and len(main) > 1:  # recua até caberem todos no quadro
                f = fov if not isinstance(fov, tuple) else fov[1]
                half = min(1.24, max(abs(q.get("to", (q["x"],))[0] - a1[0]) for q in main) + 0.52)
                need = half / (math.tan(math.radians(f / 2)) * self.size[0] / self.size[1])
                e1 = a1 + (e1 - a1) * max(1.0, need / np.linalg.norm(e1 - a1))
                e0 = a0 + (e0 - a0) * max(1.0, 1.12 * need / np.linalg.norm(e0 - a0))
            f0, f1 = fov if isinstance(fov, tuple) else (fov, fov)
            shake = more[0] if more else 0.0
        else:  # ("close" | "medio" | "busto", quem, lado, {ajustes})
            kind, who, side, *o = c
            o = o[0] if o else {}
            a = next(q for q in self.actors if q["who"] == who)
            pos, yaw = self._where(a, 0.0)
            h = a["d"].get("alto", 1.0)
            dist, y, fov = {"close": (3.15, 1.86, 34), "busto": (4.0, 1.68, 36), "medio": (5.2, 1.42, 38)}[
                kind
            ]
            dist, y = dist * o.get("k", 1.0), (y + o.get("dy", 0)) * h + pos[1]
            if a["do"] == "sentado":
                y -= 0.34
            b = yaw + side
            at = pos + _v(o.get("dx", 0), y, 0)
            d0, d1 = (
                _v(s_(b), o.get("up", 0.05), math.cos(b)),
                _v(
                    s_(b - 0.10 * np.sign(side or 1)),
                    o.get("up", 0.05),
                    math.cos(b - 0.10 * np.sign(side or 1)),
                ),
            )
            e0, e1, a0, a1, f0, f1 = (
                at + d0 * dist,
                at + d1 * dist * o.get("push", 0.86),
                at,
                at + _v(0, 0.02, 0),
                fov,
                fov,
            )
            follow, shake = (a if a.get("to") else None), o.get("shake", 0.0)
        reach = float(max(5.0, np.linalg.norm(e0 - a0) * 1.9)) if c[0] != "livre" or len(c) < 8 else c[7]

        def at_(u: float, t: float) -> dict:
            k = 0.5 * u + 0.5 * ease(u)
            e, a = e0 * (1 - k) + e1 * k, a0 * (1 - k) + a1 * k
            far = float(np.linalg.norm(e - a))
            e = (
                e
                + _v(s_(t * 1.3 + self.i), s_(t * 1.7 + 1) * 0.8, 0) * 0.0035 * far
                + shake * _v(s_(t * 41), s_(t * 37 + 1), 0)
            )
            if follow is not None:
                go = self._where(follow, t)[0] - self._where(follow, 0.0)[0]
                e, a = e + go, a + go
            return {
                "o": e,
                "a": a,
                "fov": f0 + (f1 - f0) * k,
                "foco": far,
                "lente": min(0.030, 0.0085 * far),
                "alc": reach,
            }

        return at_

    def _mix(self, u0: float, u1: float, t0: float, t1: float) -> dict:
        a, b = self.cam(u0, t0), self.cam(u1, t1)
        return {
            "olho0": a["o"],
            "olho1": b["o"],
            "alvo0": a["a"],
            "alvo1": b["a"],
            "fov": a["fov"],
            "foco": a["foco"],
            "lente": a["lente"],
            "alcance": a["alc"],
        }

    # ------------------------------------------------------------------------------- quadro
    def _bones(self, t: float) -> np.ndarray:
        out, s = [], self.s
        who = self.q["say"][0] if self.q.get("say") else None
        for a in self.actors:
            speak = a["who"] == who
            p = pose(a, t, s["dur"], speak, self.voice(s["start"] + t) if speak else 0.0)
            p.pop("_anda", None)
            pos, yaw = self._where(a, t)
            k = a["d"].get("alto", 1.0)
            M = T(*pos) @ (LYING if a["do"] == "deitado" else RY(yaw)) @ S(k)
            out.append(fruit.bones(a["d"], M, p))
        return np.concatenate(out)

    def frame(self, t: float) -> np.ndarray:
        s, g, h = self.s, self.gpu, 0.5 / FPS
        cam = self._mix(t / s["dur"], (t + h) / s["dur"], t, t + h)
        clock = s["start"] + t
        g.animate("gente", self._bones(t), self._bones(t + h))
        if self.q.get("bola"):
            g.animate("bola", *(np.array([self.q["bola"](u)]) for u in (t, t + h)))
        if self.place.fire:
            g.animate(
                "fogo",
                fruit_sets.flame_bones(self.place, clock),
                fruit_sets.flame_bones(self.place, clock + h),
            )
        if self.part:
            g.animate("part", self.part.bones(clock, cam), self.part.bones(clock + h, cam))
        lights = self.lights
        if self.place.fire:  # o fogo tremula
            lights = [
                (p, c, f * (1 + 0.14 * s_(clock * 11 + i * 2) + 0.08 * s_(clock * 23 + i)))
                if c[2] < 0.2
                else (p, c, f)
                for i, (p, c, f) in enumerate(lights)
            ]
        return self._write(g.frame(clock, cam, self.climate, self.names, lights, 0.0, self.shadows), t)

    def _write(self, img: np.ndarray, t: float) -> np.ndarray:
        card, dur = self.q.get("card"), self.s["dur"]
        fade = 1.0
        if self.i == len(self.shots) - 1:
            fade = 1 - ease((t - dur + 0.45) / 0.40)
        if not card and fade >= 1:
            return img
        im = Image.fromarray(img)
        if card:
            W, H = self.size
            if card not in self._card:
                size = 98
                font = ImageFont.truetype(str(FONTS / "Poppins-Black.ttf"), size)
                while font.getlength(card) > 930:
                    size -= 4
                    font = ImageFont.truetype(str(FONTS / "Poppins-Black.ttf"), size)
                q = Image.new("RGBA", (1080, 190))
                d = ImageDraw.Draw(q)
                d.text(
                    (545, 103),
                    card,
                    font=font,
                    fill=(0, 0, 0, 170),
                    anchor="mm",
                    stroke_width=9,
                    stroke_fill=(0, 0, 0, 170),
                )
                d.text(
                    (540, 95),
                    card,
                    font=font,
                    fill="#ffffff",
                    anchor="mm",
                    stroke_width=6,
                    stroke_fill="#15110d",
                )
                self._card[card] = q.resize((W, round(190 * W / 1080)), Image.Resampling.LANCZOS)
            q = self._card[card]
            t0 = self.q.get("card_at", 0.0)
            k = ease((t - t0) / 0.25) * (1 - ease((t - t0 - self.q.get("card_dur", 2.3)) / 0.3))
            if k > 0.01:
                a = q.getchannel("A").point(lambda v: int(v * k))
                im.paste(q, (0, int(H * self.q.get("card_y", 0.13))), a)
        out = np.asarray(im)
        return (out * fade).astype("u1") if fade < 1 else out


# ------------------------------------------------------------------------------- som
def _stretch(x: np.ndarray, n: int) -> np.ndarray:
    F = np.fft.rfft(x)
    G = np.zeros(n // 2 + 1, complex)
    k = min(len(F), len(G))
    G[:k] = F[:k]
    return np.fft.irfft(G, n) * (n / len(x))


def speak(voice: dict, text: str, path: Path) -> np.ndarray:
    """Voz neural com timbre próprio: ``corpo`` < 1 engrossa e > 1 afina, sem mudar a velocidade."""
    from app.services.studio import tts  # noqa: PLC0415

    k = voice.get("corpo", 1.0)
    info = {
        "name": voice["name"],
        "pitch": f"{voice.get('pitch', 0):+d}Hz",
        "rate": round((1 + voice.get("rate", 0) / 100) / k * 100 - 100),
    }
    tts._synthesize_edge(text, path, info, 1.0)
    with wave.open(str(path), "rb") as wf:
        rate = wf.getframerate()
        x = np.frombuffer(wf.readframes(wf.getnframes()), "<i2").astype(float) / 32768
    path.unlink(missing_ok=True)
    tts.words_path(path).unlink(missing_ok=True)
    loud = np.flatnonzero(np.abs(x) > 0.012)
    x = x[max(0, loud[0] - round(rate * 0.02)) : loud[-1] + round(rate * 0.07)]
    x = _stretch(x, int(len(x) * audio.SR / rate / k))
    return x / (np.sqrt((x**2).mean()) + 1e-9) * 0.13 * voice.get("volume", 1.0)


def plan(story: dict, said: list) -> list[dict]:  # noqa: ANN001
    out, t = [], 0.0
    for q, x in zip(story["shots"], said, strict=True):
        talk = len(x) / audio.SR if x is not None else 0.0
        lead = q.get("lead", LEAD)
        dur = max(q.get("dur", 0.0), (lead + talk + q.get("pause", TAIL)) if talk else 0.0)
        dur = round(dur * FPS) / FPS
        out.append({"start": t, "dur": dur, "end": t + dur, "say": t + lead})
        t += dur
    return out


def _ambience(kind: str, d: float) -> tuple[np.ndarray, float]:
    n, r = int(d * audio.SR), np.random.RandomState(3)
    t = np.arange(n) / audio.SR
    hiss = lambda a, b: audio.lowpass(r.randn(n), a) - audio.lowpass(r.randn(n), b)
    if kind in ("torcida", "torcida_longe", "aplauso"):
        x = hiss(1500 if kind == "torcida" else 700, 260) * (
            1 + 0.35 * np.sin(2 * np.pi * 0.7 * t) + 0.2 * np.sin(2 * np.pi * 1.9 * t)
        )
        if kind == "aplauso":
            x = hiss(5000, 900)
            clap = np.zeros(n)
            for i in r.randint(0, max(1, n - 900), int(d * 90)):
                clap[i : i + 900] += np.exp(-np.arange(900) / 130) * r.randn(900) * r.uniform(0.3, 1)
            x = x / x.std() * 0.15 + audio.lowpass(clap, 5200) / (clap.std() + 1e-9)
        return x, {"torcida": 0.040, "torcida_longe": 0.018, "aplauso": 0.035}[kind]
    if kind == "fogo":
        x = hiss(500, 60)
        x = x / x.std()
        for i in r.randint(0, max(1, n - 700), int(d * 22)):
            x[i : i + 700] += np.exp(-np.arange(700) / r.uniform(30, 160)) * r.randn(700) * r.uniform(1, 5)
        return x, 0.030
    if kind == "monitor":
        x = np.zeros(n)
        for a in np.arange(0.2, d, 0.92):
            i = int(a * audio.SR)
            q = np.sin(2 * np.pi * 960 * np.arange(4200) / audio.SR) * np.hanning(4200)
            x[i : i + 4200] += q[: n - i]
        return x * 3.2, 0.016
    if kind == "relogio":
        x = np.zeros(n)
        for a in np.arange(0.3, d, 0.5):
            i = int(a * audio.SR)
            q = np.exp(-np.arange(900) / 90) * np.sin(np.arange(900) * 0.42)
            x[i : i + 900] += q[: n - i]
        return x * 6, 0.012
    if kind == "noite":  # grilos
        return np.sin(2 * np.pi * 4300 * t) * np.clip(np.sin(2 * np.pi * 17 * t), 0, 1) * (
            np.sin(2 * np.pi * 0.9 * t) > 0.1
        ), 0.007
    return hiss({"rua": 900, "tv": 1300}.get(kind, 420), 120), {"rua": 0.010, "tv": 0.007}.get(kind, 0.007)


def soundtrack(story: dict, shots: list[dict], said: list) -> tuple[np.ndarray, np.ndarray]:  # noqa: ANN001
    """(voz sozinha, mixagem completa)."""
    n = int(shots[-1]["end"] * audio.SR)
    voice = np.zeros(n)
    for s, x in zip(shots, said, strict=True):
        if x is not None:
            i = int(s["say"] * audio.SR)
            m = min(len(x), n - i)
            voice[i : i + m] += x[:m]
    env = audio.lowpass(np.abs(voice), 3.0)
    duck = 1 - 0.50 * np.clip(env / (env.max() + 1e-9) * 2.2, 0, 1)
    bed = np.zeros(n)
    marks = [*story["music"], (len(shots), "")]
    for (a, mood), (b, _) in zip(marks, marks[1:], strict=False):
        i, j = int(shots[a]["start"] * audio.SR), int(shots[b - 1]["end"] * audio.SR)
        x = audio.music(mood, (j - i) / audio.SR + 0.01)[: j - i]
        k = min(int(0.25 * audio.SR), len(x) // 2)
        x[:k] *= np.linspace(0, 1, k)
        x[-k:] *= np.linspace(1, 0, k)
        bed[i : i + len(x)] += x
    amb, i = np.zeros(n), 0
    keys = [q["set"] for q in story["shots"]]
    while i < len(shots):  # um ambiente por locação
        j = i
        while j + 1 < len(shots) and keys[j + 1] == keys[i]:
            j += 1
        kind = story["ambience"][keys[i]]
        a, b = int(shots[i]["start"] * audio.SR), min(n, int(shots[j]["end"] * audio.SR))
        x, g = _ambience(kind, (b - a) / audio.SR)
        x = x[: b - a] / ((x.std() if kind not in ("monitor", "relogio") else 1) + 1e-9) * g
        k = min(int(0.10 * audio.SR), len(x) // 2)
        x[:k] *= np.linspace(0, 1, k)
        x[-k:] *= np.linspace(1, 0, k)
        amb[a : a + len(x)] += x
        i = j + 1
    out = voice * 0.92 + bed * duck * 0.62 + amb * 0.85
    for s, q in zip(shots, story["shots"], strict=True):
        for kind, at, gain in q.get("fx", ()):
            x, g = audio.effect(kind)
            i = max(0, int((s["start"] + at) * audio.SR))
            m = min(len(x), n - i)
            if m > 0:
                out[i : i + m] += x[:m] * g * gain / (np.abs(x).max() + 1e-9)
    out = np.tanh(out * 1.05)
    out *= 0.89 / (np.abs(out).max() + 1e-9)
    f = int(0.45 * audio.SR)
    out[-f:] *= np.linspace(1, 0, f)
    return voice, out


# ------------------------------------------------------------------------------- produção
def _load(name: str) -> dict:
    from app.studio_art.brick import fruit_stories  # noqa: PLC0415

    return getattr(fruit_stories, name)()


def _guess(story: dict) -> list:
    return [
        np.zeros(int(len(q["say"][1]) * 0.066 * audio.SR)) if q.get("say") else None for q in story["shots"]
    ]


def sheet(name: str, dest: Path, size=(324, 576), at=(0.55,), only=None, cols=8) -> None:  # noqa: ANN001, PLR0913
    story = _load(name)
    film = Film(story, plan(story, _guess(story)), size, samples=10)
    ims = []
    for i, s in enumerate(film.shots):
        if only is None or i in only:
            film.open(i)
            ims += [film.frame(s["dur"] * u).copy() for u in at]
    ims += [np.zeros_like(ims[0])] * (-len(ims) % cols)
    Image.fromarray(np.vstack([np.hstack(ims[i : i + cols]) for i in range(0, len(ims), cols)])).save(
        dest, quality=88
    )


def _encode(folder: Path, i: int, size) -> subprocess.Popen:  # noqa: ANN001
    args = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{size[0]}x{size[1]}", "-r", str(FPS), "-i", "-",
            "-c:v", "libx264", "-preset", "fast", "-crf", "15", "-pix_fmt", "yuv420p", str(folder / f"plano_{i:02d}.mp4")]  # fmt: skip
    return subprocess.Popen(args, stdin=subprocess.PIPE)  # noqa: S603, S607


def work(name: str, folder: Path, todo: list[int]) -> None:
    job = json.loads((folder / "tempos.json").read_text(encoding="utf-8"))
    film = Film(
        _load(name),
        job["shots"],
        tuple(job["size"]),
        audio.envelope(np.load(folder / "voz.npy")),
        job["samples"],
    )
    for i in todo:
        film.open(i)
        with _encode(folder, i, film.size) as proc:
            for f in range(round(film.shots[i]["dur"] * FPS)):
                proc.stdin.write(film.frame(f / FPS).tobytes())
        if proc.returncode:
            raise SystemExit(f"FFmpeg falhou no plano {i}")
        print("plano", i, "pronto", flush=True)


def record(name: str, folder: Path) -> tuple[dict, list]:
    """Grava as vozes (guardadas pelo texto: só refaz a fala que mudou)."""
    import hashlib  # noqa: PLC0415

    story = _load(name)
    cache = folder / "vozes"
    cache.mkdir(parents=True, exist_ok=True)

    def one(q: dict):  # noqa: ANN202
        if not q.get("say"):
            return None
        who, text = q["say"]
        voice = story["voices"][story["cast"][who]["voz"]]
        key = hashlib.sha256(json.dumps([voice, text], sort_keys=True).encode()).hexdigest()[:16]
        path = cache / f"{key}.npy"
        if not path.exists():
            np.save(path, speak(voice, text, cache / f"{key}.wav"))
        return np.load(path)

    with ThreadPoolExecutor(4) as pool:
        return story, list(pool.map(one, story["shots"]))


def render(name: str, folder: Path, size=SIZE, samples: int = 0, workers: int = 3) -> Path:  # noqa: ANN001
    folder.mkdir(parents=True, exist_ok=True)
    story, said = record(name, folder)
    shots = plan(story, said)
    voice, mix = soundtrack(story, shots, said)
    np.save(folder / "voz.npy", voice)
    with wave.open(str(folder / "som.wav"), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(audio.SR)
        wf.writeframes((mix * 32767).astype("<i2").tobytes())
    (folder / "tempos.json").write_text(
        json.dumps({"shots": shots, "size": size, "samples": samples}), encoding="utf-8"
    )
    loads = [[0.0, []] for _ in range(workers)]
    for i in sorted(range(len(shots)), key=lambda i: -shots[i]["dur"]):
        w = min(loads, key=lambda q: q[0])
        w[0] += shots[i]["dur"] + 0.6
        w[1].append(i)
    env = {**os.environ, "SHIM_MCCOMPAT": "0x800000001", "PYTHONIOENCODING": "utf-8"}
    procs = [
        subprocess.Popen(  # noqa: S603
            [
                sys.executable,
                "-m",
                "app.studio_art.brick.fruit_film",
                name,
                "planos",
                str(folder),
                ",".join(map(str, sorted(todo))),
            ],
            env=env,
        )
        for _, todo in loads
    ]
    if any([p.wait() for p in procs]):
        raise SystemExit("A filmagem falhou.")
    (folder / "lista.txt").write_text(
        "".join(f"file 'plano_{i:02d}.mp4'\n" for i in range(len(shots))), encoding="utf-8"
    )
    final = folder / "video.mp4"
    args = ["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", "lista.txt", "-i", "som.wav", "-af", "loudnorm=I=-15:TP=-1.5,alimiter=limit=0.84:level=false",
            "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-shortest", "-movflags", "+faststart", final.name]  # fmt: skip
    subprocess.run(args, cwd=folder, check=True)  # noqa: S603
    for f in folder.glob("plano_*.mp4"):
        f.unlink()
    return final


def main() -> None:
    name, mode, folder = sys.argv[1], sys.argv[2], Path(sys.argv[3])
    if mode == "planos":
        work(name, folder, [int(x) for x in sys.argv[4].split(",")])
    elif mode == "folha":
        only = [int(x) for x in sys.argv[4].split(",")] if len(sys.argv) > 4 else None
        sheet(name, folder / f"{name}.jpg", only=only)
    elif mode == "teste":
        print(render(name, folder, (540, 960), 7))
    else:
        print(render(name, folder))


if __name__ == "__main__":
    main()
