import numpy as np

from . import polygon as pg
from .geometry import MeshData, extrude
from .math_utils import GeometryError, dedupe


def simplify(p, tol):
    p = dedupe(p, True, tol * .1)
    keep, i, n = [], 0, len(p)
    if n < 4:
        return p
    for i in range(n):
        a, b, c = (p[keep[-1]] if keep else p[i - 1]), p[i], p[(i + 1) % n]
        d = c - a
        ln = np.linalg.norm(d)
        h = abs(d[0] * (b - a)[1] - d[1] * (b - a)[0]) / ln if ln > 1e-12 else np.linalg.norm(b - a)
        if h > tol:
            keep.append(i)
    return p[keep] if len(keep) >= 3 else p


def group(contours):
    ar = [pg.area(c) for c in contours]
    if not ar:
        return []
    main = np.sign(ar[int(np.argmax(np.abs(ar)))])
    n = len(contours)
    inside = [[j for j in range(n) if j != i and abs(ar[j]) > abs(ar[i]) and pg.points_in_polygon(contours[i], contours[j]).mean() > .5] for i in range(n)]
    if all(np.sign(a) == main for a in ar):
        hole = [len(inside[i]) % 2 == 1 for i in range(n)]
    else:
        hole = [np.sign(ar[i]) != main and bool(inside[i]) for i in range(n)]
    out = {i: [] for i in range(n) if not hole[i]}
    for i in range(n):
        if hole[i]:
            own = [j for j in inside[i] if j in out]
            if own:
                out[min(own, key=lambda j: abs(ar[j]))].append(i)
    return [(contours[i], [contours[j] for j in h]) for i, h in out.items()]


def solid(contours, bold=0.0, size=1.0):
    tol = size * 2e-4
    clean = [simplify(np.asarray(c, float)[:, :2], tol) for c in contours if len(c) > 2]
    clean = [c for c in clean if abs(pg.area(c)) > (size * 4e-3) ** 2]
    out = []
    for outer, holes in group(clean):
        outer = pg.ccw(outer)
        if bold:
            outer = pg.offset(outer, bold)
            hs = []
            for h in holes:
                try:
                    hs.append(pg.offset(h, -bold))
                except GeometryError:
                    pass
            holes = hs
        out.append(extrude(outer, 0.0, 1.0, holes))
    if not out:
        raise GeometryError("В надписи нет видимых символов")
    m = MeshData.merge(out)
    return m.verts, m.tris()


def slice_x(v, t, planes):
    v, t = np.asarray(v, float).copy(), np.asarray(t, int)
    eps = 1e-7 * max(float(np.ptp(v[:, 0])), 1e-9)
    for x in planes:
        near = np.abs(v[:, 0] - x) < eps
        v[near, 0] = x
        s = np.sign(v[:, 0] - x).astype(int)[t]
        cut = (s.min(1) < 0) & (s.max(1) > 0)
        if not cut.any():
            continue
        tc, sc = t[cut], s[cut]
        new = {}
        extra, out = [], []

        def mid(a, b):
            k = (a, b) if a < b else (b, a)
            if k not in new:
                p, q = v[k[0]], v[k[1]]
                new[k] = len(v) + len(extra)
                r = p + (q - p) * ((x - p[0]) / (q[0] - p[0]))
                r[0] = x
                extra.append(r)
            return new[k]
        for tri, sg in zip(tc.tolist(), sc.tolist()):
            if 0 in sg:
                i = sg.index(0)
                a, b, c = tri[i], tri[(i + 1) % 3], tri[(i + 2) % 3]
                m = mid(b, c)
                out += [(a, b, m), (a, m, c)]
            else:
                i = next(k for k in range(3) if sg[k] != sg[(k + 1) % 3] and sg[k] != sg[(k + 2) % 3])
                a, b, c = tri[i], tri[(i + 1) % 3], tri[(i + 2) % 3]
                m, n = mid(a, b), mid(a, c)
                out += [(a, m, n), (m, b, c), (m, c, n)]
        v = np.vstack([v, np.array(extra)]) if extra else v
        t = np.vstack([t[~cut], np.array(out, int)])
    return v, t


def bendable(v, t, step):
    lo, hi = float(v[:, 0].min()), float(v[:, 0].max())
    n = int((hi - lo) / step)
    return slice_x(v, t, np.linspace(lo, hi, n + 2)[1:-1]) if n > 0 else (v, t)
