"""Atuação dos bonecos: cada ação devolve a pose no tempo ``t`` (segundos dentro do plano)."""

import math

from app.studio_art.brick.mesh import RX, RY, RZ, T

ACTIONS = {
    "parado": "em pé, respirando",
    "anda": "entra andando e para",
    "ponta_do_pe": "anda na ponta do pé",
    "corre": "corre no lugar da ação",
    "pula": "pula de alegria",
    "comemora": "braços para cima",
    "acena": "dá tchau",
    "aponta": "aponta para a frente",
    "aponta_cima": "aponta para o alto",
    "psiu": "dedo na boca pedindo silêncio",
    "fala": "conversa gesticulando",
    "grita": "grita com as mãos na boca",
    "cochicha": "fala baixinho, inclinado",
    "ri": "gargalha",
    "chora": "chora",
    "treme": "treme de medo",
    "susto": "leva um susto",
    "olha_cima": "olha para o alto, admirado",
    "segura": "segura um objeto (prop)",
    "mostra": "ergue o objeto (prop) para a câmera",
    "oferece": "estende o objeto (prop)",
    "puxa": "puxa com força para trás",
    "empurra": "empurra para a frente",
    "danca": "dança",
    "dorme": "cochila em pé",
    "briga": "discute apontando",
    "pensa": "mão no queixo",
    "come": "come",
    "martela": "martela ou bate algo",
    "cava": "cava o chão",
    "sopra": "enche o peito e sopra o objeto (prop)",
    "orgulhoso": "mãos na cintura",
    "triste": "cabisbaixo",
    "reza": "mãos juntas",
    "senta": "sentado",
}
FEELS = {
    "calmo": dict(sorri=1.0, sobr=0.1),
    "feliz": dict(sorri=1.15, sobr=0.6),
    "triste": dict(sorri=-1, brava=-0.34, sobr=0.2),
    "bravo": dict(sorri=-1, brava=0.40, sobr=-0.35),
    "medo": dict(sorri=-1, brava=-0.22, sobr=1.1, olhao=1.14),
    "surpreso": dict(sorri=0, sobr=1.3, olhao=1.18, boca=0.45, boca_l=0.6),
    "desconfiado": dict(sorri=-1, brava=0.16, pisca=0.55),
    "convencido": dict(sorri=1.1, brava=0.12, sobr=0.5, pisca=0.7),
    "apaixonado": dict(sorri=1.2, sobr=0.8, olhao=1.1),
}
HANDS = {
    "psiu": ("solta", "aponta"),
    "aponta": ("solta", "aponta"),
    "aponta_cima": ("solta", "aponta"),
    "briga": ("aponta", "aponta"),
    "acena": ("solta", "aberta"),
}
OPEN = {
    "ponta_do_pe",
    "comemora",
    "pula",
    "grita",
    "susto",
    "treme",
    "empurra",
    "danca",
    "corre",
    "olha_cima",
}
FISTS = {"puxa", "martela", "cava", "orgulhoso", "chora"}
PROP_ACTIONS = ("segura", "mostra", "oferece", "sopra", "come", "martela", "cava")


def hands(action: str) -> tuple[str, str]:
    if action in HANDS:
        return HANDS[action]
    return (
        ("aberta", "aberta")
        if action in OPEN
        else ("punho", "punho")
        if action in FISTS
        else ("solta", "solta")
    )


def ease(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def blink(t: float, f: float = 0.0) -> float:
    x = (t + f) % 2.7
    return 1.0 if x > 0.17 else abs(x - 0.085) / 0.085 * 0.9 + 0.05


def _step(t, w, amp, f, tip=0.0, lift=0.17):
    p = {}
    for k, r, a in (("pe", "ppe", 0.0), ("pd", "ppd", math.pi)):
        x = t * w + f + a
        p[k] = (
            0.14 if k == "pe" else -0.14,
            0.085 * (tip > 0) + lift * max(0.0, math.sin(x)),
            amp * math.cos(x),
        )
        p[r] = tip or 0.5 * max(0.0, math.sin(x))
    return p


def pose(action: str, t: float, f: float = 0.0, feel: str = "calmo", dur: float = 1.5) -> dict:
    """Pose completa. ``dz``/``dx`` = deslocamento do boneco (para a frente dele), usado por quem anda."""
    s, face = math.sin, dict(FEELS.get(feel, FEELS["calmo"]))
    b, sw = blink(t, f), s(t * 2.2 + f)
    p = dict(
        tronco=(0, 0.03 * sw, 0.015 * sw),
        quadril=(0, 0.004 * sw, 0),
        amassa=1 + 0.008 * sw,
        vento=0.06 + 0.05 * s(t * 3 + f),
        rabo=0.35 * s(t * 3.1 + f),
    )
    if "pisca" in face:
        face["pisca"] = min(face["pisca"], b)
    else:
        face["pisca"] = b
    p.update(face)
    up = lambda **k: p.update(k)
    if action == "anda":
        k = 1 - ease(t / max(0.8, dur * 0.75))
        up(
            **_step(t, 8.5, 0.22 * min(1, k * 4 + 0.02), f),
            dz=-1.5 * k,
            tronco=(0.05 * k, 0.10 * s(t * 8.5 + f) * k, 0),
            me=(0.44, 0.76, 0.10 - 0.30 * k * s(t * 8.5 + f)),
            md=(-0.44, 0.76, 0.10 + 0.30 * k * s(t * 8.5 + f)),
        )
    elif action == "ponta_do_pe":
        y = 0.03 * math.cos(2 * (t * 5.2 + f))
        up(
            **_step(t, 5.2, 0.19, f, 0.52),
            dz=0.62 * (t - dur / 2),
            quadril=(0.02 * s(t * 5.2 + f), 0.035 + y, 0),
            tronco=(0.16, 0.10 * s(t * 5.2 + f), 0.05 * s(t * 5.2 + f)),
            cabeca=(-0.10, 0, -0.06 * s(t * 5.2 + f)),
            me=(0.36, 1.26 + 0.05 * s(t * 5.2), 0.40),
            md=(-0.36, 1.26 - 0.05 * s(t * 5.2), 0.40),
            rme=RX(-1.2) @ RY(-0.3),
            rmd=RX(-1.2) @ RY(0.3),
            olhar=(0.6 * s(t + f), 0),
        )
    elif action == "corre":
        w = 13.0
        up(
            **_step(t, w, 0.34, f, 0.0, 0.30),
            dz=1.9 * (t - dur / 2),
            quadril=(0, 0.05 + 0.06 * abs(s(t * w + f)), 0),
            tronco=(0.26, 0.14 * s(t * w + f), 0),
            cabeca=(-0.16, 0, 0),
            me=(0.40, 1.02, 0.10 - 0.36 * s(t * w + f)),
            md=(-0.40, 1.02, 0.10 + 0.36 * s(t * w + f)),
            vento=0.7,
            boca=max(face.get("boca", 0), 0.55),
        )
    elif action in ("pula", "comemora"):
        y = abs(s(t * 7.2 + f)) * (1 if action == "pula" else 0.22)
        up(
            quadril=(0, 0.30 * y, 0),
            pe=(0.15, 0.30 * y, 0),
            pd=(-0.15, 0.30 * y, 0),
            ppe=0.5 * y,
            ppd=0.5 * y,
            amassa=1 - 0.08 * (1 - y),
            me=(0.58, 1.72 + 0.1 * y, 0.12),
            md=(-0.58, 1.72 + 0.1 * y, 0.12),
            rme=RX(math.pi) @ RZ(0.3),
            rmd=RX(math.pi) @ RZ(-0.3),
            boca=0.85,
            sobr=0.9,
            cabeca=(-0.08, 0.12 * s(t * 5 + f), 0.06 * s(t * 7.2 + f)),
        )
    elif action == "acena":
        up(
            md=(-0.58, 1.70, 0.22),
            rmd=RX(math.pi) @ RZ(0.45 * s(t * 11 + f)),
            cabeca=(0, 0, 0.07 * s(t * 5)),
            boca=0.35,
        )
    elif action in ("aponta", "aponta_cima"):
        k = ease(t / 0.22)
        alto = action == "aponta_cima"
        up(
            md=(-0.42 + 0.02 * k, 0.72 + (0.98 if alto else 0.58) * k, 0.10 + (0.24 if alto else 0.50) * k),
            rmd=(RX(math.pi - 0.35) if alto else RX(-1.57)) if k > 0.4 else None,
            tronco=(-0.05 if alto else 0.08, 0.12 * k, 0),
            cabeca=((-0.36 if alto else 0) * k, 0, 0),
            boca=max(face.get("boca", 0), 0.4),
        )
    elif action == "psiu":
        k = ease(t / 0.25)
        up(
            md=(-0.42 + 0.345 * k, 0.74 + 0.61 * k, 0.12 + 0.365 * k),
            rmd=RX(math.pi - 0.16) if k > 0.5 else None,
            boca=0.18,
            boca_l=0.5,
            cabeca=(0.06, 0.06 * s(t * 2), 0.07 * k),
            sobr=0.8,
        )
    elif action in ("fala", "briga"):
        w = 8 if action == "fala" else 14
        a = s(t * w * 0.7 + f)
        up(
            md=(-0.24, 1.18 + 0.10 * s(t * w + f), 0.46),
            rmd=RX(-1.75 + 0.25 * s(t * w + f)),
            me=(0.40, 1.02 + 0.08 * a, 0.34),
            rme=RX(-1.9) @ RY(0.2 * a) if action == "fala" else None,
            tronco=(0.05 if action == "fala" else 0.18 + 0.03 * s(t * 9), 0.06 * a, 0),
            cabeca=(0.04 * s(t * 9 + f), 0.05 * a, 0.05 * s(t * 6 + f)),
            boca=0.12 + 0.45 * abs(s(t * 11 + f)),
        )
        if action == "briga":
            up(brava=0.4, sobr=-0.3)
    elif action == "grita":
        k = ease(t / 0.2)
        up(
            me=(0.24, 1.42, 0.40),
            md=(-0.24, 1.42, 0.40),
            rme=RX(math.pi - 0.5) @ RY(0.8),
            rmd=RX(math.pi - 0.5) @ RY(-0.8),
            boca=1.15 * k,
            pisca=0.32,
            tronco=(0.12 * k, 0, 0.012 * s(t * 50)),
            cabeca=(-0.16 * k, 0, 0.015 * s(t * 60)),
        )
    elif action == "cochicha":
        up(
            tronco=(0.22, 0.16, 0),
            md=(-0.12, 1.42, 0.42),
            rmd=RX(math.pi - 0.4) @ RY(-0.9),
            boca=0.10 + 0.16 * abs(s(t * 12)),
            boca_l=0.5,
            cabeca=(0.05, 0.2, 0.10),
            olhar=(0.8 * s(t * 1.6), 0),
        )
    elif action == "ri":
        a = abs(s(t * 9 + f))
        up(
            me=(0.20, 0.98, 0.36),
            md=(-0.20, 0.98, 0.36),
            tronco=(-0.10 + 0.10 * a, 0, 0),
            cabeca=(-0.18 + 0.10 * a, 0, 0.06 * s(t * 4)),
            boca=0.75 + 0.2 * a,
            pisca=0.0,
            quadril=(0, 0.03 * a, 0),
            sorri=1,
        )
    elif action == "chora":
        up(
            me=(0.17, 1.44, 0.40),
            md=(-0.17, 1.44, 0.40),
            tronco=(0.16, 0, 0.02 * s(t * 14)),
            cabeca=(0.22, 0, 0.04 * s(t * 14)),
            pisca=0.0,
            boca=0.40 + 0.2 * abs(s(t * 7)),
            brava=-0.4,
        )
    elif action == "treme":
        j = 0.012 * s(t * 60 + f)
        up(
            me=(0.24, 1.30 + j, 0.42),
            md=(-0.24, 1.30 - j, 0.42),
            rme=RX(math.pi - 0.4),
            rmd=RX(math.pi - 0.4),
            tronco=(0.06, j * 3, j * 2),
            cabeca=(0.03, j * 5, j * 4),
            sobr=1.2,
            brava=-0.22,
            olhao=1.16,
            boca=0.22,
            boca_l=1.1,
            quadril=(j, 0, 0),
            sorri=-1,
        )
    elif action == "susto":
        u = ease((t - (f % 0.12)) / 0.18)
        up(
            olhao=1 + 0.24 * u,
            sobr=1.4 * u,
            boca=0.95 * u,
            boca_l=0.75,
            sorri=-1,
            me=(0.42 - 0.15 * u, 0.72 + 0.70 * u, 0.10 + 0.28 * u),
            md=(-0.42 + 0.15 * u, 0.72 + 0.70 * u, 0.10 + 0.28 * u),
            rme=RX(-2.6) @ RY(0.3),
            rmd=RX(-2.6) @ RY(-0.3),
            quadril=(0, 0.16 * s(math.pi * min(1.0, max(0.0, t / 0.3))), 0),
            cabeca=(-0.12 * u, 0, 0.01 * s(t * 50)),
            pisca=1.0,
        )
    elif action == "olha_cima":
        k = ease(t / 0.5)
        up(
            cabeca=(-0.42 * k, 0.06 * s(t), 0),
            tronco=(-0.10 * k, 0, 0),
            boca=0.45 * k,
            boca_l=0.7,
            sobr=1.1 * k,
            olhar=(0, 0.8 * k),
            olhao=1 + 0.1 * k,
        )
    elif action in ("segura", "mostra", "oferece"):
        k = ease(t / 0.4)
        y, z = {
            "segura": (1.02, 0.44),
            "mostra": (1.02 + 0.42 * k, 0.48),
            "oferece": (1.02 + 0.14 * k, 0.44 + 0.13 * k),
        }[action]
        up(
            me=(0.21, y, z),
            md=(-0.21, y, z),
            rme=RX(-1.5) @ RY(-1.1),
            rmd=RX(-1.5) @ RY(1.1),
            prop=T(0, y + 0.05, z + 0.10) @ RY(0.12 * s(t * 2)),
            tronco=(0.16 * k if action == "oferece" else -0.04, 0, 0),
        )
    elif action == "sopra":
        a, k = ease(t / 0.45) * (1 - ease((t - 0.55) / 0.1)), ease((t - 0.55) / 0.08)
        v = k * s(t * 70) * 0.012
        up(
            tronco=(-0.22 * a + 0.12 * k, 0, 0),
            cabeca=(-0.10 * a - 0.05 * k, 0, v * 3),
            prop=T(v, 1.52 + 0.05 * a, 0.52 - 0.08 * a),
            me=(0.10, 1.46, 0.56),
            md=(-0.10, 1.48, 0.60),
            rme=RX(-1.4) @ RY(-1.0),
            rmd=RX(-1.4) @ RY(1.0),
            pisca=1 - 0.95 * k,
            sobr=1.2 * a,
            brava=0.22 * k,
            amassa=1 + 0.06 * a - 0.05 * k,
            sorri=0,
        )
    elif action == "puxa":
        a = s(t * 4.5 + f)
        up(
            tronco=(-0.30 - 0.06 * a, 0, 0),
            quadril=(0, -0.10, -0.14 - 0.05 * a),
            pe=(0.17, 0, 0.26),
            pd=(-0.17, 0, -0.10),
            me=(0.08, 1.08, 0.52 - 0.06 * a),
            md=(-0.08, 1.02, 0.62 - 0.06 * a),
            rme=RX(-1.6) @ RY(-1.4),
            rmd=RX(-1.6) @ RY(1.4),
            brava=0.3,
            pisca=0.45,
            cabeca=(0.14, 0, 0.02 * s(t * 30)),
            sorri=-1,
        )
    elif action == "empurra":
        a = s(t * 4.5 + f)
        up(
            tronco=(0.42 + 0.05 * a, 0, 0),
            quadril=(0, -0.10, 0.05 + 0.04 * a),
            pe=(0.16, 0, 0.20),
            pd=(-0.16, 0.02, -0.36),
            ppd=0.5,
            me=(0.27, 1.12, 0.60 + 0.04 * a),
            md=(-0.27, 1.12, 0.60 + 0.04 * a),
            rme=RX(-2.9),
            rmd=RX(-2.9),
            brava=0.3,
            pisca=0.45,
            sorri=-1,
            cabeca=(-0.2, 0, 0),
        )
    elif action == "danca":
        w = 6.4
        a = s(t * w + f)
        up(
            quadril=(0.12 * a, 0.04 * abs(a), 0),
            giro=0.35 * a,
            tronco=(0, -0.2 * a, 0.14 * a),
            cabeca=(0.05, 0.2 * a, -0.16 * a),
            me=(0.50, 1.30 + 0.34 * a, 0.26),
            md=(-0.50, 1.30 - 0.34 * a, 0.26),
            pe=(0.17, 0.10 * max(0, a), 0.05),
            pd=(-0.17, 0.10 * max(0, -a), 0.05),
            boca=0.55,
            sorri=1,
        )
    elif action == "dorme":
        a = s(t * 1.7 + f)
        up(
            pisca=0.0,
            cabeca=(0.30 + 0.05 * a, 0.10, 0.22),
            tronco=(0.10, 0, 0.05),
            boca=0.16 + 0.10 * a,
            boca_l=0.45,
            sobr=0.0,
            brava=0.0,
        )
    elif action == "pensa":
        up(
            md=(-0.09, 1.38, 0.40),
            rmd=RX(math.pi - 0.7),
            me=(0.16, 1.02, 0.34),
            cabeca=(-0.05, 0.12, 0.13),
            olhar=(0.7, 0.7),
            sorri=-1 if feel != "convencido" else 1,
        )
    elif action == "come":
        a = 0.5 + 0.5 * s(t * 5 + f)
        up(
            me=(0.12, 1.18 + 0.24 * a, 0.46),
            md=(-0.12, 1.18 + 0.24 * a, 0.46),
            rme=RX(-1.6) @ RY(-1.0),
            rmd=RX(-1.6) @ RY(1.0),
            prop=T(0, 1.24 + 0.24 * a, 0.54),
            boca=0.15 + 0.6 * a,
            cabeca=(0.06, 0, 0),
        )
    elif action in ("martela", "cava"):
        a = 0.5 + 0.5 * s(t * 8 + f)
        baixo = action == "cava"
        y, z = (0.62 + 0.40 * a, 0.56) if baixo else (0.95 + 0.70 * a, 0.52)
        up(
            me=(0.10, y, z),
            md=(-0.10, y - 0.06, z + 0.03),
            rme=RX(-1.5) @ RY(-1.3),
            rmd=RX(-1.5) @ RY(1.3),
            prop=T(0, y, z + 0.06) @ RX(-0.9 * a + (2.5 if baixo else 0.5)),
            tronco=(0.30 - 0.24 * a, 0, 0),
            cabeca=(0.05, 0, 0),
            brava=0.18,
        )
    elif action == "orgulhoso":
        up(
            me=(0.44, 0.98, 0.06),
            md=(-0.44, 0.98, 0.06),
            tronco=(-0.10, 0.04 * sw, 0),
            cabeca=(-0.10, 0.10 * s(t * 1.6), 0),
            sorri=1.1,
        )
    elif action == "triste":
        up(
            cabeca=(0.36, 0.05 * sw, 0.05),
            tronco=(0.16, 0, 0),
            sorri=-1,
            brava=-0.38,
            pisca=min(b, 0.62),
            me=(0.38, 0.70, 0.16),
            md=(-0.38, 0.70, 0.16),
        )
    elif action == "reza":
        up(
            me=(0.05, 1.26, 0.40),
            md=(-0.05, 1.26, 0.40),
            rme=RX(math.pi - 0.3) @ RY(-1.4),
            rmd=RX(math.pi - 0.3) @ RY(1.4),
            cabeca=(0.12, 0, 0),
            pisca=min(b, 0.4),
        )
    elif action == "senta":
        up(
            quadril=(0, -0.36, 0),
            pe=(0.17, 0.0, 0.42),
            pd=(-0.17, 0.0, 0.42),
            me=(0.24, 0.62, 0.34),
            md=(-0.24, 0.62, 0.34),
            cabeca=(-0.04, 0.08 * sw, 0),
        )
    return p


CROWDS = {
    "nenhuma": "",
    "parada": "parado",
    "ponta_do_pe": "ponta_do_pe",
    "corre": "corre",
    "festa": "comemora",
    "danca": "danca",
    "susto": "susto",
    "treme": "treme",
    "olha_cima": "olha_cima",
    "puxa": "puxa",
    "dorme": "dorme",
    "reza": "reza",
    "conversa": "fala",
    "ri": "ri",
    "trabalha": "martela",
}
