"""Anatomia do gigante: a IA escolhe corpo, focinho, boca, orelhas, braços, cauda, cores e enfeites.

Tudo em medidas de 0 a 10 (o motor amplia), com o rosto virado para +z.
"""

import math

BODIES = {
    "mamifero": "sentado, barriga grande (urso, gato, capivara, macaco)",
    "quadrupede": "deitado de frente como esfinge (boi, cachorro, onça, bode)",
    "ave": "em pé, asas ao lado (galo, coruja, pinguim)",
    "peixe": "corpo redondo com nadadeiras (baleia, baiacu, peixe)",
    "polvo": "cabeção com oito tentáculos",
    "reptil": "em pé, pescoço e cauda grossa (dinossauro, dragão, jacaré)",
    "casco": "cúpula enorme nas costas (tartaruga, tatu, caracol, besouro)",
    "serpente": "enrolado em espiral, cabeça erguida (cobra, minhoca, lagarta)",
    "robo": "de caixas e parafusos",
    "gente": "pessoa ou bebê gigante, sentado (color = pele, belly = roupa, dark = cabelo)",
    "pedra": "morro ou bloco vivo com braços (golem, montanha, iceberg)",
    "bolo": "massa macia em camadas (gelatina, pudim, bolo, monstro de gosma)",
    "objeto": "objeto vivo com rosto (panela, chaleira, sapato, relógio): peças próprias em own_parts",
}
MUZZLES = {
    "curto": "focinho redondo",
    "longo": "focinho comprido",
    "bico": "bico curto",
    "bico_grande": "bico de tucano ou pato",
    "tromba": "tromba",
    "nenhum": "só a boca",
}
MOUTHS = {"sorriso": "", "dentes": "dentes retos", "presas": "dentes pontudos", "nenhuma": ""}
HEAD_EARS = {
    "redondas": "",
    "pontudas": "",
    "longas": "coelho",
    "caidas": "cachorro",
    "chifres": "",
    "galhada": "",
    "antenas": "",
    "nadadeiras": "",
    "crista": "topete ou crista de galo",
    "nenhuma": "",
}
ARMS = {"patas": "braços com mãos", "asas": "", "nadadeiras": "", "pincas": "caranguejo", "nenhum": ""}
REARS = {"fina": "", "peluda": "", "grossa": "", "peixe": "", "nenhuma": ""}
BACKS = {
    "nenhum": "",
    "espinhos": "fileira de espinhos",
    "barbatana": "",
    "cristais": "",
    "cogumelos": "",
    "corcovas": "",
}
ANCHORS = {
    "topo": "alto da cabeça",
    "testa": "",
    "pescoco": "frente do pescoço",
    "peito": "",
    "costas": "alto das costas",
}


def build(d: dict) -> dict:
    """``d`` já conferido por ``spec.clean_creature`` → peças, olhos e pescoço no formato do gigante."""
    parts: list[dict] = []
    body, main, light, accent, dark = d["body"], d["color"], d["belly"], d["accent"], d["dark"]
    skin, wide, big = d["material"], d["body_width"], d["head_size"]
    snout = {"pelo": "pelo", "metal": "brilho", "vidro": "brilho"}.get(
        skin, skin
    )  # focinho de metal ficaria preto

    def add(shape, mat, c, x, y, z, w, h, dd, bone="corpo", **k) -> None:  # noqa: ANN001, ANN003, PLR0913
        """Peça pelo CENTRO (o motor usa a base)."""
        parts.append(
            {
                "shape": shape,
                "material": mat,
                "color": c,
                "x": x,
                "y": y - h / 2,
                "z": z,
                "w": w,
                "h": h,
                "d": dd,
                "bone": bone,
                **k,
            }
        )

    def ball(c, x, y, z, w, h, dd, bone="corpo", mat=None, **k) -> None:  # noqa: ANN001, ANN003, PLR0913
        add("esfera", mat or skin, c, x, y, z, w, h, dd, bone, **k)

    def chain(points, r0, r1, c, bone="corpo", dots=None, cover=False) -> None:  # noqa: ANN001, PLR0913
        """Cauda, tentáculo ou corpo de cobra: bolas que se sobrepõem ao longo do caminho."""
        n = len(points)
        for i, (x, y, z) in enumerate(points):
            r = r0 + (r1 - r0) * i / max(1, n - 1)
            ball(c, x, y, z, 2 * r, 2 * r, 2 * r, bone, cover=cover)
            if dots and i % 2 == 0:
                ball(
                    dots,
                    x,
                    max(r * 0.35, y - r * 0.2),
                    z + r * 0.72,
                    r * 0.8,
                    r * 0.8,
                    r * 0.7,
                    bone,
                    "brilho",
                )

    head, r = (0.0, 7.1, 0.3), (2.6, 2.3, 2.2)
    neck, back, chest = (0.0, 5.2, 0.0), (0.0, 5.6, -2.6), (0.0, 4.2, 2.2)
    shoulder, feet, head_box = (2.55, 4.4, 0.2), True, False

    if body in ("mamifero", "ave"):
        bird = body == "ave"
        ball(main, 0, 3.1, -0.3, 5.6 * wide, 6.2, 5.0, cover=True)
        ball(light, 0, 2.8, 1.15, 3.7 * wide, 4.7, 2.9, mat="pelo")
        head, r = ((0, 7.1, 0.1), (2.4, 2.0, 2.05)) if bird else ((0, 7.1, 0.4), (2.6, 2.25, 2.2))
        shoulder = (2.55 * wide, 4.7, 0)
    elif body == "gente":
        ball(light, 0, 3.0, -0.3, 5.4 * wide, 6.0, 4.8, mat="tecido")
        ball(light, 1.7 * wide, 1.2, 1.4, 2.3, 2.2, 3.6, mat="tecido", mirror=True)
        head, r, shoulder = (0, 7.2, 0.3), (2.6, 2.3, 2.3), (2.3 * wide, 4.6, 0)
    elif body == "quadrupede":
        ball(main, 0, 2.7, -3.2, 5.4 * wide, 5.2, 7.2, cover=True)
        ball(main, 0, 2.9, -0.2, 4.7 * wide, 5.0, 4.4, cover=True)
        ball(light, 0, 2.5, 1.0, 3.2 * wide, 3.9, 2.6, mat="pelo")
        ball(main, 2.4 * wide, 1.6, -4.4, 2.6, 3.4, 3.8, mirror=True, cover=True)
        head, r, neck, back = (0, 6.5, 1.0), (2.75, 2.35, 2.3), (0, 4.8, 0.4), (0, 5.0, -3.4)
        chest, shoulder = (0, 3.8, 2.3), (1.55 * wide, 1.0, 2.6)
    elif body == "reptil":
        ball(main, 0, 3.4, -0.8, 5.0 * wide, 6.0, 5.0, cover=True)
        ball(light, 0, 3.2, 0.7, 3.4 * wide, 4.9, 2.9, mat="escama")
        ball(main, 2.1 * wide, 1.7, 0.1, 2.2, 3.4, 3.2, mirror=True, cover=True)
        ball(main, 0, 6.0, 0.0, 3.2, 3.2, 3.0, cover=True)
        head, r, neck = (0, 7.9, 0.8), (2.35, 1.8, 2.1), (0, 6.6, 0.2)
        shoulder, back, chest = (1.95 * wide, 4.7, 1.2), (0, 5.4, -2.7), (0, 4.6, 2.0)
    elif body == "casco":
        ball(main, 0, 3.7, -2.2, 9.0 * wide, 7.4, 8.8, cover=True)
        ball(accent, 0, 1.6, -2.2, 9.5 * wide, 1.7, 9.3)
        ball(light, 0, 2.2, 1.6, 3.4, 2.8, 3.2)
        ball(light, 3.1 * wide, 0.9, 1.0, 2.0, 1.8, 2.6, mirror=True)
        ball(light, 3.0 * wide, 0.8, -5.2, 2.0, 1.6, 2.4, mirror=True)
        head, r, neck, back = (0, 4.4, 3.4), (2.35, 2.1, 2.1), (0, 3.0, 2.2), (0, 7.3, -2.2)
        chest, feet = (0, 2.6, 3.0), False
    elif body == "peixe":
        ball(main, 0, 4.9, -1.6, 8.0 * wide, 7.4, 10.0, "cabeca", cover=True)
        ball(light, 0, 3.75, -1.2, 7.5 * wide, 5.7, 9.9, "cabeca", mat="brilho")
        head, r, neck, back = (0, 5.3, -1.6), (3.9 * wide, 3.3, 4.95), (0, 4.8, -1.6), (0, 8.4, -1.8)
        shoulder, chest, feet = (3.9 * wide, 3.4, 0.4), (0, 2.0, 3.0), False
    elif body == "polvo":
        ball(main, 0, 3.0, 0, 4.8 * wide, 3.6, 4.6)
        for i in range(8):
            a = math.pi / 8 + i * math.pi / 4
            sx, sz = math.sin(a), math.cos(a)
            curl = 1 if i % 2 else -1
            path = []
            for t in (q / 9 for q in range(10)):
                out, y = (
                    1.4 + 4.6 * t,
                    2.5 * (1 - t) ** 2 + 0.62 - 0.15 * t + 1.9 * max(0, t - 0.62) ** 1.2 * 2,
                )
                side = curl * 1.3 * t * t
                path.append((sx * out + sz * side, y, sz * out - sx * side))
            chain(path, 0.95, 0.26, main, dots=light if sz > 0.2 else None)
        head, r, neck, back = (0, 6.5, 0), (3.1, 3.4, 3.0), (0, 4.4, 0), (0, 8.8, -1.8)
        shoulder, chest, feet = (2.4, 4, 1), (0, 3.6, 2.4), False
    elif body == "serpente":
        path = [
            (math.sin(a) * (3.5 - 0.10 * a), 1.15 + 0.235 * a, math.cos(a) * (3.1 - 0.09 * a) - 0.6)
            for a in (q * 0.29 for q in range(43))
        ]
        chain(path, 1.25, 1.1, main, cover=True)
        x, y, z = path[-1]
        chain(
            [(x * (1 - t), y + (7.2 - y) * t, z + (0.6 - z) * t) for t in (q / 7 for q in range(8))],
            1.1,
            1.15,
            main,
            cover=True,
        )
        head, r, neck, back = (0, 7.8, 0.9), (2.4, 1.9, 2.3), (0, 6.4, 0.2), (0, 5.4, -2.5)
        shoulder, chest, feet = (1.4, 5, 0.8), (0, 5.6, 1.6), False
    elif body == "robo":
        add("caixa", "metal", main, 0, 3.6, -0.3, 5.0 * wide, 4.6, 3.8)
        add("caixa", "metal", light, 0, 3.7, 1.65, 3.4 * wide, 2.8, 0.4)
        for i, c in enumerate(("#ff5a4a", "#ffd24a", "#5ad07a")):
            add("esfera", "luz", c, -0.9 + 0.9 * i, 4.4, 1.95, 0.5, 0.5, 0.35)
        add("engrenagem", "metal", accent, 0, 3.0, 1.95, 1.5, 1.5, 0.3)
        add("cilindro", "metal", dark, 1.35, 0.8, 0, 1.2, 1.6, 1.2, mirror=True)
        add("caixa", "metal", accent, 1.35, 0.35, 0.4, 1.9, 0.7, 2.6, mirror=True)
        add("cilindro", "metal", dark, 0, 6.0, 0, 1.6, 0.7, 1.6)
        head, r, neck = (0, 7.8, 0), (2.4, 1.65, 1.8), (0, 6.1, 0)
        shoulder, back, chest = (2.7 * wide, 5.0, 0), (0, 5.2, -2.2), (0, 5.0, 1.8)
        head_box, feet = True, False
    elif body == "pedra":
        for x, y, z, w, h, dd in (
            (0, 2.9, -0.6, 7.4 * wide, 6.2, 6.0),
            (-2.4, 1.6, 0.8, 3.6, 3.4, 3.4),
            (2.5, 1.5, 0.6, 3.8, 3.2, 3.4),
            (0.4, 1.3, 1.9, 3.6, 2.8, 2.8),
        ):
            add("pedra", skin, main, x, y, z, w, h, dd, cover=True)
        head, r, neck, back = (0, 6.9, 0.2), (2.9, 2.5, 2.4), (0, 4.9, 0), (0, 6.0, -2.8)
        shoulder, feet = (3.5 * wide, 5.2, 0.3), False
        for x, y, z, w in ((1.9, 8.9, -0.3, 1.8), (-1.4, 9.2, -0.4, 2.0), (0.3, 9.4, -0.5, 1.7)):
            add("pedra", skin, main, x, y, z, w, w * 0.9, w, "cabeca")
    elif body == "bolo":
        ball(main, 0, 1.5, -0.2, 8.4 * wide, 3.4, 7.4, cover=True)
        ball(light, 0, 3.6, -0.2, 6.9 * wide, 3.0, 6.0, mat="brilho")
        for i in range(9):
            a = i * 0.7
            ball(
                light,
                math.sin(a) * 3.25 * wide,
                2.7 - 0.5 * (i % 3),
                math.cos(a) * 2.85 - 0.2,
                1.1,
                1.8 + 0.5 * (i % 2),
                0.9,
                mat="brilho",
            )
        head, r, neck, back = (0, 6.5, 0), (2.9, 2.5, 2.6), (0, 4.4, 0), (0, 5.2, -2.6)
        shoulder, chest, feet = (3.2 * wide, 4.0, 0.6), (0, 4.0, 3.0), False

    hx, hy, hz = head
    a, b, c = (q * (big if body != "peixe" else 1) for q in r)
    if head_box:
        add("caixa", "metal", main, hx, hy, hz, 2 * a, 2 * b, 2 * c, "cabeca")
        add("caixa", "brilho", dark, hx, hy + 0.1 * b, hz + c, 1.75 * a, 1.35 * b, 0.25, "cabeca")
    elif body == "objeto":
        own = [dict(p, bone="cabeca") for p in d["own_parts"]]
        parts.extend(own)
        core = max(own, key=lambda p: p["w"] * p["h"] * p["d"])
        hx, hy, hz = core["x"], core["y"] + core["h"] / 2, core["z"]
        a, b, c = core["w"] / 2, core["h"] / 2, core["d"] / 2
        shoulder, feet = (a, hy - 0.2 * b, hz), False
        neck, back, chest = (hx, 0.5, hz), (hx, hy + b, hz - c * 0.5), (hx, hy - b * 0.6, hz + c)
    elif body == "pedra":
        add("pedra", skin, main, hx, hy, hz, 2 * a, 2 * b, 2 * c, "cabeca", cover=True)
    elif body != "peixe":
        ball(main, hx, hy, hz, 2 * a, 2 * b, 2 * c, "cabeca", cover=True)

    flat = head_box or (
        body == "objeto" and core["shape"] in ("caixa", "placa", "janela", "prisma", "estrela", "coracao")
    )

    def front(x: float, y: float) -> float:
        """Profundidade da superfície do rosto (x, y relativos, de -1 a 1)."""
        if flat:
            return hz + c
        bulge = 0.3 if body == "peixe" and y < 0 else 0.0  # a barriga clara fica por cima
        return hz + c * math.sqrt(max(0.05, 1 - x * x - y * y)) + bulge

    # rosto
    k = min(a, b * 1.15)
    muzzle = "nenhum" if body == "gente" else d["muzzle"]
    my, tone = hy - 0.36 * b, main if body == "gente" else light if light != main else accent
    if muzzle in ("curto", "longo"):
        long = muzzle == "longo"
        w, h, dd = (0.98 if long else 1.05) * k, (0.72 if long else 0.78) * k, (1.9 if long else 1.0) * k
        mz = front(0, -0.36) + (0.32 if long else 0.02) * k
        ball(tone, hx, my, mz, w * 1.15, h, dd, "cabeca", mat=snout)
        ball(dark, hx, my + h * 0.32, mz + dd * 0.40, 0.42 * k, 0.28 * k, 0.26 * k, "cabeca", mat="brilho")
        mouth = (my - h * 0.30, mz + dd * 0.10, w * 0.86, dd * 0.78)
    elif muzzle in ("bico", "bico_grande"):
        large = muzzle == "bico_grande"
        w, ln = (0.62 if large else 0.42) * k, (1.9 if large else 0.85) * k
        mz = front(0, -0.25)
        add(
            "cone",
            "brilho",
            accent,
            hx,
            hy - 0.18 * b,
            mz + ln * 0.36,
            w * 1.25,
            ln,
            w * 1.05,
            "cabeca",
            rx=103,
        )
        add("cone", "brilho", dark, hx, hy - 0.40 * b, mz + ln * 0.24, w, ln * 0.72, w * 0.62, "boca", rx=98)
        mouth = None
    elif muzzle == "tromba":
        mz = front(0, -0.2)
        chain(
            [
                (
                    hx + 0.25 * k * math.sin(3 * t),
                    hy - 0.12 * b - 1.9 * k * t + 0.55 * k * max(0, t - 0.7) * 3,
                    mz + k * (0.1 + 0.95 * math.sin(t * 2.4)),
                )
                for t in (q / 9 for q in range(10))
            ],
            0.36 * k,
            0.2 * k,
            main,
            "cabeca",
        )
        mouth = (hy - 0.55 * b, front(0, -0.55) - 0.25 * k, 0.8 * k, 0.7 * k)
    else:
        mouth = (hy - 0.46 * b, front(0, -0.46) - 0.30 * k, 1.05 * k, 0.8 * k)
    if muzzle == "nenhum" and d["mouth"] == "sorriso":  # traço curvo; a boca aberta sai de trás dele
        for i in range(41):
            u = (i - 20) / 20
            x, y = 0.40 * u, -0.50 + 0.17 * u * u
            q = (0.115 - 0.04 * abs(u)) * k
            ball("#2c0d12", hx + x * a, hy + y * b, front(x, y) - 0.01 * k, q, q, q, "cabeca", mat="brilho")
        ball(
            "#3a0f16",
            hx,
            hy - 0.5 * b - 0.17 * k,
            front(0, -0.58) - 0.02 * k,
            0.68 * k,
            0.42 * k,
            0.26 * k,
            "boca",
            mat="brilho",
        )
        ball(
            "#e0566a",
            hx,
            hy - 0.5 * b - 0.27 * k,
            front(0, -0.62) + 0.03 * k,
            0.34 * k,
            0.17 * k,
            0.24 * k,
            "boca",
            mat="brilho",
        )
        mouth = None
    if mouth and d["mouth"] != "nenhuma":
        y, z, w, dd = mouth
        ball("#3a0f16", hx, y + 0.02 * k, z + 0.03 * k, w * 0.95, 0.36 * k, dd, "cabeca", mat="brilho")
        ball("#e0566a", hx, y - 0.06 * k, z + 0.04 * k, w * 0.6, 0.2 * k, dd * 0.84, "boca", mat="brilho")
        ball(tone if muzzle != "nenhum" else main, hx, y - 0.17 * k, z, w * 0.98, 0.32 * k, dd * 1.02, "boca")
        n, sharp = 7, d["mouth"] == "presas"
        if d["mouth"] != "sorriso":
            for i in range(n):
                u = (i - (n - 1) / 2) / ((n - 1) / 2)
                add(
                    "cone" if sharp else "caixa",
                    "brilho",
                    "#fff6e4",
                    hx + u * w * 0.36,
                    y + 0.05 * k,
                    z + dd * 0.47 * math.sqrt(max(0.1, 1 - (u * 0.78) ** 2)),
                    0.12 * k,
                    (0.24 if sharp else 0.15) * k,
                    0.1 * k,
                    "cabeca",
                    rx=180 if sharp else 0,
                )
    if d["cheeks"] and not flat:
        ball(
            d["cheeks"],
            hx + 0.66 * a,
            hy - 0.22 * b,
            front(0.66, -0.22) - 0.05 * k,
            0.5 * k,
            0.36 * k,
            0.24 * k,
            "cabeca",
            mirror=True,
        )

    # olhos
    n, size = d["eyes"], d["eye_size"] * 0.62 * k
    spots = {
        1: ((0, 0.30, 1.5),),
        2: ((-0.42, 0.24, 1), (0.42, 0.24, 1)),
        3: ((-0.54, 0.16, 0.9), (0.54, 0.16, 0.9), (0, 0.52, 0.95)),
    }[n]
    if body == "peixe":
        spots = tuple((x * 1.35, y - 0.02, q * 0.75) for x, y, q in spots)
    eyes = [
        {
            "x": hx + x * a,
            "y": hy + y * b,
            "z": front(x, y) - 0.05 * size,
            "size": size * q,
            "iris": d["iris"],
            "lid": main,
            "slit": d["slit"],
        }
        for x, y, q in spots
    ]

    if body == "gente":
        ball(main, hx, hy - 0.10 * b, front(0, -0.1) + 0.05 * k, 0.42 * k, 0.36 * k, 0.4 * k, "cabeca")
        ball(main, hx + 0.98 * a, hy - 0.02 * b, hz, 0.4 * k, 0.62 * k, 0.4 * k, "cabeca", mirror=True)
        for i in range(46):  # cabelo em gomos, só no alto e atrás
            t, f = 0.12 + 1.35 * ((i + 0.5) / 46) ** 0.6, i * 2.39996
            v = (math.sin(t) * math.sin(f), math.cos(t), math.sin(t) * math.cos(f))
            if v[2] > 0.25 and v[1] < 0.80:
                continue
            q = 0.72 * k
            ball(dark, hx + v[0] * a, hy + v[1] * b, hz + v[2] * c, q, q * 0.8, q, "cabeca", mat="cabelo")

    # orelhas e afins
    ears = d["ears"]
    top = hy + b
    if ears == "redondas":
        ball(
            main,
            hx + 0.72 * a,
            hy + 0.80 * b,
            hz - 0.1 * c,
            0.85 * k,
            0.85 * k,
            0.42 * k,
            "cabeca",
            mirror=True,
        )
        ball(
            accent,
            hx + 0.72 * a,
            hy + 0.80 * b,
            hz + 0.05 * c,
            0.52 * k,
            0.52 * k,
            0.30 * k,
            "cabeca",
            mirror=True,
        )
    elif ears == "pontudas":
        add(
            "cone",
            skin,
            main,
            hx + 0.62 * a,
            hy + 1.05 * b,
            hz - 0.05 * c,
            0.85 * k,
            1.05 * k,
            0.5 * k,
            "cabeca",
            rz=-20,
            mirror=True,
        )
        add(
            "cone",
            skin,
            accent,
            hx + 0.62 * a,
            hy + 1.0 * b,
            hz + 0.08 * c,
            0.5 * k,
            0.75 * k,
            0.4 * k,
            "cabeca",
            rz=-20,
            mirror=True,
        )
    elif ears == "longas":
        ball(
            main,
            hx + 0.48 * a,
            hy + 1.65 * b,
            hz - 0.1 * c,
            0.62 * k,
            2.1 * k,
            0.4 * k,
            "cabeca",
            rz=-10,
            mirror=True,
        )
        ball(
            accent,
            hx + 0.48 * a,
            hy + 1.62 * b,
            hz + 0.03 * c,
            0.36 * k,
            1.6 * k,
            0.3 * k,
            "cabeca",
            rz=-10,
            mirror=True,
        )
    elif ears == "caidas":
        ball(accent, hx + 1.0 * a, hy - 0.05 * b, hz, 0.5 * k, 1.6 * k, 0.9 * k, "cabeca", rz=10, mirror=True)
    elif ears == "chifres":
        for i in range(6):
            t = i / 5
            q = 0.42 * k * (1 - 0.8 * t)
            ball(
                accent,
                hx + (0.62 + 0.62 * math.sin(t * 1.9)) * a,
                hy + (0.72 + 0.85 * t) * b,
                hz,
                q,
                q * 1.3,
                q,
                "cabeca",
                mat="brilho",
                mirror=True,
            )
    elif ears == "galhada":
        for x, y, h, tilt in ((0.75, 1.35, 1.5, -28), (1.25, 1.75, 0.9, -62), (1.0, 2.0, 0.9, 8)):
            add(
                "capsula",
                "madeira",
                accent,
                hx + x * a,
                hy + y * b,
                hz - 0.1 * c,
                0.2 * k,
                h * k,
                0.2 * k,
                "cabeca",
                rz=tilt,
                mirror=True,
            )
    elif ears == "antenas":
        add(
            "cilindro",
            "metal",
            dark,
            hx + 0.45 * a,
            top + 0.38 * k,
            hz,
            0.1 * k,
            0.95 * k,
            0.1 * k,
            "cabeca",
            rz=-14,
            mirror=True,
        )
        add(
            "esfera",
            "luz",
            accent,
            hx + 0.45 * a + 0.14 * k,
            top + 0.9 * k,
            hz,
            0.34 * k,
            0.34 * k,
            0.34 * k,
            "cabeca",
            mirror=True,
        )
    elif ears == "nadadeiras":
        for i in range(3):
            ball(
                accent,
                hx + (1.05 + 0.06 * i) * a,
                hy + (0.30 - 0.32 * i) * b,
                hz - 0.2 * c,
                1.0 * k,
                0.26 * k,
                0.4 * k,
                "cabeca",
                rz=28 - 26 * i,
                mirror=True,
            )
    elif ears == "crista":
        for i in range(5):
            ball(
                accent,
                hx,
                top + (0.16 - 0.05 * abs(i - 1)) * k,
                hz + (0.62 - 0.34 * i) * c,
                0.34 * k,
                (0.95 - 0.10 * abs(i - 1)) * k,
                0.6 * k,
                "cabeca",
                mat="brilho",
            )

    # braços
    sx, sy, sz = shoulder
    arms = "nenhum" if body == "serpente" else d["arms"]
    paws = body == "quadrupede" and arms != "nenhum"
    if paws:
        add("capsula", skin, main, sx, 0.75, sz, 1.5, 1.4, 4.6, "corpo", mirror=True)
        ball(light, sx, 0.72, sz + 2.2, 1.75, 1.4, 1.5, mirror=True)
        for q in (-0.5, 0, 0.5):
            ball(dark, sx + q, 0.45, sz + 2.85, 0.34, 0.4, 0.5, mat="brilho", mirror=True)
    elif arms == "patas":
        for s, bone in ((1, "braco_e"), (-1, "braco_d")):
            if body == "robo":
                add("cilindro", "metal", dark, s * (sx + 0.45), sy - 1.0, sz, 0.8, 2.6, 0.8, bone)
                add("caixa", "metal", accent, s * (sx + 0.45), sy - 2.7, sz + 0.2, 1.3, 1.2, 1.5, bone)
                add("esfera", "metal", light, s * (sx + 0.2), sy + 0.1, sz, 1.3, 1.3, 1.3, bone)
                continue
            fat = 1.5 if body in ("pedra", "mamifero", "gente") else 1.05
            ball(
                main,
                s * (sx + 0.15),
                sy - 1.35,
                sz + 0.55,
                fat,
                3.6,
                fat * 1.1,
                bone,
                rz=s * 9,
                rx=-14,
                cover=body != "pedra",
            )
            ball(tone, s * (sx + 0.32), sy - 3.0, sz + 1.1, fat * 1.05, fat * 0.95, fat * 1.1, bone)
            for q in (-0.34, 0, 0.34):
                ball(
                    dark if body in ("mamifero", "reptil") else tone,
                    s * (sx + 0.32) + q * fat,
                    sy - 3.25,
                    sz + 1.1 + fat * 0.5,
                    0.26 * fat,
                    0.42 * fat,
                    0.3 * fat,
                    bone,
                    mat="brilho",
                )
    elif arms == "asas":
        for s, bone in ((1, "braco_e"), (-1, "braco_d")):
            ball(main, s * (sx + 0.2), sy - 1.5, sz - 0.1, 1.3, 4.9, 3.5, bone, rz=s * 5, cover=True)
            ball(accent, s * (sx + 0.42), sy - 2.6, sz - 0.5, 0.9, 2.9, 2.7, bone, rz=s * 5)
    elif arms == "nadadeiras":
        for s, bone in ((1, "braco_e"), (-1, "braco_d")):
            ball(accent, s * (sx + 1.2), sy - 0.7, sz, 3.6, 0.62, 2.2, bone, rz=-s * 28)
    elif arms == "pincas":
        for s, bone in ((1, "braco_e"), (-1, "braco_d")):
            ball(main, s * (sx + 0.7), sy - 0.5, sz + 0.8, 2.0, 0.9, 0.9, bone, rz=s * 25)
            ball(main, s * (sx + 1.7), sy + 0.6, sz + 1.3, 1.9, 2.2, 1.3, bone)
            add("cone", "brilho", accent, s * (sx + 1.35), sy + 2.1, sz + 1.3, 0.8, 1.8, 0.8, bone, rz=s * 10)
            add("cone", "brilho", accent, s * (sx + 2.2), sy + 1.9, sz + 1.3, 0.6, 1.4, 0.6, bone, rz=-s * 16)
    if feet and not paws:
        fx = 1.7 * wide
        shade = accent if body == "ave" else tone
        ball(shade, fx, 0.5, 2.0, 1.7, 1.0, 2.6, mirror=True)
        for q in (-0.5, 0, 0.5):
            ball(
                shade if body in ("ave", "gente") else dark,
                fx + q,
                0.36,
                3.15,
                0.42,
                0.5,
                0.75,
                mat="brilho",
                mirror=True,
            )

    # cauda e costas
    rear, (bx, by, bz) = d["tail"], back
    if rear in ("fina", "peluda", "grossa") and body != "peixe":
        start, reach = (2.0 if body != "casco" else 3.6), 5.2 if body != "quadrupede" else 4.4
        z0 = -2.2 if body not in ("quadrupede", "casco") else -5.8
        lift = {"fina": 3.0, "peluda": 4.2, "grossa": 0.3}[rear]
        path = [
            (start + reach * math.sin(t * 1.35), 0.95 + lift * t * t, z0 + 2.2 * t)
            for t in (q / 9 for q in range(10))
        ]
        r0, r1 = {"fina": (0.42, 0.3), "peluda": (0.6, 1.35), "grossa": (1.5, 0.3)}[rear]
        chain(path, r0, r1, main, "cauda", cover=rear != "fina")
        if rear == "fina":
            x, y, z = path[-1]
            ball(accent, x, y + 0.3, z, 1.1, 1.5, 1.1, "cauda")
    elif rear == "peixe" or body == "peixe":
        z0 = -7.4 if body == "peixe" else -3.6
        ball(main, 0, 5.2, z0 + 0.6, 1.8, 2.2, 3.2, "cauda")
        ball(accent, 0, 7.0, z0 - 0.9, 0.7, 3.4, 1.9, "cauda", rx=-30)
        ball(accent, 0, 4.0, z0 - 0.9, 0.7, 2.8, 1.8, "cauda", rx=30)
    where = "cabeca" if body in ("peixe", "polvo", "objeto") else "corpo"
    kind = d["back"]
    if kind != "nenhum":
        span = {"casco": 3.0, "peixe": 3.0, "quadrupede": 2.6}.get(body, 1.3)
        for i in range(5):
            u = (i - 2) / 2
            z, y = bz - u * span, by - 0.55 * u * u * (1.0 if span > 2 else 1.6)
            s = 1.0 - 0.18 * abs(u)
            if kind == "espinhos":
                add("cone", "brilho", accent, bx, y + 0.6, z, 0.9 * s, 1.9 * s, 0.9 * s, where)
            elif kind == "barbatana":
                add("cone", skin, accent, bx, y + 0.8 * s, z, 0.4, 2.6 * s * s, 1.9, where)
            elif kind == "cristais":
                add(
                    "cristal",
                    "gelo",
                    accent,
                    bx + (0.9 if i % 2 else -0.7),
                    y + 0.9,
                    z,
                    0.95 * s,
                    2.7 * s,
                    0.95 * s,
                    where,
                    rz=-18 if i % 2 else 16,
                )
            elif kind == "cogumelos":
                add(
                    "cilindro",
                    "madeira",
                    "#f2e4c8",
                    bx + (1.0 if i % 2 else -0.9),
                    y + 0.6,
                    z,
                    0.4,
                    1.5 * s,
                    0.4,
                    where,
                )
                add(
                    "chapeu_cogumelo",
                    "brilho",
                    accent,
                    bx + (1.0 if i % 2 else -0.9),
                    y + 1.6 * s,
                    z,
                    1.9 * s,
                    0.95 * s,
                    1.9 * s,
                    where,
                )
            else:
                ball(main, bx, y, z, 2.6 * s, 1.9 * s, 1.6, where, cover=True)

    # enfeites da IA, presos num ponto do corpo
    spots_at = {
        "topo": (hx, hy + b * 0.94, hz),
        "testa": (hx, hy + 0.62 * b, front(0, 0.62)),
        "pescoco": (neck[0], neck[1] + 0.2, max(neck[2] + 1.9, hz + 0.4)),
        "peito": chest,
        "costas": back,
    }
    for p in d["extras"]:
        x, y, z = spots_at[p["at"]]
        parts.append(
            {
                **p,
                "x": p["x"] + x,
                "y": p["y"] + y,
                "z": p["z"] + z,
                "bone": "cabeca" if p["at"] in ("topo", "testa") else where,
            }
        )
    grows = d["mouth"] == "sorriso" and muzzle == "nenhum"
    return {"parts": parts, "eyes": eyes, "grows": grows, "neck": {"x": neck[0], "y": neck[1], "z": neck[2]}}
