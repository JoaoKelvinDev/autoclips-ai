"""Bonecos de blocos arredondados: gente, bicho, robô ou ET, montados por descrição, com esqueleto e rosto."""

import math
import random

import numpy as np

from app.studio_art.brick.mesh import (
    RX,
    RY,
    RZ,
    STAR,
    Batch,
    S,
    T,
    ball,
    box,
    crystal,
    cylinder,
    extrude,
    frame,
    grid,
    lathe,
    linear,
    tube,
)

(
    RAIZ,
    TRONCO,
    CABECA,
    BE,
    AE,
    ME,
    BD,
    AD,
    MD,
    CE,
    PE,
    CD,
    PD,
    OE,
    OD,
    IE,
    ID,
    SE,
    SD,
    BOCA,
    SORRISO,
    TRISTE,
    SAIA,
    FE,
    FD,
    PROP,
    CAUDA,
    CAPA,
) = range(28)
NB = 28
BALL, BALL_S = ball(6), ball(3)
SKINS = {
    "pele": 2,
    "pelo": 26,
    "metal": 12,
    "escama": 25,
    "gelo": 24,
    "brilho": 13,
    "pedra": 23,
    "plastico": 0,
    "fruta": 37,
    "casca": 38,
}
PELES = ["#5b3420", "#7a4a2c", "#9a6238", "#c08654", "#e0ac7c", "#efc49a"]


def hand(L, osso, pele, tipo, lado, pm=2):
    """Mão com 4 dedos e polegar; dedos crescem em -y, palma para +z."""
    L.add(box(0.15, 0.15, 0.085, 0.035), T(0, -0.075, 0), pele, pm, osso)
    dobra = {"aberta": (0.12, 0.15), "solta": (0.55, 0.7), "punho": (1.45, 1.6), "aponta": (1.45, 1.6)}[tipo]
    for i in range(4):
        a, b_ = (0.05, 0.05) if tipo == "aponta" and i == 0 else dobra
        x = lado * (-0.055 + i * 0.037)
        M = T(x, -0.14, 0.0) @ RZ(0 if tipo != "aberta" else lado * (i - 1.5) * 0.10) @ RX(-a)
        reto = 1.35 if tipo == "aponta" and i == 0 else 1.0
        L.add(box(0.036, 0.075, 0.042, 0.017, 2), M @ T(0, -0.03, 0), pele, pm, osso)
        M = M @ T(0, -0.06, 0) @ RX(-b_)
        L.add(box(0.034, 0.068, 0.04, 0.016, 2), M @ S(1, reto, 1) @ T(0, -0.026, 0), pele, pm, osso)
    M = (
        T(-lado * 0.08, -0.05, 0.02)
        @ RZ(-lado * (0.75 if tipo in ("aberta", "solta") else 0.25))
        @ RX(-0.35 if tipo in ("aberta", "solta") else -1.0)
    )
    L.add(box(0.042, 0.10, 0.046, 0.02, 2), M @ T(0, -0.045, 0), pele, pm, osso)


def eye(L, osso, iris_o, x, y, z, iris, k=1.0):
    L.add(BALL, T(x, y, z) @ S(0.212 * k, 0.25 * k, 0.03), "#17100d", 0, osso)
    L.add(BALL, T(x, y, z + 0.008) @ S(0.188 * k, 0.226 * k, 0.034), "#fbf7ef", 13, osso)
    L.add(BALL, T(x, y - 0.004, z + 0.017) @ S(0.125 * k, 0.138 * k, 0.03), "#2a1408", 13, iris_o)
    L.add(BALL, T(x, y - 0.004, z + 0.0205) @ S(0.108 * k, 0.121 * k, 0.03), iris, 13, iris_o)
    L.add(BALL, T(x, y - 0.004, z + 0.025) @ S(0.06 * k, 0.07 * k, 0.028), "#080505", 13, iris_o)
    L.add(
        BALL_S,
        T(x + 0.026 * k, y + 0.032 * k, z + 0.036) @ S(0.034 * k, 0.036 * k, 0.016),
        "#ffffff",
        0,
        iris_o,
    )
    L.add(
        BALL_S,
        T(x - 0.022 * k, y - 0.03 * k, z + 0.036) @ S(0.016 * k, 0.016 * k, 0.012),
        "#ffffff",
        0,
        iris_o,
    )


def _ears(cab, d, pele, pm, hc, H, W, esc):
    k = d.get("orelhas", "humana")
    dentro = esc("#f2a0a0", 1.0)
    for s in (-1, 1):
        if k == "humana":
            cab(box(0.09, 0.16, 0.12, 0.04), T(s * 0.345, hc - 0.02, -0.01), esc(pele, 0.92), pm)
        elif k == "elfo":
            cab(
                lathe(((0, 0), (0.085, 0.02), (0.075, 0.12), (0, 0.34)), 12),
                T(s * 0.33, hc - 0.02, -0.02) @ RZ(-s * 1.15) @ S(1, 1, 0.5),
                pele,
                pm,
            )
        elif k == "gato":
            cab(
                crystal(4, 0.97, 0.785),
                T(s * 0.20, H - 0.06, 0) @ RZ(-s * 0.16) @ S(0.27, 0.30, 0.17),
                pele,
                pm,
            )
            cab(
                crystal(4, 0.97, 0.785),
                T(s * 0.20, H - 0.05, 0.05) @ RZ(-s * 0.16) @ S(0.17, 0.22, 0.10),
                dentro,
                2,
            )
        elif k == "coelho":
            cab(box(0.15, 0.52, 0.09, 0.044, 3), T(s * 0.15, H + 0.20, 0) @ RZ(-s * 0.14), pele, pm)
            cab(box(0.085, 0.40, 0.03, 0.014), T(s * 0.15, H + 0.20, 0.04) @ RZ(-s * 0.14), dentro, 2)
        elif k == "urso":
            cab(BALL, T(s * 0.25, H + 0.01, -0.02) @ S(0.23, 0.23, 0.13), pele, pm)
            cab(BALL_S, T(s * 0.25, H + 0.01, 0.045) @ S(0.13, 0.13, 0.05), dentro, 2)
        elif k == "antena":
            cab(
                tube(tuple((s * (0.14 + 0.10 * t), H + 0.34 * t, 0) for t in np.linspace(0, 1, 6)), 0.018, 7),
                np.eye(4),
                esc(pele, 0.7),
                0,
            )
            cab(BALL_S, T(s * 0.24, H + 0.36, 0) @ S(0.10), d.get("cor_antena") or "#ffd84a", 9)
        elif k == "robo":
            cab(cylinder(0.09, 0.10, 0.02, 16), T(s * 0.32, hc, 0) @ RZ(-s * 1.57), esc(pele, 0.7), 12)
            cab(cylinder(0.05, 0.16, 0.015, 12), T(s * 0.33, hc, 0) @ RZ(-s * 1.57), "#e0563f", 0)
        elif k == "chifre":
            cab(
                tube(
                    tuple(
                        (s * (0.20 + 0.16 * math.sin(t * 1.6)), H - 0.03 + 0.26 * t, 0.05 * t)
                        for t in np.linspace(0, 1, 8)
                    ),
                    0.055,
                    9,
                    0.12,
                ),
                np.eye(4),
                "#e9dcc0",
                0,
            )


def _nose(cab, d, pele, pm, hc, zf, esc):
    k = d.get("nariz", "humano")
    if k == "humano":
        cab(box(0.085, 0.075, 0.08, 0.035), T(0, hc - 0.065, zf + 0.015), esc(pele, 0.86), pm)
    elif k == "focinho":
        cab(box(0.30, 0.20, 0.14, 0.065, 4), T(0, hc - 0.135, zf + 0.02), esc(pele, 1.35), pm)
        cab(BALL_S, T(0, hc - 0.065, zf + 0.095) @ S(0.11, 0.08, 0.07), "#1c1413", 13)
    elif k == "bico":
        cab(
            lathe(((0.0, 0), (0.12, 0), (0.10, 0.08), (0, 0.24)), 16),
            T(0, hc - 0.085, zf - 0.01) @ RX(1.72) @ S(1.15, 1, 0.72),
            "#f5a21f",
            0,
        )
    elif k == "tromba":
        cab(
            tube(
                tuple(
                    (0, hc - 0.06 - 0.34 * t * t, zf + 0.22 * math.sin(t * 2.4))
                    for t in np.linspace(0, 1, 10)
                ),
                0.085,
                10,
                0.6,
            ),
            np.eye(4),
            pele,
            pm,
        )


def build_person(d):
    """d: pele, blusa(cor, material), calca, sapato, cabelo(tipo, cor), roupa, olhos, extras, maos."""
    L = Batch()
    rnd = random.Random(d.get("semente", 1))
    pele = d["pele"]
    pm = SKINS.get(d.get("pele_material"), 2)
    blusa, bm = d["blusa"]
    calca = d.get("calca", "#30435e")
    g = d.get("largo", 1.0)
    ck = d.get("cabeca", 1.0)
    W, H, D = 0.66, 0.58, 0.56
    roupa = d.get("roupa", "camiseta")
    esc = lambda c, k: tuple(v * k for v in (linear(c) if isinstance(c, str) else c))
    # tronco
    L.add(box(0.62 * g, 0.60, 0.40 * g, 0.13), T(0, 0.32, 0), blusa, bm, TRONCO)
    L.add(lathe(((0.15, 0), (0.17, 0.03), (0.15, 0.06)), 16), T(0, 0.60, 0), esc(blusa, 0.75), 1, TRONCO)
    L.add(box(0.2, 0.14, 0.2, 0.07), T(0, 0.64, 0), pele, pm, TRONCO)
    L.add(box(0.58 * g, 0.24, 0.39 * g, 0.11), T(0, 0.02, 0), calca, 1, RAIZ)
    L.add(box(0.635 * g, 0.055, 0.415 * g, 0.025), T(0, 0.055, 0), esc(blusa, 0.7), 1, TRONCO)
    if roupa == "macacao":
        L.add(box(0.44, 0.36, 0.05, 0.03), T(0, 0.27, 0.195 * g), calca, 1, TRONCO)
        L.add(box(0.2, 0.13, 0.03, 0.015), T(0, 0.30, 0.228 * g), esc(calca, 0.8), 1, TRONCO)
        for s in (-1, 1):
            L.add(box(0.085, 0.34, 0.45 * g, 0.03), T(s * 0.19, 0.475, 0), calca, 1, TRONCO)
            L.add(BALL_S, T(s * 0.17, 0.42, 0.235 * g) @ S(0.055, 0.055, 0.03), "#e8b53a", 12, TRONCO)
    if roupa in ("vestido", "avental"):
        ab = [
            (0.30 * g, 0.08),
            (0.335 * g, 0.0),
            (0.375 * g, -0.09),
            (0.415 * g, -0.19),
            (0.45 * g, -0.28),
            (0.455 * g, -0.30),
            (0.42 * g, -0.30),
        ][::-1]
        m = lathe(tuple(ab), 72).copy()
        an = np.arctan2(m[:, 2], m[:, 0])
        k = 1 + 0.055 * np.sin(an * 14) * np.clip((0.08 - m[:, 1]) / 0.38, 0, 1)
        m[:, 0] *= k
        m[:, 2] *= k
        m[:, 3] -= 0.35 * np.cos(an * 14) * -np.sin(an) * np.clip((0.08 - m[:, 1]) / 0.38, 0, 1)
        m[:, 5] -= 0.35 * np.cos(an * 14) * np.cos(an) * np.clip((0.08 - m[:, 1]) / 0.38, 0, 1)
        L.add(m, S(1, 1, 0.82), blusa, bm, SAIA)
        L.add(
            lathe(((0.44 * g, -0.31), (0.475 * g, -0.295), (0.445 * g, -0.27)), 28),
            S(1, 1, 0.82),
            "#f1e6cf",
            1,
            SAIA,
        )
        L.add(box(0.64 * g, 0.08, 0.42 * g, 0.035), T(0, 0.08, 0), "#f1e6cf", 1, TRONCO)
    if roupa == "avental":
        L.add(box(0.36, 0.34, 0.03, 0.015), T(0, 0.30, 0.20 * g), "#efe5cf", 1, TRONCO)
        L.add(box(0.38, 0.30, 0.03, 0.015), T(0, -0.10, 0.375 * g) @ RX(-0.34), "#efe5cf", 1, SAIA)
    if d.get("emblema"):  # nuvem de "psiu": bolso com sol
        L.add(box(0.2, 0.2, 0.03, 0.02), T(0, 0.33, 0.205 * g), "#fff3d6", 1, TRONCO)
        L.add(BALL_S, T(0, 0.33, 0.225 * g) @ S(0.10, 0.10, 0.02), d["emblema"], 1, TRONCO)
        for i in range(8):
            L.add(
                box(0.014, 0.035, 0.012, 0.005, 1),
                T(0, 0.33, 0.225 * g) @ RZ(i * 0.785) @ T(0, 0.072, 0),
                d["emblema"],
                1,
                TRONCO,
            )
    if roupa == "traje":
        L.add(box(0.52 * g, 0.62, 0.20, 0.08), T(0, 0.36, -0.29 * g), esc(blusa, 0.8), 0, TRONCO)
        L.add(box(0.30, 0.20, 0.06, 0.03), T(0, 0.32, 0.20 * g), "#dfe4ea", 0, TRONCO)
        for i, c in enumerate(("#e0403a", "#f2c230", "#3aa7e0")):
            L.add(BALL_S, T(-0.08 + i * 0.08, 0.34, 0.235 * g) @ S(0.05, 0.05, 0.03), c, 13, TRONCO)
        for s in (-1, 1):
            L.add(
                lathe(((0.135, 0), (0.165, 0.03), (0.135, 0.06)), 16),
                T(0, -0.24, 0),
                "#dfe4ea",
                12,
                BE if s == 1 else BD,
            )
    if roupa == "armadura":
        L.add(box(0.655 * g, 0.44, 0.43 * g, 0.12), T(0, 0.39, 0), blusa, 12, TRONCO)
        L.add(box(0.10, 0.34, 0.05, 0.02), T(0, 0.38, 0.215 * g), "#e6b23c", 12, TRONCO)
        for s in (-1, 1):
            L.add(BALL, T(0, -0.02, 0) @ S(0.33, 0.26, 0.33), blusa, 12, BE if s == 1 else BD)
            L.add(box(0.19, 0.20, 0.19, 0.06), T(0, -0.17, 0), blusa, 12, AE if s == 1 else AD)
    if roupa == "jaleco":
        for s in (-1, 1):
            L.add(box(0.27 * g, 0.92, 0.44 * g, 0.05), T(s * 0.185 * g, 0.15, 0.0), "#f4f3ee", 1, TRONCO)
            L.add(
                box(0.13, 0.24, 0.03, 0.012),
                T(s * 0.11, 0.48, 0.225 * g) @ RZ(s * 0.35),
                "#ffffff",
                1,
                TRONCO,
            )
        L.add(box(0.10, 0.34, 0.03, 0.012), T(0, 0.40, 0.205 * g), blusa, bm, TRONCO)
    if d.get("cinto"):
        L.add(box(0.64 * g, 0.08, 0.43 * g, 0.03), T(0, 0.10, 0), d["cinto"], 4, TRONCO)
        L.add(box(0.13, 0.11, 0.04, 0.015), T(0, 0.10, 0.215 * g), "#e6b23c", 12, TRONCO)
    if d.get("cachecol"):
        L.add(
            lathe(((0.17, 0), (0.27, 0.03), (0.28, 0.10), (0.18, 0.14)), 22),
            T(0, 0.56, 0),
            d["cachecol"],
            15,
            TRONCO,
        )
        L.add(box(0.14, 0.34, 0.05, 0.02), T(0.13, 0.42, 0.22 * g) @ RZ(0.1), d["cachecol"], 15, TRONCO)
    if d.get("capa"):
        n = 14
        X = np.linspace(-1, 1, n)
        Y = np.linspace(0, 1, 9)
        xx, yy = np.meshgrid(X, Y, indexing="ij")
        w = 0.30 + 0.26 * yy
        P = np.stack([xx * w, -yy * 1.12, -0.06 - 0.22 * yy - 0.05 * np.cos(xx * 9) * yy + 0.10 * xx**2], -1)
        N = np.cross(np.gradient(P, axis=0), np.gradient(P, axis=1))
        N /= np.linalg.norm(N, axis=-1, keepdims=True) + 1e-9
        L.add(grid(P, N), np.eye(4), d["capa"], 1, CAPA)
        L.add(lathe(((0.20, 0), (0.27, 0.03), (0.20, 0.08)), 20), T(0, 0.57, 0), d["capa"], 1, TRONCO)
    if d.get("cauda") and d["cauda"] != "nenhuma":
        k = d["cauda"]
        cc2 = d.get("cor_cauda") or pele
        R = {"longa": 0.05, "peluda": 0.13, "reptil": 0.12}.get(k, 0.06)
        tip = {"longa": 0.7, "peluda": 0.5, "reptil": 0.1}.get(k, 0.7)
        L.add(
            tube(
                tuple(
                    (0, 0.55 * math.sin(t * 1.9) * (1 if k != "reptil" else -0.25), -0.62 * t)
                    for t in np.linspace(0, 1, 12)
                ),
                R,
                10,
                tip,
            ),
            np.eye(4),
            cc2,
            {"peluda": 26}.get(k, pm),
            CAUDA,
        )
        if k == "peluda":
            L.add(BALL, T(0, 0.50, -0.56) @ S(0.30, 0.36, 0.32), cc2, 26, CAUDA)
    # braços
    for s, B, A_, M_ in ((1, BE, AE, ME), (-1, BD, AD, MD)):
        L.add(box(0.235, 0.30, 0.245, 0.095), T(0, -0.10, 0), blusa, bm, B)
        L.add(box(0.245, 0.05, 0.255, 0.022), T(0, -0.235, 0), esc(blusa, 0.72), 1, B)
        L.add(box(0.16, 0.24, 0.165, 0.07), T(0, -0.24, 0), pele, pm, B)
        L.add(box(0.17, 0.33, 0.172, 0.07), T(0, -0.14, 0), pele, pm, A_)
        hand(
            L,
            M_,
            d.get("luvas") or pele,
            d.get("maos", ("solta", "solta"))[0 if s == 1 else 1],
            s,
            1 if d.get("luvas") else pm,
        )
        if d.get("pulseira"):
            L.add(lathe(((0.09, 0), (0.098, 0.02), (0.09, 0.04)), 14), T(0, -0.29, 0), d["pulseira"], 0, A_)
    # pernas
    curta = d.get("bermuda", False)
    for C, P in ((CE, PE), (CD, PD)):
        L.add(
            box(0.265 * g, 0.40, 0.29 * g, 0.09),
            T(0, -0.17, 0),
            calca if roupa not in ("vestido",) else pele,
            1 if roupa != "vestido" else pm,
            C,
        )
        L.add(
            box(0.215 * g, 0.36, 0.23 * g, 0.08),
            T(0, -0.14, 0),
            pele if curta or roupa == "vestido" else calca,
            pm if curta or roupa == "vestido" else 1,
            P,
        )
        if not curta and roupa != "vestido":
            L.add(box(0.25 * g, 0.07, 0.265 * g, 0.03), T(0, -0.27, 0), esc(calca, 0.8), 1, P)
        sp = d.get("sapato", "#7b2d20")
        L.add(box(0.225, 0.12, 0.36, 0.055), T(0, -0.345, 0.06), sp, 0, P)
        L.add(box(0.235, 0.05, 0.38, 0.02), T(0, -0.392, 0.062), "#efe9dc", 0, P)
        for i in range(3):
            L.add(
                box(0.12, 0.014, 0.02, 0.006, 1), T(0, -0.283 - i * 0.008, 0.06 + i * 0.045), "#f7f2e6", 1, P
            )
        if d.get("meia"):
            L.add(box(0.225, 0.10, 0.24, 0.045), T(0, -0.24, 0), d["meia"], 15, P)
    # cabeça (origem no queixo)
    K = S(ck)
    hc = H / 2

    def cab(m, M, c, k, o=CABECA):
        L.add(m, K @ M, c, k, o)

    cab(box(W, H, D, 0.17, 5), T(0, hc, 0), pele, pm)
    _ears(cab, d, pele, pm, hc, H, W, esc)
    zf = D / 2
    _nose(cab, d, pele, pm, hc, zf, esc)
    if pm == 2:
        for s in (-1, 1):
            cab(
                BALL_S,
                T(s * 0.235, hc - 0.13, zf - 0.012) @ S(0.13, 0.085, 0.03),
                esc(pele, 1.12)
                if d.get("sem_blush")
                else tuple(np.array(linear(pele)) * 0.75 + np.array([0.16, 0.02, 0.02])),
                2,
            )
    # rosto: ossos na origem do próprio olho, em escala de cabeça
    for o, i in ((OE, IE), (OD, ID)):
        eye(L, o, i, 0, 0, 0, d.get("olhos", "#7a4316"), ck * d.get("olhao", 1.0))
    cb, cc = d.get("cabelo", ("curto", "#1c120d"))
    tampado = d.get("chapeu") in ("gorro", "bone", "capacete", "cartola", "mago", "cowboy", "palha")
    if tampado and cb in ("topete", "coque"):  # o chapéu cobre o alto da cabeça
        cb = "curto"
    sb = d.get("sobrancelha", cc)
    for o in (SE, SD):
        L.add(box(0.17 * ck, 0.042 * ck, 0.04 * ck, 0.018, 2), np.eye(4), sb, 11, o)
    L.add(BALL, S(0.2 * ck, 0.15 * ck, 0.03), "#3a0d0c", 0, BOCA)
    L.add(box(0.15 * ck, 0.04 * ck, 0.02, 0.01, 2), T(0, 0.042 * ck, 0.014), "#fffaf0", 0, BOCA)
    L.add(BALL_S, T(0, -0.035 * ck, 0.012) @ S(0.12 * ck, 0.06 * ck, 0.02), "#c4484a", 0, BOCA)
    arco = tuple((math.sin(a) * 0.105, -math.cos(a) * 0.06 + 0.05, 0.0) for a in np.linspace(-1.1, 1.1, 9))
    L.add(tube(arco, 0.0125, 6), S(ck), "#3a1712", 0, SORRISO)
    arco2 = tuple((x, -y, z) for x, y, z in arco)
    L.add(tube(arco2, 0.0125, 6), S(ck * 0.8), "#3a1712", 0, TRISTE)
    if d.get("bigode"):
        for s in (-1, 1):
            cab(box(0.15, 0.065, 0.06, 0.03), T(s * 0.07, hc - 0.125, zf + 0.02) @ RZ(-s * 0.25), cc, 11)
    if d.get("barba"):
        cab(box(W + 0.03, 0.24, D + 0.02, 0.10), T(0, 0.07, 0.012), cc, 11)
        for i in range(26):
            a = rnd.uniform(-1.5, 1.5)
            cab(BALL_S, T(math.sin(a) * 0.31, rnd.uniform(-0.06, 0.10), math.cos(a) * 0.27) @ S(0.13), cc, 11)
    if d.get("oculos"):
        for s in (-1, 1):
            cab(
                tube(
                    tuple((math.cos(a) * 0.135, math.sin(a) * 0.145, 0) for a in np.linspace(0, 6.283, 22)),
                    0.013,
                    6,
                ),
                T(s * 0.145, hc + 0.035, zf + 0.05),
                d["oculos"],
                0,
            )
        cab(box(0.05, 0.018, 0.018, 0.008, 1), T(0, hc + 0.05, zf + 0.052), d["oculos"], 0)
    # cabelo
    if cb in ("cachos", "coques", "black"):
        n = {"cachos": 210, "coques": 150, "black": 330}[cb]
        cresce = {"cachos": 0.03, "coques": 0.0, "black": 0.09}[cb]
        for i in range(n):
            y = 1 - 2 * (i + 0.5) / n
            a = i * 2.39996
            r = math.sqrt(1 - y * y)
            v = np.array([math.cos(a) * r, y, math.sin(a) * r])
            q = np.sign(v) * np.abs(v) ** 0.62
            p = np.array(
                [q[0] * (W / 2 + cresce), hc + q[1] * (H / 2 + 0.02 + cresce), q[2] * (D / 2 + cresce)]
            )
            if p[1] < hc + 0.265 and p[2] > 0.02:
                continue
            if p[1] < hc - 0.12:
                continue
            if tampado and p[1] > H - 0.10:
                continue
            t = rnd.uniform(0.09, 0.15)
            cab(BALL_S, T(*p) @ S(t, t, t), esc(cc, rnd.uniform(0.7, 1.6)), 11)
        if cb == "coques":
            for s in (-1, 1):
                for i in range(60):
                    y = 1 - 2 * (i + 0.5) / 60
                    a = i * 2.39996
                    r = math.sqrt(1 - y * y)
                    t = rnd.uniform(0.075, 0.11)
                    cab(
                        BALL_S,
                        T(
                            s * 0.27 + math.cos(a) * r * 0.145,
                            H + 0.13 + y * 0.135,
                            -0.04 + math.sin(a) * r * 0.145,
                        )
                        @ S(t),
                        esc(cc, rnd.uniform(0.7, 1.7)),
                        11,
                    )
                cab(
                    lathe(((0.10, 0), (0.125, 0.025), (0.10, 0.05)), 16),
                    T(s * 0.245, H + 0.0, -0.03) @ RZ(-s * 0.3),
                    d.get("laco", "#f04a63"),
                    1,
                )
    elif cb in ("curto", "liso", "coque", "topete"):
        cab(box(W + 0.05, 0.20, D + 0.05, 0.10), T(0, H - 0.035, -0.01), cc, 11)
        cab(box(W + 0.05, 0.42, 0.20, 0.09), T(0, H - 0.20, -D / 2 + 0.05), cc, 11)
        for s in (-1, 1):
            cab(
                box(0.07, 0.20 if cb != "liso" else 0.42, 0.32, 0.03),
                T(s * (W / 2 + 0.01), H - 0.15 - (0.1 if cb == "liso" else 0), -0.09),
                cc,
                11,
            )
        for i in range(0 if tampado else 9):  # franja em mechas
            x = -0.29 + i * 0.0725
            cab(
                box(0.09, 0.17, 0.07, 0.03, 2),
                T(x, H - 0.055 + 0.015 * math.sin(i * 2.1), D / 2 + 0.012)
                @ RZ(0.18 * math.sin(i * 1.7) + 0.15)
                @ RX(-0.12),
                esc(cc, rnd.uniform(0.8, 1.35)),
                11,
            )
        if cb == "coque":
            cab(BALL, T(0, H + 0.13, -0.10) @ S(0.32, 0.27, 0.32), cc, 11)
            cab(lathe(((0.12, 0), (0.145, 0.03), (0.12, 0.06)), 16), T(0, H + 0.02, -0.10), esc(cc, 0.7), 11)
            for i in range(7):
                cab(
                    tube(
                        tuple(
                            (math.cos(a) * 0.15, 0.11 * math.sin(a * 1.0), math.sin(a) * 0.15)
                            for a in np.linspace(0, 3.1, 8)
                        ),
                        0.022,
                        6,
                    ),
                    T(0, H + 0.10, -0.10) @ RY(i * 0.9),
                    esc(cc, 1.25),
                    11,
                )
        if cb == "topete":
            for i in range(26):
                cab(
                    box(0.10, 0.20, 0.10, 0.04, 2),
                    T(rnd.uniform(-0.27, 0.27), H + 0.05, rnd.uniform(-0.2, 0.24))
                    @ RX(rnd.uniform(-0.5, 0.7))
                    @ RZ(rnd.uniform(-0.5, 0.5)),
                    esc(cc, rnd.uniform(0.7, 1.5)),
                    11,
                )
    ch = d.get("chapeu")
    cc_ = d.get("cor_chapeu") or "#c9402f"
    if ch == "palha":
        cab(
            lathe(
                (
                    (0.0, 0.0),
                    (0.50, 0.0),
                    (0.54, 0.02),
                    (0.52, 0.045),
                    (0.34, 0.05),
                    (0.33, 0.22),
                    (0.27, 0.28),
                    (0, 0.29),
                ),
                28,
            ),
            T(0, H - 0.05, -0.01) @ RX(-0.06),
            "#d9ab4e",
            11,
        )
        cab(
            lathe(((0.335, 0.06), (0.35, 0.09), (0.335, 0.13)), 28),
            T(0, H - 0.05, -0.01) @ RX(-0.06),
            "#8c2f24",
            1,
        )
        for r in (0.40, 0.46, 0.51):
            cab(
                lathe(((r, 0.035), (r + 0.012, 0.052), (r + 0.024, 0.035)), 28),
                T(0, H - 0.045, -0.01) @ RX(-0.06),
                "#b98832",
                11,
            )
    if ch == "bone":
        cab(box(W + 0.08, 0.24, D + 0.08, 0.12), T(0, H - 0.0, -0.01), d.get("cor_chapeu", "#1f6fb2"), 1)
        cab(
            box(0.44, 0.035, 0.30, 0.016),
            T(0, H - 0.06, D / 2 + 0.14) @ RX(0.14),
            d.get("cor_chapeu", "#1f6fb2"),
            1,
        )
    if ch == "coroa":
        cab(lathe(((0.27, 0), (0.30, 0.02), (0.29, 0.16), (0.26, 0.16)), 28), T(0, H - 0.02, 0), cc_, 12)
        for i in range(8):
            cab(
                box(0.10, 0.15, 0.035, 0.012, 2),
                T(0, H + 0.12, 0) @ RY(i * 0.785) @ T(0, 0.05, 0.28) @ RZ(0.785) @ S(0.8),
                cc_,
                12,
            )
            cab(
                BALL_S,
                T(0, H + 0.06, 0) @ RY(i * 0.785) @ T(0, 0, 0.30) @ S(0.055),
                ["#e0263c", "#2f7fe0", "#2fb86a"][i % 3],
                13,
            )
    if ch == "cartola":
        cab(
            lathe(
                (
                    (0, 0),
                    (0.46, 0),
                    (0.48, 0.025),
                    (0.46, 0.045),
                    (0.29, 0.05),
                    (0.31, 0.46),
                    (0.29, 0.48),
                    (0, 0.48),
                ),
                28,
            ),
            T(0, H - 0.03, 0) @ RX(-0.05),
            cc_,
            1,
        )
        cab(
            lathe(((0.298, 0.07), (0.31, 0.09), (0.30, 0.15)), 28),
            T(0, H - 0.03, 0) @ RX(-0.05),
            "#c4313f",
            1,
        )
    if ch == "gorro":
        cab(box(W + 0.09, 0.30, D + 0.09, 0.14, 4), T(0, H + 0.0, -0.01), cc_, 1)
        cab(box(W + 0.13, 0.11, D + 0.13, 0.05), T(0, H - 0.10, -0.01), "#f3ede0", 1)
        cab(BALL, T(0, H + 0.19, 0) @ S(0.19), "#f3ede0", 26)
    if ch == "capacete":
        cab(box(W + 0.12, 0.40, D + 0.14, 0.19, 5), T(0, H - 0.06, -0.03), cc_, 0)
        cab(box(W + 0.15, 0.05, D + 0.20, 0.02), T(0, H - 0.20, 0.0), esc(cc_, 0.6), 0)
        cab(box(0.12, 0.42, D + 0.18, 0.05), T(0, H - 0.05, -0.03), esc(cc_, 1.6), 0)
    if ch == "mago":
        cab(
            lathe(
                (
                    (0, 0),
                    (0.50, 0),
                    (0.52, 0.02),
                    (0.50, 0.04),
                    (0.30, 0.06),
                    (0.20, 0.34),
                    (0.08, 0.62),
                    (0, 0.74),
                ),
                28,
            ),
            T(0, H - 0.05, -0.02) @ RX(-0.12),
            cc_,
            1,
        )
        cab(
            lathe(((0.29, 0.07), (0.305, 0.10), (0.265, 0.16)), 28),
            T(0, H - 0.05, -0.02) @ RX(-0.12),
            "#e9b233",
            1,
        )
        for i in range(7):
            cab(
                extrude(STAR, 0.02),
                T(0, H - 0.05, -0.02)
                @ RX(-0.12)
                @ RY(i * 2.4)
                @ T(0, 0.22 + 0.05 * i, 0.245 - 0.032 * i)
                @ S(0.085),
                "#ffd95a",
                12,
            )
    if ch == "cowboy":
        cab(
            lathe(
                (
                    (0, 0),
                    (0.50, 0.05),
                    (0.53, 0.09),
                    (0.50, 0.075),
                    (0.31, 0.05),
                    (0.30, 0.22),
                    (0.24, 0.30),
                    (0, 0.27),
                ),
                28,
            ),
            T(0, H - 0.04, -0.01) @ S(1.05, 1, 0.95),
            cc_,
            1,
        )
        cab(
            lathe(((0.312, 0.05), (0.325, 0.08), (0.31, 0.12)), 28),
            T(0, H - 0.04, -0.01) @ S(1.05, 1, 0.95),
            "#3a2015",
            1,
        )
    if ch == "astronauta":
        cab(
            tube(
                tuple(
                    (math.sin(a) * 0.47, hc + 0.02 - math.cos(a) * 0.47, 0.16)
                    for a in np.linspace(0, 6.283, 30)
                ),
                0.05,
                10,
            ),
            np.eye(4),
            "#eef1f5",
            0,
        )
        cab(box(W + 0.20, 0.92, 0.30, 0.15, 4), T(0, hc + 0.02, -0.24), "#eef1f5", 0)
        cab(lathe(((0.30, 0), (0.38, 0.03), (0.38, 0.09), (0.30, 0.12)), 28), T(0, -0.07, 0), "#c9cfd8", 12)
        for s in (-1, 1):
            cab(cylinder(0.09, 0.10, 0.03, 16), T(s * 0.42, hc, -0.10) @ RZ(-s * 1.57), "#e0563f", 0)
    if ch == "festa":
        cab(lathe(((0.0, 0), (0.20, 0), (0.0, 0.46)), 22), T(0.03, H + 0.0, 0) @ RZ(-0.10), "#f2407a", 0)
        for i in range(16):
            a = i * 2.4
            h_ = 0.04 + i * 0.023
            r = 0.2 * (1 - h_ / 0.46)
            cab(
                BALL_S,
                T(0.03, H, 0) @ RZ(-0.10) @ T(math.cos(a) * r, h_, math.sin(a) * r) @ S(0.045),
                ["#ffd84a", "#5fd0ff", "#ffffff"][i % 3],
                0,
            )
        for i in range(20):
            cab(
                box(0.02, 0.09, 0.02, 0.008, 1),
                T(0.03, H, 0) @ RZ(-0.10) @ T(0, 0.46, 0) @ RY(i * 1.3) @ RX(i * 0.5) @ T(0, 0.04, 0),
                ["#ffd84a", "#5fd0ff", "#ffffff"][i % 3],
                0,
            )
        cab(
            tube(
                tuple(
                    (math.sin(a) * 0.345, hc - 0.02 - math.cos(a) * 0.33, 0.06)
                    for a in np.linspace(-1.9, 1.9, 20)
                ),
                0.005,
                5,
            ),
            np.eye(4),
            "#e9a7bd",
            0,
        )
    if d.get("flor"):
        for i in range(6):
            cab(
                BALL_S,
                T(0.29, H - 0.04, 0.20) @ RY(0.6) @ RZ(i * 1.047) @ T(0, 0.055, 0) @ S(0.075, 0.09, 0.04),
                d["flor"],
                21,
            )
        cab(BALL_S, T(0.31, H - 0.04, 0.222) @ S(0.06), "#ffd34d", 0)
    if d.get("brinco"):
        for s in (-1, 1):
            cab(BALL_S, T(s * 0.37, hc - 0.13, 0.02) @ S(0.06), "#ffc93d", 12)
    if d.get("colar"):
        for i in range(17):
            a = -1.5 + i * 0.1875
            L.add(
                BALL_S,
                T(math.sin(a) * 0.23, 0.55 - 0.10 * math.cos(a), 0.10 + math.cos(a) * 0.125 * g) @ S(0.055),
                d["colar"],
                12,
                TRONCO,
            )
    fecha = tuple(
        (math.sin(a) * 0.095, -math.cos(a) * 0.075 + 0.04, 0.012) for a in np.linspace(-1.25, 1.25, 11)
    )
    for o in (FE, FD):
        L.add(tube(fecha, 0.014, 6), S(ck), "#2a120d", 0, o)
        for q in (-1, 0, 1):
            L.add(
                box(0.012, 0.045, 0.012, 0.005, 1),
                S(ck) @ T(q * 0.06, -0.045 + abs(q) * 0.015, 0.014) @ RZ(q * 0.5),
                "#2a120d",
                0,
                o,
            )
    return L


def _membro(o, alvo, l1, l2, dica):
    """Cinemática inversa de dois ossos: devolve cotovelo e ponta."""
    v = alvo - o
    d = np.linalg.norm(v)
    dd = min(max(d, abs(l1 - l2) + 0.02), l1 + l2 - 0.002)
    u = v / (d + 1e-9)
    a = (l1 * l1 - l2 * l2 + dd * dd) / (2 * dd)
    h = math.sqrt(max(l1 * l1 - a * a, 0))
    p = dica - u * (dica @ u)
    p /= np.linalg.norm(p) + 1e-9
    return o + u * a + p * h, o + u * dd


REST = dict(
    quadril=(0, 0, 0),
    giro=0.0,
    tronco=(0, 0, 0),
    cabeca=(0, 0, 0),
    me=(0.42, 0.72, 0.10),
    md=(-0.42, 0.72, 0.10),
    rme=None,
    rmd=None,
    pe=(0.15, 0, 0),
    pd=(-0.15, 0, 0),
    ppe=0.0,
    ppd=0.0,
    pisca=1.0,
    olhar=(0, 0),
    sobr=0.0,
    brava=0.0,
    boca=0.0,
    boca_l=1.0,
    sorri=1.0,
    olhao=1.0,
    amassa=1.0,
    vento=0.0,
    rabo=0.0,
    prop=None,
)


def pose_bones(d, base_m, pose):
    """Matrizes do mundo (NB, 4, 4). Alvos de mãos e pés em coordenadas do boneco (adulto ≈ 2,0 de altura)."""
    p = {**REST, **pose}
    B = np.zeros((NB, 4, 4))
    g = d.get("largo", 1.0)
    ck = d.get("cabeca", 1.0)
    q = np.array(p["quadril"], float)
    q[1] += 0.82
    R = T(*q) @ RY(p["giro"])
    B[RAIZ] = R
    rx, ry, rz = p["tronco"]
    am = p["amassa"]
    Tr = R @ T(0, 0.02, 0) @ RY(ry) @ RX(rx) @ RZ(rz) @ S(1 / math.sqrt(am), am, 1 / math.sqrt(am))
    B[TRONCO] = Tr
    B[SAIA] = R
    B[CAPA] = Tr @ T(0, 0.60, -0.20 * g) @ RX(0.10 + p["vento"])
    B[CAUDA] = R @ T(0, 0.0, -0.19 * g) @ RY(p["rabo"])
    hx, hy, hz = p["cabeca"]
    C = Tr @ T(0, 0.655, 0.02) @ RY(hy) @ RX(hx) @ RZ(hz) @ S(1 / math.sqrt(am), am, 1 / math.sqrt(am))
    B[CABECA] = C
    for s, bb, a, m, al, rot in ((1, BE, AE, ME, p["me"], p["rme"]), (-1, BD, AD, MD, p["md"], p["rmd"])):
        o = (Tr @ np.array([s * (0.335 * g + 0.06), 0.50, 0, 1]))[:3]
        al = np.array(al, float)
        c, f = _membro(o, al, 0.30, 0.30, np.array([s * 0.55, -0.65, -0.6]))
        zz = np.array([0, 0.3, 1.0])
        B[bb] = frame(o, o - c, zz)
        B[a] = frame(c, c - f, zz)
        B[m] = B[a] @ T(0, -0.30, 0) @ RY(-s * 1.2) if rot is None else T(*f) @ rot
    for s, cx, pr, al, pt in ((1, CE, PE, p["pe"], p["ppe"]), (-1, CD, PD, p["pd"], p["ppd"])):
        o = (R @ np.array([s * 0.15 * g, -0.05, 0, 1]))[:3]
        al = np.array(al, float) + (0, 0.41 - 0.0, 0)
        c, f = _membro(o, al, 0.34, 0.03, np.array([0, 0.1, 1.0])) if False else (None, None)
        # coxa vai até o joelho; canela + pé é uma peça só, com o pé podendo empinar
        v = al - o
        k = o + v * 0.80 / max(1.0, np.linalg.norm(v) / 0.62)
        k = k + np.array([0, 0, max(0.0, 0.36 - np.linalg.norm(v)) * 0.9])
        B[cx] = frame(o, o - k, np.array([0, 0.2, 1.0]))
        B[pr] = T(*al) @ RY(p["giro"] * 0.6) @ RX(pt)
    zf, hc = 0.28 * ck, 0.29 * ck
    ok = d.get("olhao", 1.0)
    for s, o, i, sb in ((1, OE, IE, SE), (-1, OD, ID, SD)):
        x = s * 0.145 * ck
        e = p["pisca"]
        E = C @ T(x, hc + 0.035 * ck, zf + 0.002)
        B[o] = E @ (S(p["olhao"], e * p["olhao"], 1) if e > 0.22 else S(1e-4))
        B[FE if s == 1 else FD] = E @ S(1 if e <= 0.22 else 1e-4)
        lx, ly = p["olhar"]
        B[i] = (
            E @ T(lx * 0.03 * ck, ly * 0.034 * ck, 0) @ S(1, 1 if e > 0.3 else 0.001, 1 if e > 0.3 else 0.001)
        )
        B[sb] = (
            C
            @ T(x, hc + (0.205 + 0.05 * p["sobr"]) * ck * (1 + 0.15 * (ok - 1)), zf + 0.012)
            @ RZ(s * (0.08 + p["brava"]))
        )
    B[PROP] = p["prop"] if p["prop"] is not None else S(1e-4)
    b_ = p["boca"]
    Mb = C @ T(0, hc - 0.185 * ck, zf + 0.004)
    B[BOCA] = Mb @ S(p["boca_l"] * (0.75 + 0.25 * b_), max(b_, 0.001), 1) if b_ > 0.06 else Mb @ S(1e-4)
    aberto = b_ > 0.06
    B[SORRISO] = (
        Mb
        @ T(0, 0, 0.006)
        @ (S(p["sorri"], abs(p["sorri"]), 1) if not aberto and p["sorri"] > 0.05 else S(1e-4))
    )
    B[TRISTE] = Mb @ T(0, 0, 0.006) @ (S(1) if not aberto and p["sorri"] < -0.05 else S(1e-4))
    return base_m[None] @ B


def parts_anchor(kind, k):
    """Osso e matriz de um acessório: cabeca (base = queixo), tronco (base = cintura), costas."""
    return {
        "cabeca": (CABECA, S(k)),
        "tronco": (TRONCO, np.eye(4)),
        "costas": (TRONCO, T(0, 0, -0.22) @ RY(math.pi)),
    }.get(kind, (CABECA, S(k)))


def stand(x, z, yaw, k=1.0, y=0.0):
    return T(x, y, z) @ RY(yaw) @ S(k)
