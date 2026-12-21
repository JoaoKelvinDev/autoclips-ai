"""Atuação: ação + emoção + tempo → pose do esqueleto (``bodies.BONES``) em cada quadro.

As poses são dicionários de ângulos (radianos) e fatores; o que não aparece vale o repouso. Misturar duas
poses é interpolar os números, então toda troca de ação é suave. Também saem daqui as lágrimas, corações,
poeira e confete.
"""

from __future__ import annotations

import math
from functools import lru_cache

import numpy as np

from app.studio_art.diorama.bodies import BONES, INDEX, Body
from app.studio_art.diorama.mesh import WHITE, Mesh, rgb

ACTIONS = {
    "parado": "fica parado, respirando",
    "anda": "anda",
    "corre": "corre",
    "carrega": "anda carregando o objeto dele",
    "sai": "vai embora",
    "fala": "conversa, gesticulando",
    "aponta": "aponta para algo",
    "acena": "acena com a mão",
    "abraca": "chega perto e abraça quem está com ele",
    "comemora": "pula de braços para cima",
    "danca": "dança",
    "ri": "gargalha",
    "chora": "chora com as mãos no rosto",
    "desanima": "ombros caídos, balança a cabeça",
    "pensa": "mão no queixo",
    "procura": "procura em volta",
    "assusta": "leva um susto",
    "treme": "treme de medo ou frio",
    "cai": "tropeça e cai",
    "senta": "senta no chão",
    "ajoelha": "ajoelha",
    "dorme": "deita e dorme",
    "trabalha": "martela, cava ou mexe em algo",
    "empurra": "empurra com força",
    "mostra": "ergue o objeto dele para todos verem",
}
FEELS = {
    "calma": {"smile": 0.35},
    "alegria": {"smile": 1.0, "lift": 0.4},
    "amor": {"smile": 0.9, "lift": 0.3, "eye": 0.85},
    "tristeza": {"smile": -0.9, "brow": 0.8, "eye": 0.75, "hpitch": 0.18},
    "raiva": {"smile": -0.7, "brow": -1.0, "eye": 0.8, "spine": 0.08},
    "medo": {"smile": -0.6, "brow": 0.9, "lift": 0.6, "eye": 1.2, "open": 0.25},
    "surpresa": {"open": 0.8, "lift": 1.0, "eye": 1.3, "smile": 0.0},
    "coragem": {"smile": 0.2, "brow": -0.55, "spine": -0.05, "hpitch": -0.08},
}
MOVES = ("anda", "corre", "carrega", "sai")
SPEED = {"anda": 2.6, "carrega": 2.2, "sai": 3.0, "corre": 6.0}
_ONE = ("eye", "squash")  # fatores: o repouso é 1

Pose = dict[str, float]


def blend(a: Pose, b: Pose, k: float) -> Pose:
    if k <= 0 or k >= 1:
        return a if k <= 0 else b
    rest = {key: float(key in _ONE) for key in a.keys() | b.keys()}
    return {key: a.get(key, r) + (b.get(key, r) - a.get(key, r)) * k for key, r in rest.items()}


def _ease(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def _wave(t: float, hz: float, shift: float = 0.0) -> float:
    return math.sin(2 * math.pi * hz * t + shift)


# --------------------------------------------------------------------------- duas pernas
def _stride(phase: float, run: bool) -> Pose:
    s, c = math.sin(phase), math.cos(phase)
    leg, knee, arm = (0.95, 1.5, 1.0) if run else (0.55, 0.75, 0.5)
    lift = 0.16 if run else 0.05
    pose = {
        "lp_l": leg * s + (0.2 if run else 0), "lp_r": -leg * s + (0.2 if run else 0),
        "kn_l": knee * max(0.0, c) + 0.08, "kn_r": knee * max(0.0, -c) + 0.08,
        "ap_l": -arm * s, "ap_r": arm * s, "el_l": 1.5 if run else 0.35, "el_r": 1.5 if run else 0.35,
        "y": lift * abs(c), "twist": 0.12 * s, "spine": 0.28 if run else 0.05, "roll": 0.03 * s,
        "ao_l": 0.1, "ao_r": 0.1, "tail": 0.5 * s,
    }  # fmt: skip
    return pose


def _hop(t: float, hz: float, high: float) -> tuple[Pose, float]:
    """Pulo com agachada antes e achatada na volta; devolve também quanto está no ar (0 a 1)."""
    u = (t * hz) % 1
    if u < 0.28 or u > 0.86:
        k = math.sin(math.pi * (u / 0.28 if u < 0.28 else (u - 0.86) / 0.14))
        return {
            "y": -0.13 * k,
            "lp_l": 0.5 * k,
            "lp_r": 0.5 * k,
            "kn_l": k,
            "kn_r": k,
            "squash": 1 - 0.07 * k,
        }, 0.0
    s = (u - 0.28) / 0.58
    air = 4 * s * (1 - s)
    return {
        "y": high * air,
        "kn_l": 0.7 * air,
        "kn_r": 0.4 * air,
        "lp_l": 0.4 * air,
        "squash": 1 + 0.05 * air,
    }, air


def _biped(do: str, t: float, phase: float) -> Pose:  # noqa: C901, PLR0911, PLR0912 - uma linha por ação
    breath = _wave(t, 0.35)
    rest = {
        "spine": 0.015 * breath, "ao_l": 0.1 + 0.02 * breath, "ao_r": 0.1 + 0.02 * breath, "el_l": 0.15,
        "el_r": 0.15, "hyaw": 0.12 * _wave(t, 0.13), "hroll": 0.03 * _wave(t, 0.21), "tail": 0.35 * _wave(t, 0.8),
    }  # fmt: skip
    match do:
        case "fala":
            a, b = 0.5 + 0.5 * _wave(t, 0.55), 0.5 + 0.5 * _wave(t, 0.47, 2)
            open_ = max(0.0, _wave(t, 3.1)) * (0.55 + 0.45 * _wave(t, 0.9))
            return rest | {
                "ap_l": 0.3 + 0.7 * a, "el_l": 1.2 - 0.4 * a, "ao_l": 0.25 * a, "ap_r": 0.3 + 0.8 * b, "el_r": 1.3 - 0.5 * b,
                "ao_r": 0.3 * b, "hpitch": 0.07 * _wave(t, 1.1), "open": open_, "spine": 0.05 * _wave(t, 0.5),
            }  # fmt: skip
        case "aponta":
            k = 0.06 * _wave(t, 1.6)
            return rest | {
                "ap_r": 0.3,
                "ao_r": 1.5 + k,
                "el_r": 0.0,
                "hyaw": -0.4,
                "ao_l": 0.45,
                "el_l": 1.4,
                "spine": 0.07,
                "open": 0.3 * max(0, _wave(t, 2.4)),
                "twist": 0.2,
            }
        case "acena":
            return rest | {
                "ap_r": 2.75,
                "ao_r": -0.25 + 0.38 * _wave(t, 1.5),
                "el_r": 0.25,
                "hroll": 0.12,
                "roll": 0.03 * _wave(t, 1.5),
            }
        case "abraca":
            k = 0.04 * _wave(t, 0.8)
            return rest | {
                "ap_l": 1.35,
                "ap_r": 1.45,
                "ai_l": 0.4 + k,
                "ai_r": 0.4 + k,
                "el_l": 0.55,
                "el_r": 0.5,
                "spine": 0.14,
                "hroll": 0.2,
                "roll": k,
                "eye": 0.3,
            }
        case "comemora":
            pose, air = _hop(t, 1.25, 0.6)
            return (
                rest
                | pose
                | {
                    "ap_l": 2.7 + 0.25 * air,
                    "ap_r": 2.7 + 0.25 * air,
                    "ao_l": -0.35 - 0.15 * _wave(t, 2.5),
                    "ao_r": -0.35 + 0.15 * _wave(t, 2.5),
                    "el_l": 0.2,
                    "el_r": 0.2,
                    "open": 0.7,
                    "hpitch": -0.18,
                    "tail": _wave(t, 3),
                }
            )
        case "danca":
            a = _wave(t, 1.0)
            return rest | {
                "roll": 0.1 * a,
                "ap_l": 1.6 + 1.1 * a,
                "ap_r": 1.6 - 1.1 * a,
                "ao_l": 0.2,
                "ao_r": 0.2,
                "el_l": 0.7,
                "el_r": 0.7,
                "lp_l": 0.45 * max(0, a),
                "kn_l": 0.9 * max(0, a),
                "lp_r": 0.45 * max(0, -a),
                "kn_r": 0.9 * max(0, -a),
                "y": 0.08 * abs(_wave(t, 1.0, 1.57)),
                "twist": 0.35 * a,
                "hroll": -0.15 * a,
                "yaw": 0.4 * _wave(t, 0.25),
            }
        case "ri":
            shake = abs(_wave(t, 2.6))
            return rest | {
                "spine": -0.12 + 0.09 * shake,
                "hpitch": -0.25 + 0.1 * shake,
                "open": 0.55 + 0.4 * shake,
                "eye": 0.25,
                "ap_l": 0.7,
                "ap_r": 0.7,
                "el_l": 1.9,
                "el_r": 1.9,
                "ao_l": -0.2,
                "ao_r": -0.2,
                "y": 0.04 * shake,
            }
        case "chora":
            sob = abs(_wave(t, 1.6))
            return rest | {
                "spine": 0.2 + 0.05 * sob,
                "hpitch": 0.02 + 0.07 * sob,
                "ap_l": 1.35,
                "ap_r": 1.35,
                "el_l": 2.1,
                "el_r": 2.1,
                "ao_l": 0.42,
                "ao_r": 0.42,
                "y": -0.02 * sob,
                "open": 0.3 * sob,
                "lp_l": 0.12,
                "kn_l": 0.2,
                "kn_r": 0.2,
                "lp_r": 0.12,
            }
        case "desanima":
            return rest | {
                "spine": 0.27,
                "hpitch": 0.42,
                "hyaw": 0.35 * _wave(t, 0.55),
                "ap_l": 0.15,
                "ap_r": 0.15,
                "ao_l": 0.02,
                "ao_r": 0.02,
                "el_l": 0.05,
                "el_r": 0.05,
            }
        case "pensa":
            return rest | {
                "ap_r": 0.85,
                "el_r": 2.25,
                "ao_r": 0.4,
                "ap_l": 0.55,
                "el_l": 1.5,
                "ai_l": 0.7,
                "hroll": 0.14 + 0.05 * _wave(t, 0.4),
                "hpitch": -0.12,
                "hyaw": 0.25 * _wave(t, 0.22),
            }
        case "procura":
            look = _wave(t, 0.33)
            return rest | {
                "hyaw": 0.75 * look,
                "yaw": 0.45 * look,
                "spine": 0.12,
                "ap_r": 1.75,
                "el_r": 2.0,
                "ao_r": 0.35,
                "ap_l": 0.1,
                "hpitch": 0.05,
            }
        case "assusta":
            jump = math.sin(math.pi * min(1.0, t / 0.35)) if t < 0.35 else 0.0
            shake = 0.03 * _wave(t, 9)
            return rest | {
                "y": 0.4 * jump,
                "spine": -0.16,
                "ap_l": 1.9 + shake,
                "ap_r": 1.9 - shake,
                "ao_l": 0.35,
                "ao_r": 0.35,
                "el_l": 1.1,
                "el_r": 1.1,
                "open": 1.0,
                "eye": 1.35,
                "lift": 1.0,
                "roll": shake,
                "kn_l": 0.3,
                "kn_r": 0.3,
                "lp_l": 0.2,
                "lp_r": 0.2,
            }
        case "treme":
            shake = _wave(t, 8)
            return rest | {
                "roll": 0.018 * shake,
                "spine": 0.16,
                "ap_l": 0.75,
                "ap_r": 0.75,
                "el_l": 1.7,
                "el_r": 1.7,
                "ai_l": 0.6,
                "ai_r": 0.6,
                "ao_l": 0.25,
                "ao_r": 0.25,
                "hyaw": 0.05 * shake,
                "kn_l": 0.3,
                "kn_r": 0.3,
                "lp_l": 0.18,
                "lp_r": 0.18,
            }
        case "cai":
            k = min(1.0, t / 0.55) ** 2
            bounce = 0.12 * abs(math.sin((t - 0.55) * 9)) * max(0.0, 1 - (t - 0.55) * 2) if t > 0.55 else 0.0
            up = _ease((t - 1.2) / 0.5)
            return rest | {
                "yaw": 0.9 * k,
                "pitch": 1.42 * k - bounce,
                "y": 0.22 * k,
                "ap_l": 2.6 * k,
                "ap_r": 2.3 * k,
                "kn_l": 0.5 * k,
                "hpitch": -0.75 * up,
                "spine": -0.2 * up,
                "open": 0.7 * (1 - up),
                "eye": 1 - 0.3 * k,
            }
        case "senta" | "dorme":
            if do == "dorme":
                k = _ease(t / 0.7)
                return rest | {
                    "yaw": 1.25 * k,
                    "pitch": -1.5 * k,
                    "y": 0.26 * k,
                    "eye": 1 - 0.92 * k,
                    "ap_l": 0.3 * k,
                    "el_l": 1.6 * k,
                    "ao_l": -0.5 * k,
                    "spine": 0.03 * _wave(t, 0.25),
                    "open": 0.15 + 0.15 * _wave(t, 0.25),
                }
            k = _ease(t / 0.5)
            return rest | {
                "drop": 0.86 * k,
                "lp_l": 1.5 * k,
                "lp_r": 1.35 * k,
                "kn_l": 0.35 * k,
                "kn_r": 0.2 * k,
                "spine": -0.08 * k,
                "ap_l": -0.35 * k,
                "ap_r": 0.7 * k,
                "el_r": 0.5,
            }
        case "ajoelha":
            k = _ease(t / 0.45)
            return rest | {
                "drop": 0.42 * k,
                "lp_l": 0.25 * k,
                "lp_r": 0.05 * k,
                "kn_l": 1.75 * k,
                "kn_r": 1.6 * k,
                "ap_l": 1.0 * k,
                "ap_r": 1.0 * k,
                "el_l": 1.0 * k,
                "el_r": 1.0 * k,
                "ai_l": 0.5 * k,
                "ai_r": 0.5 * k,
                "spine": 0.14 * k,
            }
        case "trabalha":
            u = (t * 1.3) % 1
            hit = _ease(u / 0.65) if u < 0.65 else 1 - _ease((u - 0.65) / 0.18)
            return rest | {
                "ap_r": 0.7 + 1.9 * hit,
                "el_r": 0.4 + 0.7 * hit,
                "ap_l": 0.8,
                "el_l": 0.8,
                "spine": 0.38 - 0.28 * hit,
                "lp_l": 0.35,
                "kn_l": 0.35,
                "kn_r": 0.2,
                "hpitch": 0.12,
                "y": -0.03,
                "hand": 1.0,
            }
        case "empurra":
            k = 0.5 + 0.5 * _wave(t, 0.9)
            return rest | {
                "ap_l": 1.5,
                "ap_r": 1.5,
                "el_l": 0.5 * (1 - k),
                "el_r": 0.5 * (1 - k),
                "spine": 0.36 + 0.08 * k,
                "lp_l": 0.55,
                "kn_l": 0.7,
                "lp_r": -0.5,
                "kn_r": 0.1,
                "drop": 0.1,
                "eye": 0.6,
                "brow": -0.8,
            }
        case "mostra":
            k = _ease(t / 0.4)
            return rest | {
                "ap_l": 0.9 + 1.75 * k,
                "ap_r": 0.9 + 1.75 * k,
                "ao_l": -0.12,
                "ao_r": -0.12,
                "el_l": 0.7 - 0.6 * k,
                "el_r": 0.7 - 0.6 * k,
                "item": 1.0,
                "iy": k,
                "hpitch": -0.25 * k,
                "y": 0.03 * _wave(t, 1.2),
            }
    if do == "carrega_parado":
        return rest | {
            "ap_l": 0.95,
            "ap_r": 0.95,
            "el_l": 0.65,
            "el_r": 0.65,
            "ao_l": -0.05,
            "ao_r": -0.05,
            "item": 1.0,
        }
    if do in MOVES:
        pose = _stride(phase, do == "corre")
        if do == "carrega":
            pose |= {
                "ap_l": 0.95,
                "ap_r": 0.95,
                "el_l": 0.65,
                "el_r": 0.65,
                "ao_l": -0.05,
                "ao_r": -0.05,
                "item": 1.0,
                "spine": -0.06,
            }
        return pose
    return rest


# --------------------------------------------------------------------------- quatro patas
def _quadruped(do: str, t: float, phase: float) -> Pose:  # noqa: C901, PLR0911 - uma linha por ação
    rest = {
        "tail": 0.6 * _wave(t, 1.4),
        "spine": 0.012 * _wave(t, 0.4),
        "hyaw": 0.2 * _wave(t, 0.17),
        "hroll": 0.05 * _wave(t, 0.3),
    }
    if do in MOVES:
        run = do == "corre"
        s, c = math.sin(phase), math.cos(phase)
        a, k = (0.9, 1.1) if run else (0.5, 0.6)
        other = -0.75 if run else -1.0  # no galope, as patas do mesmo par quase se juntam
        return {
            "ap_l": a * s, "ap_r": a * s * (0.8 if run else -1), "lp_l": a * s * other, "lp_r": a * s * (other if run else 1),
            "kf_l": k * max(0, c), "kf_r": k * max(0, c if run else -c), "kn_l": k * max(0, -c), "kn_r": k * max(0, -c if run else c),
            "y": (0.22 if run else 0.04) * abs(c), "spine": (0.13 if run else 0.02) * s, "tail": 0.7 * s, "hpitch": -0.05,
            "item": float(do == "carrega"), "open": 0.4 * run,
        }  # fmt: skip
    sit = {
        "spine": -0.5,
        "ap_l": -0.5,
        "ap_r": -0.5,
        "lp_l": 0.9,
        "lp_r": 0.9,
        "kn_l": 1.3,
        "kn_r": 1.3,
        "drop": 0.12,
        "hpitch": 0.4,
    }
    match do:
        case "comemora" | "danca" | "ri":
            pose, air = _hop(t, 1.7, 0.6)
            return rest | {
                "y": max(0.0, pose["y"]),
                "spine": -0.25 * air,
                "ap_l": 0.8 * air,
                "ap_r": 0.6 * air,
                "tail": 1.1 * _wave(t, 4),
                "open": 0.6,
                "hpitch": -0.15,
                "yaw": 0.4 * _wave(t, 0.6),
            }
        case "fala" | "aponta":
            bark = max(0.0, _wave(t, 2.0))
            return rest | {
                "open": bark,
                "hpitch": -0.25 - 0.15 * bark,
                "y": 0.05 * bark,
                "spine": -0.05 * bark,
                "tail": 0.9 * _wave(t, 3),
            }
        case "abraca":
            return rest | {
                "spine": -0.62,
                "ap_l": 1.1 + 0.15 * _wave(t, 2),
                "ap_r": 1.0 - 0.15 * _wave(t, 2),
                "lp_l": -0.55,
                "lp_r": -0.55,
                "tail": 1.1 * _wave(t, 4),
                "open": 0.45,
                "hpitch": 0.35,
            }
        case "acena":
            return (
                rest
                | sit
                | {"ap_r": 1.0 + 0.35 * _wave(t, 1.6), "kf_r": 0.4, "tail": 0.9 * _wave(t, 2.5), "open": 0.3}
            )
        case "senta" | "ajoelha" | "pensa" | "mostra":
            k = _ease(t / 0.4)
            return rest | {key: v * k for key, v in sit.items()} | {"item": float(do == "mostra")}
        case "chora" | "desanima":
            return rest | {
                "hpitch": 0.55,
                "hyaw": 0.1 * _wave(t, 0.4),
                "tail": 0.05,
                "spine": 0.06,
                "eye": 0.7,
            }
        case "procura" | "trabalha":
            return rest | {
                "hpitch": 0.75 + 0.08 * _wave(t, 3),
                "hyaw": 0.5 * _wave(t, 0.5),
                "spine": 0.12,
                "yaw": 0.35 * _wave(t, 0.28),
            }
        case "assusta" | "treme" | "empurra":
            shake = _wave(t, 8)
            jump = math.sin(math.pi * min(1.0, t / 0.3)) if t < 0.3 and do == "assusta" else 0.0
            return rest | {
                "y": 0.35 * jump,
                "spine": -0.1,
                "roll": 0.02 * shake,
                "tail": 0.0,
                "eye": 1.3,
                "open": 0.5 if do == "assusta" else 0.1,
                "drop": 0.05,
            }
        case "cai" | "dorme":
            k = _ease(t / 0.5)
            return rest | {
                "roll": 1.45 * k,
                "y": 0.3 * k,
                "eye": 1 - 0.9 * k if do == "dorme" else 1.0,
                "tail": 0.1,
                "ap_l": 0.4 * k,
                "lp_l": -0.3 * k,
            }
    return rest


def pose(body: Body, do: str, feel: str, t: float, phase: float = 0.0, clock: float = 0.0) -> Pose:
    """Pose do personagem ``t`` segundos depois de começar a ação; ``clock`` rege as piscadas."""
    pace = t * body.spec["energy"]
    base = (_quadruped if body.spec["rig"] == "bicho" else _biped)(do, pace, phase)
    if body.spec["rig"] == "flutua":
        keep = {k: v for k, v in base.items() if k[:2] not in ("lp", "kn", "kf") and k != "drop"}
        base = keep | {
            "y": base.get("y", 0) + 0.16 + 0.12 * _wave(clock, 0.45),
            "roll": 0.05 * _wave(clock, 0.3),
        }
    face = FEELS.get(feel, FEELS["calma"])
    out = dict(base)
    for key, value in face.items():
        if key in ("spine", "hpitch"):
            out[key] = out.get(key, 0.0) + value
        elif key == "eye":
            out[key] = min(out.get(key, 1.0), value) if value < 1 else out.get(key, 1.0) * value
        elif key == "open":
            out[key] = max(out.get(key, 0.0), value)
        else:
            out.setdefault(key, value)
    if (clock * 0.31 + body.spec["energy"]) % 1 < 0.045:  # pisca a cada 3 s
        out["eye"] = 0.08
    return out


# --------------------------------------------------------------------------- pose → matrizes
def _rot(axis: int, a: float) -> np.ndarray:
    m = np.eye(4)
    c, s = math.cos(a), math.sin(a)
    i, j = ((1, 2), (2, 0), (0, 1))[axis]
    m[i, i], m[i, j], m[j, i], m[j, j] = c, -s, s, c
    return m


def _move(x: float, y: float, z: float) -> np.ndarray:
    m = np.eye(4)
    m[:3, 3] = x, y, z
    return m


def _scale(x: float, y: float, z: float) -> np.ndarray:
    return np.diag((x, y, z, 1.0))


def matrices(body: Body, p: Pose, at: tuple[float, float], yaw: float, size: float = 1.0) -> np.ndarray:
    """Uma matriz 4 x 4 por osso, já no mundo da maquete."""
    g = p.get
    quad = body.spec["rig"] == "bicho"
    j = {name: _move(*body.joints[i]) for name, i in INDEX.items()}
    k = max(1e-3, size * body.scale)
    squash = g("squash", 1.0)
    out: dict[str, np.ndarray] = {}
    up = g("y", 0) - g("drop", 0) * body.leg
    root = _move(at[0], 0, at[1]) @ _rot(1, yaw + g("yaw", 0)) @ _scale(k, k, k) @ _move(0, up, 0)
    root = root @ _rot(0, g("pitch", 0)) @ _rot(2, g("roll", 0)) @ _scale(2 - squash, squash, 2 - squash)
    out["root"] = root
    out["hips"] = root @ j["hips"]
    base = root if quad else out["hips"]
    out["chest"] = chest = base @ j["chest"] @ _rot(0, g("spine", 0)) @ _rot(1, g("twist", 0))
    turn = _rot(1, g("hyaw", 0)) @ _rot(0, g("hpitch", 0)) @ _rot(2, g("hroll", 0))
    out["head"] = head = chest @ j["head"] @ turn
    legs = chest if quad else out["hips"]
    for side, sign in (("l", 1), ("r", -1)):
        out[f"arm_{side}"] = (
            chest
            @ j[f"arm_{side}"]
            @ _rot(2, sign * g(f"ao_{side}", 0))
            @ _rot(1, -sign * g(f"ai_{side}", 0))
            @ _rot(0, -g(f"ap_{side}", 0))
        )
        bend = g(f"kf_{side}", 0) if quad else -g(f"el_{side}", 0)
        out[f"fore_{side}"] = out[f"arm_{side}"] @ j[f"fore_{side}"] @ _rot(0, bend)
        out[f"leg_{side}"] = legs @ j[f"leg_{side}"] @ _rot(0, -g(f"lp_{side}", 0))
        out[f"shin_{side}"] = out[f"leg_{side}"] @ j[f"shin_{side}"] @ _rot(0, g(f"kn_{side}", 0))
        out[f"eye_{side}"] = head @ j[f"eye_{side}"] @ _scale(1, max(0.06, g("eye", 1.0)), 1)
        brow = _move(0, 0.07 * g("lift", 0) + 0.03 * abs(g("brow", 0)), 0) @ _rot(
            2, -sign * 0.4 * g("brow", 0)
        )
        out[f"brow_{side}"] = head @ j[f"brow_{side}"] @ brow
        smile, open_ = g("smile", 0.3), g("open", 0.0)
        out[f"corner_{side}"] = (
            head @ j[f"corner_{side}"] @ _move(0, 0.05 * smile, 0) @ _rot(2, sign * 0.6 * smile)
        )
    open_ = max(0.0, g("open", 0.0))
    out["mouth"] = (
        head @ j["mouth"] @ _move(0, -0.055 * open_, 0) @ _scale(1 - 0.15 * open_, 1 + 3.2 * open_, 1)
    )
    lean = -0.75 if quad else -1.9  # cauda para trás
    out["tail"] = (chest if quad else out["hips"]) @ j["tail"] @ _rot(0, lean) @ _rot(2, 0.6 * g("tail", 0))
    held = max(1e-3, g("item", 0.0))
    lift = _move(0, g("iy", 0) * (body.trunk * 0.7 + 1.2), -0.35 * g("iy", 0))
    out["item"] = (
        (head if quad else chest)
        @ (_move(0, 0, 0.6) if quad else j["item"])
        @ lift
        @ _scale(held, held, held)
    )
    if g("hand", 0) and not quad and any(part["on"] == "objeto" for part in body.spec["parts"]):
        grip = _move(0, -0.45 * body.spec["arms"], 0.1) @ _rot(0, 1.35)  # a ferramenta vai na mão direita
        out["item"] = out["fore_r"] @ grip @ _scale(0.9, 0.9, 0.9)
    return np.stack([out[name] for name in BONES])


# --------------------------------------------------------------------------- efeitos
def _fx_mesh(name: str) -> Mesh:
    m = Mesh()
    kind, _, color = name.partition(":")
    c = rgb(color or "#FFFFFF")
    if kind == "drop":
        m.cone(0, -0.05, 0, 0.09, 0, 0.26, rgb("#6FC4F5"), 5)
        m.rock(0, -0.05, 0, 0.1, rgb("#6FC4F5"), 1, 0.02, 0.05)
    elif kind == "heart":
        red = rgb("#F0405E")
        for s in (-1, 1):
            m.rock(0.13 * s, 0.1, 0, (0.18, 0.18, 0.1), red, 1, 0.02, 0.04)
        m.quad(
            (-0.29, 0.04, 0.08), (0.29, 0.04, 0.08), (0, -0.33, 0.04), (0, -0.33, 0.04), red, 0, (0, 0, -1)
        )
        m.quad(
            (-0.29, 0.04, -0.08), (0.29, 0.04, -0.08), (0, -0.33, -0.04), (0, -0.33, -0.04), red, 0, (0, 0, 1)
        )
    elif kind == "puff":
        m.rock(0, 0, 0, 0.3, rgb("#D9CDB8"), 2, 0.1, 0.05)
    elif kind == "steam":
        m.rock(0, 0, 0, 0.16, WHITE, 2, 0.1, 0.03)
    elif kind == "bang":
        m.box(0, 0.25, 0, 0.2, 0.7, 0.16, rgb("#FFD21F"))
        m.box(0, -0.05, 0, 0.2, 0.2, 0.16, rgb("#FFD21F"))
    elif kind == "ask":
        y = rgb("#FFFFFF")
        for x, h, w, t in (
            (0, 0.8, 0.5, 0.15),
            (0.2, 0.5, 0.15, 0.4),
            (0.05, 0.42, 0.35, 0.14),
            (-0.05, 0.22, 0.15, 0.25),
            (-0.05, -0.05, 0.16, 0.16),
        ):
            m.box(x, h, 0, w, t, 0.12, y)
    elif kind == "zed":
        for x, h, w, t in (
            (0, 0.44, 0.44, 0.1),
            (0.08, 0.31, 0.16, 0.13),
            (-0.06, 0.18, 0.16, 0.13),
            (0, 0.08, 0.44, 0.1),
        ):
            m.box(x, h, 0, w, t, 0.08, WHITE)
    else:  # confete
        m.box(0, 0, 0, 0.2, 0.02, 0.13, c)
    return m


@lru_cache(maxsize=32)
def fx_array(name: str) -> np.ndarray:
    return _fx_mesh(name).array()


CONFETTI = ("#FFD21F", "#F0405E", "#3FAE49", "#2F86C5", "#8E4FA8")


def effects(do: str, feel: str, t: float, bones: np.ndarray, cam: float, scale: float, moving: bool) -> list:
    """Lágrimas, corações, poeira...: [(malha, matriz)], em volta da cabeça e dos pés."""
    head, foot = bones[INDEX["head"]] @ (0, 0.75, 0, 1), bones[INDEX["root"]] @ (0, 0, 0, 1)
    face = _rot(1, cam)
    out = []

    def put(
        name: str, x: float, y: float, z: float, size: float, spin: np.ndarray | None = None, at=head
    ) -> None:  # noqa: ANN001
        if size > 0.02:
            off = face @ (x, y, z, 1)
            turn = face if spin is None else spin
            out.append((f"fx:{name}", _move(*(at[:3] + off[:3])) @ turn @ _scale(size, size, size)))

    if do == "chora":
        for i in range(6):
            u = (t * 1.3 + i / 6) % 1
            side = 1 if i % 2 else -1
            put(
                "drop",
                side * (0.45 + 0.5 * u),
                -0.5 + 0.5 * u - 2.6 * u * u,
                0.7,
                0.9 * scale * min(1, 5 * (1 - u)),
            )
    elif do == "dorme":
        for i in range(3):
            u = (t * 0.4 + i / 3) % 1
            put("zed", 0.5 + 0.8 * u, 0.6 + 1.7 * u, 0, scale * (0.5 + 0.7 * u) * min(1, 6 * u, 5 * (1 - u)))
    elif do == "assusta" and t < 1.6:
        pop = min(1.0, t / 0.12) * min(1.0, (1.6 - t) / 0.2)
        put("bang", 0, 0.9 + 0.1 * _wave(t, 3), 0, 1.3 * scale * pop)
    elif do in ("pensa", "procura") and t > 0.4:
        put("ask", 0.75, 0.75 + 0.1 * _wave(t, 0.8), 0, 0.9 * scale * min(1.0, (t - 0.4) / 0.2))
    elif do == "comemora":
        for i in range(16):
            u = (t * 0.55 + i * 0.137) % 1
            a = i * 2.4
            r = 0.6 + 1.9 * u
            y = 1.1 + 2.0 * u - 4.0 * u * u
            spin = _rot(0, 7 * u + i) @ _rot(1, 5 * u)
            put(
                f"confetti:{CONFETTI[i % 5]}",
                r * math.cos(a),
                y,
                r * math.sin(a) * 0.6,
                1.4 * min(1, 5 * (1 - u)),
                spin,
            )
    if feel == "amor" or do == "abraca":
        for i in range(3):
            u = (t * 0.5 + i / 3) % 1
            put(
                "heart",
                0.6 * math.sin(i * 2.1 + 3 * u),
                0.7 + 1.6 * u,
                0.3,
                1.1 * scale * min(1, 5 * u, 4 * (1 - u)),
            )
    if feel == "raiva" and not moving:
        for i in range(4):
            u = (t * 1.1 + i / 4) % 1
            side = 1 if i % 2 else -1
            put(
                "steam",
                side * (0.6 + 0.8 * u),
                0.2 + 0.5 * u,
                0,
                scale * (0.6 + 0.8 * u) * min(1, 4 * (1 - u)),
            )
    if moving and do == "corre":
        back = bones[INDEX["root"]][:3, 2]
        back = back / max(1e-6, np.linalg.norm(back))
        for i in range(4):
            u = (t * 2.2 + i / 4) % 1
            spot = foot[:3] - back * (0.5 + 1.8 * u) + (0, 0.15 + 0.5 * u, 0.25 * math.sin(i * 3))
            out.append(("fx:puff", _move(*spot) @ _scale(*(0.9 * scale * (0.5 + u) * (1 - u),) * 3)))
    return out
