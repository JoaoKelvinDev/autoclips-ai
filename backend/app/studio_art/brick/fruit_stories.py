"""Histórias da novela das frutas. Cada função devolve elenco, vozes, trilha e planos (um por fala)."""

import math
import random

import numpy as np

from app.studio_art.brick import people as pp
from app.studio_art.brick.mesh import RX, RY, T, box, tube

ANTONIO, FRANCISCA, THALITA = (
    "pt-BR-AntonioNeural",
    "pt-BR-FranciscaNeural",
    "pt-BR-ThalitaMultilingualNeural",
)
PI = math.pi


def a(who, x, z, yaw=0.0, do="parado", feel="calmo", **more):  # noqa: ANN001, ANN003, ANN201
    return {"who": who, "x": x, "z": z, "yaw": yaw, "do": do, "feel": feel, **more}


def povo(
    n,
    xs,
    zs,
    do="parado",
    feel="calmo",
    yaw=0.0,
    seed=1,
    look=None,
    gap=1.0,
    kinds=("maca", "limao", "tomate", "pera", "morango", "uva", "berinjela", "laranja"),
):  # noqa: ANN001, ANN201, PLR0913
    """Figurantes espalhados, sem sobrepor."""
    r, out = random.Random(seed), []
    for _ in range(400):
        if len(out) >= n:
            break
        x, z = r.uniform(*xs), r.uniform(*zs)
        if any(math.hypot(x - q["x"], z - q["z"]) < gap for q in out):
            continue
        k = kinds[len(out) % len(kinds)]
        d = {
            "fruta": k, "blusa": (r.choice(("#e2574c", "#f0a03c", "#3f85c4", "#4fa88b", "#d9739a", "#f1ead8")), r.choice((1, 14, 15, 16))),
            "calca": r.choice(("#2d4a72", "#4a3a2c", "#6b6f78")), "cilios": k in ("morango", "uva", "laranja"), "alto": r.uniform(0.94, 1.05), "largo": 0.95, **(look or {}),
        }  # fmt: skip
        out.append(
            a(
                d,
                x,
                z,
                yaw + r.uniform(-0.2, 0.2),
                r.choice(do) if isinstance(do, tuple) else do,
                feel,
                f=r.uniform(0, 6),
            )
        )
    return out


def _coil(L):  # noqa: ANN001, ANN202
    """Mangueiras enroladas nos dois ombros."""
    for s in (-1, 1):
        for q in range(3):
            pts = tuple(
                (0, math.cos(k) * (0.20 + q * 0.055), math.sin(k) * (0.20 + q * 0.055))
                for k in np.linspace(0, 6.284, 22)
            )
            L.add(tube(pts, 0.036, 7), T(s * (0.34 + 0.02 * q), 0.50, 0.0), "#e9dcc0", 1, pp.TRONCO)


def _bandage(L):  # noqa: ANN001, ANN202
    L.add(box(0.30, 0.13, 0.02, 0.008, 1), T(0.12, 0.60, 0.40) @ RY(0.3) @ RX(-0.2), "#f7f2e6", 1, pp.CABECA)


FUT = dict(blusa=("#1d62c9", 1), calca="#ffffff", bermuda=True, sapato="#1b1b1f", meia="#1d62c9", largo=0.92)


# =============================================================================== 1. Laranana
def laranana() -> dict:
    lara = dict(
        fruta="laranja", topo=["casca_banana"], olhos="#7a4316", sobr_cor="#8a4a10", voz="lara", sobr_k=1.1
    )
    cast = {
        "lara_velho": {**lara, "blusa": ("#d9cdb4", 1), "calca": "#6b6f78", "bermuda": True, "sapato": "#5a3a24", "largo": 0.90, "alto": 0.94},
        "lara_casa": {**lara, "blusa": ("#c9d6e6", 15), "calca": "#5a6a86", "largo": 0.90},
        "lara": {**lara, **FUT, "numero": "10"},
        "limao": dict(fruta="limao", **FUT, numero="8", voz="limao", olhos="#3f6a2a"),
        "maca": dict(fruta="maca", **FUT, numero="7", voz="maca"),
        "tecnico": dict(fruta="berinjela", topo=[], chapeu="bone", cor_chapeu="#d8433b", chapeu_y=0.74, blusa=("#2f8f5a", 1), listra="#f4f4f0", calca="#22262e", manga="longa", bigode="#1b1020", voz="tecnico", largo=1.08, cracha=True),
        "pai": dict(fruta="banana", blusa=("#ece6da", 1), manga="regata", barriga=True, corrente=True, bermuda=True, calca="#4a6a94", sapato="#8a5a34", sobr_k=1.5, sobr_cor="#8a6414", voz="pai", largo=1.08),
        "mae": dict(fruta="laranja", topo=["folha"], roupa="vestido", blusa=("#4f9f8b", 16), cilios=True, batom="#c23a2a", sapato="#b8453a", voz="mae", largo=0.95),
        "porteiro": dict(fruta="pera", topo=[], chapeu="quepe", cor_chapeu="#25344e", chapeu_y=0.70, blusa=("#cfe0f0", 1), gravata="#25344e", calca="#25344e", manga="longa", cracha=True, voz="porteiro"),
    }  # fmt: skip
    time_ = dict(FUT, numero="9")
    torcida = dict(blusa=("#1d62c9", 1))

    def shot(t: float):  # noqa: ANN202
        """Bola parada, chute aos 0,95 s e voo na direção do gol, subindo no canto."""
        k = max(0.0, t - 0.98)
        return T(0.10 + 1.70 * k, 0.18 + 2.05 * k - 0.55 * k * k, -3.0 - 11.5 * k) @ RX(-16 * k)

    return {
        "titulo": "Laranana: o filho que o pai largou",
        "voices": {
            "lara": dict(name=ANTONIO, pitch=14, rate=8, corpo=1.07), "limao": dict(name=ANTONIO, pitch=20, rate=12, corpo=1.17),
            "maca": dict(name=FRANCISCA, pitch=-8, rate=10, corpo=0.95), "tecnico": dict(name=ANTONIO, pitch=-10, rate=10, corpo=0.88),
            "pai": dict(name=ANTONIO, pitch=0, rate=2, corpo=0.95), "mae": dict(name=FRANCISCA, pitch=4, rate=12), "porteiro": dict(name=ANTONIO, pitch=-14, rate=4, corpo=1.05),
        },
        "ambience": {"vestiario": "eco", "campo_treino": "rua", "quarto:bola": "noite", "estadio": "torcida", "sala": "tv", "portao": "torcida_longe"},
        "music": [(0, "travesso"), (2, "aventura"), (4, "emocao"), (5, "festa"), (7, "travesso"), (12, "emocao"), (15, "tensao")],
        "cast": cast,
        "shots": [
            dict(set="vestiario", say=("limao", "Olha o Laranana de chuteira! Isso aí joga ou vira suco?"), cam=("livre", (0.9, 1.9, 6.0), (0.05, 1.45, 0), (0.55, 1.85, 4.9), (0.05, 1.5, 0), 40),
                 actors=[a("lara_velho", 0.55, 0.45, -0.25, "triste", "triste"), a("limao", -0.85, -0.35, 0.75, "aponta", "feliz"), a("maca", 1.5, -0.95, -0.7, "ri", "feliz")],
                 crowd=povo(2, (-2.2, 2.4), (-1.9, -1.5), "ri", "feliz", look=time_, seed=5, gap=1.3), fx=[("risada_magica", 0.0, 0.0)], pause=0.35),
            dict(set="vestiario", say=("lara_velho", "Um dia vocês vão pagar ingresso pra me ver."), cam=("close", "lara_velho", 0.28), actors=[a("lara_velho", 0.55, 0.45, -0.1, "parado", "bravo"), a("maca", -0.75, -1.5, 0.4, "ri", "feliz"), a("limao", 1.9, -1.4, -0.5, "ri", "feliz")], pause=0.45),
            dict(set="campo_treino", say=("tecnico", "Oxente! De onde saiu esse moleque?"), cam=("livre", (0.1, 1.5, 5.4), (0.0, 1.35, 0), (0.0, 1.35, 4.6), (0.0, 1.45, 0), 42),
                 actors=[a("lara_velho", -0.35, -9.5, 0.03, "corre", "bravo", to=(-0.25, 0.4)), a("tecnico", 0.80, 0.1, -0.75, "aponta", "surpreso")], crowd=povo(3, (-3.0, -1.6), (-6.5, -1.5), ("triste", "treme"), "triste", look=time_, seed=3, gap=1.7), fx=[("vento", 0.2, 0.7)]),
            dict(set="campo_treino", say=("maca", "Do banco, professor. Ninguém escolheu ele."), cam=("livre", (0.35, 1.75, 3.9), (0.05, 1.62, 0), (0.2, 1.75, 3.5), (0.05, 1.66, 0), 40),
                 actors=[a("maca", -0.55, 0.1, 0.75, "fala", "surpreso"), a("tecnico", 0.68, 0.0, -0.7, "pensa", "desconfiado")], pause=0.35),
            dict(set="quarto:bola", say=("lara_casa", "Meu pai foi embora dizendo que eu não ia dar em nada. Ele vai ver."), cam=("livre", (1.05, 3.05, 0.15), (-0.85, 1.0, -1.2), (0.60, 2.85, -0.25), (-1.0, 1.05, -1.22), 46),
                 actors=[a("lara_casa", 0.70, -1.25, 0, "deitado", "triste", y=0.86, olhar=(0.15, 0.5))], pause=0.5),
            dict(set="estadio", card="2 ANOS DEPOIS...", say=("tecnico", "A camisa dez é sua, Laranana. Hoje é a final!"), lead=0.9, cam=("livre", (-0.7, 1.7, 5.6), (0, 1.6, 0), (-0.3, 1.65, 4.5), (0, 1.62, 0), 42),
                 actors=[a("tecnico", -0.68, 0, 0.75, "oferece", "feliz", prop="camisa"), a({**cast["lara"], "numero": None}, 0.68, 0, -0.7, "orgulhoso", "feliz")], crowd=povo(5, (-3.6, 3.6), (-4.5, -2.2), "aplaude", "feliz", look=time_, seed=8, gap=1.2), fx=[("corneta", 0.0, 0.6)]),
            dict(set="estadio", say=("lara", "Pode deixar, professor."), cam=("close", "lara", -0.25), actors=[a("lara", 0, 0, 0.1, "orgulhoso", "convencido")], crowd=povo(4, (-3, 3), (-5, -2.5), "comemora", "feliz", look=time_, seed=9, gap=1.3), pause=0.4),
            dict(set="sala", say=("mae", "Teu filho joga a final hoje, e tu aí nesse sofá!"), cam=("livre", (0.75, 1.75, 4.7), (0.0, 1.35, -0.6), (0.5, 1.7, 4.0), (0.0, 1.38, -0.6), 42),
                 actors=[a("pai", -0.95, -1.12, 0.25, "sentado", "desconfiado", y=0.20, olhar=(0.6, 0.1)), a("mae", 0.85, -0.55, -0.75, "briga", "bravo")]),
            dict(set="sala", say=("pai", "Que filho? Aquele moleque nem sabe chutar."), cam=("close", "pai", 0.30, {"dy": 0.0}), actors=[a("pai", -0.95, -1.12, 0.20, "sentado", "desconfiado", y=0.20, olhar=(0.4, 0.1))]),
            dict(set="sala", say=("mae", "Levanta daí, seu banana!"), cam=("close", "mae", 0.25, {"push": 0.74}), actors=[a("mae", 0.85, -0.55, -0.35, "briga", "bravo")], fx=[("impacto", 0.05, 0.6)], pause=0.4),
            dict(set="portao", say=("pai", "Deixa eu entrar! Eu sou o pai do camisa dez."), cam=("livre", (-0.9, 1.9, 6.4), (0.1, 1.75, -0.6), (-0.6, 1.8, 5.0), (0.1, 1.72, -0.6), 42),
                 actors=[a("pai", -0.68, 0, 0.8, "fala", "feliz"), a("porteiro", 0.78, -0.35, -0.75, "bracos_cruzados", "desconfiado")]),
            dict(set="portao", say=("porteiro", "Ué. Ele falou que não tinha pai."), cam=("close", "porteiro", 0.30, {"dy": 0.03}), actors=[a("porteiro", 0.78, -0.35, -0.45, "bracos_cruzados", "desconfiado"), ], pause=0.6, fx=[("coracao", 1.6, 0.5)]),
            dict(set="estadio", say=("pai", "Filho? Olha só o tamanho que você ficou."), cam=("livre", (0.9, 1.8, 5.0), (0.0, 1.6, 0), (0.6, 1.78, 4.2), (0.0, 1.62, 0), 42),
                 actors=[a("pai", -0.70, 0.1, 0.85, "estende", "triste"), a("lara", 0.70, 0, -0.85, "bracos_cruzados", "bravo")], crowd=povo(3, (-3.4, 3.4), (-6, -3.5), "comemora", "feliz", look=torcida, seed=4, gap=1.5)),
            dict(set="estadio", say=("lara", "Fiquei desse tamanho sem você."), cam=("close", "lara", -0.22, {"push": 0.80}), actors=[a("lara", 0, 0, 0.05, "parado", "bravo")], pause=0.7),
            dict(set="estadio", say=("tecnico", "Laranana! É pênalti! Último minuto!"), cam=("busto", "tecnico", 0.2, {"shake": 0.012}), actors=[a("tecnico", 0, 0, 0.0, "grita", "medo")], crowd=povo(5, (-3, 3), (-5, -2), ("susto", "treme"), "medo", look=time_, seed=2, gap=1.2), fx=[("corneta", 0.0, 0.7)]),
            dict(set="estadio", say=("lara", "Assiste, pai. Dessa vez, vê se fica até o fim."), cam=("livre", (-0.75, 1.9, 3.6), (0.15, 1.75, 0), (-0.55, 1.88, 3.1), (0.18, 1.78, 0), 40), actors=[a("lara", 0.35, 0.3, -0.35, "parado", "convencido"), a("pai", -0.75, -0.9, 0.45, "reza", "triste")], pause=0.4),
            dict(set="estadio", dur=2.15, cam=("livre", (1.45, 1.05, 2.6), (0.45, 1.25, -10), (1.25, 0.95, 1.8), (0.65, 1.35, -10), 52, 0.0, 30.0), bola=shot, actors=[a("lara", -0.15, -0.2, PI, "chuta", "bravo", to=(-0.10, -2.62), when=(0, 0.80)), a({**time_, "fruta": "tomate", "blusa": ("#2f9f58", 1), "numero": "1", "luvas": "#ffd23a"}, 0.0, -19.3, 0, "treme", "medo")], fx=[("coracao", 0.0, 0.9), ("impacto", 0.98, 0.8)]),
            dict(set="estadio", say=("pai", "Vai, meu filho!"), card="CONTINUA...", card_at=0.7, card_dur=3, card_y=0.74, cam=("close", "pai", 0.18, {"push": 0.72}), dur=2.5, actors=[a("pai", 0, 0, 0, "grita", "surpreso")], crowd=povo(4, (-3, 3), (-4.5, -2.2), "susto", "surpreso", look=torcida, seed=6, gap=1.3), fx=[("tremor", 0.5, 0.7)]),
        ],
    }  # fmt: skip


# =============================================================================== 2. Cocolância
def cocolancia() -> dict:
    coco = dict(
        fruta="melancia",
        topo=["coqueiro"],
        olhos="#3f7a3a",
        cilios=True,
        batom="#b8323c",
        voz="coco",
        largo=0.90,
    )
    farda = dict(blusa=("#c9a24a", 1), calca="#c9a24a", refletivo="#f4f0c0", manga="longa", sapato="#1b1b1f")
    treino = dict(blusa=("#d8433b", 1), calca="#22262e", sapato="#1b1b1f", largo=0.95)
    gala = dict(
        blusa=("#22304e", 1),
        calca="#22304e",
        manga="longa",
        sapato="#111214",
        ombreira="#e8b83a",
        botoes="#e8b83a",
    )
    cast = {
        "coco": {**coco, **treino}, "coco_casa": {**coco, "blusa": ("#e8a0b0", 16), "calca": "#6a5a86"}, "coco_gala": {**coco, **gala, "medalhas": 3},
        "coco_fogo": {**coco, **farda, "chapeu": "bombeiro", "cor_chapeu": "#f4f0e6"}, "coco_treino": {**coco, **treino, "extra": (_coil,)},
        "coco_chora": {**coco, **farda, "lagrima": True},
        "pera": dict(fruta="pera", **treino, voz="pera"), "pera_fogo": dict(fruta="pera", topo=[], **farda, chapeu="bombeiro", cor_chapeu="#d8261f", chapeu_y=0.72, voz="pera"),
        "uva": dict(fruta="uva", topo=["cachos"], **treino, cilios=True, voz="uva"),
        "capitao": dict(fruta="tomate", topo=[], chapeu="quepe", cor_chapeu="#22304e", **{**gala, "medalhas": 6}, bigode="#5a2a18", voz="capitao", largo=1.1),
        "pai": dict(fruta="coco", blusa=("#d9d2c0", 1), manga="regata", barriga=True, bermuda=True, calca="#6b5a44", sapato="#8a5a34", sobr_k=1.5, sobr_cor="#2a1608", voz="pai", largo=1.08),
        "pai_manta": dict(fruta="coco", blusa=("#d9d2c0", 1), manga="regata", bermuda=True, calca="#6b5a44", sapato="#8a5a34", sobr_k=1.5, sobr_cor="#2a1608", voz="pai", largo=1.05, manta="#b8b2a4", lagrima=True, extra=(_bandage,)),
        "mae": dict(fruta="melancia", roupa="vestido", blusa=("#e88aa0", 16), cilios=True, batom="#c23a4a", sapato="#b8453a", voz="mae", largo=1.0),
    }  # fmt: skip
    bomb = {k: v for k, v in farda.items()} | dict(topo=[], chapeu="bombeiro", cor_chapeu="#d8261f")
    return {
        "titulo": "Cocolância: a filha que ele abandonou",
        "voices": {
            "coco": dict(name=THALITA, pitch=0, rate=8, corpo=1.02), "pera": dict(name=ANTONIO, pitch=16, rate=12, corpo=1.12), "uva": dict(name=FRANCISCA, pitch=14, rate=12, corpo=1.08),
            "capitao": dict(name=ANTONIO, pitch=-12, rate=8, corpo=0.86), "pai": dict(name=ANTONIO, pitch=-4, rate=4, corpo=0.96), "mae": dict(name=FRANCISCA, pitch=-6, rate=10, corpo=0.96),
        },
        "ambience": {"quartel": "eco", "patio": "rua", "quarto:fogo": "noite", "sala:azul": "tv", "incendio": "fogo", "dentro_fogo": "fogo"},
        "music": [(0, "travesso"), (2, "aventura"), (4, "emocao"), (5, "festa"), (7, "travesso"), (10, "tensao"), (17, "emocao")],
        "cast": cast,
        "shots": [
            dict(set="quartel", say=("pera", "Uma melancia com cabelo de côco? Vai apagar fogo com quê? Água de côco?"), cam=("livre", (-0.9, 1.9, 6.2), (0.0, 1.5, 0), (-0.5, 1.85, 4.9), (0.0, 1.55, 0), 41),
                 actors=[a("pera", 0.80, -0.15, -0.8, "aponta", "feliz"), a("coco", -0.62, 0.4, 0.35, "triste", "triste"), a("uva", -1.7, -1.3, 0.8, "ri", "feliz")], crowd=povo(2, (0.9, 2.6), (-2.2, -1.4), "ri", "feliz", look=treino, seed=5, kinds=("maca", "limao"), gap=1.1), pause=0.3),
            dict(set="quartel", say=("coco", "Pode rir. Um dia você ainda vai gritar o meu nome."), cam=("close", "coco", -0.26, {"dy": 0.05}), actors=[a("coco", -0.62, 0.4, 0.05, "parado", "bravo"), a("pera", 0.95, -1.3, -0.4, "ri", "feliz")], pause=0.45),
            dict(set="patio", say=("capitao", "Quem é aquela ali, correndo com duas mangueiras?"), cam=("livre", (-0.1, 1.55, 5.6), (0.05, 1.45, 0), (0.0, 1.45, 4.7), (0.05, 1.5, 0), 42),
                 actors=[a("coco_treino", -0.35, -9.5, 0.03, "corre", "bravo", to=(-0.30, 0.3)), a("capitao", 0.80, 0.1, -0.8, "aponta", "surpreso")], crowd=povo(3, (-2.9, -1.7), (-7, -2), "triste", "triste", look=treino, seed=3, gap=1.8), fx=[("vento", 0.2, 0.7)]),
            dict(set="patio", say=("uva", "É a novata, capitão. Ela bateu o recorde do quartel!"), cam=("livre", (0.35, 1.8, 4.1), (0.05, 1.68, 0), (0.2, 1.8, 3.6), (0.05, 1.72, 0), 41), actors=[a("uva", -0.58, 0.1, 0.75, "fala", "feliz"), a("capitao", 0.70, 0.0, -0.7, "pensa", "surpreso")], pause=0.35),
            dict(set="quarto:fogo", say=("coco_casa", "Meu pai foi embora porque eu nasci misturada. Eu vou provar que ele errou."), cam=("livre", (1.05, 3.05, 0.15), (-0.85, 1.0, -1.2), (0.60, 2.85, -0.25), (-1.0, 1.05, -1.22), 46), actors=[a("coco_casa", 0.70, -1.25, 0, "deitado", "triste", y=0.86, olhar=(0.15, 0.5))], pause=0.5),
            dict(set="patio", card="3 ANOS DEPOIS...", say=("capitao", "Por coragem, você agora é capitã. Parabéns, Cocolância!"), lead=0.9, cam=("livre", (-0.7, 1.8, 5.8), (0, 1.7, 0), (-0.3, 1.75, 4.7), (0, 1.7, 0), 42),
                 actors=[a("capitao", -0.70, 0, 0.75, "oferece", "feliz", prop="medalha"), a("coco_gala", 0.70, 0, -0.65, "continencia", "feliz")], crowd=povo(7, (-3.8, 3.8), (-5.5, -2.3), "aplaude", "feliz", look={**gala}, seed=8, gap=1.25), fx=[("corneta", 0.0, 0.6)], particles="confete"),
            dict(set="patio", say=("coco_gala", "Obrigada, senhor. Essa medalha é da minha mãe."), cam=("close", "coco_gala", -0.25, {"dy": 0.05}), actors=[a("coco_gala", 0, 0, 0.1, "orgulhoso", "feliz")], crowd=povo(5, (-3, 3), (-5, -2.5), "aplaude", "feliz", look={**gala}, seed=9, gap=1.3), pause=0.4, particles="confete"),
            dict(set="sala:azul", say=("mae", "Nossa filha virou capitã dos bombeiros. Vai lá ver ela!"), cam=("livre", (0.75, 1.75, 4.7), (0.0, 1.35, -0.6), (0.5, 1.7, 4.0), (0.0, 1.38, -0.6), 42), actors=[a("pai", -0.95, -1.12, 0.25, "sentado", "desconfiado", y=0.20, olhar=(0.6, 0.1)), a("mae", 0.85, -0.55, -0.75, "fala", "feliz")]),
            dict(set="sala:azul", say=("pai", "Eu não tenho filha nenhuma."), cam=("close", "pai", 0.30), actors=[a("pai", -0.95, -1.12, 0.20, "sentado", "bravo", y=0.20, olhar=(-0.4, 0.0))], pause=0.4),
            dict(set="sala:azul", say=("mae", "Tem, sim. E ela tem o teu cabelo!"), cam=("close", "mae", 0.25, {"push": 0.80, "dx": -0.14}), actors=[a("mae", 0.85, -0.55, -0.35, "briga", "bravo")], fx=[("impacto", 0.05, 0.6)], pause=0.4),
            dict(set="incendio", say=("pai", "Socorro! Eu tô preso aqui em cima!"), cam=("livre", (1.6, 1.4, 9.0), (0.0, 5.4, -6), (0.7, 2.6, 4.2), (0.0, 6.6, -6), (54, 36), 0.01, 16.0), actors=[a("pai", 0.0, -5.35, 0, "comemora", "medo", y=5.32)], crowd=povo(4, (-3.2, 3.4), (-3.4, -1.6), "susto", "medo", yaw=PI, seed=4, gap=1.4), fx=[("explosao", 0.0, 0.9)]),
            dict(set="incendio", say=("pera_fogo", "Capitã Cocolância! Tem um homem no terceiro andar!"), cam=("livre", (-0.9, 1.85, 4.9), (0.05, 1.8, 0), (-0.6, 1.8, 4.1), (0.05, 1.8, 0), 42), actors=[a("pera_fogo", -0.66, 0, 0.85, "grita", "medo"), a("coco_fogo", 0.72, 0.1, -0.7, "parado", "bravo")], crowd=povo(2, (1.4, 2.6), (-2.6, -1.4), "aponta_cima", "medo", yaw=PI, look=bomb, seed=4, kinds=("maca", "limao"), gap=1.0)),
            dict(set="incendio", say=("coco_fogo", "Eu vou buscar."), cam=("close", "coco_fogo", 0.24, {"push": 0.76, "dy": 0.08}), actors=[a("coco_fogo", 0.2, 0.6, 0.0, "parado", "bravo")], pause=0.5, fx=[("coracao", 0.0, 0.7)]),
            dict(set="dentro_fogo", say=("pai", "Filha? É você?"), cam=("livre", (0.5, 2.0, 4.6), (0.0, 1.3, -0.4), (0.3, 1.95, 4.0), (0.0, 1.35, -0.4), 42), actors=[a("pai", -0.75, -0.6, 0.55, "tosse", "medo"), a("coco_fogo", 1.7, -0.4, -1.1, "caminha", "bravo", to=(0.72, -0.35), when=(0, 0.9))], pause=0.35),
            dict(set="dentro_fogo", say=("coco_fogo", "Segura a minha mão, senhor."), cam=("close", "coco_fogo", 0.30, {"dy": 0.05, "k": 1.12}), actors=[a("coco_fogo", 0.55, -0.35, -0.45, "estende", "bravo")]),
            dict(set="dentro_fogo", say=("pai", "Eu sou o teu pai!"), cam=("close", "pai", -0.25, {"push": 0.78}), actors=[a("pai", -0.55, -0.6, 0.35, "peito", "triste")]),
            dict(set="dentro_fogo", say=("coco_fogo", "Meu pai foi embora. Eu só tô fazendo o meu trabalho."), cam=("close", "coco_fogo", 0.18, {"push": 0.76, "dy": 0.07}), actors=[a("coco_fogo", 0.35, -0.35, -0.2, "parado", "triste")], pause=0.7),
            dict(set="incendio", say=("pai_manta", "Ela me salvou. E eu nem sei o dia do aniversário dela."), cam=("livre", (0.7, 1.7, 4.6), (0.0, 1.45, 0.4), (0.4, 1.65, 3.6), (0.0, 1.5, 0.4), 40), actors=[a("pai_manta", 0, 0.4, 0.08, "parado", "triste", olhar=(0.1, -0.5))], crowd=povo(3, (-2.6, 2.6), (-3.4, -1.6), "parado", "triste", yaw=PI, look=bomb, seed=7, gap=1.2), pause=0.45),
            dict(set="incendio", say=("pera_fogo", "Capitã, ele tava segurando isso aqui."), cam=("livre", (0.8, 1.9, 4.2), (0.0, 1.72, 0), (0.55, 1.85, 3.6), (0.0, 1.7, 0), 41), actors=[a("pera_fogo", -0.64, 0, 0.75, "oferece", "triste", prop="foto"), a("coco_fogo", 0.70, 0.05, -0.7, "parado", "surpreso", olhar=(-0.3, -0.6))]),
            dict(set="incendio", say=("coco_chora", "Sou eu... Ele guardou a minha foto?"), card="CONTINUA...", card_at=2.2, card_dur=5, card_y=0.74, cam=("close", "coco_chora", 0.20, {"push": 0.74, "dy": 0.05}), actors=[a("coco_chora", 0, 0.3, 0, "mostra", "triste", prop="foto", olhar=(0.0, -0.5))], pause=1.5, fx=[("coracao", 2.0, 0.6)]),
        ],
    }  # fmt: skip


# =============================================================================== 3. Uvacate
def uvacate() -> dict:
    uva = dict(
        fruta="abacate",
        topo=["cachos"],
        olhos="#6b3b14",
        cilios=True,
        batom="#8a2f5a",
        voz="uvacate",
        largo=0.90,
    )
    limpeza = dict(blusa=("#e8b84a", 1), roupa="avental", calca="#4a5a6a", sapato="#f1f1ee", luvas="#f07ab0")
    med = dict(
        blusa=("#3f9fb4", 1),
        roupa="jaleco",
        calca="#3f7f94",
        sapato="#f1f1ee",
        manga="longa",
        esteto=True,
        cracha=True,
    )
    cast = {
        "uva_limpa": {**uva, **limpeza}, "uva_casa": {**uva, "blusa": ("#b8a0e0", 15), "calca": "#5a6a86"}, "uva_dra": {**uva, **med},
        "limao": dict(fruta="limao", blusa=("#ffffff", 1), roupa="jaleco", manga="longa", calca="#2a3444", oculos="#20242a", gravata="#b8323c", voz="limao", sobr_k=1.3, olhos="#3f6a2a"),
        "diretora": dict(fruta="morango", topo=["calice"], blusa=("#6d3a8a", 1), manga="longa", calca="#3a2450", cilios=True, batom="#8a1020", colar="#fff6e0", voz="diretora"),
        "pai": dict(fruta="abacate", blusa=("#2a3040", 1), gravata="#c9a23a", manga="longa", calca="#2a3040", sapato="#1b1410", bigode="#26340f", sobr_k=1.4, sobr_cor="#1f2c0c", voz="pai", largo=1.1),
        "pai_leito": dict(fruta="abacate", blusa=("#bfe0e6", 16), calca="#bfe0e6", bigode="#26340f", sobr_k=1.4, sobr_cor="#1f2c0c", voz="pai", largo=1.05),
        "pai_chora": dict(fruta="abacate", blusa=("#bfe0e6", 16), calca="#bfe0e6", bigode="#26340f", sobr_k=1.4, sobr_cor="#1f2c0c", voz="pai", largo=1.05, lagrima=True),
        "mordomo": dict(fruta="pera", blusa=("#1d2026", 1), gravata="#f4f4f0", manga="longa", calca="#1d2026", luvas="#ffffff", voz="mordomo", largo=0.92),
        "enfermeira": dict(fruta="morango", topo=[], chapeu="enfermeira", chapeu_y=0.86, blusa=("#8fd0d6", 1), calca="#8fd0d6", sapato="#f1f1ee", cilios=True, cracha=True, voz="enfermeira"),
        "mae": dict(fruta="uva", topo=["cachos"], roupa="vestido", blusa=("#e0b04a", 15), cilios=True, batom="#c23a6a", sapato="#7a3a5a", oculos="#d9b25a", voz="mae", lagrima=True),
    }  # fmt: skip
    plateia = dict(blusa=("#ffffff", 1), roupa="jaleco", manga="longa")
    return {
        "titulo": "Uvacate: a doutora que ele rejeitou",
        "voices": {
            "uvacate": dict(name=THALITA, pitch=6, rate=8, corpo=1.03), "limao": dict(name=ANTONIO, pitch=10, rate=10, corpo=1.12), "diretora": dict(name=FRANCISCA, pitch=-4, rate=8, corpo=0.97),
            "pai": dict(name=ANTONIO, pitch=-10, rate=2, corpo=0.90), "mordomo": dict(name=ANTONIO, pitch=4, rate=12, corpo=1.03), "enfermeira": dict(name=FRANCISCA, pitch=14, rate=12, corpo=1.07), "mae": dict(name=FRANCISCA, pitch=-12, rate=0, corpo=0.94),
        },
        "ambience": {"corredor:noite": "hospital", "corredor:dia": "hospital", "quarto:livro": "noite", "auditorio": "aplauso", "mansao": "relogio", "recepcao": "hospital", "leito": "monitor"},
        "music": [(0, "travesso"), (3, "emocao"), (4, "festa"), (6, "misterio"), (8, "tensao"), (10, "emocao"), (14, "tensao"), (16, "emocao")],
        "cast": cast,
        "shots": [
            dict(set="corredor:noite", say=("limao", "Ei, menina da limpeza! Para de sonhar e limpa esse chão!"), cam=("livre", (0.9, 1.9, 6.2), (0.0, 1.55, 0), (0.5, 1.85, 4.9), (0.0, 1.6, 0), 41), actors=[a("limao", 0.72, -0.2, -0.85, "briga", "bravo"), a("uva_limpa", -0.68, 0.2, 0.55, "mopa", "triste", prop="esfregao")], crowd=povo(2, (-1.4, 1.4), (-6.5, -4.5), "parado", "desconfiado", look=plateia, seed=5, kinds=("maca", "pera"), gap=1.4)),
            dict(set="corredor:noite", say=("uva_limpa", "Você tá falando com a futura médica deste hospital."), cam=("close", "uva_limpa", -0.25, {"dy": 0.08}), actors=[a("uva_limpa", -0.4, 0.2, 0.05, "mopa", "convencido", prop="esfregao")], pause=0.4),
            dict(set="corredor:noite", say=("limao", "Médica? Você nem sabe se é uva ou abacate!"), cam=("close", "limao", 0.25, {"push": 0.78}), actors=[a("limao", 0.5, -0.2, -0.2, "ri", "feliz")], crowd=povo(2, (-1.4, 0.1), (-5.5, -2.5), "ri", "feliz", look=plateia, seed=7, kinds=("maca", "pera"), gap=1.2), pause=0.4),
            dict(set="quarto:livro", say=("uva_casa", "Meu pai largou a gente. Disse que mistura não vinga. Eu vou vingar, sim."), cam=("livre", (1.05, 3.05, 0.15), (-0.85, 1.0, -1.2), (0.60, 2.85, -0.25), (-1.0, 1.05, -1.22), 46), actors=[a("uva_casa", 0.70, -1.25, 0, "deitado", "triste", y=0.86, olhar=(0.15, 0.5))], pause=0.5),
            dict(set="auditorio", card="8 ANOS DEPOIS...", card_y=0.70, say=("diretora", "Com vocês, a melhor cirurgiã do país: doutora Uvacate!"), lead=0.9, cam=("livre", (-0.8, 1.8, 6.4), (0.1, 1.75, 0), (-0.4, 1.75, 5.0), (0.05, 1.72, 0), 42), actors=[a("diretora", 0.95, -0.95, -0.35, "aponta", "feliz"), a("uva_dra", -0.55, 0.1, 0.1, "acena", "feliz")], crowd=povo(4, (-3.4, 3.4), (-2.4, -1.6), "aplaude", "feliz", look=plateia, seed=8, kinds=("maca", "pera", "laranja"), gap=1.4), fx=[("corneta", 0.0, 0.5)]),
            dict(set="auditorio", say=("limao", "Peraí... aquela é a menina da limpeza?"), cam=("close", "limao", 0.25), actors=[a("limao", 0.0, 0.4, 0.1, "susto", "surpreso")], crowd=povo(4, (-2.6, 2.6), (-1.9, -0.8), "aplaude", "feliz", look=plateia, seed=4, kinds=("maca", "pera", "laranja"), gap=1.3), pause=0.45),
            dict(set="mansao", say=("pai", "Eu tenho tudo que o dinheiro compra. Eu não preciso de... ai! Meu peito!"), cam=("livre", (0.8, 1.9, 6.6), (0.0, 1.7, 0), (0.35, 1.8, 4.3), (0.0, 1.62, 0), 41), actors=[a("pai", 0.0, 0.1, 0.1, "peito", "medo"), a("mordomo", 1.0, -1.7, -0.5, "parado", "surpreso")], fx=[("coracao", 2.6, 1.0)]),
            dict(set="mansao", say=("mordomo", "Seu Abacate! Alguém chama a ambulância!"), cam=("busto", "mordomo", 0.22, {"shake": 0.008}), actors=[a("mordomo", 0.2, 0.1, -0.1, "grita", "medo")]),
            dict(set="recepcao", say=("mordomo", "Salva o meu patrão! Ele paga qualquer preço!"), cam=("livre", (-0.9, 1.85, 5.2), (0.0, 1.65, -0.3), (-0.6, 1.8, 4.3), (0.0, 1.66, -0.3), 41), actors=[a("mordomo", -0.66, 0, 0.8, "reza", "medo"), a("enfermeira", 0.70, -0.25, -0.75, "prancheta", "surpreso", prop="prancheta")]),
            dict(set="recepcao", say=("enfermeira", "Só uma médica faz essa cirurgia. A doutora Uvacate."), cam=("close", "enfermeira", 0.26, {"k": 1.1}), actors=[a("enfermeira", 0.6, -0.25, -0.3, "prancheta", "calmo", prop="prancheta")], pause=0.4),
            dict(set="leito", say=("pai_leito", "Esse cabelo de uva... É você, filha?"), cam=("livre", (1.7, 2.75, 3.0), (-0.55, 1.45, -1.4), (1.35, 2.65, 2.4), (-0.6, 1.48, -1.4), 46), actors=[a("pai_leito", 0.62, -1.05, 0, "deitado", "surpreso", y=0.95, olhar=(0.5, 0.4)), a("uva_dra", -0.25, -2.2, -0.15, "bracos_cruzados", "bravo", olhar=(-0.5, -0.6))], pause=0.4),
            dict(set="leito", say=("uva_dra", "O senhor falou que mistura não vingava. Lembra?"), cam=("close", "uva_dra", 0.22, {"dy": 0.10}), actors=[a("uva_dra", 0.55, 0.0, -0.15, "parado", "bravo", olhar=(-0.2, -0.3))], pause=0.45),
            dict(set="leito", say=("uva_dra", "Pois é. Eu vinguei."), cam=("close", "uva_dra", -0.12, {"dy": 0.10, "k": 0.86, "push": 0.86}), actors=[a("uva_dra", 0.55, 0.0, 0.0, "parado", "convencido")], pause=0.55, fx=[("impacto", 0.05, 0.7)]),
            dict(set="leito", say=("pai_chora", "Me perdoa, minha filha..."), cam=("livre", (0.85, 3.0, 0.25), (-0.95, 1.15, -1.0), (0.45, 2.85, -0.1), (-1.05, 1.18, -1.03), 46), actors=[a("pai_chora", 0.62, -1.05, 0, "deitado", "triste", y=0.95, olhar=(0.3, 0.2))], pause=0.3),
            dict(set="leito", say=("enfermeira", "Doutora! O coração dele tá parando!"), cam=("busto", "enfermeira", 0.2, {"shake": 0.010}), actors=[a("enfermeira", 0.9, -0.1, -0.15, "grita", "medo")], fx=[("bipe", 0.0, 1.2), ("bipe", 0.45, 1.2), ("bipe", 0.9, 1.2)]),
            dict(set="leito", say=("uva_dra", "Ninguém morre no meu plantão. Prepara a sala!"), cam=("close", "uva_dra", 0.2, {"dy": 0.10, "push": 0.76}), actors=[a("uva_dra", 0.4, 0.1, -0.05, "aponta", "bravo")], fx=[("coracao", 0.0, 0.8)]),
            dict(set="corredor:dia", say=("mae", "Filha... você vai salvar o homem que abandonou a gente?"), cam=("livre", (0.8, 1.9, 5.0), (0.0, 1.7, 0), (0.5, 1.85, 4.2), (0.0, 1.72, 0), 41), actors=[a("mae", -0.68, 0.1, 0.8, "estende", "triste"), a("uva_dra", 0.70, 0, -0.75, "parado", "triste")]),
            dict(set="corredor:dia", say=("uva_dra", "Vou. Porque eu não sou igual a ele."), cam=("close", "uva_dra", 0.2, {"dy": 0.10, "push": 0.80}), actors=[a("uva_dra", 0.2, 0, -0.05, "parado", "bravo")], pause=0.5),
            dict(set="corredor:dia", dur=2.6, card="CONTINUA...", card_at=0.5, card_dur=5, card_y=0.74, cam=("livre", (0.2, 1.7, 3.4), (0.0, 1.6, -3), (0.1, 1.7, 2.4), (0.0, 1.6, -6), 44, 0.0, 14.0), actors=[a("uva_dra", 0.1, -1.0, PI, "caminha", "bravo", to=(0.0, -4.6)), a("mae", -1.05, -0.4, PI - 0.4, "reza", "triste")], fx=[("bipe", 0.2, 0.9), ("coracao", 0.6, 1.0)]),
        ],
    }  # fmt: skip


STORIES = {"laranana": laranana, "cocolancia": cocolancia, "uvacate": uvacate}
