import math

import numpy as np

from .analysis import _ragged, components, intersecting_pairs, shell_volumes, topology, tri_normals, weld
from .geometry import MeshData, tile
from .math_utils import GeometryError

CREASE = math.cos(math.radians(28))
MAX_CELLS = 70_000_000


class Sources:
    def __init__(self, groups, fine=0.0):
        V, T, C, S, G, base = [], [], [], [], [], 0
        items = [(m, False, g) for g, (a, _) in enumerate(groups) for m in a] + [(m, True, g) for g, (_, c) in enumerate(groups) for m in c]
        for i, (m, cut, g) in enumerate(items):
            v, t = np.asarray(m.verts, float), m.tris()
            if not len(t):
                continue
            v, t, _ = weld(v, t, 1e-6)
            t = t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])]
            V.append(v)
            T.append(t + base)
            C.append(np.full(len(t), cut))
            G.append(np.full(len(t), g))
            S.append(np.full(len(t), i))
            base += len(v)
        if not V:
            raise GeometryError("Нет деталей для слияния")
        self.v, self.t = np.vstack(V), np.vstack(T).astype(np.int64)
        self.cut, self.part, self.group = np.concatenate(C), np.concatenate(S), np.concatenate(G)
        self.groups = sorted({(int(g)) for g in self.group[~self.cut]})
        self.p = self.v[self.t]
        self.fn, self.area = tri_normals(self.v, self.t)
        self.patch = self._patches()
        if fine:
            self._swallow(fine)
        self.cn = self._corner_normals()
        self.n_patch = int(self.patch.max()) + 1
        self.patch_part = np.zeros(self.n_patch, int)
        self.patch_part[self.patch] = self.part
        self.patch_cut = np.zeros(self.n_patch, bool)
        self.patch_cut[self.patch] = self.cut

    def _patches(self):
        t, n = self.t, len(self.t)
        e = np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]])
        s = np.sort(e, 1)
        key = s[:, 0] * len(self.v) + s[:, 1]
        o = np.argsort(key, kind="stable")
        k = key[o]
        same = np.nonzero(k[1:] == k[:-1])[0]
        a, b = o[same] % n, o[same + 1] % n
        thin = (self.area[a] < 1e-9) | (self.area[b] < 1e-9)
        ok = (np.sum(self.fn[a] * self.fn[b], 1) > CREASE) | thin
        a, b = a[ok], b[ok]
        p = np.arange(n)
        while True:
            lo = np.minimum(p[a], p[b])
            q = p.copy()
            for i in (a, b, p[a], p[b]):
                np.minimum.at(q, i, lo)
            q = q[q]
            if np.array_equal(q, p):
                break
            p = q
        return np.unique(p, return_inverse=True)[1].reshape(-1)

    def _swallow(self, width, rounds=4):
        t, n = self.t, len(self.t)
        e = np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]])
        s = np.sort(e, 1)
        o = np.argsort(s[:, 0] * len(self.v) + s[:, 1], kind="stable")
        k = (s[:, 0] * len(self.v) + s[:, 1])[o]
        i = np.nonzero(k[1:] == k[:-1])[0]
        a, b = o[i] % n, o[i + 1] % n
        ln = np.linalg.norm(self.v[s[o[i], 0]] - self.v[s[o[i], 1]], axis=1)
        for _ in range(rounds):
            m = int(self.patch.max()) + 1
            pa, pb = self.patch[a], self.patch[b]
            x = pa != pb
            if not x.any():
                return
            pa, pb, l = np.concatenate([pa[x], pb[x]]), np.concatenate([pb[x], pa[x]]), np.tile(ln[x], 2)
            area = np.bincount(self.patch, self.area, m)
            thin = 2 * area < width * np.bincount(pa, l, m)
            if not thin.any():
                return
            uq, inv = np.unique(pa * m + pb, return_inverse=True)
            border = np.bincount(inv.reshape(-1), l)
            p, q = uq // m, uq % m
            ok = thin[p] & (~thin[q] | (area[q] > area[p]) | (area[q] == area[p]) & (q < p))
            p, q, border = p[ok], q[ok], border[ok]
            o2 = np.lexsort((-border, p))
            p, q = p[o2], q[o2]
            first = np.concatenate([[True], p[1:] != p[:-1]]) if len(p) else np.zeros(0, bool)
            to = np.arange(m)
            to[p[first]] = q[first]
            for _j in range(8):
                to = to[to]
            self.patch = np.unique(to[self.patch], return_inverse=True)[1].reshape(-1)

    def _corner_normals(self):
        p, t = self.p, self.t
        key = (self.patch[:, None] * len(self.v) + t).ravel()
        uq, inv = np.unique(key, return_inverse=True)
        inv = inv.reshape(-1)
        out = np.zeros((len(uq), 3))
        for k in range(3):
            a, b = p[:, (k + 1) % 3] - p[:, k], p[:, (k + 2) % 3] - p[:, k]
            c = np.sum(a * b, 1) / np.maximum(np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1), 1e-18)
            np.add.at(out, inv[k::3], self.fn * (np.arccos(np.clip(c, -1, 1)) * self.area)[:, None])
        ln = np.linalg.norm(out, axis=1)
        out /= np.where(ln < 1e-20, 1, ln)[:, None]
        return out[inv].reshape(-1, 3, 3)


def _rays(p, t, org, h, na, nb):
    lo = np.maximum(np.ceil((p[:, :, 1].min(1) - org[1]) / h).astype(np.int64), 0)
    hi = np.minimum(np.floor((p[:, :, 1].max(1) - org[1]) / h).astype(np.int64), nb - 1)
    own, k = _ragged(np.maximum(hi - lo + 1, 0))
    row = lo[own] + k
    y = org[1] + row * h
    x0, x1 = np.full(len(own), np.inf), np.full(len(own), -np.inf)
    for m, n in ((0, 1), (1, 2), (2, 0)):
        ya, yb, xa, xb = p[own, m, 1], p[own, n, 1], p[own, m, 0], p[own, n, 0]
        s = np.clip((y - ya) / np.where(ya == yb, 1.0, yb - ya), 0, 1)
        on = (np.minimum(ya, yb) <= y) & (y <= np.maximum(ya, yb))
        x = xa + (xb - xa) * s
        x0 = np.where(on, np.minimum(x0, np.where(ya == yb, np.minimum(xa, xb), x)), x0)
        x1 = np.where(on, np.maximum(x1, np.where(ya == yb, np.maximum(xa, xb), x)), x1)
    ok = x1 >= x0
    own, row, x0, x1 = own[ok], row[ok], x0[ok], x1[ok]
    c0 = np.maximum(np.ceil((x0 - org[0]) / h - 1e-6).astype(np.int64), 0)
    cnt = np.maximum(np.minimum(np.floor((x1 - org[0]) / h + 1e-6).astype(np.int64), na - 1) - c0 + 1, 0)
    keep = np.nonzero(cnt)[0]
    cs = np.cumsum(cnt[keep])
    out = []
    i = 0
    while i < len(keep):
        base = cs[i - 1] if i else 0
        j = max(i + 1, int(np.searchsorted(cs, base + 3_000_000, side="right")))
        r = keep[i:j]
        at, k = _ragged(cnt[r])
        r = r[at]
        f, ix, iy = own[r], c0[r] + k, row[r]
        x, y = org[0] + ix * h, org[1] + iy * h
        T, I = p[f], t[f]
        E, side = [], []
        for m, n in ((0, 1), (1, 2), (2, 0)):
            turn = I[:, m] > I[:, n]
            A, B = np.where(turn[:, None], T[:, n, :2], T[:, m, :2]), np.where(turn[:, None], T[:, m, :2], T[:, n, :2])
            e = (B[:, 0] - A[:, 0]) * (y - A[:, 1]) - (B[:, 1] - A[:, 1]) * (x - A[:, 0])
            sg = np.where(turn, -1, 1)
            E.append(e * sg)
            side.append(np.where(e >= 0, sg, -sg))
        d = E[0] + E[1] + E[2]
        ok = (side[0] == side[1]) & (side[1] == side[2]) & (d != 0)
        f, d, up = f[ok], d[ok], side[0][ok] > 0
        u, w = E[2][ok] / d, E[0][ok] / d
        T = T[ok]
        z = T[:, 0, 2] + u * (T[:, 1, 2] - T[:, 0, 2]) + w * (T[:, 2, 2] - T[:, 0, 2])
        out.append((iy[ok] * na + ix[ok], z, np.where(up, -1, 1), f, u, w))
        i = j
    if not out:
        z = np.zeros(0)
        return z.astype(np.int64), z, z.astype(np.int64), z.astype(np.int64), z, z
    return tuple(np.concatenate(x) for x in zip(*out))


def _axis(src, org, h, dims, ax):
    o1, o2 = (ax + 1) % 3, (ax + 2) % 3
    perm = [o1, o2, ax]
    na, nb, nz = dims[o1], dims[o2], dims[ax]
    line, z, sg, f, u, w = _rays(src.p[:, :, perm], src.t, org[perm], h, na, nb)
    o = np.lexsort((z - sg * 2e-6, line))
    line, z, sg, f, u, w = line[o], z[o], sg[o], f[o], u[o], w[o]
    cut = src.cut[f]
    inside = np.zeros(len(line), bool)
    ws = np.cumsum(sg)
    for g in src.groups:
        own = src.group[f] == g
        a = np.cumsum(np.where(own & ~cut, sg, 0)) > 0
        c = own & cut
        inside |= a & (np.cumsum(np.where(c, sg, 0)) <= 0) if c.any() else a
    before = np.concatenate([[False], inside[:-1]])
    first = np.concatenate([[True], line[1:] != line[:-1]]) if len(line) else np.zeros(0, bool)
    before &= ~first
    tr = np.nonzero(inside != before)[0]
    k = np.clip(np.ceil((z[tr] - org[ax]) / h).astype(np.int64), 0, nz)
    D = np.zeros((na * nb) * (nz + 1), np.int8)
    np.add.at(D, line[tr] * (nz + 1) + k, np.where(inside[tr], 1, -1).astype(np.int8))
    st = np.cumsum(D.reshape(nb, na, nz + 1), axis=2, dtype=np.int8)[:, :, :nz] > 0
    st = np.moveaxis(st, (0, 1, 2), (o2, o1, ax))
    g = np.nonzero(~inside[tr[:-1]] & inside[tr[1:]] & (line[tr[1:]] == line[tr[:-1]]) & (z[tr[1:]] - z[tr[:-1]] < 2 * h) & (k[1:] > k[:-1]))[0]
    fa, fb = f[tr[g]], f[tr[g + 1]]
    face = np.einsum("ij,ij->i", src.fn[fa], src.fn[fb]) * np.where(src.cut[fa] == src.cut[fb], 1, -1)
    wide = (z[tr[g + 1]] - z[tr[g]]) * np.maximum(np.abs(src.fn[fa, ax]), np.abs(src.fn[fb, ax]))
    g = g[(wide < .9 * h) & (face < np.where(src.part[fa] == src.part[fb], -.9, -.6)) & ~(src.cut[fa] & src.cut[fb])]
    own, d = _ragged(k[g + 1] - k[g])
    fill = np.zeros((len(own), 3), np.int64)
    fill[:, o1], fill[:, o2], fill[:, ax] = line[tr[g[own]]] % na, line[tr[g[own]]] // na, k[g[own]] + d
    ev = {"fill": fill, "key": line[tr] * (nz + 1) + k, "z": z[tr], "enter": inside[tr], "f": f[tr], "u": u[tr], "w": w[tr]}
    bad = int((np.concatenate([ws[:-1][first[1:]], ws[-1:]]) != 0).sum()) if len(ws) else 0
    return st, ev, bad


def _dual_table():
    edges, idx = [], {}
    for ax in range(3):
        for c in range(8):
            if not c >> ax & 1:
                idx[(c, c | 1 << ax)] = len(edges)
                edges.append((c, c | 1 << ax))
    faces = []
    for ax in range(3):
        a, b = 1 << (ax + 1) % 3, 1 << (ax + 2) % 3
        for s in (0, 1 << ax):
            faces.append((s, s | a, s | a | b, s | b))
    tab = np.full((256, 12), -1, np.int8)
    for cfg in range(256):
        p = list(range(12))

        def root(i):
            while p[i] != i:
                i = p[i]
            return i
        on = [(cfg >> a & 1) != (cfg >> b & 1) for a, b in edges]
        for q in faces:
            es = [idx[tuple(sorted((q[i], q[(i + 1) % 4])))] for i in range(4)]
            act = [e for e in es if on[e]]
            if len(act) == 2:
                p[root(act[0])] = root(act[1])
            elif len(act) == 4:
                for i in range(4):
                    if cfg >> q[i] & 1:
                        p[root(es[i - 1])] = root(es[i])
        ids = {}
        for e in range(12):
            if on[e]:
                tab[cfg, e] = ids.setdefault(root(e), len(ids))
    return np.array(edges), tab


EDGES, GROUPS = _dual_table()


def closest_on_tris(p, T):
    a, ab, ac = T[:, 0], T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]
    ap = p - a
    d1, d2 = np.einsum("ij,ij->i", ab, ap), np.einsum("ij,ij->i", ac, ap)
    aa, bb, cc = np.einsum("ij,ij->i", ab, ab), np.einsum("ij,ij->i", ab, ac), np.einsum("ij,ij->i", ac, ac)
    den = aa * cc - bb * bb
    den = np.where(den > 1e-24, den, 1)
    v, w = (cc * d1 - bb * d2) / den, (aa * d2 - bb * d1) / den
    out = (v < 0) | (w < 0) | (v + w > 1)
    if out.any():
        i = np.nonzero(out)[0]
        aa, bb, cc, d1, d2 = aa[i], bb[i], cc[i], d1[i], d2[i]
        s1 = np.clip(d1 / np.maximum(aa, 1e-24), 0, 1)
        s2 = np.clip(d2 / np.maximum(cc, 1e-24), 0, 1)
        l3 = np.maximum(aa + cc - 2 * bb, 1e-24)
        s3 = np.clip((d2 - d1 + aa - bb) / l3, 0, 1)
        V = np.stack([s1, np.zeros_like(s1), 1 - s3], 1)
        W = np.stack([np.zeros_like(s1), s2, s3], 1)
        q = aa[:, None] * V * V + cc[:, None] * W * W + 2 * bb[:, None] * V * W - 2 * V * d1[:, None] - 2 * W * d2[:, None]
        k = np.argmin(q, 1)
        r = np.arange(len(i))
        v[i], w[i] = V[r, k], W[r, k]
    return a + ab * v[:, None] + ac * w[:, None], v, w


def curved(c, T, n, b):
    d = np.einsum("ijk,ijk->ij", c[:, None] - T, n) * b
    return c - .5 * np.einsum("ij,ijk->ik", d, n)


class Locator:
    def __init__(self, src, reach, cell=2.0, near=None):
        self.s, self.r = src, reach
        self.near = Locator(src, near, 2.2) if near else None
        lo, hi = src.p.min(1) - reach, src.p.max(1) + reach
        size = np.median((hi - lo).max(1))
        c = max(cell * reach, float(size) * .6)
        self.org = lo.min(0)
        while True:
            c0 = np.floor((lo - self.org) / c).astype(np.int64)
            c1 = np.floor((hi - self.org) / c).astype(np.int64)
            sp = c1 - c0 + 1
            if sp.prod(1).sum() < 14_000_000:
                break
            c *= 1.3
        self.c = c
        self.dim = c1.max(0) + 1
        own, k = _ragged(sp.prod(1))
        sx, sy = sp[own, 0], sp[own, 1]
        x = c0[own, 0] + k % sx
        y = c0[own, 1] + k // sx % sy
        z = c0[own, 2] + k // (sx * sy)
        key = x + self.dim[0] * (y + self.dim[1] * z)
        o = np.argsort(key, kind="stable")
        self.tri = own[o]
        self.key, st = np.unique(key[o], return_index=True)
        self.st, self.en = st, np.append(st[1:], len(o))

    def query(self, p, patch, far=1.5, chunk=2_500_000):
        if self.near is not None:
            out = self.near.query(p, patch, 1.0, chunk)
            i = np.nonzero(~np.isfinite(out[2]))[0]
            if len(i):
                for a, b in zip(out, self._find(p[i], patch[i], far, chunk)):
                    a[i] = b
            return out
        return self._find(p, patch, far, chunk)

    def _find(self, p, patch, far, chunk):
        s, n = self.s, len(p)
        pos, nor, dist, tri = p.copy(), np.zeros((n, 3)), np.full(n, np.inf), np.full(n, -1)
        g = np.floor((p - self.org) / self.c).astype(np.int64)
        ok = np.all((g >= 0) & (g < self.dim), 1)
        k = g[:, 0] + self.dim[0] * (g[:, 1] + self.dim[1] * g[:, 2])
        i = np.minimum(np.searchsorted(self.key, k), len(self.key) - 1)
        ok &= self.key[i] == k
        q = np.nonzero(ok)[0]
        cnt = self.en[i[q]] - self.st[i[q]]
        cs = np.cumsum(cnt)
        a = 0
        while a < len(q):
            base = cs[a - 1] if a else 0
            b = max(a + 1, int(np.searchsorted(cs, base + chunk, side="right")))
            own, d = _ragged(cnt[a:b])
            qi = q[a:b][own]
            f = self.tri[self.st[i[qi]] + d]
            m = s.patch[f] == patch[qi]
            qi, f = qi[m], f[m]
            if len(qi):
                c, u, w = closest_on_tris(p[qi], s.p[f])
                e = p[qi] - c
                dd = np.einsum("ij,ij->i", e, e)
                head = np.nonzero(np.concatenate([[True], qi[1:] != qi[:-1]]))[0]
                best = np.minimum.reduceat(dd, head)
                ln = np.diff(np.append(head, len(qi)))
                hit = np.nonzero(dd <= np.repeat(best, ln))[0]
                j = hit[np.concatenate([[True], qi[hit][1:] != qi[hit][:-1]])]
                t = qi[j]
                b3 = np.stack([1 - u[j] - w[j], u[j], w[j]], 1)
                nn = s.cn[f[j]]
                pos[t], dist[t], tri[t] = curved(c[j], s.p[f[j]], nn, b3), np.sqrt(dd[j]), f[j]
                nn = np.einsum("ij,ijk->ik", b3, nn)
                ln = np.linalg.norm(nn, axis=1)
                nor[t] = nn / np.where(ln < 1e-12, 1, ln)[:, None]
            a = b
        dist[dist > self.r * far] = np.inf
        return pos, nor, dist, tri


def _clear_ambiguous(S, rounds=12):
    for _ in range(rounds):
        add = []
        for ax in range(3):
            i, j = (ax + 1) % 3, (ax + 2) % 3

            def part(a, b):
                k = [slice(None)] * 3
                k[i] = slice(1, None) if a else slice(0, -1)
                k[j] = slice(1, None) if b else slice(0, -1)
                return S[tuple(k)]
            a, b, c, d = part(0, 0), part(1, 0), part(1, 1), part(0, 1)
            odd = (a == c) & (b == d) & (a != b)
            q = np.stack(np.nonzero(odd), 1)
            if not len(q):
                continue
            q[:, i] += S[q[:, 0], q[:, 1], q[:, 2]]
            add.append(q)
        if not add:
            return
        q = np.vstack(add)
        S[q[:, 0], q[:, 1], q[:, 2]] = True


def _extract(src, h, dims, org):
    votes = np.zeros(dims, np.int8)
    evs, open_rays = [], 0
    for ax in range(3):
        st, ev, bad = _axis(src, org, h, dims, ax)
        votes += st
        evs.append(ev)
        open_rays += bad
    S = votes >= 2
    del votes
    for ev in evs:
        S[tuple(ev["fill"].T)] = True
    _clear_ambiguous(S)
    nx, ny, nz = dims
    cell_key, vrow, quads, E_pos, E_patch, E_nor = [], [], [], [], [], []
    for ax in range(3):
        o1, o2 = (ax + 1) % 3, (ax + 2) % 3
        sl0, sl1 = [slice(None)] * 3, [slice(None)] * 3
        sl0[ax], sl1[ax] = slice(0, -1), slice(1, None)
        a, b = S[tuple(sl0)], S[tuple(sl1)]
        n = np.stack(np.nonzero(a != b), 1)
        out = a[n[:, 0], n[:, 1], n[:, 2]]
        ev = evs[ax]
        ln = (n[:, o2] * dims[o1] + n[:, o1]) * (dims[ax] + 1) + n[:, ax] + 1
        key = ev["key"] * 2 + ev["enter"]
        od = np.argsort(key, kind="stable")
        want = ln * 2 + ~out
        i = np.searchsorted(key[od], want, side="right") - 1
        ok = i >= 0
        ok[ok] = key[od][i[ok]] == want[ok]
        e = od[np.maximum(i, 0)] if len(od) else np.zeros(len(n), np.int64)
        pos = org + n * h
        pos[:, ax] = np.where(ok, ev["z"][e], pos[:, ax] + h / 2)
        f, u, w = ev["f"][e], ev["u"][e], ev["w"][e]
        nn = src.cn[f]
        nn = nn[:, 0] * (1 - u - w)[:, None] + nn[:, 1] * u[:, None] + nn[:, 2] * w[:, None]
        E_pos.append(pos)
        E_patch.append(np.where(ok, src.patch[f], -1))
        E_nor.append(np.where(src.cut[f][:, None], -nn, nn))
        q = []
        for d1, d2 in ((-1, -1), (0, -1), (0, 0), (-1, 0)):
            c = n.copy()
            c[:, o1] += d1
            c[:, o2] += d2
            corner = (-d1 << o1) | (-d2 << o2)
            loc = next(k for k, (x, y) in enumerate(EDGES) if x == corner and y == corner | 1 << ax)
            q.append((c[:, 0] * ny + c[:, 1]) * nz + c[:, 2])
            vrow.append(np.full(len(n), loc))
        q = np.stack(q, 1)
        quads.append((q, out))
        cell_key += [q[:, k] for k in range(4)]
    ck = np.concatenate(cell_key)
    loc = np.concatenate(vrow)
    cells, inv = np.unique(ck, return_inverse=True)
    inv = inv.reshape(-1)
    cx, cy, cz = cells // nz // ny, cells // nz % ny, cells % nz
    cfg = np.zeros(len(cells), np.int64)
    for c in range(8):
        cfg |= S[cx + (c & 1), cy + (c >> 1 & 1), cz + (c >> 2 & 1)].astype(np.int64) << c
    grp = GROUPS[cfg[inv], loc]
    vk, vid = np.unique(inv * 4 + grp, return_inverse=True)
    vid = vid.reshape(-1)
    F, own, at = [], [], 0
    for ax in range(3):
        q, out = quads[ax]
        m = len(q)
        ids = vid[at:at + 4 * m].reshape(4, m).T
        at += 4 * m
        F.append(np.where(out[:, None], ids, ids[:, ::-1]))
        own.append(ids)
    F = np.vstack(F)
    own = np.vstack(own)
    pos, pat, nor = np.vstack(E_pos), np.concatenate(E_patch), np.vstack(E_nor)
    ei = np.repeat(np.arange(len(own)), 4)
    vi = own.ravel()
    nv = len(vk)
    cnt = np.bincount(vi, minlength=nv)
    P = np.stack([np.bincount(vi, pos[ei, k], nv) for k in range(3)], 1) / cnt[:, None]
    N = np.stack([np.bincount(vi, nor[ei, k], nv) for k in range(3)], 1)
    m = pat[ei] >= 0
    k = vi[m] * src.n_patch + pat[ei][m]
    uq, c = np.unique(k, return_counts=True)
    v, pt = uq // src.n_patch, uq % src.n_patch
    o = np.lexsort((-c, v))
    v, pt = v[o], pt[o]
    first = np.nonzero(np.concatenate([[True], v[1:] != v[:-1]]))[0] if len(v) else np.zeros(0, int)
    rank = np.arange(len(v)) - np.repeat(first, np.diff(np.append(first, len(v))))
    A = np.full((nv, 3), -1, np.int64)
    r = rank < 3
    A[v[r], rank[r]] = pt[r]
    return P, N, A, F, open_rays


def _solve(p, q, n, ok, lim):
    m = q.shape[1]
    A = np.where(ok[:, :, None], n, 0.0)
    r = np.einsum("ijk,ijk->ij", A, q - p[:, None])
    G = A @ np.swapaxes(A, 1, 2)
    G[:, np.arange(m), np.arange(m)] += 2e-3
    y = np.linalg.solve(G, r[:, :, None])[:, :, 0]
    d = np.einsum("ijk,ij->ik", A, y)
    ln = np.linalg.norm(d, axis=1)
    return p + d * np.minimum(1.0, lim / np.maximum(ln, 1e-12))[:, None]


def _snap(loc, P, A, idx, h, steps=4):
    if not len(idx):
        return
    k = (A[idx] >= 0).sum(1)
    one = idx[k == 1]
    if len(one):
        q, _n, d, _t = loc.query(P[one], A[one, 0])
        ok = np.isfinite(d)
        P[one[ok]] = q[ok]
    for m in (2, 3):
        i = idx[k == m]
        if not len(i):
            continue
        start = P[i].copy()
        for _ in range(steps):
            Q, N, O = np.zeros((len(i), m, 3)), np.zeros((len(i), m, 3)), np.zeros((len(i), m), bool)
            for j in range(m):
                q, n, d, _t = loc.query(P[i], A[i, j])
                Q[:, j], N[:, j], O[:, j] = q, n, np.isfinite(d)
            P[i] = _solve(P[i], Q, N, O, .6 * h)
        far = np.linalg.norm(P[i] - start, axis=1) > 1.8 * h
        P[i[far]] = start[far]


def _drop_parallel(loc, P, A, limit=7.0):
    c = math.cos(math.radians(limit))
    for a, b in ((0, 1), (0, 2), (1, 2)):
        i = np.nonzero((A[:, a] >= 0) & (A[:, b] >= 0))[0]
        if not len(i):
            continue
        n1, d1 = loc.query(P[i], A[i, a])[1:3]
        n2, d2 = loc.query(P[i], A[i, b])[1:3]
        s1, s2 = np.where(loc.s.patch_cut[A[i, a]], -1, 1), np.where(loc.s.patch_cut[A[i, b]], -1, 1)
        A[i[(np.einsum("ij,ij->i", n1, n2) * s1 * s2 > c) & np.isfinite(d1) & np.isfinite(d2)], b] = -1
    A[:] = -np.sort(-A, 1)


def mesh_edges(F):
    e = np.vstack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 3]], F[:, [3, 0]]])
    e = np.sort(e[e[:, 0] != e[:, 1]], 1)
    k = np.unique(e[:, 0] * (int(F.max()) + 1) + e[:, 1])
    n = int(F.max()) + 1
    return np.stack([k // n, k % n], 1)


def share(A, a, b):
    x, y = A[a], A[b]
    return ((x[:, :, None] == y[:, None, :]) & (x[:, :, None] >= 0)).any((1, 2))


def common(A, *ids):
    out = np.full(len(ids[0]), -1, np.int64)
    for j in range(3):
        x = A[ids[0], j]
        ok = x >= 0
        for i in ids[1:]:
            ok &= (A[i] == x[:, None]).any(1)
        out = np.where((out < 0) & ok, x, out)
    return out


def _relax(loc, P, A, F, h, rounds, idx=None, lam=.6):
    E = mesh_edges(F)
    k = (A >= 0).sum(1)
    sm = (k[E[:, 0]] == 1) | (k[E[:, 1]] == 1)
    line = (k[E[:, 0]] == 2) & (k[E[:, 1]] == 2)
    a, b = np.sort(A[E[:, 0], :2], 1), np.sort(A[E[:, 1], :2], 1)
    line &= (a == b).all(1)
    src = np.concatenate([E[sm, 0], E[sm, 1], E[line, 0], E[line, 1]])
    dst = np.concatenate([E[sm, 1], E[sm, 0], E[line, 1], E[line, 0]])
    ok = (k[dst] == 1) | (np.arange(len(dst)) >= 2 * sm.sum())
    if idx is not None:
        m = np.zeros(len(P), bool)
        m[idx] = True
        ok &= m[dst]
    src, dst = src[ok], dst[ok]
    n = np.bincount(dst, minlength=len(P))
    mv = np.nonzero((n >= 2) & (k <= 2))[0]
    n = np.maximum(n, 1)
    for _ in range(rounds):
        M = np.stack([np.bincount(dst, P[src, j], len(P)) for j in range(3)], 1) / n[:, None]
        P[mv] += lam * (M[mv] - P[mv])
        _snap(loc, P, A, mv, h, 2)


def _level(P, A, F, rounds=24):
    bare = (A < 0).all(1)
    if not bare.any():
        return
    a, b = _neighbors(F)
    k = bare[b]
    a, b = a[k], b[k]
    n = np.bincount(b, minlength=len(P))
    i = np.nonzero(bare & (n > 0))[0]
    for _ in range(rounds):
        P[i] = np.stack([np.bincount(b, P[a, j], len(P)) for j in range(3)], 1)[i] / n[i][:, None]


def _neighbors(F):
    E = mesh_edges(F)
    a, b = np.concatenate([E[:, 0], E[:, 1]]), np.concatenate([E[:, 1], E[:, 0]])
    o = np.argsort(b, kind="stable")
    return a[o], b[o]


def _cg(mul, rhs, x, diag, rounds=400, eps=1e-6):
    r = rhs - mul(x)
    z = r / diag
    p = z.copy()
    rz = np.einsum("ij,ij->j", r, z)
    stop = np.maximum(rz * eps * eps, 1e-24)
    for _ in range(rounds):
        q = mul(p)
        al = rz / np.maximum(np.einsum("ij,ij->j", p, q), 1e-30)
        x = x + p * al
        r = r - q * al
        z = r / diag
        new = np.einsum("ij,ij->j", r, z)
        if (new <= stop).all():
            break
        p = z + p * (new / np.maximum(rz, 1e-30))
        rz = new
    return x


def _fillet(src, loc, P, A, F, h, radius):
    part = np.where(A >= 0, src.patch_part[A], -1)
    iscut = (A >= 0) & src.patch_cut[A]
    pa = np.where(iscut, -1, part)
    top = pa.max(1)
    other = np.where(pa == top[:, None], -1, pa).max(1)
    a, b = _neighbors(F)
    bare = (A < 0).all(1)
    if bare.any():
        for _ in range(4):
            k = np.nonzero(bare[b] & (top[b] < 0) & (top[a] >= 0))[0]
            if not len(k):
                break
            np.maximum.at(top, b[k], top[a[k]])
        k = np.nonzero(bare[b] & (top[a] >= 0) & (top[a] != top[b]))[0]
        np.maximum.at(other, b[k], top[a[k]])
        k = bare & (top >= 0) & (other < 0)
        other[k] = top[k]
    seam = np.nonzero(other >= 0)[0]
    share_ = np.zeros(len(P))
    if not len(seam) or radius <= 0:
        return share_
    size = np.full(int(src.part.max()) + 1, np.inf)
    for i in np.unique(src.part):
        q = src.p[src.part == i].reshape(-1, 3)
        size[i] = (q.max(0) - q.min(0)).min()
    R = np.zeros(len(P))
    R[seam] = np.minimum(radius, .25 * np.minimum(size[top[seam]], size[other[seam]]))
    R[bare] = np.maximum(R[bare], 2.2 * h) * (R[bare] > 0)
    near = np.full(len(P), -1, np.int64)
    near[seam] = seam
    D = np.full(len(P), np.inf)
    D[seam] = 0
    for _ in range(int(1.5 * R.max() / (.5 * h)) + 3):
        s = near[a]
        d = np.where(s >= 0, np.linalg.norm(P[b] - P[s], axis=1), np.inf)
        k = np.nonzero((d < D[b]) & (d < 1.6 * R[s]))[0]
        if not len(k):
            break
        k = k[np.lexsort((d[k], b[k]))]
        k = k[np.concatenate([[True], b[k][1:] != b[k][:-1]])]
        near[b[k]], D[b[k]] = s[k], d[k]
    t = np.where(near >= 0, D / np.maximum(R[near], 1e-9), np.inf)
    cutp = np.where(iscut, A, -1).max(1)
    metal = (pa >= 0).any(1) | bare
    rim = metal & (cutp >= 0)
    free = np.nonzero((t < 1.5) & metal)[0]
    if not len(free):
        return share_
    ids = np.zeros(len(P), bool)
    ids[free] = True
    ring = np.unique(np.concatenate([free, a[ids[b]]]))
    k2 = (A >= 0).sum(1)
    edge = rim | ((k2 >= 2) & (other < 0))
    e0, e1 = a, b
    use = ids[e0] | ids[e1] | np.isin(e1, ring)
    e0, e1 = e0[use], e1[use]
    along = np.where(rim[e1], rim[e0] & (cutp[e0] == cutp[e1]), edge[e0] | (other[e0] >= 0))
    ok = np.where(edge[e1], along, metal[e0]) & np.isin(e1, ring) & metal[e1]
    e0, e1 = e0[ok], e1[ok]
    allp = np.unique(np.concatenate([e0, e1]))
    m = len(allp)
    e0, e1 = np.searchsorted(allp, e0), np.searchsorted(allp, e1)
    X0 = P[allp]
    w = 1 / np.maximum(np.linalg.norm(X0[e0] - X0[e1], axis=1), .3 * h)
    tot = np.bincount(e1, w, m)
    cnt = np.bincount(e1, minlength=m)
    row = (cnt >= 3) | (edge[allp] & (cnt == 2))
    w = w / np.maximum(tot[e1], 1e-12) * row[e1]
    dia = row.astype(float)

    def lap(x):
        return np.stack([np.bincount(e1, w * x[e0, j], m) for j in range(3)], 1) - x * dia[:, None]

    def lapt(y):
        return np.stack([np.bincount(e0, w * y[e1, j], m) for j in range(3)], 1) - y * dia[:, None]
    tt = np.where(metal[allp], t[allp], np.inf)
    hold = 4.0 * np.clip((tt - .55) / .9, 0, 1) ** 4
    hold = np.where(tt >= 1.5, 1e3, np.where(row, hold, np.maximum(hold, 1.0))) + 1e-7
    diag0 = dia + np.bincount(e0, w * w, m)
    x = X0.copy()
    rm = np.nonzero(rim[allp] & (tt < 1.5))[0]
    lap0 = lap(X0) * np.clip((tt - .55) / .9, 0, 1)[:, None]
    goal = X0
    for step in range(3 if len(rm) else 1):
        H = hold.copy()
        if step:
            q, _n, d, _t = loc.query(x[rm], cutp[allp[rm]])
            fin = np.isfinite(d)
            goal = goal.copy()
            goal[rm[fin]] = q[fin]
            x[rm[fin]] = q[fin]
            H[rm[fin]] = 1e2
        x = _cg(lambda y: lapt(lap(y)) + y * H[:, None], lapt(lap0) + goal * H[:, None], x, (diag0 + H)[:, None])
    if len(rm):
        q, _n, d, _t = loc.query(x[rm], cutp[allp[rm]])
        fin = np.isfinite(d)
        x[rm[fin]] = q[fin]
    mv = tt < 1.5
    P[allp[mv]] = x[mv]
    share_[allp[mv]] = np.clip((1.5 - tt[mv]) / .5, 0, 1)
    wall = np.unique(a[(t[b] < 1.5) & rim[b]])
    wall = np.unique(np.concatenate([wall, a[np.isin(b, wall)]]))
    wall = wall[~metal[wall]]
    if len(wall):
        _relax(loc, P, A, F, h, 2, wall)
    return share_


def triangles(P, A, F, src):
    a, b, c, d = F.T
    p1, p2 = common(A, a, b, c), common(A, a, c, d)
    q1, q2 = common(A, a, b, d), common(A, b, c, d)

    def worst(i, j, k):
        x, y, z = P[i], P[j], P[k]
        u, v, w = y - x, z - y, x - z
        ar = np.linalg.norm(np.cross(u, v), axis=1)
        l = np.stack([np.linalg.norm(u, axis=1), np.linalg.norm(v, axis=1), np.linalg.norm(w, axis=1)], 1)
        l.sort(1)
        return ar / np.maximum(l[:, 1] * l[:, 2], 1e-18)
    s1, s2 = np.minimum(worst(a, b, c), worst(a, c, d)), np.minimum(worst(a, b, d), worst(b, c, d))
    ok1, ok2 = (p1 >= 0) & (p2 >= 0), (q1 >= 0) & (q2 >= 0)
    first = np.where(ok1 == ok2, s1 >= s2, ok1)[:, None]
    T = np.vstack([np.where(first, np.stack([a, b, c], 1), np.stack([a, b, d], 1)), np.where(first, np.stack([a, c, d], 1), np.stack([b, c, d], 1))])
    f = first[:, 0]
    pat = np.concatenate([np.where(f, p1, q1), np.where(f, p2, q2)])
    keep = (T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 0] != T[:, 2])
    return T[keep], pat[keep], int((~(ok1 | ok2)).sum())


def _heal(loc, P, A, T, pat, thin=.05, rounds=14):
    live = np.nonzero(T[:, 0] >= 0)[0]
    if not len(live):
        return 0
    t, part = T[live], pat[live]
    loose = (A >= 0).sum(1) < 2

    def shape(t):
        p = P[t]
        a, b, c = p[:, 1] - p[:, 0], p[:, 2] - p[:, 1], p[:, 0] - p[:, 2]
        n = np.cross(a, -c)
        ar = np.linalg.norm(n, axis=1)
        l = np.sort(np.stack([np.linalg.norm(a, axis=1), np.linalg.norm(b, axis=1), np.linalg.norm(c, axis=1)], 1), 1)
        return p, n, ar, ar < thin * l[:, 1] * l[:, 2]
    p, n, ar, needle = shape(t)
    want = n / np.maximum(ar, 1e-18)[:, None]
    vn = np.stack([np.bincount(t.ravel(), np.repeat(n[:, j], 3), len(P)) for j in range(3)], 1)
    vn /= np.maximum(np.linalg.norm(vn, axis=1), 1e-18)[:, None]
    odd = needle | (np.einsum("ij,ikj->ik", want, vn[t]).min(1) < .5)
    m = np.zeros(len(P), bool)
    m[t[odd].ravel()] = True
    m[t[m[t].any(1)].ravel()] = True
    i = np.nonzero((part >= 0) & m[t].any(1))[0]
    _q, m, d, _t = loc.query(p[i].mean(1), part[i])
    ok = np.isfinite(d)
    want[i[ok]] = m[ok] * np.where(loc.s.patch_cut[part[i[ok]]], -1, 1)[:, None]
    if not len(i):
        return 0
    m = np.zeros(len(P), bool)
    m[t[i].ravel()] = True
    for _ in range(3):
        k = m[t].any(1)
        m[t[k].ravel()] = True
    t, want = t[k], want[k]
    first = None
    for step in range(rounds):
        _p, n, ar, needle = shape(t)
        fold = np.einsum("ij,ij->i", n, want) < -.1 * ar
        if first is None:
            first = int(fold.sum())
        if not (fold | needle).any():
            break
        m = np.zeros(len(P), bool)
        m[t[needle].ravel()] = True
        m &= loose
        m[t[fold].ravel()] = True
        if step > rounds // 2:
            m[t[m[t].any(1) & fold].ravel()] = True
        q = t[m[t].any(1)]
        e0 = np.concatenate([q[:, 0], q[:, 1], q[:, 2], q[:, 1], q[:, 2], q[:, 0]])
        e1 = np.concatenate([q[:, 1], q[:, 2], q[:, 0], q[:, 0], q[:, 1], q[:, 2]])
        k = m[e1]
        e0, e1 = e0[k], e1[k]
        cnt = np.bincount(e1, minlength=len(P))
        i = np.nonzero(m & (cnt > 0))[0]
        M = np.stack([np.bincount(e1, P[e0, j], len(P)) for j in range(3)], 1)[i] / cnt[i][:, None]
        P[i] += .7 * (M - P[i])
    return first


def _angle_sin(p, q, r):
    ux, uy, uz = q[0] - p[0], q[1] - p[1], q[2] - p[2]
    vx, vy, vz = r[0] - p[0], r[1] - p[1], r[2] - p[2]
    n = (uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx)
    a = ux * ux + uy * uy + uz * uz
    b = vx * vx + vy * vy + vz * vz
    wx, wy, wz = ux - vx, uy - vy, uz - vz
    c = wx * wx + wy * wy + wz * wz
    lo = min(a, b, c)
    ar = math.sqrt(n[0] * n[0] + n[1] * n[1] + n[2] * n[2])
    return ar / max(math.sqrt(a * b * c / max(lo, 1e-30)), 1e-18), n


def tri_quality(P, T):
    p = P[T]
    l = np.stack([np.linalg.norm(p[:, i] - p[:, i - 1], axis=1) for i in range(3)], 1)
    ar = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1)
    l.sort(1)
    return ar / np.maximum(l[:, 1] * l[:, 2], 1e-18)


def _tidy(P, T, pat, A, goal=.34, passes=5, tiny=0.0):
    k = (A >= 0).sum(1)
    for _ in range(passes):
        live = np.nonzero(T[:, 0] >= 0)[0]
        ql = tri_quality(P, T[live])
        bad = live[ql < goal]
        if not len(bad):
            break
        bad = bad[np.argsort(ql[ql < goal])]
        m = np.zeros(len(P), bool)
        m[T[bad].ravel()] = True
        for _r in range(2):
            t = live[m[T[live]].any(1)]
            m[T[t].ravel()] = True
        full = np.zeros(len(P), bool)
        full[T[bad].ravel()] = True
        t = live[full[T[live]].any(1)]
        full[T[t].ravel()] = True
        t = live[m[T[live]].any(1)]
        tri, own = {}, {}
        for i, (a, b, c) in zip(t.tolist(), T[t].tolist()):
            tri[i] = (a, b, c)
            for x in (a, b, c):
                own.setdefault(x, set()).add(i)
        ids = np.unique(T[t])
        pos = dict(zip(ids.tolist(), P[ids].tolist()))
        kk = dict(zip(ids.tolist(), k[ids].tolist()))
        aa = {x: frozenset(v for v in r if v >= 0) for x, r in zip(ids.tolist(), A[ids].tolist())}
        pp = dict(zip(t.tolist(), pat[t].tolist()))
        moved = 0

        def cost(tris, ref):
            w = 0.0
            for x in tris:
                q, n = _angle_sin(pos[x[0]], pos[x[1]], pos[x[2]])
                if n[0] * ref[0] + n[1] * ref[1] + n[2] * ref[2] <= 0:
                    return None
                w += max(0.0, goal - q)
            return w
        for i in bad.tolist():
            if i not in tri:
                continue
            q0, n0 = _angle_sin(*(pos[x] for x in tri[i]))
            if q0 >= goal:
                continue
            best = None
            for e in range(3):
                a, b, c = tri[i][e], tri[i][(e + 1) % 3], tri[i][(e + 2) % 3]
                both = own[a] & own[b]
                if len(both) != 2:
                    continue
                j = next(x for x in both if x != i)
                d = next(x for x in tri[j] if x != a and x != b)
                nj = _angle_sin(*(pos[x] for x in tri[j]))[1]
                ref = (n0[0] + nj[0], n0[1] + nj[1], n0[2] + nj[2])
                ln = math.sqrt(ref[0] ** 2 + ref[1] ** 2 + ref[2] ** 2) or 1.0
                ref = (ref[0] / ln, ref[1] / ln, ref[2] / ln)
                if pp[i] == pp[j] and pp[i] >= 0 and not own[c] & own[d]:
                    new = [(a, d, c), (d, b, c)]
                    w1 = cost(new, ref)
                    w0 = goal - q0 + max(0.0, goal - _angle_sin(*(pos[x] for x in tri[j]))[0])
                    if w1 is not None and w0 - w1 > .01 and (best is None or w0 - w1 > best[0]):
                        best = (w0 - w1, 0, (i, j), new)
                na = {v for z in own[a] for v in tri[z]}
                nb = {v for z in own[b] for v in tri[z]}
                if len(na & nb) != 4:
                    continue
                same = math.dist(pos[a], pos[b]) < tiny
                for x, y in ((a, b), (b, a)):
                    if not (full[x] and full[y]) or not (aa[x] <= aa[y] or same and kk[x] <= kk[y]):
                        continue
                    old = own[x] - both
                    ref = [0.0, 0.0, 0.0]
                    for z in own[x]:
                        n = _angle_sin(*(pos[v] for v in tri[z]))[1]
                        ref = [ref[0] + n[0], ref[1] + n[1], ref[2] + n[2]]
                    lr = math.sqrt(ref[0] ** 2 + ref[1] ** 2 + ref[2] ** 2) or 1.0
                    new, bad_fold = [], False
                    w0 = w1 = 0.0
                    for z in own[x]:
                        q, n = _angle_sin(*(pos[v] for v in tri[z]))
                        w0 += max(0.0, goal - q)
                        if z in both:
                            continue
                        t2 = tuple(y if v == x else v for v in tri[z])
                        q2, n2 = _angle_sin(*(pos[v] for v in t2))
                        dt = n[0] * n2[0] + n[1] * n2[1] + n[2] * n2[2]
                        l1 = math.sqrt(n[0] ** 2 + n[1] ** 2 + n[2] ** 2)
                        l2 = math.sqrt(n2[0] ** 2 + n2[1] ** 2 + n2[2] ** 2)
                        if q > .1 and dt < .85 * l1 * l2 or q <= .1 and n2[0] * ref[0] + n2[1] * ref[1] + n2[2] * ref[2] < .3 * l2 * lr:
                            bad_fold = True
                            break
                        w1 += max(0.0, goal - q2)
                        new.append((z, t2))
                    if not bad_fold and old and w0 - w1 > .01 and (best is None or w0 - w1 > best[0]):
                        best = (w0 - w1, 1, (x, y, both), new)
            if best is None:
                continue
            moved += 1
            if best[1] == 0:
                for z, t2 in zip(best[2], best[3]):
                    for v in tri[z]:
                        own[v].discard(z)
                    tri[z] = t2
                for z, t2 in zip(best[2], best[3]):
                    for v in t2:
                        own[v].add(z)
                    T[z] = t2
            else:
                x, y, both = best[2]
                for z in both:
                    for v in tri[z]:
                        own[v].discard(z)
                    del tri[z]
                    T[z] = -1
                for z, t2 in best[3]:
                    tri[z] = t2
                    own[y].add(z)
                    T[z] = t2
                own[x] = set()
        if not moved:
            break


def _pair(P, T, pat, n):
    a, b = T[:n], T[n:]
    ok = (a[:, 0] >= 0) & (b[:, 0] >= 0) & (pat[:n] == pat[n:]) & (pat[:n] >= 0)
    com = (a[:, :, None] == b[:, None, :])
    ok &= com.any(2).sum(1) == 2
    i = np.nonzero(ok)[0]
    a, b = a[i], b[i]
    lone = np.argmin(com[i].any(2), 1)
    lb = np.argmin(com[i].any(1), 1)
    r = np.arange(len(i))
    Q = np.stack([a[r, (lone + 1) % 3], b[r, lb], a[r, (lone + 2) % 3], a[r, lone]], 1)
    p = P[Q]
    e = np.roll(p, -1, 1) - p
    ln = np.linalg.norm(e, axis=2)
    e /= np.maximum(ln, 1e-12)[:, :, None]
    cs = np.abs(np.einsum("ijk,ijk->ij", e, np.roll(e, 1, 1)))
    n1, n2 = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), np.cross(p[:, 2] - p[:, 0], p[:, 3] - p[:, 0])
    fl = np.einsum("ij,ij->i", n1, n2) / np.maximum(np.linalg.norm(n1, axis=1) * np.linalg.norm(n2, axis=1), 1e-18)
    good = (cs.max(1) < .77) & (fl > .98)
    used = i[good]
    left = T[:, 0] >= 0
    left[used] = left[used + n] = False
    return Q[good], pat[used], T[left], pat[left]


class Surface:
    def __init__(self, verts, quads, tris, sharp, info):
        self.verts, self.quads, self.tris, self.sharp, self.info = verts, quads, tris, sharp, info

    def triangles(self):
        q = self.quads
        return np.vstack([q[:, [0, 1, 2]], q[:, [0, 2, 3]], self.tris]) if len(q) else self.tris

    def mesh(self):
        return MeshData(self.verts, [self.quads, self.tris])


def pick_step(size, step, cells=MAX_CELLS, area=0.0, points=0):
    if points:
        step = max(step, math.sqrt(1.35 * area / points))
    while np.prod(np.ceil(np.asarray(size) / step) + 5) > cells:
        step *= 1.04
    return step


def _sharp_edges(P, T, pat, seam, patch_cut, limit=12.0):
    n = len(P)
    e = np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    f = np.tile(np.arange(len(T)), 3)
    s = np.sort(e, 1)
    key = s[:, 0] * n + s[:, 1]
    o = np.argsort(key, kind="stable")
    k = key[o]
    i = np.nonzero(k[1:] == k[:-1])[0]
    fa, fb, E = f[o[i]], f[o[i + 1]], s[o[i]]
    m = pat[fa] != pat[fb]
    fa, fb, E = fa[m], fb[m], E[m]
    if not len(E):
        return np.zeros((0, 2), np.int64)
    p = P[T]
    fn = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    base = int(pat.max()) + 2
    vk = (T * base + (pat + 1)[:, None]).ravel()
    uq, inv = np.unique(vk, return_inverse=True)
    inv = inv.reshape(-1)
    N = np.stack([np.bincount(inv, np.repeat(fn[:, j], 3), len(uq)) for j in range(3)], 1)
    N /= np.maximum(np.linalg.norm(N, axis=1), 1e-18)[:, None]

    def side(v, face):
        return N[np.searchsorted(uq, v * base + pat[face] + 1)]
    cs = [np.einsum("ij,ij->i", side(E[:, c], fa), side(E[:, c], fb)) for c in (0, 1)]
    ang = np.degrees(np.arccos(np.clip((cs[0] + cs[1]) / 2, -1, 1)))
    for _ in range(3):
        w = np.bincount(E.ravel(), np.repeat(ang, 2), n) / np.maximum(np.bincount(E.ravel(), minlength=n), 1)
        ang = (ang + w[E[:, 0]] + w[E[:, 1]]) / 3
    ca, cb = (pat[fa] >= 0) & patch_cut[pat[fa]], (pat[fb] >= 0) & patch_cut[pat[fb]]
    return E[(ang > limit) & (ca | cb | (seam[E].min(1) < .5))]


def _dust(P, Q, L, sharp, h):
    T = np.vstack([Q[:, [0, 1, 2]], Q[:, [0, 2, 3]], L])
    lab, n = components(T, len(P))
    if n < 2:
        return Q, L, sharp, 0
    vol = np.abs(shell_volumes(P, T, lab, n))
    bad = vol < max(12 * h ** 3, .002)
    bad[np.argmax(vol)] = False
    if not bad.any():
        return Q, L, sharp, 0
    ok = ~bad[lab]
    Q, L = Q[ok[:len(Q)]], L[ok[2 * len(Q):]]
    live = np.zeros(len(P), bool)
    live[Q.ravel()] = True
    live[L.ravel()] = True
    return Q, L, sharp[live[sharp].all(1)], int(bad.sum())


def unify(groups, step=.06, fillet=.12, rounds=3, cells=MAX_CELLS, points=0, tell=None):
    tell = tell or (lambda x: None)
    ends = np.vstack([[m.verts.min(0), m.verts.max(0)] for a, _ in groups for m in a])
    lo, hi = ends.min(0), ends.max(0)
    area = sum(float(tri_normals(m.verts, m.tris())[1].sum()) for a, _ in groups for m in a) if points else 0.0
    h = pick_step(hi - lo, step, cells, area, points)
    src = Sources(groups, .7 * h)
    org = lo - h * 2.371
    dims = tuple(int(x) for x in np.ceil((hi - org) / h) + 3)
    tell(.05)
    P, _N, A, F, open_rays = _extract(src, h, dims, org)
    if not len(F):
        raise GeometryError("После вырезов от детали ничего не осталось")
    tell(.25)
    loc = Locator(src, .9 * h, near=.3 * h)
    _snap(loc, P, A, np.arange(len(P)), h)
    _drop_parallel(loc, P, A)
    tell(.45)
    _level(P, A, F)
    _relax(loc, P, A, F, h, rounds)
    _level(P, A, F)
    tell(.75)
    share_ = _fillet(src, loc, P, A, F, h, fillet)
    tell(.85)
    T, pat, _miss = triangles(P, A, F, src)
    n = len(F)
    if len(T) != 2 * n:
        raise GeometryError("Сетка решётки повреждена")
    miss = np.nonzero(pat < 0)[0]
    pat[miss] = A[T[miss], 0].max(1)
    folds = _heal(loc, P, A, T, pat)
    _tidy(P, T, pat, A, tiny=.03 * h)
    _heal(loc, P, A, T, pat)
    live = T[:, 0] >= 0
    sharp = _sharp_edges(P, T[live], pat[live], share_, src.patch_cut)
    Q, _qp, L, _lp = _pair(P, T, pat, n)
    tell(.95)
    Q, L, sharp, lost = _dust(P, Q, L, sharp, h)
    used = np.zeros(len(P), bool)
    used[Q.ravel()] = True
    used[L.ravel()] = True
    new = np.cumsum(used) - 1
    P, Q, L, sharp = P[used], new[Q], new[L], new[sharp]
    s = Surface(P, Q, L, sharp, {})
    s.info = {"step": h, "open": open_rays, "points": len(P), "quads": len(Q), "tris": len(L), "fillet": int((share_ > 0).sum()), "dust": lost, "folds": folds,
              "rays": int(dims[0] * dims[1] + dims[1] * dims[2] + dims[0] * dims[2])}
    return s


def inflate(v, t, d):
    v, t, _ = topology(v, t)
    n, _a = tri_normals(v, t)
    p = v[t]
    out = np.zeros_like(v)
    for k in range(3):
        a, b = p[:, (k + 1) % 3] - p[:, k], p[:, (k + 2) % 3] - p[:, k]
        c = np.sum(a * b, 1) / np.maximum(np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1), 1e-15)
        np.add.at(out, t[:, k], n * np.arccos(np.clip(c, -1, 1))[:, None])
    ln = np.linalg.norm(out, axis=1)
    out /= np.where(ln < 1e-12, 1, ln)[:, None]
    cos = np.ones(len(v))
    for k in range(3):
        np.minimum.at(cos, t[:, k], np.sum(out[t[:, k]] * n, 1))
    return v + out * (d / np.clip(cos, .5, 1.0))[:, None], t


class Group:
    def __init__(self, solids, cutters=(), plain=None, fuse=True, exact=(), copies=None):
        self.copies = None if copies is None else np.asarray(copies, float)
        self.solids, self.cutters, self.fuse, self.exact = list(solids), list(cutters) + list(exact), fuse, list(exact)
        self.plain = list(plain) if plain is not None and len(plain) == len(self.solids) else self.solids


def _inside_nodes(meshes, step):
    V, T, O, base = [], [], [], 0
    for i, m in enumerate(meshes):
        t = m.tris()
        V.append(m.verts)
        T.append(t + base)
        O.append(np.full(len(t), i))
        base += len(m.verts)
    v, t, own = np.vstack(V), np.vstack(T), np.concatenate(O)
    lo, hi = v.min(0), v.max(0)
    while np.prod((hi - lo) / step + 3) > 4e7:
        step *= 1.1
    org = lo - step * 1.371
    d = np.ceil((hi - org) / step).astype(np.int64) + 2
    line, z, sg, f, _u, _w = _rays(v[t], t, org, step, d[0], d[1])
    o = np.lexsort((z - sg * 2e-6, line, own[f]))
    line, z, sg, mid = line[o], z[o], sg[o], own[f[o]]
    a = np.nonzero((np.cumsum(sg)[:-1] > 0) & (line[1:] == line[:-1]) & (mid[1:] == mid[:-1]))[0]
    k0 = np.ceil((z[a] - org[2]) / step).astype(np.int64)
    n = np.maximum(np.floor((z[a + 1] - org[2]) / step).astype(np.int64) - k0 + 1, 0)
    i, k = _ragged(n)
    return line[a][i] * int(d[2] + 2) + k0[i] + k, mid[a][i]


def touching(meshes, step=.12, need=None):
    n = len(meshes)
    if n < 2:
        return
    lo, hi = np.stack([m.verts.min(0) for m in meshes]), np.stack([m.verts.max(0) for m in meshes])
    node, mid = _inside_nodes(meshes, step)
    o = np.lexsort((mid, node))
    node, mid = node[o], mid[o]
    same = np.nonzero((node[1:] == node[:-1]) & (mid[1:] != mid[:-1]))[0]
    out = {(int(a), int(b)) for a, b in np.unique(np.stack([mid[same], mid[same + 1]], 1), axis=0)} if len(same) else set()
    yield from sorted(out)
    for i in range(n):
        near = np.nonzero((lo[i] <= hi[i + 1:]).all(1) & (hi[i] >= lo[i + 1:]).all(1))[0] + i + 1
        for j in near.tolist():
            if (i, j) in out or need is not None and not need(i, j):
                continue
            a, b = meshes[i], meshes[j]
            l, u = np.maximum(lo[i], lo[j]) - 1e-3, np.minimum(hi[i], hi[j]) + 1e-3
            ta, tb = a.tris(), b.tris()
            ta = ta[((a.verts[ta].min(1) <= u) & (a.verts[ta].max(1) >= l)).all(1)]
            tb = tb[((b.verts[tb].min(1) <= u) & (b.verts[tb].max(1) >= l)).all(1)]
            if len(ta) and len(tb):
                x = intersecting_pairs(np.vstack([a.verts, b.verts]), np.vstack([ta, tb + len(a.verts)]))
                if len(x) and ((x[:, 0] < len(ta)) != (x[:, 1] < len(ta))).any():
                    yield i, j


def _dense(m, step):
    a = tri_normals(m.verts, m.tris())[1]
    return float(a.sum()) < .55 * step * step * len(a)


def clusters(groups, step=0.0):
    items = [(g, i, m) for g, x in enumerate(groups) for i, m in enumerate(x.plain)]
    cuts = [(g, m) for g, x in enumerate(groups) for m in x.cutters]
    n = len(items)
    p = list(range(n))

    def find(i):
        while p[i] != i:
            p[i] = p[p[i]]
            i = p[i]
        return i
    hit = {}

    def need(a, b):
        if b < n:
            return find(a) != find(b) and groups[items[a][0]].fuse and groups[items[b][0]].fuse
        return a < n and items[a][0] == cuts[b - n][0]
    for a, b in touching([m for _, _, m in items] + [m for _, m in cuts], need=need):
        if b < n:
            if groups[items[a][0]].fuse and groups[items[b][0]].fuse:
                p[find(a)] = find(b)
        elif a < n and items[a][0] == cuts[b - n][0]:
            hit.setdefault(a, set()).add(b - n)
    out = {}
    for i in range(n):
        out.setdefault(find(i), []).append(i)
    res = []
    for ids in out.values():
        work = len(ids) > 1 or bool(hit.get(ids[0]))
        gs = []
        for g in sorted({items[i][0] for i in ids}):
            mine = [i for i in ids if items[i][0] == g]
            cs = sorted(set().union(*[hit.get(i, set()) for i in mine]))
            pick = [items[i][2] if not work or step and _dense(items[i][2], step) else groups[g].solids[items[i][1]] for i in mine]
            gs.append((pick, [cuts[c][1] for c in cs]))
        res.append((gs, work))
    return res


def _loose_copies(groups):
    base = [g for g in groups if g.copies is None]
    links = [g for g in groups if g.copies is not None]
    if not links:
        return base, []
    box = [(m.verts.min(0), m.verts.max(0)) for g in base for m in g.plain + g.cutters]
    out = []
    for g in links:
        v = np.vstack([m.verts for m in g.plain])
        c = np.array([[x, y, z, 1.0] for x in (v[:, 0].min(), v[:, 0].max()) for y in (v[:, 1].min(), v[:, 1].max()) for z in (v[:, 2].min(), v[:, 2].max())])
        w = np.einsum("kij,nj->kni", g.copies[:, :3], c)
        lo, hi = w.min(1), w.max(1)
        near = np.zeros(len(lo), bool)
        for a, b in box:
            near |= ((lo <= b) & (hi >= a)).all(1)
        for m in g.copies[near]:
            base.append(Group([x.transformed(m) for x in g.solids], g.cutters and [x.transformed(m) for x in g.cutters], [x.transformed(m) for x in g.plain], g.fuse))
        if (~near).any():
            out.append((g, g.copies[~near]))
    return base, out


def assemble(groups, step=.06, fillet=.12, cells=MAX_CELLS, points=0, tell=None, grow=0.0):
    tell = tell or (lambda x: None)
    base, links = _loose_copies(groups)
    done, plain, count = _pieces(base, step, fillet, cells, points, (lambda x: tell(x * .5)) if links else tell, grow) if base else ([], [], 0)
    for i, (g, mats) in enumerate(links):
        k = len(mats)
        d, p, c = _pieces([Group(g.solids, g.cutters, g.plain, g.fuse)], step, fillet, cells, max(points // k, 9000) if points else 0,
                          lambda x, i=i: tell(.5 + .5 * (i + x) / len(links)), grow)
        for x in d:
            v = np.einsum("kij,nj->kni", mats[:, :3, :3], x.verts) + mats[:, None, :3, 3]
            off = (np.arange(k) * len(x.verts))[:, None, None]
            done.append(Surface(v.reshape(-1, 3), (x.quads[None] + off).reshape(-1, 4), (x.tris[None] + off).reshape(-1, 3), (x.sharp[None] + off).reshape(-1, 2), x.info))
        plain += [tile(m, mats) for m in p]
        count += c * k
    return _join(done, plain, count)


def _pieces(groups, step, fillet, cells, points, tell, grow):
    cl = clusters(groups, step)
    if grow:
        def fat(m, d):
            return MeshData(*inflate(m.verts, m.tris(), d))
        keep = {id(m) for g in groups for m in g.exact}
        cl = [([([fat(m, grow) for m in a], [m if id(m) in keep else fat(m, -grow) for m in c]) for a, c in gs], work) for gs, work in cl]
    done, plain = [], []
    todo = [gs for gs, work in cl if work]
    weight = [sum(float(np.prod(np.ptp(m.verts, axis=0) + 1)) for m in gs[0][0]) for gs in todo]
    at, full = 0.0, sum(weight) or 1.0
    for gs, w in zip(todo, weight):
        free = [m for a, c in gs if not c for m in a]
        gs = [(a, c) for a, c in gs if c] + ([(free, [])] if free else [])
        share = int(max(points * w / full, min(points, 60_000)))
        done.append(unify(gs, step, fillet, cells=cells, points=share, tell=lambda x, b=at, k=w: tell((b + x * k) / full)))
        at += w
    for gs, work in cl:
        if not work:
            plain += [m for a, _ in gs for m in a]
    return done, plain, len(cl)


def _join(done, plain, count):
    V, Q, L, E, base = [], [], [], [], 0
    for s in done:
        V.append(s.verts)
        Q.append(s.quads + base)
        L.append(s.tris + base)
        E.append(s.sharp + base)
        base += len(s.verts)
    soft = base
    for m in plain:
        V.append(m.verts)
        for q in m.polys:
            if q.shape[1] == 4:
                Q.append(q + base)
            elif q.shape[1] == 3:
                L.append(q + base)
            else:
                L += [q[:, [0, i, i + 1]] + base for i in range(1, q.shape[1] - 1)]
        base += len(m.verts)
    if not V:
        raise GeometryError("Нет деталей для сборки")
    Z4, Z3, Z2 = np.zeros((0, 4), np.int64), np.zeros((0, 3), np.int64), np.zeros((0, 2), np.int64)
    s = Surface(np.vstack(V), np.vstack([Z4] + Q), np.vstack([Z3] + L), np.vstack([Z2] + E), {})
    s.info = {"pieces": count, "plain": len(plain), "soft": soft, "step": max([x.info["step"] for x in done], default=0.0),
              "open": sum(x.info["open"] for x in done) / max(sum(x.info["rays"] for x in done), 1),
              "dust": sum(x.info["dust"] for x in done), "folds": sum(x.info["folds"] for x in done), "fillet": sum(x.info["fillet"] for x in done)}
    return s


def detail(meshes, step):
    area = count = 0.0
    for m in meshes:
        a = tri_normals(m.verts, m.tris())[1]
        area += float(a.sum())
        count += len(a)
    return float(np.clip(math.sqrt(area / max(count, 1) / (.55 * step * step)), 1.0, 2.5))


def smoothness(verts, tris, sharp):
    q = tri_quality(verts, tris)
    n, _a = tri_normals(verts, tris)
    e = np.sort(np.vstack([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]]), 1).astype(np.int64)
    k = e[:, 0] * len(verts) + e[:, 1]
    o = np.argsort(k, kind="stable")
    i = np.nonzero(k[o][1:] == k[o][:-1])[0]
    a, b, k = o[i] % len(tris), o[i + 1] % len(tris), k[o[i]]
    if len(sharp):
        s = np.sort(np.asarray(sharp, np.int64), 1)
        m = ~np.isin(k, s[:, 0] * len(verts) + s[:, 1])
        a, b = a[m], b[m]
    bend = np.degrees(np.arccos(np.clip(np.einsum("ij,ij->i", n[a], n[b]), -1, 1)))
    return {"angle": float(np.degrees(np.arcsin(min(1.0, q.min())))), "narrow": 100 * float((q < math.sin(math.radians(10))).mean()),
            "bend": float(np.percentile(bend, 99.9)), "worst": float(bend.max())}
