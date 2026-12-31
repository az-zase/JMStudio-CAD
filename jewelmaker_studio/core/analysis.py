import math

import numpy as np

from .math_utils import basis, unit


def tri_normals(v, t):
    c = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
    a = np.linalg.norm(c, axis=1)
    return c / np.where(a < 1e-18, 1, a)[:, None], a / 2


def volume(v, t):
    p = v[t]
    return float(np.sum(np.cross(p[:, 0], p[:, 1]) * p[:, 2]) / 6) if len(t) else 0.0


def weld(v, t, eps=1e-5):
    if not len(v):
        return v, t, 0
    key = np.round(v / eps).astype(np.int64)
    _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    inv = inv.reshape(-1)
    return v[first], inv[t], len(v) - len(first)


def edge_report(t):
    if not len(t):
        return {"boundary": 0, "nonmanifold": 0, "flipped": 0, "touching": 0, "bad_edges": np.zeros((0, 2), int)}
    e = np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]).astype(np.int64)
    s = np.sort(e, axis=1)
    n = int(t.max()) + 1
    key = s[:, 0] * n + s[:, 1]
    uq, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
    sg = np.where(e[:, 0] < e[:, 1], 1, -1)
    bal = np.zeros(len(uq), int)
    np.add.at(bal, inv.reshape(-1), sg)
    bad = uq[(cnt == 1) | (bal != 0)]
    return {"boundary": int((cnt == 1).sum()), "nonmanifold": int(((cnt > 2) & (bal != 0)).sum()),
            "flipped": int(((cnt == 2) & (bal != 0)).sum()), "touching": int(((cnt > 2) & (bal == 0)).sum()),
            "bad_edges": np.stack([bad // n, bad % n], 1)}


def split_diagonals(v, t, poly):
    if not len(t):
        return v, t
    n = len(t)
    e = np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]).astype(np.int64)
    s = np.sort(e, 1)
    key = s[:, 0] * (int(t.max()) + 1) + s[:, 1]
    _, inv, cnt = np.unique(key, return_inverse=True, return_counts=True)
    many = np.nonzero(cnt[inv.reshape(-1)] > 2)[0]
    if not len(many):
        return v, t
    by = {}
    for i in many.tolist():
        by.setdefault((int(key[i]), int(poly[i % n])), []).append(i)
    mids, cuts = [], {}
    for ids in by.values():
        if len(ids) == 2 and e[ids[0], 0] == e[ids[1], 1] and e[ids[0], 1] == e[ids[1], 0]:
            m = len(v) + len(mids)
            mids.append((v[e[ids[0], 0]] + v[e[ids[0], 1]]) / 2)
            for i in ids:
                cuts.setdefault(i % n, []).append((int(e[i, 0]), int(e[i, 1]), m))
    if not mids:
        return v, t
    keep = np.ones(n, bool)
    out = []
    for f, cs in cuts.items():
        keep[f] = False
        ring = t[f].tolist()
        for a, b, m in cs:
            ring.insert(ring.index(a) + 1 if ring[(ring.index(a) + 1) % len(ring)] == b else ring.index(b), m)
        out += _fan(ring, set(m for *_x, m in cs))
    return np.vstack([v, np.array(mids)]), np.vstack([t[keep], np.array(out, int)])


def _fan(ring, mids):
    if len(ring) == 4:
        i = next(k for k in range(4) if ring[k] in mids)
        a, b, c, d = (ring[(i + k) % 4] for k in range(4))
        return [(a, b, c), (a, c, d)]
    if len(ring) == 5:
        i = next(k for k in range(5) if ring[k] in mids and ring[(k + 2) % 5] in mids)
        a, b, c, d, e = (ring[(i + k) % 5] for k in range(5))
        return [(a, b, c), (a, c, d), (a, d, e)]
    i = next(k for k in range(6) if ring[k] in mids)
    r = [ring[(i + k) % 6] for k in range(6)]
    return [(r[0], r[1], r[2]), (r[2], r[3], r[4]), (r[4], r[5], r[0]), (r[0], r[2], r[4])]


def topology(v, t, eps=1e-5):
    if len(t):
        e = edge_report(t)
        if e["boundary"] == 0 and e["nonmanifold"] == 0:
            return v, t, weld(v, t, eps)[2]
    return weld(v, t, eps)


def components(t, nv):
    if not len(t):
        return np.zeros(0, int), 0
    p = np.arange(nv)
    a = np.concatenate([t[:, 0], t[:, 1]])
    b = np.concatenate([t[:, 1], t[:, 2]])
    while True:
        lo = np.minimum(p[a], p[b])
        q = p.copy()
        np.minimum.at(q, a, lo)
        np.minimum.at(q, b, lo)
        np.minimum.at(q, p[a], lo)
        np.minimum.at(q, p[b], lo)
        q = q[q]
        if np.array_equal(q, p):
            break
        p = q
    uq, lab = np.unique(p[t[:, 0]], return_inverse=True)
    return lab.reshape(-1), len(uq)


def shell_volumes(v, t, lab, n):
    p = v[t]
    out = np.zeros(n)
    np.add.at(out, lab, np.sum(np.cross(p[:, 0], p[:, 1]) * p[:, 2], 1) / 6)
    return out


def _ragged(counts):
    own = np.repeat(np.arange(len(counts)), counts)
    start = np.repeat(np.cumsum(counts) - counts, counts)
    return own, np.arange(len(own)) - start


def candidate_pairs(v, t, max_pairs=6_000_000):
    p = v[t]
    lo, hi = p.min(1), p.max(1)
    size = max(float(np.percentile((hi - lo).max(1), 75)) * 1.5, 1e-6)
    org = lo.min(0)
    c0 = np.floor((lo - org) / size).astype(np.int64)
    c1 = np.floor((hi - org) / size).astype(np.int64)
    span = c1 - c0 + 1
    while span.prod(1).sum() > 4_000_000:
        size *= 2
        c0 = np.floor((lo - org) / size).astype(np.int64)
        c1 = np.floor((hi - org) / size).astype(np.int64)
        span = c1 - c0 + 1
    own, k = _ragged(span.prod(1))
    sx, sy = span[own, 0], span[own, 1]
    cell = c0[own] + np.stack([k % sx, k // sx % sy, k // (sx * sy)], 1)
    dims = c1.max(0) + 1
    key = cell[:, 0] + dims[0] * (cell[:, 1] + dims[1] * cell[:, 2])
    o = np.argsort(key, kind="stable")
    key, own = key[o], own[o]
    nxt = np.searchsorted(key, key, side="right")
    cnt = nxt - np.arange(len(key)) - 1
    out, i, total = [], 0, 0
    cs = np.cumsum(cnt)
    while i < len(cnt):
        base = cs[i - 1] if i else 0
        j = max(i + 1, int(np.searchsorted(cs, base + 2_000_000, side="right")))
        a, d = _ragged(cnt[i:j])
        a = a + i
        x, y = own[a], own[a + d + 1]
        ok = np.all((lo[x] <= hi[y]) & (lo[y] <= hi[x]), 1) & (x != y)
        x, y = np.minimum(x, y)[ok], np.maximum(x, y)[ok]
        if len(x):
            u = np.unique(x * len(t) + y)
            out.append(u)
            total += len(u)
        i = j
        if total > max_pairs:
            break
    if not out:
        return np.zeros((0, 2), int)
    u = np.unique(np.concatenate(out))
    return np.stack([u // len(t), u % len(t)], 1)


def _seg_tri(p, q, tri, eps):
    d = q - p
    e1, e2 = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    h = np.cross(d, e2)
    a = np.sum(e1 * h, 1)
    ln = np.linalg.norm(d, axis=1) * np.linalg.norm(np.cross(e1, e2), axis=1)
    ok = np.abs(a) > 1e-9 * np.maximum(ln, 1e-18)
    f = 1 / np.where(ok, a, 1)
    s = p - tri[:, 0]
    u = f * np.sum(s * h, 1)
    c = np.cross(s, e1)
    w = f * np.sum(d * c, 1)
    r = f * np.sum(e2 * c, 1)
    return ok & (u > eps) & (w > eps) & (u + w < 1 - eps) & (r > eps) & (r < 1 - eps)


def intersecting_pairs(v, t, eps=1e-6):
    if len(t) < 2:
        return np.zeros((0, 2), int)
    pr = candidate_pairs(v, t)
    if not len(pr):
        return pr
    a, b = t[pr[:, 0]], t[pr[:, 1]]
    share = np.zeros(len(pr), bool)
    for i in range(3):
        for j in range(3):
            share |= a[:, i] == b[:, j]
    pr, a, b = pr[~share], a[~share], b[~share]
    hit = np.zeros(len(pr), bool)
    for i in range(0, len(pr), 500_000):
        sl = slice(i, i + 500_000)
        A, B = v[a[sl]], v[b[sl]]
        h = np.zeros(len(A), bool)
        for k in range(3):
            h |= _seg_tri(A[:, k], A[:, (k + 1) % 3], B, eps)
            h |= _seg_tri(B[:, k], B[:, (k + 1) % 3], A, eps)
        hit[sl] = h
    return pr[hit]


def _columns(v, t, res):
    p = v[t]
    lo = v.min(0)[:2] - res * 0.5371
    ext = v.max(0)[:2] - lo
    nx, ny = int(ext[0] / res) + 2, int(ext[1] / res) + 2
    a = np.ceil((p[:, :, :2].min(1) - lo) / res).astype(np.int64)
    b = np.floor((p[:, :, :2].max(1) - lo) / res).astype(np.int64)
    sp = np.maximum(b - a + 1, 0)
    cnt = sp.prod(1)
    keep = np.nonzero(cnt)[0]
    cols, zs, sg, fs = [], [], [], []
    cs = np.cumsum(cnt[keep])
    i = 0
    while i < len(keep):
        base = cs[i - 1] if i else 0
        j = max(i + 1, int(np.searchsorted(cs, base + 3_000_000, side="right")))
        f = keep[i:j]
        own, k = _ragged(cnt[f])
        f = f[own]
        ix, iy = a[f, 0] + k % sp[f, 0], a[f, 1] + k // sp[f, 0]
        x, y = lo[0] + ix * res, lo[1] + iy * res
        T = p[f]
        d = (T[:, 1, 0] - T[:, 0, 0]) * (T[:, 2, 1] - T[:, 0, 1]) - (T[:, 2, 0] - T[:, 0, 0]) * (T[:, 1, 1] - T[:, 0, 1])
        ok = np.abs(d) > 1e-15
        dd = np.where(ok, d, 1)
        u = ((x - T[:, 0, 0]) * (T[:, 2, 1] - T[:, 0, 1]) - (T[:, 2, 0] - T[:, 0, 0]) * (y - T[:, 0, 1])) / dd
        w = ((T[:, 1, 0] - T[:, 0, 0]) * (y - T[:, 0, 1]) - (x - T[:, 0, 0]) * (T[:, 1, 1] - T[:, 0, 1])) / dd
        ok &= (u >= 0) & (w >= 0) & (u + w <= 1)
        cols.append((iy * nx + ix)[ok])
        zs.append((T[:, 0, 2] + u * (T[:, 1, 2] - T[:, 0, 2]) + w * (T[:, 2, 2] - T[:, 0, 2]))[ok])
        sg.append(np.where(d[ok] > 0, 1, -1))
        fs.append(f[ok])
        i = j
    if not cols:
        z = np.zeros(0)
        return z.astype(int), z, z.astype(int), z.astype(int), lo, nx, ny
    return np.concatenate(cols), np.concatenate(zs), np.concatenate(sg), np.concatenate(fs), lo, nx, ny


def union_volume(v, t, columns=360):
    if not len(t):
        return 0.0
    ext = np.ptp(v, axis=0)
    ax = int(np.argmin(ext))
    v = np.roll(v, 2 - ax, axis=1)
    ext = np.ptp(v, axis=0)
    res = max(float(ext[:2].max()) / columns, 1e-6)
    col, z, sg, _, _, _, _ = _columns(v, t, res)
    if not len(col):
        return 0.0
    o = np.lexsort((z, col))
    col, z, sg = col[o], z[o], sg[o]
    depth = -np.cumsum(sg)
    first = np.concatenate([[True], col[1:] != col[:-1]])
    st = np.maximum.accumulate(np.where(first, np.arange(len(col)), 0))
    before = np.where(st > 0, depth[st - 1], 0)
    depth = depth - before
    same = ~np.concatenate([first[1:], [True]])
    ln = np.concatenate([np.diff(z), [0]])
    return float(np.sum(ln[(depth > 0) & same]) * res * res)


class RayCaster:
    def __init__(self, v, t):
        self.v, self.t = np.asarray(v, float), np.asarray(t, int)
        self.n, self.a = tri_normals(self.v, self.t)
        self.tree = None
        try:
            from mathutils.bvhtree import BVHTree
            self.tree = BVHTree.FromPolygons(self.v.tolist(), self.t.tolist(), all_triangles=True)
        except ImportError:
            pass

    def hits(self, o, d, limit=1e9):
        o, d = np.asarray(o, float), unit(d)
        if self.tree is not None:
            return [self._walk(a, b, limit) for a, b in zip(o, d)]
        out = []
        e0 = self.v[self.t[:, 0]]
        e1, e2 = self.v[self.t[:, 1]] - e0, self.v[self.t[:, 2]] - e0
        for i in range(0, len(o), 64):
            O, D = o[i:i + 64, None], d[i:i + 64, None]
            h = np.cross(D, e2[None])
            a = np.sum(e1[None] * h, -1)
            ok = np.abs(a) > 1e-14
            f = 1 / np.where(ok, a, 1)
            s = O - e0[None]
            u = f * np.sum(s * h, -1)
            q = np.cross(s, e1[None])
            w = f * np.sum(D * q, -1)
            r = f * np.sum(e2[None] * q, -1)
            ok &= (u >= 0) & (w >= 0) & (u + w <= 1) & (r > 1e-6) & (r < limit)
            sg = np.where(np.sum(D * self.n[None], -1) > 0, 1, -1)
            for k in range(ok.shape[0]):
                m = ok[k]
                if m.any():
                    tt, ss = r[k][m], sg[k][m]
                    j = np.argsort(tt)
                    tt, ss = tt[j], ss[j]
                    kp = np.concatenate([[True], (np.diff(tt) > 1e-7) | (np.diff(ss) != 0)])
                    out.append((tt[kp], ss[kp]))
                else:
                    out.append((np.zeros(0), np.zeros(0, int)))
        return out

    def first(self, o, d, limit=1e9):
        o, d = np.asarray(o, float), unit(d)
        lim = np.broadcast_to(np.asarray(limit, float), (len(o),))
        r, f = np.full(len(o), np.inf), np.full(len(o), -1)
        e0 = self.v[self.t[:, 0]]
        e1, e2 = self.v[self.t[:, 1]] - e0, self.v[self.t[:, 2]] - e0
        if self.tree is not None:
            for i in range(len(o)):
                _p, _n, k, dist = self.tree.ray_cast(tuple(o[i]), tuple(d[i]), float(lim[i]))
                if k is not None:
                    r[i], f[i] = dist, k
        else:
            for i in range(0, len(o), 64):
                O, D = o[i:i + 64, None], d[i:i + 64, None]
                h = np.cross(D, e2[None])
                a = np.sum(e1[None] * h, -1)
                ok = np.abs(a) > 1e-14
                g = 1 / np.where(ok, a, 1)
                s = O - e0[None]
                u = g * np.sum(s * h, -1)
                q = np.cross(s, e1[None])
                w = g * np.sum(D * q, -1)
                x = g * np.sum(e2[None] * q, -1)
                x = np.where(ok & (u >= -1e-9) & (w >= -1e-9) & (u + w <= 1 + 1e-9) & (x > 0) & (x < lim[i:i + 64, None]), x, np.inf)
                k = np.argmin(x, 1)
                b = x[np.arange(len(k)), k]
                m = np.isfinite(b)
                r[i:i + 64][m], f[i:i + 64][m] = b[m], k[m]
        k = np.maximum(f, 0)
        q = o + d * np.where(f >= 0, r, 0)[:, None] - e0[k]
        a, b = e1[k], e2[k]
        aa, ab, bb, qa, qb = (np.sum(x * y, 1) for x, y in ((a, a), (a, b), (b, b), (q, a), (q, b)))
        det = np.maximum(aa * bb - ab * ab, 1e-30)
        u, w = np.clip((bb * qa - ab * qb) / det, 0, 1), np.clip((aa * qb - ab * qa) / det, 0, 1)
        return r, f, u, w

    def _walk(self, o, d, limit):
        ts, sg, base = [], [], 0.0
        p, dv = tuple(o + d * 1e-6), tuple(d)
        for _ in range(256):
            loc, nrm, _i, dist = self.tree.ray_cast(p, dv, limit - base)
            if loc is None:
                break
            base += dist + 1e-6
            ts.append(base)
            sg.append(1 if nrm[0] * d[0] + nrm[1] * d[1] + nrm[2] * d[2] > 0 else -1)
            base += 1e-5
            p = tuple(o + d * base)
        return np.array(ts), np.array(sg, int)


def metal_run(hit):
    t, s = hit
    if not len(t) or s.sum() != 1:
        return None
    d = 1 - np.cumsum(s)
    k = np.nonzero(d <= 0)[0]
    return float(t[k[0]]) if len(k) else None


def thickness(v, t, samples=4000, seed=1):
    n, a = tri_normals(v, t)
    rng = np.random.default_rng(seed)
    good = np.nonzero(a > 1e-10)[0]
    if not len(good):
        return np.zeros(0, int), np.zeros(0), np.zeros((0, 3))
    f = good if len(good) <= samples else np.sort(rng.choice(good, samples, replace=False, p=a[good] / a[good].sum()))
    c = v[t[f]].mean(1)
    hits = RayCaster(v, t).hits(c - n[f] * 1e-5, -n[f])
    th = np.array([np.nan if (r := metal_run(h)) is None else r for h in hits])
    return f, th, c


def sharp_mask(v, t, faces, angle=50.0):
    n, _ = tri_normals(v, t)
    e = np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]).astype(np.int64)
    e.sort(1)
    key = e[:, 0] * (int(t.max()) + 1) + e[:, 1]
    fi = np.tile(np.arange(len(t)), 3)
    o = np.argsort(key, kind="stable")
    key, fi = key[o], fi[o]
    same = np.nonzero(key[1:] == key[:-1])[0]
    a, b = fi[same], fi[same + 1]
    sh = np.sum(n[a] * n[b], 1) < math.cos(math.radians(angle))
    m = np.zeros(len(t), bool)
    m[a[sh]] = True
    m[b[sh]] = True
    return m[faces]


def _shift_max(h, dx, dy, dz):
    out = np.full_like(h, -np.inf)
    ny, nx = h.shape
    ys, yd = slice(max(0, dy), ny + min(0, dy)), slice(max(0, -dy), ny + min(0, -dy))
    xs, xd = slice(max(0, dx), nx + min(0, dx)), slice(max(0, -dx), nx + min(0, -dx))
    out[yd, xd] = h[ys, xs] + dz
    return out


def tool_reach(v, t, direction, tool_d, ball=True, reach=1e9, res=0.05, tol=0.03):
    m = basis((0, 0, 0), direction)[:3, :3]
    w = v @ m
    ext = np.ptp(w, axis=0)
    res = max(res, float(ext[:2].max()) / 700)
    col, z, _, _, lo, nx, ny = _columns(w, t, res)
    pad = int(math.ceil(tool_d / res)) + 2
    floor = float(w[:, 2].min()) - 1.0
    H = np.full(nx * ny, floor)
    np.maximum.at(H, col, z)
    H = np.pad(H.reshape(ny, nx), pad, constant_values=floor)
    r = tool_d / 2
    k = int(r / res)
    off = [(i, j, math.sqrt(max(r * r - (i * i + j * j) * res * res, 0)) - r if ball else 0.0)
           for i in range(-k, k + 1) for j in range(-k, k + 1) if (i * i + j * j) * res * res <= r * r + 1e-9]
    tip = np.full_like(H, floor)
    for i, j, dz in off:
        tip = np.maximum(tip, _shift_max(H, i, j, dz))
    cut = np.full_like(H, np.inf)
    for i, j, dz in off:
        cut = np.minimum(cut, -_shift_max(-tip, i, j, dz))
    n, a = tri_normals(w, t)
    c = w[t].mean(1) + n * res * 0.75
    ix = np.clip(np.round((c[:, 0] - lo[0]) / res).astype(int) + pad, 0, H.shape[1] - 1)
    iy = np.clip(np.round((c[:, 1] - lo[1]) / res).astype(int) + pad, 0, H.shape[0] - 1)
    ok = (cut[iy, ix] - c[:, 2] <= tol + res) & (n[:, 2] > -0.02)
    ok &= (w[:, 2].max() - c[:, 2]) <= reach
    return ok, a


def mesh_report(v, t):
    v, t = np.asarray(v, float), np.asarray(t, int)
    vw, tw, dup = topology(v, t)
    _, ar = tri_normals(vw, tw)
    deg = (ar < 1e-9) | (tw[:, 0] == tw[:, 1]) | (tw[:, 1] == tw[:, 2]) | (tw[:, 0] == tw[:, 2])
    live = tw[~((tw[:, 0] == tw[:, 1]) | (tw[:, 1] == tw[:, 2]) | (tw[:, 0] == tw[:, 2]))]
    er = edge_report(live)
    lab, n = components(live, len(vw))
    vol = shell_volumes(vw, live, lab, n)
    pairs = intersecting_pairs(vw, live)
    own = int((lab[pairs[:, 0]] == lab[pairs[:, 1]]).sum()) if len(pairs) else 0
    closed = er["boundary"] == 0 and er["nonmanifold"] == 0
    return {"verts": len(v), "tris": len(t), "duplicates": dup, "degenerate": int(deg.sum()),
            "boundary": er["boundary"], "nonmanifold": er["nonmanifold"], "flipped": er["flipped"], "touching": er["touching"],
            "shells": n, "inverted_shells": int((vol < -1e-9).sum()), "self_intersections": own,
            "shell_intersections": len(pairs) - own, "closed": closed,
            "volume": float(vol.sum()), "union_volume": union_volume(vw, live) if closed else None,
            "bad_points": vw[np.unique(er["bad_edges"])] if len(er["bad_edges"]) else np.zeros((0, 3)),
            "cross_points": vw[live[pairs[:, 0]]].mean(1) if len(pairs) else np.zeros((0, 3))}
