import math

import numpy as np

from . import polygon as pg
from .math_utils import TAU, GeometryError, apply_m, frames, unit


class MeshData:
    __slots__ = ("verts", "polys")

    def __init__(self, verts, polys):
        self.verts = np.asarray(verts, float).reshape(-1, 3)
        if isinstance(polys, np.ndarray):
            polys = [polys]
        self.polys = [np.asarray(p, int) for p in polys if len(p)]

    @staticmethod
    def empty():
        return MeshData(np.zeros((0, 3)), [])

    @staticmethod
    def merge(items):
        vs, by, base = [], {}, 0
        for m in items:
            vs.append(m.verts)
            for p in m.polys:
                by.setdefault(p.shape[1], []).append(p + base)
            base += len(m.verts)
        if not vs:
            return MeshData.empty()
        return MeshData(np.vstack(vs), [np.vstack(v) for v in by.values()])

    def copy(self):
        return MeshData(self.verts.copy(), [p.copy() for p in self.polys])

    def transformed(self, m):
        out = MeshData(apply_m(m, self.verts), [p.copy() for p in self.polys])
        return out.flipped() if np.linalg.det(m[:3, :3]) < 0 else out

    def flipped(self):
        return MeshData(self.verts, [p[:, ::-1].copy() for p in self.polys])

    def tris(self):
        out = []
        for p in self.polys:
            k = p.shape[1]
            if k == 3:
                out.append(p)
            elif k == 4:
                v = self.verts
                d1 = np.linalg.norm(v[p[:, 0]] - v[p[:, 2]], axis=1)
                d2 = np.linalg.norm(v[p[:, 1]] - v[p[:, 3]], axis=1)
                a = d1 <= d2
                out += [p[a][:, [0, 1, 2]], p[a][:, [0, 2, 3]], p[~a][:, [0, 1, 3]], p[~a][:, [1, 2, 3]]]
            else:
                for i in range(1, k - 1):
                    out.append(p[:, [0, i, i + 1]])
        return np.vstack(out) if out else np.zeros((0, 3), int)

    def face_list(self):
        return [tuple(f) for p in self.polys for f in p.tolist()]

    def face_count(self):
        return sum(len(p) for p in self.polys)

    def volume(self):
        t = self.verts[self.tris()]
        return float(np.sum(np.cross(t[:, 0], t[:, 1]) * t[:, 2]) / 6.0) if len(t) else 0.0

    def oriented(self):
        return self.flipped() if self.volume() < 0 else self

    def bounds(self):
        return self.verts.min(0), self.verts.max(0)


def _cap(ring, base, flip):
    c = ring.mean(0)
    q = ring - c
    nrm = np.sum(np.cross(q, np.roll(q, -1, 0)), 0)
    ln = np.linalg.norm(nrm)
    idx = np.arange(len(ring)) + base
    if ln < 1e-14:
        f = idx[None]
        return f[:, ::-1] if flip else f
    z = nrm / ln
    x = unit(q[np.argmax(np.linalg.norm(q, axis=1))])
    x = unit(x - (x @ z) * z)
    p2 = np.stack([q @ x, q @ np.cross(z, x)], 1)
    f = idx[None] if pg.is_convex(p2, 1e-9) and len(ring) <= 96 else pg.triangulate(p2) + base
    return f[:, ::-1] if flip else f


def loft(rings, closed=False, caps=True):
    r = np.asarray(rings, float)
    m, k, _ = r.shape
    i = np.arange(m if closed else m - 1)[:, None]
    j = np.arange(k)[None]
    a = i * k + j
    b = i * k + (j + 1) % k
    c = ((i + 1) % m) * k + (j + 1) % k
    d = ((i + 1) % m) * k + j
    polys = [np.stack([a, b, c, d], -1).reshape(-1, 4)]
    if not closed and caps:
        polys += [_cap(r[0], 0, True), _cap(r[-1], (m - 1) * k, False)]
    by = {}
    for p in polys:
        by.setdefault(p.shape[1], []).append(p)
    return MeshData(r.reshape(-1, 3), [np.vstack(v) for v in by.values()]).oriented()


def sweep(path, profile, closed=False, scale=None, twist=None, up=None, cap="FLAT", cap_seg=4):
    path = np.asarray(path, float)
    if path.shape[1] == 2:
        path = np.column_stack([path, np.zeros(len(path))])
    if len(path) < 2:
        raise GeometryError("Путь состоит из одной точки")
    prof = np.asarray(profile, float)
    t, n, b = frames(path, closed, up)
    m = len(path)
    s = np.ones((m, 2)) if scale is None else np.asarray(scale, float)
    if s.ndim == 1:
        s = np.stack([s, s], 1)
    if twist is not None:
        tw = np.asarray(twist, float)[:, None]
        n, b = n * np.cos(tw) + b * np.sin(tw), b * np.cos(tw) - n * np.sin(tw)
    if cap == "ROUND" and not closed:
        rad = float(np.abs(prof).max())
        ph = np.linspace(0, math.pi / 2, cap_seg + 1)[1:]
        fall = np.maximum(np.cos(ph), 0.12)

        def ext(i, sign):
            pp = path[i] + sign * t[i] * (rad * s[i].min() * np.sin(ph))[:, None]
            return pp, np.repeat(n[i][None], len(ph), 0), np.repeat(b[i][None], len(ph), 0), s[i] * fall[:, None]

        p0, n0, b0, s0 = ext(0, -1.0)
        p1, n1, b1, s1 = ext(-1, 1.0)
        path = np.vstack([p0[::-1], path, p1])
        n, b = np.vstack([n0, n, n1]), np.vstack([b0, b, b1])
        s = np.vstack([s0[::-1], s, s1])
    pr = prof[None] * s[:, None, :]
    return loft(path[:, None] + pr[..., :1] * n[:, None] + pr[..., 1:] * b[:, None], closed)


def circle2(r, n=12, ry=None):
    a = np.linspace(0, TAU, n, endpoint=False) + math.pi / n
    return np.stack([np.cos(a) * r, np.sin(a) * (r if ry is None else ry)], 1)


def rect2(w, h, r=0.0, seg=2):
    p = np.array([[w / 2, -h / 2], [w / 2, h / 2], [-w / 2, h / 2], [-w / 2, -h / 2]])
    return pg.fillet(p, r, seg) if r > 0 else p


def wire(path, d, closed=False, seg=10, scale=None, cap="ROUND", up=None):
    return sweep(path, circle2(d / 2, seg), closed, scale=scale, cap=cap, up=up)


def lathe(profile, seg=32, axis_cap=True):
    p = np.asarray(profile, float)
    a = np.linspace(0, TAU, seg, endpoint=False)
    r = np.maximum(p[:, 0], 1e-4)
    rings = np.stack([r[:, None] * np.cos(a), r[:, None] * np.sin(a), np.repeat(p[:, 1:2], seg, 1)], -1)
    return loft(rings, caps=axis_cap)


def lathe_closed(section, seg=32):
    p = np.asarray(section, float)
    if p[:, 0].min() <= 0:
        raise GeometryError("Сечение тела вращения пересекает ось")
    a = np.linspace(0, TAU, seg, endpoint=False)
    rings = np.stack([p[None, :, 0] * np.cos(a)[:, None], p[None, :, 0] * np.sin(a)[:, None],
                      np.repeat(p[None, :, 1], seg, 0)], -1)
    return loft(rings, closed=True)


def cylinder(p0, p1, r0, r1=None, seg=16, bevel=0.0):
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    r1 = r0 if r1 is None else r1
    ln = np.linalg.norm(p1 - p0)
    if ln < 1e-9:
        raise GeometryError("Нулевая длина цилиндра")
    b = min(bevel, ln * 0.45, r0 * 0.9, r1 * 0.9)
    pr = [(r0, 0), (r1, ln)] if b <= 0 else [(r0 - b, 0), (r0, b), (r1, ln - b), (r1 - b, ln)]
    from .math_utils import basis
    return lathe(pr, seg).transformed(basis(p0, p1 - p0))


def sphere(c, r, seg=16, squash=1.0):
    n = max(4, seg // 2)
    a = np.linspace(0, math.pi, n + 1)
    pr = np.stack([np.sin(a) * r, -np.cos(a) * r * squash], 1)
    m = lathe(pr, seg)
    m.verts += np.asarray(c, float)
    return m


def torus(R, r, seg=48, rseg=12, ry=None):
    a = np.linspace(0, TAU, rseg, endpoint=False)
    return lathe_closed(np.stack([R + r * np.cos(a), (r if ry is None else ry) * np.sin(a)], 1), seg)


def box(c, size, bevel=0.0):
    sx, sy, sz = size
    return translate(extrude(rect2(sx, sy), -sz / 2, sz / 2, bevel=bevel), c)


def translate(m, d):
    return MeshData(m.verts + np.asarray(d, float), m.polys)


def extrude(outer, z0, z1, holes=(), bevel=0.0, bevel_seg=1, top_scale=None):
    if z1 <= z0:
        raise GeometryError("Высота вытягивания должна быть больше нуля")
    outer = pg.ccw(outer)
    holes = [pg.ccw(h) for h in holes]
    b = min(max(bevel, 0.0), (z1 - z0) * 0.49)
    st = [(0.0, z0), (0.0, z1)]
    if b > 1e-6:
        k = max(1, int(bevel_seg))
        ph = np.linspace(0, math.pi / 2, k + 1)
        lo = [(b * (1 - math.sin(x)), z0 + b * (1 - math.cos(x))) for x in ph]
        st = lo + [(o, z0 + z1 - z) for o, z in lo[::-1]]
    if not holes:
        rings = [np.column_stack([pg.offset(outer, -o), np.full(len(outer), z)]) for o, z in st]
        return loft(rings)
    verts, quads, base, first, last = [], [], 0, [], []
    for li, loop in enumerate([outer] + holes):
        k = len(loop)
        sg = -1.0 if li == 0 else 1.0
        rings = [np.column_stack([pg.offset(loop, sg * o), np.full(k, z)]) for o, z in st]
        m = len(rings)
        i, j = np.arange(m - 1)[:, None], np.arange(k)[None]
        q = np.stack([i * k + j, i * k + (j + 1) % k, (i + 1) * k + (j + 1) % k, (i + 1) * k + j], -1).reshape(-1, 4)
        quads.append((q if li == 0 else q[:, ::-1]) + base)
        verts.append(np.vstack(rings))
        first.append((rings[0][:, :2], base))
        last.append((rings[-1][:, :2], base + (m - 1) * k))
        base += m * k
    tris = []
    for loops, flip in ((first, True), (last, False)):
        t = pg.triangulate(loops[0][0], [q for q, _ in loops[1:]])
        remap = np.concatenate([np.arange(len(q)) + bs for q, bs in loops])
        f = remap[t]
        tris.append(f[:, ::-1] if flip else f)
    return MeshData(np.vstack(verts), [np.vstack(quads), np.vstack(tris)]).oriented()


def grid_normals(g, closed_u=False):
    du = np.gradient(g, axis=0) if not closed_u else np.roll(g, -1, 0) - np.roll(g, 1, 0)
    return unit(np.cross(du, np.gradient(g, axis=1)))


def sheet(grid, thickness):
    g = np.asarray(grid, float)
    nu, nv, _ = g.shape
    t = np.broadcast_to(np.asarray(thickness, float), (nu, nv))[..., None] / 2
    n = grid_normals(g)
    return heightfield(g + n * t, g - n * t)


def heightfield(top, bottom):
    nu, nv, _ = top.shape
    i, j = np.arange(nu - 1)[:, None], np.arange(nv - 1)[None]
    q = np.stack([i * nv + j, (i + 1) * nv + j, (i + 1) * nv + j + 1, i * nv + j + 1], -1).reshape(-1, 4)
    off = nu * nv
    edge = np.concatenate([np.arange(nv), nv * np.arange(1, nu) + nv - 1,
                           (nu - 1) * nv + np.arange(nv - 2, -1, -1), nv * np.arange(nu - 2, 0, -1)])
    e2 = np.roll(edge, -1)
    side = np.stack([edge, e2, e2 + off, edge + off], 1)
    return MeshData(np.vstack([top.reshape(-1, 3), bottom.reshape(-1, 3)]),
                    [np.vstack([q, q[:, ::-1] + off, side])]).oriented()


def ring_map(p, radius):
    p = np.asarray(p, float)
    a = p[..., 0] / radius
    r = radius + p[..., 2]
    return np.stack([r * np.sin(a), p[..., 1], r * np.cos(a)], -1)


def bend_to_ring(mesh, radius):
    return MeshData(ring_map(mesh.verts, radius), mesh.polys)


def tile(mesh, mats):
    mats = np.asarray(mats)
    v = np.einsum("kij,nj->kni", mats[:, :3, :3], mesh.verts) + mats[:, None, :3, 3]
    off = (np.arange(len(mats)) * len(mesh.verts))[:, None, None]
    return MeshData(v.reshape(-1, 3), [(p[None] + off).reshape(-1, p.shape[1]) for p in mesh.polys])
