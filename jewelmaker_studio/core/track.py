import math

import numpy as np

from .analysis import RayCaster
from .geometry import MeshData
from .math_utils import TAU, GeometryError, arc_lengths, basis, frames, unit


class Tube:
    def __init__(self, angles, center, closed, up, sec, twist=None, holes=()):
        self.a, self.c, self.closed = np.asarray(angles, float), np.asarray(center, float), closed
        self.t, self.u, self.b = frames(self.c, closed, up)
        self.tw = np.zeros(len(self.c)) if twist is None else np.asarray(twist, float)
        self.turns = 0.0 if twist is None else (self.tw[-1] - self.tw[0]) / (self.a[-1] - self.a[0]) * TAU
        self.holes = list(holes)
        self.sec = np.asarray(sec, float)
        e = np.roll(self.sec, -1, 0) - self.sec
        n = unit(np.stack([e[:, 1], -e[:, 0]], 1))
        if np.sum(self.sec[:, 0] * np.roll(self.sec[:, 1], -1) - np.roll(self.sec[:, 0], -1) * self.sec[:, 1]) < 0:
            n = -n
        self.en = n
        p = np.roll(n, 1, 0)
        soft = np.sum(p * n, 1) > math.cos(math.radians(35))
        v = unit(p + n)
        self.v0 = np.where(soft[:, None], v, n)
        self.v1 = np.where(np.roll(soft, -1)[:, None], np.roll(v, -1, 0), n)

    def wrap(self, a):
        a = np.asarray(a, float)
        if self.closed:
            return a
        m = (self.a[0] + self.a[-1]) / 2
        return np.mod(a - m + math.pi, TAU) + m - math.pi

    def twist(self, a):
        x = self.wrap(a)
        return self.tw[0] + self.turns / TAU * (x - self.a[0])

    def _row(self, a):
        if self.closed:
            x = np.mod(np.asarray(a, float) - self.a[0], TAU) + self.a[0]
            g = np.append(self.a, self.a[0] + TAU)
            wrap = lambda z: np.vstack([z, z[:1]])
            tw = np.append(self.tw, self.tw[0] + self.turns)
        else:
            x, g, wrap, tw = np.clip(self.wrap(a), self.a[0], self.a[-1]), self.a, lambda z: z, self.tw
        f = lambda z: np.stack([np.interp(x, g, wrap(z)[:, i]) for i in range(3)], 1)
        return f(self.c), unit(f(self.u)), unit(f(self.b)), np.interp(x, g, tw)

    def reach(self):
        return float(np.linalg.norm(self.sec, axis=1).max())

    def at(self, a, side=0.0, phi=0.0):
        a = np.asarray(a, float)
        side, phi = np.broadcast_to(np.asarray(side, float), a.shape), np.broadcast_to(np.asarray(phi, float), a.shape)
        c, u, b, tw = self._row(a)
        w = phi - tw
        d = np.stack([np.cos(w), np.sin(w)], 1)
        o = -side[:, None] * np.stack([-d[:, 1], d[:, 0]], 1)
        p, q = self.sec, np.roll(self.sec, -1, 0)
        e = q - p
        den = d[:, None, 0] * e[None, :, 1] - d[:, None, 1] * e[None, :, 0]
        r = p[None] - o[:, None]
        safe = np.where(np.abs(den) < 1e-12, 1.0, den)
        s = (r[..., 0] * e[None, :, 1] - r[..., 1] * e[None, :, 0]) / safe
        k = (r[..., 0] * d[:, None, 1] - r[..., 1] * d[:, None, 0]) / safe
        s = np.where((np.abs(den) > 1e-12) & (k >= -1e-9) & (k <= 1 + 1e-9), s, -np.inf)
        i = np.argmax(s, 1)
        j = np.arange(len(a))
        ok = np.isfinite(s[j, i])
        if not self.closed:
            ok &= (self.wrap(a) >= self.a[0] - 1e-9) & (self.wrap(a) <= self.a[-1] + 1e-9)
        x2 = o + d * np.where(ok, s[j, i], 0)[:, None]
        k = np.clip(k[j, i], 0, 1)[:, None]
        n2 = unit(self.v0[i] * (1 - k) + self.v1[i] * k)

        def place(z, cc, uu, bb, ww):
            cs, sn = np.cos(ww), np.sin(ww)
            return cc + (z[:, 0] * cs - z[:, 1] * sn)[:, None] * uu + (z[:, 0] * sn + z[:, 1] * cs)[:, None] * bb
        P = place(x2, c, u, b, tw)
        h = 1e-4
        D = place(x2, *self._row(a + h)) - place(x2, *self._row(a - h))
        zero = np.zeros_like(c)
        flat = place(n2, zero, u, b, tw)
        E = place(np.stack([-n2[:, 1], n2[:, 0]], 1), zero, u, b, tw)
        N = unit(np.cross(E, D))
        N *= np.where(np.sum(N * flat, 1) < 0, -1, 1)[:, None]
        return P, N, u, ok


class Skin:
    def __init__(self, v, t):
        from .solid import Sources
        self.src = Sources([([MeshData(v, t)], [])])
        self.ray = RayCaster(self.src.v, self.src.t)
        self.far = float(np.hypot(self.src.v[:, 0], self.src.v[:, 2]).max()) + 1
        self.closed, self.turns, self.holes = True, 0.0, []

    def wrap(self, a):
        return np.asarray(a, float)

    def twist(self, a):
        return 0.0 * np.asarray(a, float)

    def _hit(self, o, d, limit=1e9):
        from .solid import curved
        dist, f, u, w = self.ray.first(o, d, limit)
        ok = f >= 0
        f = np.maximum(f, 0)
        c = o + unit(d) * np.where(ok, dist, 0)[:, None]
        b = np.stack([1 - u - w, u, w], 1)
        n = unit(np.einsum("ij,ijk->ik", b, self.src.cn[f]))
        return np.where(ok[:, None], curved(c, self.src.p[f], self.src.cn[f], b), c), n, ok

    def drop(self, P):
        P = np.asarray(P, float)
        o = np.column_stack([P[:, :2], np.full(len(P), self.src.v[:, 2].max() + 1)])
        return self._hit(o, np.tile([0.0, 0.0, -1.0], (len(P), 1)))

    def _center(self, a, U):
        o = U * self.far
        r = np.full(len(a), np.nan)
        for i, (t, s) in enumerate(self.ray.hits(o, -U, self.far * 1.0)):
            e = np.nonzero(s > 0)[0]
            if len(t) and len(e):
                r[i] = self.far - (t[0] + t[e[0]]) / 2
        return r

    def at(self, a, side=0.0, phi=0.0):
        a = np.asarray(a, float)
        side, phi = np.broadcast_to(np.asarray(side, float), a.shape), np.broadcast_to(np.asarray(phi, float), a.shape)
        U = np.stack([np.sin(a), 0 * a, np.cos(a)], 1)
        Y = np.array([0.0, 1.0, 0.0])
        if not np.any(phi):
            o = U * self.far + side[:, None] * Y
            P, N, ok = self._hit(o, -U, self.far)
            return P, N, U, ok
        r = self._center(a, U)
        ok = np.isfinite(r)
        d = np.cos(phi)[:, None] * U - np.sin(phi)[:, None] * Y
        s = np.sin(phi)[:, None] * U + np.cos(phi)[:, None] * Y
        c = U * np.where(ok, r, 0)[:, None] + side[:, None] * s
        big = float(np.ptp(self.src.v, axis=0).max())
        reach = min(big, self.far)
        lim = np.minimum(reach, np.where(ok, np.maximum(r, 1), 1) * .9)
        P, N, hit = self._hit(c + d * lim[:, None], -d, lim)
        return P, N, U, ok & hit


def _walk(P, L, start, pitch):
    out, s = [start], start
    p = np.array([np.interp(s, L, P[:, i]) for i in range(3)])
    j = int(np.searchsorted(L, s, "right"))
    while j < len(P):
        d = np.linalg.norm(P[j:] - p, axis=1)
        k = np.nonzero(d >= pitch)[0]
        if not len(k):
            break
        i = j + int(k[0])
        a, b = (P[i - 1], L[i - 1]) if i > j else (p, s)
        lo, hi = 0.0, 1.0
        for _ in range(30):
            m = (lo + hi) / 2
            if np.linalg.norm(a + (P[i] - a) * m - p) < pitch:
                lo = m
            else:
                hi = m
        s = b + (L[i] - b) * hi
        p = a + (P[i] - a) * hi
        out.append(s)
        j = i
    return np.array(out)


def _runs(ok):
    k = np.nonzero(np.diff(np.concatenate([[0], ok.astype(int), [0]])))[0]
    return [(int(a), int(b) - 1) for a, b in zip(k[::2], k[1::2]) if b - a > 1]


def lay(track, a0, a1, size, gap, rows=1, row_size=None, stagger=False, count=0, side=0.0, spiral=False, turns=0.0, phase=0.0, strands=1,
        sector=math.radians(80), total=0):
    row_size = size if row_size is None else row_size
    pitch = size + gap
    if pitch <= 0:
        raise GeometryError("Отрицательный зазор больше самого камня")
    span = a1 - a0
    if span <= 0:
        raise GeometryError("Конечный угол должен быть больше начального")
    full = span >= TAU - 1e-4
    rate, mid = (turns or track.turns) / TAU, (a0 + a1) / 2
    edge = row_size * .5
    hexa = stagger and rows > 1 and abs(row_size - size) < .02 * size
    dy = (row_size + gap) * (math.sqrt(3) / 2 if hexa else 1)
    offs = [side + (r - (rows - 1) / 2) * dy for r in range(rows)]
    lanes = [phase + TAU * j / strands for j in range(strands)] if spiral else [None]
    lim = math.cos(min(sector, math.pi))
    out, notes, lost, group = [], [], 0, 0

    def phi(a, lane):
        return 0.0 if lane is None else lane + (rate * track.wrap(a) if turns else track.twist(a))

    def probe(a, y, lane):
        P, N, U, ok = track.at(a, y, phi(a, lane))
        good = ok & (np.sum(N * U, 1) >= lim - 1e-9)
        for e in (-edge, edge):
            good &= track.at(a, y + e, phi(a, lane))[3]
        for h, w in track.holes:
            da = np.abs((a - h + math.pi) % TAU - math.pi)
            r = np.linalg.norm(P, axis=1)
            good &= da * r > w + size / 2
        return P, N, U, good
    for lane in lanes:
        n = int(np.clip(260 * (1 + abs(rate) * TAU * .35 * spiral) * span / TAU * max(1, 1.5 / pitch), 121, 2400))
        a = np.linspace(a0, a1, n, endpoint=not full)
        best = None
        for y in dict.fromkeys([offs[0], offs[-1], side]):
            P, _N, _U, good = probe(a, y, lane)
            if good.sum() < 2:
                continue
            ln = float(np.linalg.norm(np.diff(P, axis=0), axis=1)[good[1:] & good[:-1]].sum()) / max(1, good.sum())
            if best is None or ln < best[0] - 1e-9:
                best = (ln, P, good)
        if best is None:
            lost += 1
            continue
        _ln, P, good = best
        rings = []

        def rows_of(k, closed):
            return sum(k - (1 if stagger and r % 2 and not closed else 0) for r in range(rows))
        ring = full and good.all()
        runs = _runs(good)
        if full and not ring and len(runs) > 1 and good[0] and good[-1]:
            i, j = runs[0], runs.pop()
            a = np.concatenate([a[j[0]:] - TAU, a[:j[0]]])
            P = np.vstack([P[j[0]:], P[:j[0]]])
            m = n - j[0]
            runs = [(0, i[1] + m)] + [(x + m, y + m) for x, y in runs[1:]]
        own = next(((i, j) for i, j in runs if a[i] <= mid <= a[j]), None) if total and len(lanes) == 1 else None
        if own:
            i, j = own
            Q, L, aa = P[i:j + 1], arc_lengths(P[i:j + 1]), a[i:j + 1]
            top = len(_walk(Q, L, 0.0, pitch)) - int(ring)
            k = next((x for x in range(1, top + 1) if rows_of(x, False) >= total), 0)
            if k:
                c = float(np.interp(mid, aa, L))
                lo = max(0.0, min(c - (k - 1) / 2 * pitch, L[-1] - (k - 1) * pitch))
                for _ in range(3):
                    s = _walk(Q, L, lo, pitch)[:k]
                    lo = float(np.clip(lo + c - (s[0] + s[-1]) / 2, 0.0, max(0.0, L[-1] - (s[-1] - s[0]))))
                while True:
                    s = _walk(Q, L, lo, pitch)[:k]
                    if len(s) == k or lo <= 0:
                        break
                    lo = max(0.0, lo - .05 * pitch)
                rings.append((np.interp(s, L, aa), False, np.interp((s[1:] + s[:-1]) / 2, L, aa)))
        if rings:
            pass
        elif ring:
            Q, L = np.vstack([P, P[:1]]), arc_lengths(P, True)
            k = count or len(_walk(Q, L, 0.0, pitch))
            aa = np.append(a, a[0] + TAU)
            while k > 1:
                s = np.arange(k) * L[-1] / k
                x = np.stack([np.interp(s, L, Q[:, i]) for i in range(3)], 1)
                if count or np.linalg.norm(x - np.roll(x, -1, 0), axis=1).min() >= pitch - 1e-3 * size:
                    break
                k -= 1
            rings.append((np.interp(np.arange(k) * L[-1] / k, L, aa), True, np.interp((np.arange(k) + .5) * L[-1] / k, L, aa)))
        else:
            tot = sum(arc_lengths(P[i:j + 1])[-1] for i, j in runs)
            for i, j in runs:
                Q, L, aa = P[i:j + 1], arc_lengths(P[i:j + 1]), a[i:j + 1]
                if count:
                    k = count if len(runs) == 1 else max(1, round(count * L[-1] / tot))
                    s = np.linspace(0, L[-1], k) if k > 1 else np.array([L[-1] / 2])
                else:
                    s = _walk(Q, L, 0.0, pitch)
                    s = _walk(Q, L, (L[-1] - s[-1]) / 2, pitch)[:len(s)]
                rings.append((np.interp(s, L, aa), False, np.interp((s[1:] + s[:-1]) / 2, L, aa)))
        for an, _closed, odd in rings:
            for r, y in enumerate(offs):
                x = odd if stagger and r % 2 else an
                if not len(x):
                    continue
                P, N, U, good = probe(x, y, lane)
                h = 1e-3
                T = track.at(x + h, y, phi(x + h, lane))[0] - track.at(x - h, y, phi(x - h, lane))[0]
                lost += int((~good).sum())
                for i in np.nonzero(good)[0]:
                    out.append((basis(P[i], N[i], T[i]), float((x[i] - a0) / span), group))
                group += 1
    if not out:
        raise GeometryError("На изделии не нашлось места: проверьте дугу, размер камня и сдвиг поперёк")
    if total:
        if len(out) > total:
            far = sorted(range(len(out)), key=lambda i: -abs(out[i][1] - .5))[:len(out) - total]
            out, lost = [x for i, x in enumerate(out) if i not in set(far)], 0
        elif len(out) < total:
            notes.append(f"Помещается только {len(out)} из {total}: уменьшите камень, зазор или добавьте ряд")
    if lost:
        notes.append(f"Мест за краем изделия не создано: {lost}. Уменьшите число рядов, размер камня или дугу")
    return out, notes
