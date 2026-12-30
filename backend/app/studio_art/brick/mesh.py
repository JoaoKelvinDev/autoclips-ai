"""Malhas do estilo boneco 3D (numpy): cada malha é um array (n, 9) de triângulos = posição, normal, cor."""

import math
from functools import lru_cache

import numpy as np


def _tri(P, N, C, F):
    F = np.asarray(F).reshape(-1)
    return np.concatenate([P[F], N[F], C[F]], 1).astype("f4")


def grid(P, N, C=None):
    """Superfície a partir de uma grade (a, b, 3)."""
    a, b, _ = P.shape
    i = np.arange(a * b).reshape(a, b)
    q = np.stack([i[:-1, :-1], i[1:, :-1], i[1:, 1:], i[:-1, :-1], i[1:, 1:], i[:-1, 1:]], -1)
    C = np.ones_like(P) if C is None else C
    return _tri(P.reshape(-1, 3), N.reshape(-1, 3), C.reshape(-1, 3), q)


@lru_cache(None)
def box(w=1.0, h=1.0, d=1.0, r=0.1, seg=3):
    """Caixa de cantos arredondados (r = metade do lado vira esfera)."""
    r = min(r, w / 2, h / 2, d / 2)
    t = np.tan(np.linspace(0, math.pi / 4, seg + 1))
    s = np.concatenate([-t[::-1], t])
    g = np.concatenate([-np.ones(seg + 1), np.ones(seg + 1)])
    meio = np.array([w / 2 - r, h / 2 - r, d / 2 - r])
    out = []
    for eixo in range(3):
        for lado in (-1, 1):
            u, v = (eixo + 1) % 3, (eixo + 2) % 3
            D = np.zeros((len(s), len(s), 3))
            S = np.zeros_like(D)
            D[..., u] = s[:, None]
            D[..., v] = s[None]
            D[..., eixo] = lado
            S[..., u] = g[:, None]
            S[..., v] = g[None]
            S[..., eixo] = lado
            D /= np.linalg.norm(D, axis=-1, keepdims=True)
            out.append(grid(S * meio + D * r, D))
    return np.concatenate(out)


def ball(seg=6):
    return box(1.0, 1.0, 1.0, 0.5, seg)


@lru_cache(None)
def lathe(perfil, n=20, liso=0.6):
    """Sólido de revolução; perfil = ((raio, y), ...) de baixo para cima."""
    p = np.array(perfil, float)
    d = np.diff(p, axis=0)
    ns = np.stack([d[:, 1], -d[:, 0]], 1)
    ns /= np.linalg.norm(ns, axis=1, keepdims=True) + 1e-9
    a = np.linspace(0, 2 * math.pi, n + 1)
    ca, sa = np.cos(a), np.sin(a)
    out = []
    for i in range(len(d)):
        n0 = n1 = ns[i]
        if i and ns[i] @ ns[i - 1] > liso:
            n0 = ns[i] + ns[i - 1]
        if i < len(d) - 1 and ns[i] @ ns[i + 1] > liso:
            n1 = ns[i] + ns[i + 1]
        P = np.stack([np.stack([q[0] * ca, np.full(n + 1, q[1]), q[0] * sa], -1) for q in (p[i], p[i + 1])])
        N = np.stack(
            [
                np.stack([q[0] * ca, np.full(n + 1, q[1]), q[0] * sa], -1)
                for q in (n0 / np.linalg.norm(n0), n1 / np.linalg.norm(n1))
            ]
        )
        out.append(grid(P, N))
    return np.concatenate(out)


def cylinder(r=0.5, h=1.0, b=0.04, n=16):
    return lathe(((0, 0), (r - b, 0), (r, b), (r, h - b), (r - b, h), (0, h)), n)


@lru_cache(None)
def tube(pontos, raio=0.05, n=8, ponta=1.0):
    P = np.array(pontos, float)
    T = np.gradient(P, axis=0)
    T /= np.linalg.norm(T, axis=1, keepdims=True) + 1e-9
    ref = np.array([0, 1.0, 0]) if abs(T[0, 1]) < 0.9 else np.array([1.0, 0, 0])
    a = np.linspace(0, 2 * math.pi, n + 1)
    rs = raio * np.linspace(1, ponta, len(P))
    G, N = [], []
    for p, t, r in zip(P, T, rs):
        x = np.cross(ref, t)
        x /= np.linalg.norm(x) + 1e-9
        y = np.cross(t, x)
        ref = y
        nn = np.outer(np.cos(a), x) + np.outer(np.sin(a), y)
        N.append(nn)
        G.append(p + nn * r)
    return grid(np.array(G), np.array(N))


@lru_cache(None)
def blade(comp=1.0, larg=0.36, curva=0.12, na=7, nb=5, pos=0.55, ponta=0.0):
    """Pena/folha: base em y=0, cresce em +y, frente +z. A cor do vértice escurece a base e clareia a borda."""
    t = np.linspace(0, 1, na)
    u = np.linspace(-1, 1, nb)
    w = larg * np.sin(math.pi * np.clip(t, 0.04, 1) ** pos) ** 0.7 * 0.5 + ponta
    X = w[:, None] * u[None]
    Y = np.repeat(t[:, None] * comp, nb, 1)
    Z = curva * np.sin(t * math.pi * 0.9)[:, None] * comp - 0.5 * np.abs(X) ** 1.5
    P = np.stack([X, Y, Z], -1)
    N = np.cross(np.gradient(P, axis=1), np.gradient(P, axis=0))
    N /= np.linalg.norm(N, axis=-1, keepdims=True) + 1e-9
    tom = 0.45 + 0.6 * t[:, None] + 0.12 * np.abs(u[None])
    C = np.repeat(tom[..., None], 3, -1)
    return grid(P, N, C)


@lru_cache(None)
def panel(w=1.0, h=1.0, u0=0.0, v0=0.0, u1=1.0, v1=1.0):
    """Retângulo com textura: a cor guarda o UV (recorte do atlas de placas)."""
    P = np.array([[-w / 2, -h / 2, 0], [w / 2, -h / 2, 0], [w / 2, h / 2, 0], [-w / 2, h / 2, 0]], float)
    return _tri(
        P,
        np.tile([0, 0, 1.0], (4, 1)),
        np.array([[u0, v1, 0], [u1, v1, 0], [u1, v0, 0], [u0, v0, 0]], float),
        [0, 1, 2, 0, 2, 3],
    )


def merge(partes):
    """[(malha, matriz 4x4, cor)] → uma malha só."""
    out = []
    for m, M, c in partes:
        m = m.copy()
        A = M[:3, :3]
        cof = np.stack(
            [np.cross(A[:, 1], A[:, 2]), np.cross(A[:, 2], A[:, 0]), np.cross(A[:, 0], A[:, 1])], 1
        )
        m[:, :3] = m[:, :3] @ A.T + M[:3, 3]
        n = m[:, 3:6] @ cof.T
        m[:, 3:6] = n / (np.linalg.norm(n, axis=1, keepdims=True) + 1e-9)
        m[:, 6:9] *= c
        out.append(m)
    return np.concatenate(out).astype("f4")


# ---- matrizes
def T(x=0.0, y=0.0, z=0.0):
    M = np.eye(4)
    M[:3, 3] = x, y, z
    return M


def S(x=1.0, y=None, z=None):
    return np.diag([x, x if y is None else y, x if z is None else z, 1.0])


def RX(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0, 0], [0, c, -s, 0], [0, s, c, 0], [0, 0, 0, 1.0]])


def RY(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s, 0], [0, 1, 0, 0], [-s, 0, c, 0], [0, 0, 0, 1.0]])


def RZ(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0, 0], [s, c, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1.0]])


def frame(o, y, z):
    """Matriz com o eixo Y em ``y`` e o Z o mais perto possível de ``z``."""
    y = np.asarray(y, float)
    y = y / (np.linalg.norm(y) + 1e-9)
    x = np.cross(y, z)
    x = x / (np.linalg.norm(x) + 1e-9)
    M = np.eye(4)
    M[:3, 0] = x
    M[:3, 1] = y
    M[:3, 2] = np.cross(x, y)
    M[:3, 3] = o
    return M


def linear(h):
    h = h.lstrip("#")
    return tuple((int(h[i : i + 2], 16) / 255) ** 2.2 for i in (0, 2, 4))


class Batch:
    """Lista de peças: (malha, matriz, cor linear, material, osso)."""

    def __init__(self):
        self.p = []

    def add(self, malha, M, c="#ffffff", mat=0, osso=0):
        self.p.append((malha, M, linear(c) if isinstance(c, str) else c, mat, osso))
        return self

    def join(self, outro, M):
        for m, A, c, k, o in outro.p:
            self.p.append((m, M @ A, c, k, o))
        return self


@lru_cache(None)
def rock(seed=0, seg=7, rough=0.22):
    """Pedra irregular (diâmetro ~1)."""
    m = ball(seg).copy()
    p = m[:, :3] * 2
    r = np.random.RandomState(seed)
    k = np.ones(len(p))
    for f in (1.7, 3.1, 5.3):
        d = r.normal(size=(3, 3)) * f
        k += rough / f * 1.7 * np.sin(p @ d[0] + r.rand() * 6) * np.cos(p @ d[1] + r.rand() * 6)
    m[:, :3] *= k[:, None]
    t = m[:, :3].reshape(-1, 3, 3)
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-9
    n = np.repeat(n, 3, 0)
    n[(n * m[:, 3:6]).sum(1) < 0] *= -1
    m[:, 3:6] = 0.55 * n + 0.45 * m[:, 3:6]
    return m


@lru_cache(None)
def crystal(sides=6, tip=0.35, seed=0):
    """Cristal pontudo de faces planas: base 1 × 1, altura 1."""
    a = np.linspace(0, 2 * math.pi, sides + 1) + seed
    c = np.stack([np.cos(a), np.zeros(sides + 1), np.sin(a)], 1) * 0.5
    out = []
    top = c * 0.92 + [0, 1 - tip, 0]
    peak = np.array([0.06, 1.0, 0.04])
    for i in range(sides):
        for tri in ((c[i], top[i], top[i + 1]), (c[i], top[i + 1], c[i + 1]), (top[i], peak, top[i + 1])):
            n = np.cross(tri[1] - tri[0], tri[2] - tri[0])
            n /= np.linalg.norm(n) + 1e-9
            out += [[*p, *n, 1, 1, 1] for p in tri]
    return np.array(out, "f4")


@lru_cache(None)
def extrude(outline, depth=0.2):
    """Contorno plano (estrelado em torno da origem) com espessura."""
    p = np.array(outline, float)
    out = []
    h = depth / 2
    n = len(p)
    for i in range(n):
        a, b = p[i], p[(i + 1) % n]
        e = np.array([b[1] - a[1], a[0] - b[0], 0.0])
        e /= np.linalg.norm(e) + 1e-9
        for tri, nn in (
            (((0, 0, h), (*a, h), (*b, h)), (0, 0, 1)),
            (((0, 0, -h), (*b, -h), (*a, -h)), (0, 0, -1)),
            (((*a, h), (*a, -h), (*b, -h)), e),
            (((*a, h), (*b, -h), (*b, h)), e),
        ):
            out += [[*q, *nn, 1, 1, 1] for q in tri]
    return np.array(out, "f4")


STAR = tuple(
    (
        (0.5 if i % 2 == 0 else 0.21) * math.sin(i * math.pi / 5),
        (0.5 if i % 2 == 0 else 0.21) * math.cos(i * math.pi / 5),
    )
    for i in range(10)
)
HEART = tuple(
    (
        0.031 * 16 * math.sin(a) ** 3,
        0.031 * (13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a)),
    )
    for a in np.linspace(0, 2 * math.pi, 28, endpoint=False)
)
