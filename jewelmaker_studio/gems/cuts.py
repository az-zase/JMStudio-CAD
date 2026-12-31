import math

import numpy as np

from ..core import polygon as pg
from ..core.geometry import MeshData, sphere
from ..core.math_utils import TAU, GeometryError

CUTS = {
    "ROUND": ("Круг", "BRILLIANT", "CIRCLE", .16, .43, .57),
    "OVAL": ("Овал", "BRILLIANT", "OVAL", .155, .44, .57),
    "CUSHION": ("Кушон", "BRILLIANT", "CUSHION", .155, .44, .58),
    "PEAR": ("Груша", "BRILLIANT", "PEAR", .155, .44, .57),
    "MARQUISE": ("Маркиз", "BRILLIANT", "MARQUISE", .155, .44, .57),
    "HEART": ("Сердце", "BRILLIANT", "HEART", .15, .43, .57),
    "PRINCESS": ("Принцесса", "PRINCESS", "SQUARE", .12, .58, .70),
    "SQUARE": ("Карре", "STEP", "SQUARE", .155, .44, .62),
    "ASSCHER": ("Ашер", "STEP", "OCTAGON", .15, .48, .58),
    "OCTAGON": ("Октагон", "STEP", "OCTAGON", .155, .44, .64),
    "EMERALD": ("Изумрудная", "STEP", "EMERALD", .14, .46, .62),
    "BAGUETTE": ("Багет", "STEP", "RECT", .12, .40, .66),
    "RADIANT": ("Радиант", "RADIANT", "EMERALD", .14, .50, .64),
    "FLANDERS": ("Фландерс", "BRILLIANT", "OCTAGON", .155, .44, .58),
    "TRILLION": ("Триллион", "BRILLIANT", "TRILLION", .12, .36, .56),
    "TRILLIANT": ("Триллиант", "BRILLIANT6", "TRILLION", .155, .44, .54),
    "TRIANGLE": ("Треугольник", "STEP", "TRIANGLE", .155, .44, .60),
    "HEXAGON": ("Шестиугольник", "STEP", "HEXAGON", .15, .44, .62),
    "SHIELD": ("Щит", "BRILLIANT", "SHIELD", .15, .42, .58),
    "ROSE": ("Роза", "ROSE", "CIRCLE", .38, .03, 0.0),
    "CABOCHON": ("Кабошон", "CABOCHON", "OVAL", .40, .06, 0.0),
    "BALL": ("Шар (жемчуг)", "BALL", "CIRCLE", .50, .50, 0.0),
}
SAME = ("ROUND", "PRINCESS", "ASSCHER", "OCTAGON", "SQUARE", "FLANDERS", "ROSE", "BALL")
LONG = {"PEAR": 1.5, "MARQUISE": 2.0, "OVAL": 1.35, "EMERALD": 1.4, "BAGUETTE": 2.0, "RADIANT": 1.2, "CUSHION": 1.1, "SHIELD": 1.15}
SMOOTH = ("CABOCHON", "BALL")


RING_ORDER = ("ROUND", "OVAL", "CUSHION", "PRINCESS", "EMERALD", "ASSCHER", "BAGUETTE", "PEAR", "MARQUISE", "HEART", "TRILLION", "RADIANT", "OCTAGON")
HEAD_ORDER = ("ROUND", "OVAL", "CUSHION", "PEAR", "MARQUISE", "PRINCESS", "BAGUETTE", "SQUARE", "ASSCHER", "RADIANT", "FLANDERS", "OCTAGON", "HEART", "TRILLION",
              "TRILLIANT", "TRIANGLE", "EMERALD")


def options(order):
    return tuple((k, CUTS[k][0]) for k in order + tuple(k for k in CUTS if k not in order and k != "BALL"))


def cut_shape(cut):
    return CUTS[cut][2] if cut in CUTS else "CIRCLE"


def girdle_h(m):
    return max(.02 * m, .03)


def proportions(cut):
    c = CUTS.get(cut, CUTS["ROUND"])
    return c[3], c[4]


class _Mesh:
    def __init__(self):
        self.v, self.key, self.f = [], {}, []

    def p(self, x, y, z):
        k = (round(x, 7), round(y, 7), round(z, 7))
        i = self.key.get(k)
        if i is None:
            i = self.key[k] = len(self.v)
            self.v.append((x, y, z))
        return i

    def face(self, *ids):
        out = []
        for i in ids:
            if not out or out[-1] != i:
                out.append(i)
        while len(out) > 1 and out[0] == out[-1]:
            out.pop()
        if len(set(out)) >= 3:
            self.f.append(out)

    def mesh(self):
        by = {}
        for f in self.f:
            by.setdefault(len(f), []).append(f)
        return MeshData(np.array(self.v), [np.array(x) for x in by.values()]).oriented()


def _ring(out, w, l, n_main, phase=0.0):
    q = out / [w / 2, l / 2]
    a = np.arctan2(q[:, 1], q[:, 0]) % TAU
    r = np.hypot(q[:, 0], q[:, 1])
    o = np.argsort(a)
    a, r = a[o], r[o]
    pts = np.stack([np.cos(a) * r, np.sin(a) * r], 1)

    def at(t):
        t = t % TAU
        i = int(np.searchsorted(a, t, side="right")) % len(a)
        p0, p1 = pts[i - 1], pts[i]
        d = np.array([math.cos(t), math.sin(t)])
        e = p1 - p0
        den = d[0] * e[1] - d[1] * e[0]
        k = (p0[0] * e[1] - p0[1] * e[0]) / den if abs(den) > 1e-12 else np.hypot(*p0)
        return k

    def between(t0, t1):
        d = (a - t0) % TAU
        s = (t1 - t0) % TAU
        k = np.nonzero((d > 1e-3) & (d < s - 1e-3))[0]
        return [pts[i] for i in k[np.argsort(d[k])]]
    return at, between


def _brilliant(out, w, l, crown, pav, table, n=8, phase=0.0, star=.5, low=.78):
    m = min(w, l)
    g = girdle_h(m) / 2
    at, between = _ring(out, w, l, n, phase)
    M = _Mesh()
    st = TAU / n
    hx, hy = w / 2, l / 2

    def pt(x, y, z):
        return M.p(x * hx, y * hy, z)
    hc = crown * m - g
    hp = pav * m - g
    mains = [phase + i * st for i in range(n)]
    halves = [t + st / 2 for t in mains]
    T, G, H = [], [], []
    for t in mains:
        r = at(t)
        G.append((math.cos(t) * r, math.sin(t) * r))
    for t in halves:
        r = at(t)
        H.append((math.cos(t) * r, math.sin(t) * r))
    c = math.cos(st / 2)
    rs = table + (1 - table) * star
    zs = g + hc * min(1.0, max(0.0, (1 - rs * c) / (1 - table)))
    S, sp = [], []
    for i, (x, y) in enumerate(H):
        k, z = rs, zs
        for t, (gx, gy) in ((mains[i], G[i]), (mains[i] + st, G[(i + 1) % n])):
            rg, pr = math.hypot(gx, gy), x * math.cos(t) + y * math.sin(t)
            if pr * k > rg * .93 and pr > rg:
                e = [G[i], G[(i + 1) % n]]
                edge_r = table * math.hypot((e[0][0] + e[1][0]) / 2, (e[0][1] + e[1][1]) / 2) / math.hypot(x, y)
                k = max(rg * .93 / pr, edge_r * 1.08)
                z = g + hc * .86
        S.append(pt(x * k, y * k, z))
        sp.append((x * k, y * k))
    for i, t in enumerate(mains):
        d = (math.cos(t), math.sin(t))
        lim = .90 * min(sp[i - 1][0] * d[0] + sp[i - 1][1] * d[1], sp[i][0] * d[0] + sp[i][1] * d[1])
        r = min(math.hypot(*G[i]) * table, lim)
        T.append(pt(d[0] * r, d[1] * r, crown * m))
    rl = 1 - low
    zl = -g - hp * (1 - rl * c)
    L = [pt(x * rl, y * rl, zl) for x, y in H]
    Q = pt(0, 0, -pav * m)

    def edge(i, apex, z):
        t0, t1, t2 = mains[i], halves[i], mains[i] + st
        j = (i + 1) % n
        out = []
        for a, b, u0, u1 in ((G[i], H[i], t0, t1), (H[i], G[j], t1, t2)):
            A, B, C = np.array([a[0] * hx, a[1] * hy, z]), np.array([b[0] * hx, b[1] * hy, z]), np.array(M.v[apex])
            nn = np.cross(B - A, C - A)
            row = [pt(*a, z)]
            for x, y in between(u0, u1):
                zz = z if abs(nn[2]) < 1e-12 else A[2] - (nn[0] * (x * hx - A[0]) + nn[1] * (y * hy - A[1])) / nn[2]
                row.append(pt(x, y, min(max(zz, z * .25), z * 1.6) if z > 0 else max(min(zz, z * .25), z * 1.6)))
            out.append(row + [pt(*b, z)])
        return out
    M.face(*T)
    for i in range(n):
        j = (i + 1) % n
        up, dn = edge(i, S[i], g), edge(i, L[i], -g)
        M.face(T[i], S[i], T[j])
        M.face(T[i], S[i - 1], pt(*G[i], g), S[i])
        for e in up:
            M.face(S[i], *e)
        for e in dn:
            M.face(*([L[i]] + e))
        M.face(Q, L[i - 1], pt(*G[i], -g), L[i])
        for a, b in zip(up, dn):
            for k in range(len(a) - 1):
                M.face(a[k], a[k + 1], b[k + 1], b[k])
    return _outward(M)


def _outward(M):
    v = np.array(M.v)
    c = np.array([*((v[:, :2].min(0) + v[:, :2].max(0)) / 2), (v[:, 2].min() * .35)])
    for k, f in enumerate(M.f):
        p = v[f]
        n = np.sum(np.cross(p, np.roll(p, -1, 0)), 0)
        if n @ (p.mean(0) - c) < 0:
            M.f[k] = f[:1] + f[1:][::-1]
    return M.mesh()


def corners(kind, w, l):
    hx, hy = w / 2, l / 2
    if kind in ("SQUARE", "RECT"):
        return np.array([[hx, -hy], [hx, hy], [-hx, hy], [-hx, -hy]])
    if kind in ("OCTAGON", "EMERALD"):
        k = min(w, l) * (.2929 if kind == "OCTAGON" else .16)
        return np.array([[hx, -hy + k], [hx, hy - k], [hx - k, hy], [-hx + k, hy], [-hx, hy - k], [-hx, -hy + k], [-hx + k, -hy], [hx - k, -hy]])
    if kind == "TRIANGLE":
        a = np.radians([90, 210, 330])
        v = np.stack([np.cos(a), np.sin(a)], 1)
        lo, hi = v.min(0), v.max(0)
        return (v - (lo + hi) / 2) / (hi - lo) * [w, l]
    if kind == "HEXAGON":
        a = np.radians(np.arange(6) * 60)
        return np.stack([np.cos(a) * hx, np.sin(a) * hy / math.sin(math.pi / 3)], 1)
    raise GeometryError(kind)


def _inset(kind, P, w, l, t):
    if kind in ("TRIANGLE", "HEXAGON"):
        c = P.mean(0) if kind == "TRIANGLE" else np.zeros(2)
        return c + (P - c) * (1 - t)
    hx, hy = w / 2, l / 2
    m = min(hx, hy)
    d = m * t
    out = []
    for x, y in P:
        cx, cy = hx - abs(x), hy - abs(y)
        out.append((math.copysign(max(0.0, hx - d - cx * (1 - t)), x), math.copysign(max(0.0, hy - d - cy * (1 - t)), y)))
    return np.array(out)


CROWN_STEPS = ((.30, .42), (.64, .76), (1.0, 1.0))
PAV_STEPS = ((.30, .46), (.62, .78), (1.0, 1.0))


def _step(kind, w, l, crown, pav, table):
    m = min(w, l)
    g = girdle_h(m) / 2
    P = corners(kind, w, l)
    M = _Mesh()
    ti = 1 - table
    st = [(-pav * m + (pav * m - g) * (1 - z), _inset(kind, P, w, l, t)) for t, z in reversed(PAV_STEPS)]
    st += [(-g, P), (g, P)]
    st += [(g + (crown * m - g) * z, _inset(kind, P, w, l, ti * t)) for t, z in CROWN_STEPS]
    R = [[M.p(x + 0.0, y + 0.0, z) for x, y in q] for z, q in st]
    k = len(P)
    for a, b in zip(R, R[1:]):
        for i in range(k):
            j = (i + 1) % k
            M.face(a[i], a[j], b[j], b[i])
    M.face(*R[-1])
    return _outward(M)


def _princess(w, l, crown, pav, table, chevrons=3):
    m = min(w, l)
    g = girdle_h(m) / 2
    hx, hy = w / 2, l / 2
    M = _Mesh()
    C = [np.array(c) for c in ((hx, -hy), (hx, hy), (-hx, hy), (-hx, -hy))]
    zt = crown * m
    Q = M.p(0, 0, -pav * m)
    T = [M.p(*(c * table), zt) for c in C]
    M.face(*T)
    for i in range(4):
        a, b = C[i], C[(i + 1) % 4]
        mid = (a + b) / 2
        j = (i + 1) % 4
        up = [M.p(*a, g), M.p(*mid, g), M.p(*b, g)]
        dn = [M.p(*a, -g), M.p(*mid, -g), M.p(*b, -g)]
        s = M.p(*(mid * (table + (1 - table) * .52)), g + (zt - g) * .62)
        M.face(T[i], s, T[j])
        M.face(T[i], up[0], s)
        M.face(T[j], s, up[2])
        M.face(s, up[0], up[1])
        M.face(s, up[1], up[2])
        for k in range(2):
            M.face(up[k], up[k + 1], dn[k + 1], dn[k])
        hp = pav * m - g

        def rib(c, f):
            return M.p(*(c * (1 - f)), -g - hp * (f + .10 * math.sin(math.pi * f)))

        def cen(f):
            return M.p(*(mid * (1 - f)), -g - hp * (f + .16 * math.sin(math.pi * f)))
        fr = [i_ / (chevrons + 1) for i_ in range(1, chevrons + 1)]
        fc = [min(.97, f * 1.0 + .16) for f in fr]
        for c, e in ((a, 0), (b, 2)):
            r = [dn[e]] + [rib(c, f) for f in fr] + [Q]
            v = [dn[1]] + [cen(f) for f in fc] + [Q]
            for k in range(len(r) - 1):
                M.face(r[k], v[k], v[k + 1])
                M.face(r[k], v[k + 1], r[k + 1])
    return _outward(M)


def _rose(out, w, l, crown, pav):
    m = min(w, l)
    M = _Mesh()
    at, between = _ring(out, w, l, 6)
    hx, hy = w / 2, l / 2
    z1 = crown * m * .68
    top = M.p(0, 0, crown * m)
    g = pav * m
    a6 = [i * TAU / 6 for i in range(6)]
    I = [M.p(math.cos(t) * .56 * hx, math.sin(t) * .56 * hy, z1) for t in a6]
    allb = []
    for i, t in enumerate(a6):
        j = (i + 1) % 6
        h = t + TAU / 12
        pts = [(math.cos(t) * at(t), math.sin(t) * at(t))] + between(t, h) + [(math.cos(h) * at(h), math.sin(h) * at(h))]
        pt2 = [(math.cos(h) * at(h), math.sin(h) * at(h))] + between(h, t + TAU / 6) + [(math.cos(t + TAU / 6) * at(t + TAU / 6), math.sin(t + TAU / 6) * at(t + TAU / 6))]
        M.face(top, I[i], I[j])
        e1 = [M.p(x * hx, y * hy, 0.0) for x, y in pts]
        e2 = [M.p(x * hx, y * hy, 0.0) for x, y in pt2]
        M.face(I[i], *e1)
        M.face(I[i], e1[-1], I[j])
        M.face(I[j], *e2)
        d1 = [M.p(x * hx, y * hy, -g) for x, y in pts]
        d2 = [M.p(x * hx, y * hy, -g) for x, y in pt2]
        for e, d in ((e1, d1), (e2, d2)):
            for k in range(len(e) - 1):
                M.face(e[k], e[k + 1], d[k + 1], d[k])
        allb += d1[:-1] + d2[:-1]
    M.face(*allb)
    v = np.array(M.v)
    c = np.array([0, 0, crown * m * .2])
    for k, f in enumerate(M.f):
        p = v[f]
        if np.sum(np.cross(p, np.roll(p, -1, 0)), 0) @ (p.mean(0) - c) < 0:
            M.f[k] = f[:1] + f[1:][::-1]
    return M.mesh()


def _cabochon(out, w, l, crown, pav, rows=10):
    from ..core.geometry import loft
    m = min(w, l)
    g = girdle_h(m) / 2
    a = np.linspace(0, math.pi / 2, rows + 1)[:-1]
    st = [(1.0, -pav * m), (1.0, g)] + [(math.cos(t), g + (crown * m - g) * math.sin(t)) for t in a[1:]]
    st.append((.06, crown * m))
    return loft([np.column_stack([out * k, np.full(len(out), z)]) for k, z in st])


def build(cut, w, l=None, seg=64):
    if cut not in CUTS:
        raise GeometryError(f"Неизвестная огранка «{cut}»")
    l = w if l is None or cut in SAME else l
    if min(w, l) < .2:
        raise GeometryError("Камень меньше 0.2 мм")
    _, scheme, shape, crown, pav, table = CUTS[cut]
    if scheme == "BALL":
        return sphere((0, 0, 0), w / 2, 32)
    if scheme == "STEP":
        return _step(shape, w, l, crown, pav, table)
    if scheme == "PRINCESS":
        return _princess(w, l, crown, pav, table)
    if shape in ("PEAR", "MARQUISE") and l <= w * (1.02 if shape == "PEAR" else 1.0):
        raise GeometryError(f"«{CUTS[cut][0]}»: длина должна быть больше ширины")
    out = pg.outline("CIRCLE" if shape == "OVAL" and abs(w - l) < 1e-9 else shape, w, l, seg)
    if scheme == "CABOCHON":
        return _cabochon(out, w, l, crown, pav)
    if scheme == "ROSE":
        return _rose(out, w, l, crown, pav)
    if scheme == "BRILLIANT6" or shape == "TRILLION":
        return _brilliant(out, w, l, crown, pav, table, 6, math.pi / 6)
    if shape == "SHIELD":
        return _brilliant(out, w, l, crown, pav, table, 8, math.pi / 2)
    if scheme == "RADIANT":
        return _brilliant(out, w, l, crown, pav, table, 8, 0.0, .45, .70)
    return _brilliant(out, w, l, crown, pav, table)


def default_length(cut, w):
    return w * LONG.get(cut, 1.0)
