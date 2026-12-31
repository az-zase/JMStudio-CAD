import math

import numpy as np

TAU = 2.0 * math.pi


class GeometryError(ValueError):
    pass


def unit(v):
    v = np.asarray(v, float)
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.where(n < 1e-12, 1.0, n)


def smoothstep(x, a=0.0, b=1.0):
    t = np.clip((np.asarray(x, float) - a) / (b - a if b != a else 1e-9), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def lerp(a, b, t):
    return a + (b - a) * t


def arc_lengths(pts, closed=False):
    pts = np.asarray(pts, float)
    p = np.vstack([pts, pts[:1]]) if closed else pts
    seg = np.linalg.norm(np.diff(p, axis=0), axis=1)
    return np.concatenate([[0.0], np.cumsum(seg)])


def path_length(pts, closed=False):
    return float(arc_lengths(pts, closed)[-1])


def dedupe(pts, closed=False, eps=1e-7):
    pts = np.asarray(pts, float)
    keep = np.ones(len(pts), bool)
    keep[1:] = np.linalg.norm(np.diff(pts, axis=0), axis=1) > eps
    pts = pts[keep]
    if closed and len(pts) > 2 and np.linalg.norm(pts[0] - pts[-1]) <= eps:
        pts = pts[:-1]
    return pts


def resample(pts, n, closed=False):
    pts = np.asarray(pts, float)
    s = arc_lengths(pts, closed)
    p = np.vstack([pts, pts[:1]]) if closed else pts
    if s[-1] < 1e-12:
        raise GeometryError("Кривая имеет нулевую длину")
    t = np.linspace(0.0, s[-1], n, endpoint=not closed)
    return np.stack([np.interp(t, s, p[:, k]) for k in range(p.shape[1])], axis=1)


def sample_at(pts, s_query, closed=False):
    pts = np.asarray(pts, float)
    s = arc_lengths(pts, closed)
    p = np.vstack([pts, pts[:1]]) if closed else pts
    q = np.asarray(s_query, float)
    q = np.mod(q, s[-1]) if closed else np.clip(q, 0.0, s[-1])
    return np.stack([np.interp(q, s, p[:, k]) for k in range(p.shape[1])], axis=-1)


def catmull(pts, per_seg=8, closed=False):
    p = np.asarray(pts, float)
    n = len(p)
    if n < 3:
        return resample(p, max(2, per_seg), closed) if n == 2 else p
    ext = np.vstack([p[-1:], p, p[:2]]) if closed else np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    out = []
    for i in range(n if closed else n - 1):
        p0, p1, p2, p3 = ext[i:i + 4]
        t0 = 0.0
        t1 = t0 + max(np.linalg.norm(p1 - p0), 1e-9) ** 0.5
        t2 = t1 + max(np.linalg.norm(p2 - p1), 1e-9) ** 0.5
        t3 = t2 + max(np.linalg.norm(p3 - p2), 1e-9) ** 0.5
        t = np.linspace(t1, t2, per_seg, endpoint=False)[:, None]
        a1 = (t1 - t) / (t1 - t0) * p0 + (t - t0) / (t1 - t0) * p1
        a2 = (t2 - t) / (t2 - t1) * p1 + (t - t1) / (t2 - t1) * p2
        a3 = (t3 - t) / (t3 - t2) * p2 + (t - t2) / (t3 - t2) * p3
        b1 = (t2 - t) / (t2 - t0) * a1 + (t - t0) / (t2 - t0) * a2
        b2 = (t3 - t) / (t3 - t1) * a2 + (t - t1) / (t3 - t1) * a3
        out.append((t2 - t) / (t2 - t1) * b1 + (t - t1) / (t2 - t1) * b2)
    if not closed:
        out.append(p[-1:])
    return np.vstack(out)


def bezier(p0, p1, p2, p3, n=16):
    t = np.linspace(0.0, 1.0, n)[:, None]
    p0, p1, p2, p3 = (np.asarray(q, float) for q in (p0, p1, p2, p3))
    return (1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t * t * p2 + t ** 3 * p3


def tangents(pts, closed=False):
    pts = np.asarray(pts, float)
    if closed:
        d = np.roll(pts, -1, 0) - np.roll(pts, 1, 0)
    else:
        d = np.empty_like(pts)
        d[1:-1] = pts[2:] - pts[:-2]
        d[0] = pts[1] - pts[0]
        d[-1] = pts[-1] - pts[-2]
    return unit(d)


def _any_perp(t):
    a = np.array([0.0, 0.0, 1.0]) if abs(t[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    return unit(a - np.dot(a, t) * t)


def frames(pts, closed=False, up=None):
    pts = np.asarray(pts, float)
    t = tangents(pts, closed)
    n = len(pts)
    if up is not None:
        u = np.broadcast_to(np.asarray(up, float), pts.shape)
        nn = u - np.sum(u * t, axis=1, keepdims=True) * t
        bad = np.linalg.norm(nn, axis=1) < 1e-6
        nn = unit(nn)
        for i in np.nonzero(bad)[0]:
            nn[i] = _any_perp(t[i])
        return t, nn, np.cross(t, nn)
    r = np.empty_like(pts)
    r[0] = _any_perp(t[0])

    def step(x0, x1, t0, t1, r0):
        v1 = x1 - x0
        c1 = v1 @ v1
        if c1 < 1e-18:
            return r0
        rl = r0 - (2.0 / c1) * (v1 @ r0) * v1
        tl = t0 - (2.0 / c1) * (v1 @ t0) * v1
        v2 = t1 - tl
        c2 = v2 @ v2
        return rl if c2 < 1e-18 else rl - (2.0 / c2) * (v2 @ rl) * v2

    for i in range(n - 1):
        r[i + 1] = step(pts[i], pts[i + 1], t[i], t[i + 1], r[i])
    r = unit(r - np.sum(r * t, axis=1, keepdims=True) * t)
    if closed:
        last = step(pts[-1], pts[0], t[-1], t[0], r[-1])
        ang = math.atan2(np.cross(last, r[0]) @ t[0], last @ r[0])
        a = ang * np.arange(n) / n
        b = np.cross(t, r)
        r = r * np.cos(a)[:, None] + b * np.sin(a)[:, None]
    return t, r, np.cross(t, r)


def rot(axis, angle):
    x, y, z = unit(axis)
    c, s = math.cos(angle), math.sin(angle)
    k = 1 - c
    m = np.eye(4)
    m[:3, :3] = [[c + x * x * k, x * y * k - z * s, x * z * k + y * s],
                 [y * x * k + z * s, c + y * y * k, y * z * k - x * s],
                 [z * x * k - y * s, z * y * k + x * s, c + z * z * k]]
    return m


def trans(x, y=None, z=None):
    m = np.eye(4)
    m[:3, 3] = x if y is None else (x, y, z)
    return m


def scale_m(x, y=None, z=None):
    return np.diag([x, x if y is None else y, x if z is None else z, 1.0])


def basis(origin, z, x=None):
    z = unit(z)
    x = _any_perp(z) if x is None else np.asarray(x, float)
    x = x - (x @ z) * z
    x = _any_perp(z) if np.linalg.norm(x) < 1e-9 else unit(x)
    m = np.eye(4)
    m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = x, np.cross(z, x), z, origin
    return m


def apply_m(m, pts):
    pts = np.asarray(pts, float)
    return pts @ m[:3, :3].T + m[:3, 3]


def segments_distance(p1, q1, p2, q2):
    d1, d2, r = q1 - p1, q2 - p2, p1 - p2
    a = np.sum(d1 * d1, -1)
    e = np.sum(d2 * d2, -1)
    f = np.sum(d2 * r, -1)
    c = np.sum(d1 * r, -1)
    b = np.sum(d1 * d2, -1)
    den = a * e - b * b
    s = np.where(den > 1e-14, np.clip((b * f - c * e) / np.where(den > 1e-14, den, 1), 0, 1), 0.0)
    e_ = np.where(e > 1e-14, e, 1.0)
    a_ = np.where(a > 1e-14, a, 1.0)
    t = np.clip((b * s + f) / e_, 0, 1)
    s = np.clip((b * t - c) / a_, 0, 1)
    return np.linalg.norm(p1 + s[..., None] * d1 - p2 - t[..., None] * d2, axis=-1)


def polyline_distance(a, b, a_closed=False, b_closed=False):
    a, b = np.asarray(a, float), np.asarray(b, float)
    a1 = np.vstack([a, a[:1]]) if a_closed else a
    b1 = np.vstack([b, b[:1]]) if b_closed else b
    d = segments_distance(a1[:-1, None], a1[1:, None], b1[None, :-1], b1[None, 1:])
    return float(d.min())
