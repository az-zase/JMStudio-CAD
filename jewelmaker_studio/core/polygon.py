import math

import numpy as np

from .math_utils import TAU, GeometryError, arc_lengths, dedupe, resample, unit


def area2(p):
    p = np.asarray(p, float)
    x, y = p[:, 0], p[:, 1]
    return float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def area(p):
    return 0.5 * area2(p)


def ccw(p):
    p = np.asarray(p, float)
    return p if area2(p) > 0 else p[::-1].copy()


def is_convex(p, tol=1e-9):
    p = ccw(p)
    a, b = np.roll(p, 1, 0), np.roll(p, -1, 0)
    c = (p[:, 0] - a[:, 0]) * (b[:, 1] - p[:, 1]) - (p[:, 1] - a[:, 1]) * (b[:, 0] - p[:, 0])
    return bool(np.all(c > -tol))


def convex_hull(pts):
    pts = np.unique(np.round(np.asarray(pts, float), 9), axis=0)
    if len(pts) < 3:
        raise GeometryError("Недостаточно точек для контура")

    def half(ps):
        h = []
        for q in ps:
            while len(h) > 1 and ((h[-1][0] - h[-2][0]) * (q[1] - h[-2][1])
                                  - (h[-1][1] - h[-2][1]) * (q[0] - h[-2][0])) <= 1e-12:
                h.pop()
            h.append(q)
        return h[:-1]

    return np.array(half(pts) + half(pts[::-1]))


def points_in_polygon(q, poly):
    q, poly = np.atleast_2d(np.asarray(q, float)), np.asarray(poly, float)
    x, y = q[:, 0:1], q[:, 1:2]
    x0, y0 = poly[:, 0], poly[:, 1]
    x1, y1 = np.roll(x0, -1), np.roll(y0, -1)
    cond = (y0 > y) != (y1 > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        xi = (x1 - x0) * (y - y0) / (y1 - y0) + x0
    return (np.sum(cond & (x < xi), axis=1) % 2) == 1


def distance_to_polyline(q, poly, closed=True):
    q, a = np.atleast_2d(np.asarray(q, float)), np.asarray(poly, float)
    b = np.roll(a, -1, 0)
    if not closed:
        a, b = a[:-1], b[:-1]
    d = b - a
    ll = np.sum(d * d, 1)
    ll = np.where(ll < 1e-18, 1.0, ll)
    out = np.empty(len(q))
    for i in range(0, len(q), 4096):
        w = q[i:i + 4096, None, :] - a[None]
        t = np.clip(np.sum(w * d[None], -1) / ll, 0, 1)
        out[i:i + 4096] = np.sqrt(np.min(np.sum((w - t[..., None] * d[None]) ** 2, -1), axis=1))
    return out


def vertex_normals(p):
    e = unit(np.roll(p, -1, 0) - p)
    n1 = np.stack([e[:, 1], -e[:, 0]], 1)
    n0 = np.roll(n1, 1, 0)
    n = unit(n0 + n1)
    c = np.clip(np.sum(n * n1, 1), 0.25, 1.0)
    return n, 1.0 / c


def crossings(p):
    a, b = p, np.roll(p, -1, 0)

    def side(u, v, w):
        return (v[..., 0] - u[..., 0]) * (w[..., 1] - u[..., 1]) - (v[..., 1] - u[..., 1]) * (w[..., 0] - u[..., 0])
    A, B_, C, D = a[:, None], b[:, None], a[None], b[None]
    e = -1e-18
    m = (side(A, B_, C) * side(A, B_, D) < e) & (side(C, D, A) * side(C, D, B_) < e)
    i, j = np.nonzero(np.triu(m, 1))
    return i, j


def untangle(q):
    n = len(q)
    for _ in range(8):
        i, j = crossings(q)
        if not len(i):
            break
        gap = np.minimum(j - i, n - (j - i))
        gap = np.where(gap > n // 4, -1, gap)
        k = int(np.argmax(gap))
        if gap[k] < 0:
            break
        a, b = (int(i[k]), int(j[k])) if j[k] - i[k] <= n / 2 else (int(j[k]), int(i[k]))
        A, A2, E, E2 = q[a].copy(), q[(a + 1) % n].copy(), q[b].copy(), q[(b + 1) % n].copy()
        r, s = A2 - A, E2 - E
        t = ((E - A)[0] * s[1] - (E - A)[1] * s[0]) / (r[0] * s[1] - r[1] * s[0])
        x = A + r * t
        m = (b - a) % n
        for c in range(1, m + 1):
            f = c / (m + 1)
            q[(a + c) % n] = A + (x - A) * 2 * f if f <= .5 else x + (E2 - x) * (2 * f - 1)
    return q


def offset(p, d):
    p = ccw(p)
    if abs(d) < 1e-9:
        return p.copy()
    n, m = vertex_normals(p)
    q = p + n * (m * d)[:, None]
    dist = distance_to_polyline(q, p)
    ok = dist > abs(d) * 0.985 - 1e-9
    inside = points_in_polygon(q, p)
    ok &= inside if d < 0 else ~inside
    if ok.sum() < 3:
        raise GeometryError("Смещение контура больше самой формы: уменьшите толщину или фаску")
    if not ok.all():
        idx = np.nonzero(ok)[0]
        k = len(p)
        for r in range(len(idx)):
            a, e = idx[r], idx[(r + 1) % len(idx)]
            cnt = (e - a) % k or k
            if cnt < 2:
                continue
            A, E = q[a].copy(), q[e].copy()
            d1 = unit(A - q[idx[r - 1]]) if (a - idx[r - 1]) % k <= 2 else unit(p[a] - p[a - 1])
            f = idx[(r + 2) % len(idx)]
            d2 = unit(E - q[f]) if (f - e) % k <= 2 else unit(p[e] - p[(e + 1) % k])
            den = d1[0] * d2[1] - d1[1] * d2[0]
            ch = E - A
            mid = None
            if abs(den) > 1e-3:
                t1 = (ch[0] * d2[1] - ch[1] * d2[0]) / den
                t2 = (ch[0] * d1[1] - ch[1] * d1[0]) / den
                lim = 3 * np.linalg.norm(ch) + abs(d)
                if -1e-9 <= t1 <= lim and -1e-9 <= t2 <= lim:
                    mid = A + d1 * t1
            for j in range(1, cnt):
                x = j / cnt
                q[(a + j) % k] = A + ch * x if mid is None else (A + (mid - A) * 2 * x if x <= .5 else mid + (E - mid) * (2 * x - 1))
    if m.max() > 1.02 or not ok.all():
        q = untangle(q)
    if d < 0 and area(q) <= 0:
        raise GeometryError("Смещение контура больше самой формы: уменьшите толщину или фаску")
    return q


def fillet(p, r, seg=4):
    p = np.asarray(p, float)
    seg = max(1, int(seg))
    prev, nxt = np.roll(p, 1, 0), np.roll(p, -1, 0)
    r = np.broadcast_to(np.asarray(r, float), (len(p),))
    out = []
    for i in range(len(p)):
        a, b = prev[i] - p[i], nxt[i] - p[i]
        la, lb = np.linalg.norm(a), np.linalg.norm(b)
        a, b = a / max(la, 1e-12), b / max(lb, 1e-12)
        half = 0.5 * math.acos(float(np.clip(a @ b, -1, 1)))
        th = math.tan(half) if half < 1.5707 else 1e9
        cut = min(max(r[i], 1e-6) / max(th, 1e-9), 0.49 * la, 0.49 * lb)
        s, e = p[i] + a * cut, p[i] + b * cut
        t = np.linspace(0, 1, seg + 1)[:, None]
        w = math.sin(half)
        num = (1 - t) ** 2 * s + 2 * w * t * (1 - t) * p[i] + t * t * e
        out.append(num / ((1 - t) ** 2 + 2 * w * t * (1 - t) + t * t))
    return np.vstack(out)


def resample_corners(p, n, corner_deg=20.0):
    p = dedupe(p, closed=True)
    e = unit(np.roll(p, -1, 0) - p)
    turn = np.degrees(np.arccos(np.clip(np.sum(e * np.roll(e, 1, 0), 1), -1, 1)))
    corners = np.nonzero(turn > corner_deg)[0]
    if len(corners) == 0 or len(corners) > n // 2:
        return resample(p, n, closed=True)
    k = len(p)
    runs = []
    for i, c in enumerate(corners):
        nx = corners[(i + 1) % len(corners)]
        if len(corners) == 1:
            nx = c
        cnt = (nx - c) % k or k
        runs.append(p[(c + np.arange(cnt + 1)) % k])
    ln = np.array([arc_lengths(r)[-1] for r in runs])
    cnt = np.maximum(1, np.floor(ln / ln.sum() * n).astype(int))
    while cnt.sum() > n:
        cnt[np.argmax(cnt)] -= 1
    while cnt.sum() < n:
        cnt[np.argmax(ln / cnt)] += 1
    return np.vstack([resample(r, c + 1)[:-1] for r, c in zip(runs, cnt)])


def one_size(p, w="w", l="l", shape="shape"):
    return {**p, l: p[w]} if p[shape] == "CIRCLE" else p


def not_circle(get):
    return get("shape") != "CIRCLE"


def rect_c(cx, cy, w, h):
    return np.array([[cx + w / 2, cy - h / 2], [cx + w / 2, cy + h / 2], [cx - w / 2, cy + h / 2], [cx - w / 2, cy - h / 2]])


def smooth_closed(p, width):
    p = np.asarray(p, float)
    s = arc_lengths(p, True)
    n = len(p)
    q = resample(p, n, True)
    k = min(n // 6, max(1, int(round(width / (s[-1] / n)))))
    w = np.hanning(2 * k + 3)[1:-1]
    w /= w.sum()
    e = np.concatenate([q[-k:], q, q[:k]])
    return np.stack([np.convolve(e[:, c], w, mode="valid") for c in range(q.shape[1])], 1)


def polar_start(p):
    p = ccw(p)
    c = p.mean(0)
    a = np.arctan2(p[:, 1] - c[1], p[:, 0] - c[0])
    return np.roll(p, -int(np.argmin(np.abs(a))), axis=0)


def _arc(cx, cy, r, a0, a1, n):
    a = np.linspace(a0, a1, n)
    return np.stack([cx + r * np.cos(a), cy + r * np.sin(a)], 1)


SHAPES = [
    ("CIRCLE", "Круг"), ("OVAL", "Овал"), ("SQUARE", "Квадрат"), ("RECT", "Прямоугольник"),
    ("CUSHION", "Кушон"), ("OCTAGON", "Восьмиугольник"), ("HEXAGON", "Шестиугольник"),
    ("TRIANGLE", "Треугольник"), ("MARQUISE", "Маркиз"), ("PEAR", "Капля"), ("HEART", "Сердце"),
    ("SHIELD", "Щит"), ("STAR", "Звезда"), ("CROSS", "Крест"), ("CRESCENT", "Полумесяц"),
    ("FLOWER", "Цветок"), ("DROP", "Лист"),
]


def outline(kind, w, l=None, n=64, points=5):
    l = w if l is None else l
    if w <= 0 or l <= 0:
        raise GeometryError("Размер формы должен быть больше нуля")
    a = np.linspace(0, TAU, n, endpoint=False)
    c, s = np.cos(a), np.sin(a)
    if kind == "CIRCLE":
        l = w
    if kind in ("CIRCLE", "OVAL"):
        return np.stack([c * w / 2, s * l / 2], 1)
    if kind == "CUSHION":
        e = 2 / 3.6
        big = np.stack([np.sign(c) * np.abs(c) ** e, np.sign(s) * np.abs(s) ** e], 1)
        return polar_start(resample(big * [w / 2, l / 2], n, True))
    hx, hy = w / 2, l / 2
    if kind in ("SQUARE", "RECT"):
        p = np.array([[hx, -hy], [hx, hy], [-hx, hy], [-hx, -hy]])
    elif kind in ("OCTAGON", "EMERALD"):
        k = min(w, l) * (0.2929 if kind == "OCTAGON" else 0.16)
        p = np.array([[hx, -hy + k], [hx, hy - k], [hx - k, hy], [-hx + k, hy],
                      [-hx, hy - k], [-hx, -hy + k], [-hx + k, -hy], [hx - k, -hy]])
    elif kind == "HEXAGON":
        b = np.radians(np.arange(6) * 60)
        p = np.stack([np.cos(b) * hx, np.sin(b) * hy / math.sin(math.pi / 3)], 1)
    elif kind in ("TRIANGLE", "TRILLION"):
        b = np.radians([90, 210, 330])
        v = np.stack([np.cos(b), np.sin(b)], 1)
        if kind == "TRILLION":
            parts = []
            for i in range(3):
                p0, p1 = v[i], v[(i + 1) % 3]
                mid = (p0 + p1) / 2
                t = np.linspace(0, 1, 13)[:-1, None]
                parts.append(p0 + (p1 - p0) * t + unit(mid) * 0.2 * 4 * t * (1 - t))
            v = np.vstack(parts)
        lo, hi = v.min(0), v.max(0)
        p = (v - (lo + hi) / 2) / (hi - lo) * [w, l]
    elif kind in ("MARQUISE", "DROP"):
        r = (w * w / 4 + hy * hy) / w
        if hy <= hx:
            raise GeometryError("Для формы «маркиз» длина должна быть больше ширины")
        b = math.asin(min(1.0, hy / r))
        right = _arc(hx - r, 0, r, -b, b, 33)
        left = -right
        p = np.vstack([right[:-1], left[:-1]])
    elif kind == "PEAR":
        if l <= w * 1.02:
            raise GeometryError("Для формы «капля» длина должна быть больше ширины")
        cy = -hy + hx
        h = hy - cy
        r = (w * w / 4 + h * h) / w
        b = math.atan2(h, r - hx)
        right = _arc(hx - r, cy, r, 0, b, 25)
        left = right[::-1] * [-1, 1]
        bottom = _arc(0, cy, hx, math.pi, TAU, 33)
        p = np.vstack([right[:-1], left[:-1], bottom[:-1]])
    elif kind == "HEART":
        t = np.linspace(0, TAU, 241)[:-1]
        x = 16 * np.sin(t) ** 3
        y = 13 * np.cos(t) - 5 * np.cos(2 * t) - 2 * np.cos(3 * t) - np.cos(4 * t)
        v = np.stack([x, y], 1)
        lo, hi = v.min(0), v.max(0)
        p = (v - (lo + hi) / 2) / (hi - lo) * [w, l]
        p = smooth_closed(resample(ccw(p), 480, True), min(w, l) * .05)
        lo, hi = p.min(0), p.max(0)
        p = (p - (lo + hi) / 2) / (hi - lo) * [w, l]
    elif kind == "SHIELD":
        top = np.array([[-hx, hy], [-hx, hy * 0.05]])
        t = np.linspace(0, 1, 14)[1:, None]
        lft = (1 - t) ** 2 * np.array([-hx, hy * 0.05]) + 2 * t * (1 - t) * np.array([-hx, -hy * 0.65]) \
            + t * t * np.array([0, -hy])
        rgt = lft[::-1][1:] * [-1, 1]
        p = np.vstack([top, lft, rgt, [[hx, hy * 0.05], [hx, hy]]])
    elif kind == "STAR":
        k = max(3, int(points))
        b = np.pi / 2 + np.arange(2 * k) * math.pi / k
        rr = np.where(np.arange(2 * k) % 2 == 0, 1.0, 0.45)
        p = np.stack([np.cos(b) * rr * hx, np.sin(b) * rr * hy], 1)
    elif kind == "CROSS":
        k = min(w, l) * 0.16
        yb = hy * 0.32
        p = np.array([[k, -hy], [k, yb - k], [hx, yb - k], [hx, yb + k], [k, yb + k], [k, hy], [-k, hy],
                      [-k, yb + k], [-hx, yb + k], [-hx, yb - k], [-k, yb - k], [-k, -hy]])
    elif kind == "CRESCENT":
        outer = _arc(0, 0, 1, math.radians(50), math.radians(310), 49)
        r2 = 0.80
        cx = math.cos(math.radians(50)) + math.sqrt(max(0.0, r2 ** 2 - math.sin(math.radians(50)) ** 2)) * 0.12
        b = math.atan2(math.sin(math.radians(50)), math.cos(math.radians(50)) - cx)
        r2 = math.hypot(math.sin(math.radians(50)), math.cos(math.radians(50)) - cx)
        inner = _arc(cx, 0, r2, TAU - b, b, 41)[1:-1]
        v = np.vstack([outer, inner])
        lo, hi = v.min(0), v.max(0)
        p = (v - (lo + hi) / 2) / (hi - lo) * [w, l]
    elif kind == "FLOWER":
        k = max(3, int(points))
        r = 1 + 0.22 * np.cos(k * (a - math.pi / 2))
        v = np.stack([c * r, s * r], 1) / 1.22
        p = v * [hx, hy]
        return polar_start(resample(p, n, True))
    else:
        raise GeometryError(f"Неизвестная форма: {kind}")
    return polar_start(resample_corners(ccw(p), n))


def _cross(o, a, b):
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _in_tri(p, a, b, c):
    return _cross(a, b, p) >= -1e-13 and _cross(b, c, p) >= -1e-13 and _cross(c, a, p) >= -1e-13


def _bridge(pts, loop, hole):
    m = max(hole, key=lambda i: (pts[i][0], -pts[i][1]))
    mx, my = pts[m]
    best, bi = None, None
    n = len(loop)
    for k in range(n):
        a, b = pts[loop[k]], pts[loop[(k + 1) % n]]
        if (a[1] > my) == (b[1] > my) and not (a[1] == my and b[1] == my):
            if a[1] != my:
                continue
        if a[1] == b[1]:
            x, cand = (min(a[0], b[0]), k if a[0] < b[0] else (k + 1) % n)
            if a[1] != my:
                continue
        else:
            t = (my - a[1]) / (b[1] - a[1])
            if t < 0 or t > 1:
                continue
            x = a[0] + t * (b[0] - a[0])
            cand = k if a[0] > b[0] else (k + 1) % n
        if x >= mx - 1e-12 and (best is None or x < best):
            best, bi = x, cand
    if bi is None:
        raise GeometryError("Отверстие выходит за внешний контур")
    p = pts[loop[bi]]
    ip = (best, my)
    tri = (ip, (mx, my), p) if _cross(ip, (mx, my), p) > 0 else ((mx, my), ip, p)
    cand, ang = bi, None
    for k in range(n):
        q = pts[loop[k]]
        if q[0] < mx or loop[k] == loop[bi]:
            continue
        prv, nx = pts[loop[k - 1]], pts[loop[(k + 1) % n]]
        if _cross(prv, q, nx) < 0 and _in_tri(q, *tri):
            a = abs(math.atan2(q[1] - my, q[0] - mx))
            if ang is None or a < ang:
                ang, cand = a, k
    same = [k for k in range(n) if pts[loop[k]] == pts[loop[cand]]]
    for k in same:
        q, prv, nx = pts[loop[k]], pts[loop[k - 1]], pts[loop[(k + 1) % n]]
        h = (mx, my)
        convex = _cross(prv, q, nx) > 0
        i1, i2 = _cross(q, nx, h) > 0, _cross(prv, q, h) > 0
        if (i1 and i2) if convex else (i1 or i2):
            cand = k
            break
    j = hole.index(m)
    return loop[:cand + 1] + hole[j:] + hole[:j + 1] + loop[cand:]


def triangulate(outer, holes=()):
    outer = np.asarray(outer, float)
    holes = [np.asarray(h, float) for h in holes]
    allp = np.vstack([outer] + holes)
    want = abs(area(outer)) - sum(abs(area(h)) for h in holes)
    c = allp.mean(0)
    size = max(float(np.ptp(allp, axis=0).max()), 1e-12)
    err, spare = None, None
    for ang, best in ((.7391, False), (.2113, False), (.7391, True), (1.9137, True), (1.2377, False), (2.6171, True)):
        r = np.array([[math.cos(ang), math.sin(ang)], [-math.sin(ang), math.cos(ang)]]) / size
        try:
            t = _clip_ears((outer - c) @ r, [(h - c) @ r for h in holes], best)
        except GeometryError as e:
            err = e
            continue
        p = allp[t]
        a = ((p[:, 1, 0] - p[:, 0, 0]) * (p[:, 2, 1] - p[:, 0, 1]) - (p[:, 1, 1] - p[:, 0, 1]) * (p[:, 2, 0] - p[:, 0, 0])) / 2
        miss = abs(np.abs(a).sum() - want) / size ** 2
        if len(t) == len(allp) - 2 + 2 * len(holes):
            if miss <= 1e-7:
                return t
            if miss < 1e-4 and (spare is None or miss < spare[0]):
                spare = (miss, t)
    if spare is not None:
        return spare[1]
    raise err or GeometryError("Контур пересекает сам себя")


def _clip_ears(outer, holes, best=False):
    allp = [tuple(q) for q in outer]
    loop = list(range(len(outer)))
    if area2(outer) < 0:
        loop.reverse()
    hs, base = [], len(outer)
    for h in holes:
        h = np.asarray(h, float)
        ids = list(range(base, base + len(h)))
        if area2(h) > 0:
            ids.reverse()
        allp += [tuple(q) for q in h]
        hs.append(ids)
        base += len(h)
    hs.sort(key=lambda ids: -max(allp[i][0] for i in ids))
    for ids in hs:
        loop = _bridge(allp, loop, ids)

    tris = []
    n = len(loop)
    nxt = {k: (k + 1) % n for k in range(n)}
    prv = {k: (k - 1) % n for k in range(n)}
    P = np.array([allp[i] for i in loop])
    alive = np.ones(n, bool)

    def ear(k, strict):
        a, b, c = P[prv[k]], P[k], P[nxt[k]]
        cr = _cross(a, b, c)
        if cr <= (1e-13 if strict else -1e-7):
            return False
        q = P[alive]
        d1 = (b[0] - a[0]) * (q[:, 1] - a[1]) - (b[1] - a[1]) * (q[:, 0] - a[0])
        d2 = (c[0] - b[0]) * (q[:, 1] - b[1]) - (c[1] - b[1]) * (q[:, 0] - b[0])
        d3 = (a[0] - c[0]) * (q[:, 1] - c[1]) - (a[1] - c[1]) * (q[:, 0] - c[0])
        e = -1e-13 if strict else 1e-7
        ins = (d1 >= e) & (d2 >= e) & (d3 >= e)
        for v in (a, b, c):
            ins &= (np.abs(q[:, 0] - v[0]) > 1e-12) | (np.abs(q[:, 1] - v[1]) > 1e-12)
        return not ins.any()

    left, k, miss, strict = n, 0, 0, True

    def quality(i):
        a, b, c = P[prv[i]], P[i], P[nxt[i]]
        return _cross(a, b, c) / max(np.sum((a - b) ** 2), np.sum((b - c) ** 2), np.sum((c - a) ** 2), 1e-30)
    while left > 3:
        if best:
            order = sorted(np.nonzero(alive)[0].tolist(), key=quality, reverse=True)
            k = next((i for i in order if ear(i, True)), None)
            if k is None:
                k = next((i for i in order if ear(i, False)), None)
            if k is None:
                raise GeometryError("Контур пересекает сам себя")
            a, c = prv[k], nxt[k]
            tris.append((loop[a], loop[k], loop[c]))
            alive[k] = False
            nxt[a], prv[c] = c, a
            left -= 1
            k = c
            continue
        if ear(k, strict):
            a, c = prv[k], nxt[k]
            tris.append((loop[a], loop[k], loop[c]))
            alive[k] = False
            nxt[a], prv[c] = c, a
            left -= 1
            k, miss, strict = nxt[c] if left % 2 else c, 0, True
        else:
            k = nxt[k]
            miss += 1
            if miss > left:
                if not strict:
                    raise GeometryError("Контур пересекает сам себя")
                strict, miss = False, 0
    tris.append((loop[prv[k]], loop[k], loop[nxt[k]]))
    return np.array(tris, int)
