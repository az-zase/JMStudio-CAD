import math
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from ..core import polygon as pg
from ..gems import cuts
from ..gems.cuts import SAME
from . import norms
from ..core.geometry import circle2, loft, rect2, sweep
from ..core.math_utils import TAU, GeometryError, arc_lengths, basis, catmull, path_length, sample_at, unit
from ..core.params import Anchor, Build, cnt, curve_points, deg, enum, flag, generator, mm, pct, src


@dataclass
class Gem:
    outline: np.ndarray
    crown: float
    pavilion: float
    girdle: float
    z0: float = 0.0
    belly: tuple = ()
    keel: bool = False
    tip: tuple = None

    @property
    def size(self):
        return np.ptp(self.outline, axis=0)


def stone_size(p):
    return p["stone_w"], p["stone_w"] if p["cut"] in SAME else p["stone_l"]


def nominal_gem(cut, w, l, n=48):
    c, p = cuts.proportions(cut)
    m = min(w, l)
    shape = cuts.cut_shape(cut)
    belly, keel, tip = _shape_of(cut, round(max(l, .1) / max(w, .1), 2))
    return Gem(pg.outline("CIRCLE" if shape == "OVAL" and abs(w - l) < 1e-9 else shape, w, l, n), c * m, p * m, cuts.girdle_h(m), 0.0,
               belly, keel, (tip[0] * w, tip[1] * w))


def pav_depth(gem, k):
    x = [0.0] + [1 - a for a, _ in gem.belly] + [1.0]
    return gem.pavilion * float(np.interp(1 - k, x, [0.0] + [b for _, b in gem.belly] + [1.0]))


def pav_scale(gem, depth):
    y = [0.0] + [b for _, b in gem.belly] + [1.0]
    return 1 - float(np.interp(depth / max(gem.pavilion, 1e-6), y, [0.0] + [1 - a for a, _ in gem.belly] + [1.0]))


def section(gem, k, outline=None):
    o = gem.outline if outline is None else outline
    c = o.mean(0) if gem.tip is None else np.array(gem.tip)
    e = np.ptp(o, axis=0)
    return c + (o - c) * ([1 - (1 - k) * e.min() / e[0], 1 - (1 - k) * e.min() / e[1]] if gem.keel else k)


def _pavilion(v, gem):
    bottom = v[v[:, 2] < v[:, 2].min() + .02 * gem.pavilion]
    e = gem.size
    span = np.ptp(bottom[:, :2], axis=0).max()
    gem.tip = tuple(float(x) for x in (bottom[:, :2].min(0) + bottom[:, :2].max(0)) / 2)
    gem.keel = bool(.12 * e.max() < span < .8 * e.max() and e.max() > e.min() * 1.05)
    low = v[v[:, 2] < -gem.girdle * .6]
    if len(low) < 3 or gem.pavilion <= gem.girdle:
        return gem
    ks = np.linspace(1, .02, 50)
    y = np.clip((-low[:, 2] - gem.girdle / 2) / (gem.pavilion - gem.girdle / 2), 0, 1)
    x = np.zeros(len(low))
    for k in ks:
        x[pg.points_in_polygon(low[:, :2], section(gem, k + .004))] = 1 - k
    P = np.vstack([[[0, 0], [1, 1]], np.column_stack([x, y])])
    P = P[np.lexsort((P[:, 1], P[:, 0]))]
    h = []
    for p in P:
        while len(h) > 1 and (h[-1][0] - h[-2][0]) * (p[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (p[0] - h[-2][0]) >= -1e-9:
            h.pop()
        h.append(p)
    q = [(float(1 - max(a, .005)), float(b)) for a, b in h if b - a > .03 and a < .97]
    while len(q) > 3:
        q.pop(min(range(len(q)), key=lambda i: q[i][1] + q[i][0]))
    gem.belly = tuple(q)
    return gem


@lru_cache(maxsize=256)
def _shape_of(cut, ratio):
    try:
        v = cuts.build(cut, 10.0, 10.0 * ratio).verts
    except GeometryError:
        return (), False, (0.0, 0.0)
    if cuts.CUTS[cut][1] in ("ROSE", "CABOCHON"):
        return ((.995, 1.0),), False, (0.0, 0.0)
    g = gem_from_mesh(v)
    return g.belly, g.keel, (g.tip[0] / 10, g.tip[1] / 10)


def gem_solid(gem, grow=0.0, table=.55):
    o, g = pg.offset(gem.outline, grow) if abs(grow) > 1e-6 else gem.outline, gem.girdle / 2
    st = [(.05, -gem.pavilion)] + [(k, -g - pav_depth(gem, k) * .98) for k, _ in reversed(gem.belly)] + [(1, -g), (1, g), (table, gem.crown)]
    return loft([np.column_stack([section(gem, s, o), np.full(len(o), z)]) for s, z in st])


def gem_from_mesh(verts, n=64):
    v = np.asarray(verts, float)
    if len(v) < 6:
        raise GeometryError("У камня нет пригодной геометрии")
    c = (v[:, :2].min(0) + v[:, :2].max(0)) / 2
    xy = v[:, :2] - c
    hull = pg.convex_hull(xy)
    size = float(np.ptp(hull, axis=0).max())
    near = pg.distance_to_polyline(xy, hull) < size * .01
    zg = v[near, 2]
    z0, z1 = float(zg.min()), float(zg.max())
    band = v[(v[:, 2] >= z0 - size * .02) & (v[:, 2] <= z1 + size * .02)][:, :2] - c
    a = np.arctan2(band[:, 1], band[:, 0])
    o = np.argsort(a)
    a, r = a[o], np.hypot(band[o, 0], band[o, 1])
    keep, i = [], 0
    while i < len(a):
        j = i
        while j < len(a) and a[j] - a[i] < .01:
            j += 1
        k = i + int(np.argmax(r[i:j]))
        keep.append((r[k] * math.cos(a[k]), r[k] * math.sin(a[k])))
        i = j
    star = np.array(keep)
    out = star if len(star) >= 8 and .80 < pg.area(star) / pg.area(hull) < .985 else hull
    out = pg.polar_start(pg.resample_corners(pg.ccw(out), n)) + c
    mid = (z0 + z1) / 2
    g = Gem(out, float(v[:, 2].max() - mid), float(mid - v[:, 2].min()), max(z1 - z0, size * .01), mid)
    return _pavilion(v - [0, 0, mid], g)


def _mirror_gap(out, axis):
    size, c = np.ptp(out, axis=0).max(), (out.min(0) + out.max(0)) / 2
    m = out - c
    m[:, axis] *= -1
    return float(pg.distance_to_polyline(m + c, np.vstack([out, out[:1]])).max() / size)


def _balanced(out, count, seeds, per, axis=0):
    c = (out.min(0) + out.max(0)) / 2
    s, n = arc_lengths(out, True)[:-1], len(out)
    x, y = out[:, axis] - c[axis], out[:, 1 - axis] - c[1 - axis]
    cross = []
    for i in range(n):
        j = (i + 1) % n
        if (x[i] <= 0 < x[j]) or (x[j] <= 0 < x[i]):
            k = x[i] / (x[i] - x[j])
            cross.append(((s[i] + k * ((s[j] - s[i]) % per)) % per, y[i] + k * (y[j] - y[i])))
    if len(cross) != 2:
        return None
    (t, _), (b, _) = sorted(cross, key=lambda q: -q[1])
    half, w = per / 2, per / 16

    def turn(q):
        p = sample_at(out, np.array([q - w, q - w / 8, q + w / 8, q + w]) % per, True)
        d0, d1 = p[1] - p[0], p[3] - p[2]
        return math.atan2(d0[0] * d1[1] - d0[1] * d1[0], d0[0] * d1[0] + d0[1] * d1[1])
    bend = {"t": turn(t), "b": turn(b)}
    u = sorted(min((q - t) % per, (t - q) % per) for q in seeds)
    tol, pairs = per * .03, []
    for q in u:
        if tol < q < half - tol and not (pairs and q - pairs[-1] < tol):
            pairs.append(q)
    best = None
    for on in (("t",), ("b",)) if count % 2 else ((), ("t", "b")):
        m = (count - len(on)) // 2
        if m < len(pairs) or (not on and not pairs):
            continue
        edge = ([0.0] if "t" in on else []) + pairs + ([half] if "b" in on else [])
        span = [[p, q, 0, False] for p, q in zip(edge, edge[1:])]
        if "t" not in on and bend["t"] > -.3:
            span.append([edge[0], 0.0, 0, True])
        if "b" not in on and bend["b"] > -.3:
            span.append([edge[-1], half, 0, True])
        if not span:
            continue

        def gap(q, e):
            return 2 * abs(q[1] - q[0]) / (2 * e + 1) if q[3] else (q[1] - q[0]) / (e + 1)
        for _ in range(m - len(pairs)):
            q = max(span, key=lambda q: gap(q, q[2]))
            q[2] += 1
        pos = list(pairs)
        for p, q, e, over in span:
            pos += [p + (2 * (q - p) / (2 * e + 1) if over else (q - p) / (e + 1)) * k for k in range(1, e + 1)]
        bare = sum(v for k, v in bend.items() if k not in on and v > .9)
        r = (max(gap(q, q[2]) for q in span), bare, [t] * ("t" in on) + [b] * ("b" in on) + [z for q in pos for z in (t + q, t - q)])
        if best is None or r[1] + r[0] / per * 3 < best[1] + best[0] / per * 3 - 1e-9:
            best = r
    return None if best is None else (np.sort(np.array(best[2]) % per), best[0], best[1], min(bend.values()) < -.3)


def prong_positions(out, count, start=0.0, corners=True):
    pos, seeds, per = _spread(out, count, start, corners)
    if not seeds:
        return pos
    pos = np.sort(pos % per)
    axes = [a for a in (0, 1) if _mirror_gap(out, a) < .02]
    if not axes:
        return pos

    def even(a):
        p = sample_at(out, pos, True)
        c, m = (out.min(0) + out.max(0)) / 2, p.copy()
        m[:, a] = 2 * c[a] - m[:, a]
        return np.linalg.norm(p[:, None] - m[None], axis=2).min(0).max() < per * .02
    new = _balanced(out, count, seeds, per, axes[0])
    if new is None:
        return pos
    old = float(np.diff(np.append(pos, pos[0] + per)).max())
    if new[3] or not any(even(a) for a in axes):
        return new[0]
    return new[0] if new[1] < old - per * .02 and new[2] < .1 else pos


def _spread(out, count, start=0.0, corners=True):
    s = arc_lengths(out, True)
    per = s[-1]
    r = np.hypot(*(out - out.mean(0)).T)
    seeds = []
    if corners and r.max() > r.min() * 1.12:
        w = max(1, len(out) // 10)
        for i in range(len(out)):
            if r[i] >= max(r[(i + k) % len(out)] for k in range(-w, w + 1)) - 1e-6 * r.max():
                seeds.append(s[i])
        cl = []
        for x in seeds:
            if cl and x - cl[-1][-1] < per * .12:
                cl[-1].append(x)
            else:
                cl.append([x])
        if len(cl) > 1 and cl[0][0] + per - cl[-1][-1] < per * .12:
            cl[0] = [x - per for x in cl.pop()] + cl[0]
        seeds = sorted(np.mean(c) % per for c in cl)
    if seeds and len(seeds) > count:
        seeds = seeds[::len(seeds) // count][:count] if len(seeds) % count == 0 else []
    if not seeds:
        return (np.arange(count) + .5) * per / count + math.radians(start) / TAU * per, [], per
    gaps = [(seeds[(i + 1) % len(seeds)] - seeds[i]) % per or per for i in range(len(seeds))]
    extra = [0] * len(seeds)
    for _ in range(count - len(seeds)):
        i = max(range(len(seeds)), key=lambda k: gaps[k] / (extra[k] + 1))
        extra[i] += 1
    pos = []
    for a, g, e in zip(seeds, gaps, extra):
        pos += [a + g * k / (e + 1) for k in range(e + 1)]
    return np.array(pos), seeds, per


def _at_outline(out, s):
    p = sample_at(out, s, True)
    e = path_length(out, True) * .01
    t = unit(sample_at(out, s + e, True) - sample_at(out, s - e, True))
    return p, np.stack([t[:, 1], -t[:, 0]], 1)


PRONG_SHAPES = (("ROUND", "Круглый"), ("CLAW", "Коготь"), ("OVAL", "Плоский"), ("SQUARE", "Квадратный"),
                ("DROP", "Каплевидный"), ("V", "Уголок (V)"), ("CUSTOM", "Своя кривая"))


def prong_section(shape, d, n=12, custom=None):
    r = d / 2
    if shape == "OVAL":
        return circle2(r * .62, n, r * 1.35)
    if shape == "SQUARE":
        return rect2(d * .9, d * .9, d * .14, 2)
    if shape == "DROP":
        p = pg.outline("PEAR", d, d * 1.35, max(16, n))
        return np.stack([-p[:, 1], p[:, 0]], 1)
    if shape == "V":
        a = np.array([[.50, 0], [-.55, 1.05], [-.90, .70], [-.18, 0], [-.90, -.70], [-.55, -1.05]]) * d * .8
        return pg.ccw(a)
    if shape == "CUSTOM":
        if custom is None or len(custom) < 3:
            raise GeometryError("Для своей формы крапана выберите замкнутую кривую")
        c = pg.ccw(np.asarray(custom, float)[:, :2])
        c = c - (c.min(0) + c.max(0)) / 2
        return c * d / max(np.ptp(c, axis=0).max(), 1e-9)
    return circle2(r, n)


TIPS = (("ROUND", "Полусфера", "Гладкий купол"), ("LOW", "Низкий купол", "Приплюснутый кончик"),
        ("FLAT", "Плоский срез", "Ровный торец: закрепщик оформит сам"), ("POINT", "Острый коготь", "Конус с притуплением"))
NOTCHES = (("NONE", "Без посадки", "Крапан цельный: закрепщик вырежет место сам"), ("MARK", "Метка 0.1 мм", "Мелкая риска показывает высоту рундиста"),
           ("FULL", "Готовая посадка", "Место под рундист вырезано по форме камня на глубину захода"))


def section_reach(sec, shape, d, bite):
    if shape == "V":
        return d * (.144 - bite * .5), d * .45
    lo, hi = float(sec[:, 0].min()), float(sec[:, 0].max())
    return -lo - (hi - lo) * bite, hi - lo


def _stem(path, sec, sc, up, tip="ROUND", seg=4):
    rad = float(np.abs(sec).max())
    ph = np.linspace(0, math.pi / 2, seg + 1)[1:]
    dn, tp = unit(path[0] - path[1]), unit(path[-1] - path[-2])
    low = path[0] + dn * (rad * sc[0] * np.sin(ph))[:, None]
    fall = np.maximum(np.cos(ph), .12)
    if tip == "FLAT":
        top, ts = np.array([path[-1] + tp * rad * sc[-1] * .12]), np.array([.88])
    elif tip == "POINT":
        k = np.array([.35, .75, 1.0])
        top, ts = path[-1] + tp * (rad * sc[-1] * 1.7 * k)[:, None], 1 - k * .82
    else:
        top, ts = path[-1] + tp * (rad * sc[-1] * (.5 if tip == "LOW" else 1.0) * np.sin(ph))[:, None], fall
    return sweep(np.vstack([low[::-1], path, top]), sec, scale=np.concatenate([sc[0] * fall[::-1], sc, sc[-1] * ts]), up=up)


def safe_taper(shape, taper):
    return min(taper, .15) if shape == "V" else taper


def prongs(gem, count, d, depth, above=None, bite=.3, shape="ROUND", taper=.45, fold=.0, start=0.0, corners=True,
           pairs=False, q=None, custom=None, ratio=1.0, tip=None, base=1.0, tip_shape="ROUND", lean=0.0):
    n = q.n(14, 10) if q else 12
    taper = safe_taper(shape, taper)
    above = gem.crown * .75 if above is None else above
    tip = (.62 if shape == "CLAW" else .92) if tip is None else tip
    pos = prong_positions(gem.outline, count, start, corners)
    if pairs:
        e = d * .62
        pos = np.sort(np.concatenate([pos - e, pos + e]))
    P, N = _at_outline(gem.outline, pos)
    per = path_length(gem.outline, True)
    gap = np.min(np.diff(np.sort(pos % per))) if len(pos) > 1 else per
    if gap < d * .98:
        raise GeometryError("Крапаны перекрывают друг друга: уменьшите число или диаметр")
    sec = prong_section(shape, d, n, custom) * [ratio, 1.0]
    c0 = P + N * section_reach(sec, shape, d, bite)[0]
    out = []
    push = math.tan(math.radians(lean)) * above
    for c, nn, b in zip(c0, N, P):
        low = c - b * taper
        top = c - nn * (d * fold - push)
        z = np.array([-depth, -depth * .45, 0, above * .7, above])
        xy = np.array([low, low + (c - low) * .62, c, c + (top - c) * .35, top])
        path = catmull(np.column_stack([xy, z]), 4 if q and not q.final else 6)
        sc = np.interp(path[:, 2], [-depth, 0, above], [base, 1.0, tip])
        out.append(_stem(path, sec, sc, (nn[0], nn[1], 0.0), tip_shape))
    return out


def basket_rail(gem, d, z, depth, taper, bite, wire_d, q=None, axis=None):
    k = 1 - taper * min(1.0, abs(z) / depth) ** .8
    o = pg.smooth_closed(pg.offset(gem.outline, d * (.5 - bite) if axis is None else axis) * k, wire_d * .75)
    path = np.column_stack([o, np.full(len(o), z)])
    return sweep(path, circle2(wire_d / 2, q.n(12, 10) if q else 10), closed=True, up=(0, 0, 1))


def prong_head(gem, count, d, depth, q=None, rails=2, rail_w=.85, **kw):
    shape, bite, ratio = kw.get("shape", "ROUND"), kw.get("bite", .3), kw.get("ratio", 1.0)
    t = safe_taper(shape, kw.get("taper", .45))
    items = prongs(gem, count, d, depth, q=q, **kw)
    ax, rad = section_reach(prong_section(shape, d, 12, kw.get("custom")) * [ratio, 1.0], shape, d, bite)
    for f in {0: (), 1: (.62,), 2: (.42, .82), 3: (.25, .54, .82)}.get(rails, np.linspace(.2, .85, max(rails, 1))):
        items.append(basket_rail(gem, d, -depth * f, depth, t, bite, (d if shape == "V" else min(rad, d)) * rail_w, q, ax))
    return items


def notch(gem, radial, bite, mode, clearance=.02):
    if mode == "FULL":
        return gem_solid(gem, clearance)
    if mode == "MARK":
        return gem_solid(gem, min(0.0, .1 - bite * radial))
    return None


def shared_prongs(gems, d, above, depth, bite, sec, shape="ROUND", tip=.9, base=1.0, tip_shape="ROUND", ends=True, closed=None):
    if len(gems) < 2:
        raise GeometryError("Для общих крапанов нужно не меньше двух камней в ряду")
    P = np.array([m[:3, 3] for m, _ in gems])
    seq = order_chain(P)
    step = np.linalg.norm(np.diff(P[seq], axis=0), axis=1)
    last = np.linalg.norm(P[seq[0]] - P[seq[-1]])
    closed = len(gems) > 4 and last < np.median(step) * 1.3 if closed is None else closed
    ax, _ = section_reach(sec, shape, d, bite)
    out = []

    def reach(i, p, side):
        inv, g = np.linalg.inv(gems[i][0]), gems[i][1]
        s = np.linspace(0, float(g.size.max()), 160)
        q = np.column_stack([p + side * s[:, None], np.ones(len(s))]) @ inv.T
        dist = pg.distance_to_polyline(q[:, :2], g.outline) * np.where(pg.points_in_polygon(q[:, :2], g.outline), -1, 1)
        k = np.nonzero(dist >= ax)[0]
        return s[k[0]] if len(k) else s[-1]

    def stem(p, n, out_dir):
        path = np.array([p - n * depth, p - n * depth * .5, p, p + n * above * .6, p + n * above])
        sc = np.interp([-depth, -depth * .5, 0, above * .6, above], [-depth, 0, above], [base, 1.0, tip])
        out.append(_stem(path, sec, sc, tuple(out_dir), tip_shape))
    k = len(seq)
    for i in range(k if closed else k - 1):
        a, b = seq[i], seq[(i + 1) % k]
        n = unit(gems[a][0][:3, 2] + gems[b][0][:3, 2])
        m = (P[a] + P[b]) / 2
        side = unit(np.cross(n, P[b] - P[a]))
        for sg in (1, -1):
            s = max(reach(a, m, side * sg), reach(b, m, side * sg))
            stem(m + side * sg * s, n, side * sg)
    if ends and not closed:
        for e, nb in ((0, 1), (-1, -2)):
            i, j = seq[e], seq[nb]
            n = gems[i][0][:3, 2]
            t = unit(P[i] - P[j] - n * (n @ (P[i] - P[j])))
            for sg in (1, -1):
                dr = unit(t + sg * unit(np.cross(n, t)))
                stem(P[i] + dr * reach(i, P[i], dr), n, dr)
    return out


def bezel(gem, wall, depth, above=None, clearance=.05, ledge=.35, flare=.0, q=None):
    above = min(gem.crown * .55 + .1, gem.crown) if above is None else above
    o = gem.outline
    g = gem.girdle / 2
    inner = float(np.hypot(*(o - o.mean(0)).T).min())
    ledge = min(ledge, inner * .7)
    seat = -g - pav_depth(gem, 1 - ledge / inner)
    depth = max(depth, -seat + .3)
    sec = [(-ledge, -depth), (clearance + wall * (1 - flare), -depth), (clearance + wall, above), (clearance, above),
           (clearance, -g), (-ledge, seat)]
    rings = np.stack([np.column_stack([pg.offset(o, a), np.full(len(o), z)]) for a, z in sec])
    return [loft(rings, closed=True)]


def cutter(gem, depth, clearance=.05, above=None, hole=.5, seat=0.0, q=None, hole_shape="STONE", bottom=1.0, flare=0.0, azure=0.0):
    o, g = gem.outline, gem.girdle / 2
    above = gem.crown + .6 if above is None or above <= 0 else above
    c = o.mean(0)
    body = pg.offset(o, clearance)
    small = float(np.ptp(body, axis=0).min())
    rnd = pg.outline("CIRCLE", small, small, len(o)) + c

    def sc(k):
        return section(gem, k, body)

    def hl(k):
        return c + (rnd - c) * k if hole_shape == "ROUND" else sc(k)

    z_h = -g - pav_depth(gem, hole) + clearance * .5
    top = pg.offset(o, clearance + math.tan(math.radians(flare)) * max(0.0, above - g)) if flare > 0 else body
    st = [(top, above)] + ([(body, g)] if flare > 0 else []) + [(body, -g - seat)]
    if depth > -z_h + seat + .02:
        zb = z_h - seat
        st += [(sc(k), -g - seat - pav_depth(gem, k)) for k, _ in gem.belly if k > hole + .02]
        st.append((hl(hole), zb))
        if azure > 0 and depth - azure > -zb + .05:
            st += [(hl(hole * bottom), -(depth - azure)), (sc(.92), -depth)]
        else:
            st.append((hl(hole * bottom), -depth))
    else:
        k = min(.95, max(.08, pav_scale(gem, max(0.0, depth - g - seat))))
        st += [(sc(q), -g - seat - pav_depth(gem, q)) for q, _ in gem.belly if q > k + .02]
        st += [(sc(k), -max(depth, g + seat + .02))]
    return loft([np.column_stack([r, np.full(len(o), z)]) for r, z in st])


def _bead(p, n, d, low, high, q=None):
    s = q.n(12, 10) if q else 10
    return sweep(np.array([p - n * low, p + n * high * .4]), circle2(d / 2, s), cap="ROUND", cap_seg=3, up=None)


def _pair_beads(a, b, na, nb, d, bd):
    m, n = (a + b) / 2, unit(na + nb)
    t = b - a
    pitch = np.linalg.norm(t)
    side = unit(np.cross(n, t))
    x = d * d / 4 - (pitch / 2 - bd / 2 * .62) ** 2
    s = max(math.sqrt(x) if x > (.12 * d) ** 2 else .12 * d, bd * .53)
    return [(m + side * s, n), (m - side * s, n)]


def beads_between(P, N, d, closed, q=None, bd=None):
    bd = max(.28, d * .28) if bd is None else bd
    k = len(P)
    out = []
    for i in range(k if closed else k - 1):
        for p, n in _pair_beads(P[i], P[(i + 1) % k], N[i], N[(i + 1) % k], d, bd):
            out.append(_bead(p, n, bd, d * .35, d * .22, q))
    return out


def pave_beads(P, N, d, gap, bd, q=None):
    P, N = np.asarray(P, float), np.asarray(N, float)
    if len(P) == 1:
        z = unit(N[0])
        M = basis(P[0], z)
        r = d / 2 + bd * .2
        return [_bead(P[0] + M[:3, 0] * r * math.cos(a) + M[:3, 1] * r * math.sin(a), z, bd, d * .35, d * .22, q)
                for a in np.radians([45, 135, 225, 315])]
    D = np.linalg.norm(P[:, None] - P[None], axis=2)
    lim = (d + gap) * 1.18
    cand = []
    for i, j in zip(*np.nonzero(np.triu(D < lim, 1))):
        cand += _pair_beads(P[i], P[j], N[i], N[j], d, bd)
    C, V, K = np.zeros((0, 3)), [], []
    for p, n in cand:
        if np.min(np.linalg.norm(P - p, axis=1)) < d / 2 - bd * .05:
            continue
        i = int(np.argmin(np.linalg.norm(C - p, axis=1))) if len(C) else -1
        if i >= 0 and np.linalg.norm(C[i] - p) < bd * 1.15:
            C[i] = (C[i] * K[i] + p) / (K[i] + 1)
            V[i] = V[i] + n
            K[i] += 1
        else:
            C, V, K = np.vstack([C, p]), V + [n.copy()], K + [1]
    out = []
    for p, n, k in zip(C, V, K):
        need = 2 * (float(np.min(np.linalg.norm(P - p, axis=1))) - d / 2 + bd * .16) if k > 1 else bd
        out.append(_bead(p, unit(n), float(np.clip(need, bd, bd * 1.7)), d * .35, d * .22, q))
    return out


def order_chain(P):
    P = np.asarray(P, float)
    D = np.linalg.norm(P[:, None] - P[None], axis=2)
    far = int(np.argmax(D.sum(1)))
    left, seq = set(range(len(P))) - {far}, [far]
    while left:
        j = min(left, key=lambda k: D[seq[-1], k])
        seq.append(j)
        left.remove(j)
    return seq


def channel(gems, wall, above, depth, q=None):
    if len(gems) < 2:
        raise GeometryError("Для канала нужно не меньше двух камней")
    P = np.array([m[:3, 3] for m, _ in gems])
    seq = order_chain(P)
    P = P[seq]
    N = unit(np.array([gems[i][0][:3, 2] for i in seq]))
    hw = max(float(g.size.min()) for _, g in gems) / 2
    d0, d1 = unit(P[0] - P[1]), unit(P[-1] - P[-2])
    step = np.linalg.norm(np.diff(P, axis=0), axis=1)
    ring = len(P) > 4 and np.linalg.norm(P[0] - P[-1]) < np.median(step) * 1.3
    if ring:
        path, up = catmull(P, 5, closed=True), np.vstack([N, N[:1]])
        up = unit(np.stack([np.interp(np.linspace(0, 1, len(path), endpoint=False), np.linspace(0, 1, len(up)), up[:, k]) for k in range(3)], 1))
    else:
        path = catmull(np.vstack([P[0] + d0 * (hw + wall), P, P[-1] + d1 * (hw + wall)]), 5)
        up = np.vstack([N[:1], N, N[-1:]])
        up = unit(np.stack([np.interp(np.linspace(0, 1, len(path)), np.linspace(0, 1, len(up)), up[:, k]) for k in range(3)], 1))
    bite = .12 * hw
    out = []
    for sg in (1, -1):
        y0, y1 = hw - bite, hw - bite + wall
        sec = np.array([[-depth, y0], [-depth, y1], [above, y1], [above, y0]]) * [1, sg]
        out.append(sweep(path, sec, closed=ring, up=up))
    return out


FIX = (("PRONG", "Крапаны"), ("PAIRS", "Парные крапаны"), ("BEZEL", "Глухая (безель)"), ("PAVE", "Паве / корнеры"),
       ("CHANNEL", "Канальная"), ("SEAT", "Только посадочные места"), ("SHARED", "Общие крапаны (ряд)"))


def _both(a, b):
    return lambda g: all(vals(g(k)) if callable(vals) else g(k) in vals for k, vals in a + b)


def prong_params(when, taper=45, group="Крапаны", rails=2, shared=(), seat_group="Посадка в крапане"):
    wide = shared or when
    return (
        enum("prong_shape", "Сечение крапана", PRONG_SHAPES, "ROUND", group, when=wide),
        src("prong_curve", "Кривая сечения крапана", "CURVE", group, when=_both(wide, (("prong_shape", ("CUSTOM",)),))),
        pct("prong_ratio", "Толщина к ширине", 100, 30, 200, group, "Меньше 100 % - плоский крапан, больше - вытянутый от камня", when=wide),
        pct("bite", "Заход на камень", 30, 5, 60, group, "Какая часть толщины крапана перекрывает рундист. Обычно до 25 %", when=wide),
        pct("above", "Высота над рундистом", 75, 10, 400, group, "В процентах от высоты короны камня, без кончика",
            when=wide if not shared else ()),
        mm("above_add", "Запас на обжатие", 0, 0, 3, group, "Добавка к высоте крапана: закрепщик прижмёт её к камню и лишнее сточит", when=wide),
        enum("tip_shape", "Форма кончика", TIPS, "ROUND", "Форма крапана", when=wide),
        pct("tip", "Размер у кончика", 92, 15, 160, "Форма крапана", "Относительно диаметра на уровне рундиста", when=wide),
        pct("prong_base", "Размер у основания", 100, 50, 250, "Форма крапана", when=wide),
        deg("lean", "Наклон наружу", 0, -25, 25, "Форма крапана", "Развал верхней части крапанов: облегчает установку камня", when=when),
        pct("taper", "Сужение каста книзу", taper, 0, 75, "Форма крапана", when=when),
        pct("fold", "Обжатие крапана", 0, 0, 40, "Форма крапана", "Наклон кончика на корону: показывает закреплённое состояние", when=when),
        deg("start", "Поворот крапанов", 0, -180, 180, group, when=when),
        cnt("rail_n", "Ободков каста", rails, 0, 5, "Форма крапана", when=when),
        pct("rail_w", "Толщина ободка", 85, 30, 200, "Форма крапана", "Относительно толщины крапана", when=_both(when, (("rail_n", lambda v: v > 0),))),
        enum("notch", "Посадка в крапане", NOTCHES, "NONE", seat_group, when=wide),
    )


_PR = (("fix", ("PRONG", "PAIRS")),)
_PS = (("fix", ("PRONG", "PAIRS", "SHARED")),)

FIX_PARAMS = (
    enum("fix", "Тип закрепки", FIX, "PRONG", "Закрепка"),
    cnt("count", "Крапанов на камень", 4, 1, 24, "Крапаны", when=_PR),
    mm("prong_d", "Диаметр крапана / корнера", .8, .2, 4, "Крапаны", when=(("fix", ("PRONG", "PAIRS", "SHARED", "PAVE")),)),
) + prong_params(_PR, 35, shared=_PS) + (
    flag("corners", "Ставить на углы камня", True, "Крапаны", when=_PR),
    flag("ends", "Крапаны на концах ряда", True, "Крапаны", when=(("fix", ("SHARED",)),)),
    mm("wall", "Толщина стенки", .6, .2, 4, "Стенка", when=(("fix", ("BEZEL", "CHANNEL")),)),
    mm("ledge", "Опорный поясок", .35, .05, 3, "Стенка", when=(("fix", ("BEZEL",)),)),
    mm("depth", "Глубина каста под рундистом", 2.5, .2, 15, "Закрепка", when=(("fix", lambda v: v != "SEAT"),)),
    flag("seats", "Вырезать посадочные места", True, "Посадочное место", "Полость вычитается из выбранной основы"),
    mm("clearance", "Зазор вокруг камня", .05, -.5, .5, "Посадочное место", "Меньше нуля - место уже камня, доводит закрепщик", when=(("seats", (True,)),)),
    pct("hole", "Диаметр отверстия", 50, 10, 95, "Посадочное место", "В процентах от размера камня", when=(("seats", (True,)),)),
    enum("hole_shape", "Форма отверстия", (("STONE", "По контуру камня"), ("ROUND", "Круглое, под сверло")), "STONE", "Посадочное место", when=(("seats", (True,)),)),
    pct("hole_bottom", "Отверстие снизу", 100, 20, 200, "Посадочное место", "Относительно верха: больше 100 % - расширяется к низу", when=(("seats", (True,)),)),
    mm("hole_depth", "Глубина от рундиста", 3.0, .1, 20, "Посадочное место", when=(("seats", (True,)),)),
    mm("azure", "Азюр: раззенковка снизу", 0, 0, 5, "Посадочное место", "Высота расширения с обратной стороны, 0 - нет", when=(("seats", (True,)),)),
    mm("seat_depth", "Дополнительное заглубление", 0, 0, 3, "Посадочное место", when=(("seats", (True,)),)),
    mm("handle", "Высота над рундистом", 0, 0, 20, "Посадочное место", "Насколько вырез поднимается над камнем, 0 - автоматически", when=(("seats", (True,)),)),
    deg("flare", "Развал вверх", 0, 0, 60, "Посадочное место", "Стенки места расходятся кверху: открывает корону", when=(("seats", (True,)),)),
)


_HEAD = {"fix": enum("fix", "Тип закрепки", tuple(x for x in FIX if x[0] in ("PRONG", "PAIRS", "BEZEL", "PAVE")), "PRONG", "Закрепка"),
         "corners": flag("corners", "Ставить на углы камня", True, "Крапаны",
                         when=lambda g: g("fix") in ("PRONG", "PAIRS") and g("cut") not in ("ROUND", "CUSHION"))}
HEAD_PARAMS = tuple(_HEAD.get(x.key, x) for x in FIX_PARAMS if x.group != "Посадочное место" and x.key != "ends")


def prong_kw(p, gem, sources, corners=True):
    k = .67 if p["prong_shape"] == "CLAW" else 1.0
    return {"above": gem.crown * p["above"] / 100 + p["above_add"], "bite": p["bite"] / 100, "taper": p["taper"] / 100, "fold": p["fold"] / 100,
            "start": p["start"], "corners": corners, "shape": p["prong_shape"], "custom": curve_points(sources, "prong_curve"),
            "ratio": p["prong_ratio"] / 100, "tip": p["tip"] / 100 * k, "base": p["prong_base"] / 100, "tip_shape": p["tip_shape"], "lean": p["lean"],
            "rails": p["rail_n"], "rail_w": p["rail_w"] / 100}


def report_prongs(b, p, gem, count, shared=False):
    d = float(gem.size.min())
    sec = prong_section(p["prong_shape"] if p["prong_shape"] != "CUSTOM" else "ROUND", p["prong_d"]) * [p["prong_ratio"] / 100, 1]
    rad = section_reach(sec, p["prong_shape"], p["prong_d"], 0)[1]
    bite = rad * p["bite"] / 100
    high = gem.crown * p["above"] / 100 + p["above_add"]
    tip = {"FLAT": .06, "LOW": .25, "POINT": .85}.get(p["tip_shape"], .5) * p["prong_d"] * p["tip"] / 100
    b.info["Заход крапана на камень, мм"] = round(bite, 3)
    b.info["Высота крапана над рундистом, мм"] = f"{high + tip:.2f} (обычно около {norms.above(d):.2f})"
    b.info["Диаметр крапана, мм"] = f"{p['prong_d']:.2f} (обычно около {norms.shared_d(d) if shared else norms.prong_d(d, count):.2f})"
    b.warnings += norms.prong_notes(d, p["prong_d"], rad, bite, high + tip, p["notch"], count, shared)
    return rad


def gem_gap(gems):
    P = np.array([m[:3, 3] for m, _ in gems])
    r = np.array([np.linalg.norm(g.size) / 2 for _, g in gems])
    best, far = np.inf, np.inf
    for i in range(len(P) - 1):
        D = P[i + 1:] - P[i]
        d = np.linalg.norm(D, axis=1)
        far = min(far, float((d - r[i + 1:] - r[i]).min()))
        for k in np.nonzero(d < r[i + 1:] + r[i] + 1.0)[0]:
            u = D[k] / max(d[k], 1e-9)
            best = min(best, float(d[k]) - _extent(gems[i], u) - _extent(gems[i + 1 + k], u))
    return best if np.isfinite(best) else far


def _extent(item, u):
    m, g = item
    a = u @ m[:3, :2]
    n = np.linalg.norm(a)
    if n < .3:
        return float(np.mean(g.size)) / 2
    c = g.outline - (g.outline.min(0) + g.outline.max(0)) / 2
    return float((c @ (a / n)).max())


def fix_gems(gems, p, q, sources, b):
    fx, made = p["fix"], {}

    def same(g, make, kind=0):
        k = (id(g), kind)
        if k not in made:
            made[k] = make()
        return made[k]
    P = np.array([m[:3, 3] for m, _ in gems])
    N = unit(np.array([m[:3, 2] for m, _ in gems]))
    if fx in ("PRONG", "PAIRS", "SHARED"):
        rad = report_prongs(b, p, gems[0][1], p["count"], fx == "SHARED")
        if fx == "SHARED":
            g0 = gems[0][1]
            sec = prong_section(p["prong_shape"], p["prong_d"], q.n(14, 10), curve_points(sources, "prong_curve")) * [p["prong_ratio"] / 100, 1]
            b.add("Общие крапаны", *shared_prongs(gems, p["prong_d"], g0.crown * p["above"] / 100 + p["above_add"], p["depth"], p["bite"] / 100, sec,
                                                p["prong_shape"], p["tip"] / 100, p["prong_base"] / 100, p["tip_shape"], p["ends"]))
        else:
            for M, g in gems:
                for m in same(g, lambda: prong_head(g, p["count"], p["prong_d"], p["depth"], q=q, pairs=fx == "PAIRS", **prong_kw(p, g, sources, p["corners"]))):
                    b.add("Крапаны", m.transformed(M))
        for M, g in gems:
            cut = same(g, lambda: notch(g, rad, p["bite"] / 100, p["notch"]), 1)
            if cut is not None:
                b.notches.append(cut.transformed(M))
    elif fx == "BEZEL":
        for M, g in gems:
            for m in same(g, lambda: bezel(g, p["wall"], p["depth"], g.crown * p["above"] / 100, p["clearance"], p["ledge"], q=q)):
                b.add("Глухой каст", m.transformed(M))
    elif fx == "PAVE":
        d = float(np.mean([g.size.mean() for _, g in gems]))
        D = np.linalg.norm(P[:, None] - P[None], axis=2) + np.eye(len(P)) * 1e9
        gap = max(0.0, float(np.median(D.min(1))) - d) if len(P) > 1 else .1
        b.add("Корнеры", *pave_beads(P, N, d, gap, p["prong_d"], q))
        if len(P) > 1 and gap > d * .35:
            b.warnings.append("Камни стоят далеко друг от друга: корнеры могут не доставать до рундиста")
    elif fx == "CHANNEL":
        crown = float(np.mean([g.crown for _, g in gems]))
        b.add("Канал", *channel(gems, p["wall"], crown * p["above"] / 100, p["depth"], q))
    if p["seats"]:
        for M, g in gems:
            b.cutters.append(same(g, lambda: cutter(g, p["hole_depth"], p["clearance"], p["handle"], p["hole"] / 100, p["seat_depth"], q, p["hole_shape"],
                                                   p["hole_bottom"] / 100, p["flare"], p["azure"]), 2).transformed(M))
        dh = float(gems[0][1].size.min()) * p["hole"] / 100
        if dh < norms.HOLE_MIN:
            b.warnings.append(f"Отверстие {dh:.2f} мм меньше {norms.HOLE_MIN} мм: при литье может заплыть")
    if len(P) > 1:
        gap = gem_gap(gems)
        b.info["Наименьший зазор между камнями, мм"] = round(gap, 3)
        if gap < 0:
            b.warnings.append("Камни пересекаются по рундисту")
        elif gap < norms.GAP_MIN - .012:
            b.warnings.append(f"Между камнями {gap:.2f} мм: обычно оставляют от {norms.GAP_MIN} мм")
    b.info["Камней"] = len(gems)
    return b


@generator("setting_gems", "Закрепка выбранных камней", "SETTING", (
    src("gems", "Камни", "GEMS", "Камни", "Список связанных камней"),
    src("host", "Основа для посадочных мест", "OBJECT", "Камни", "Из этого объекта вычитаются посадочные места"),
) + FIX_PARAMS, "Крапаны, касты и посадочные места по измеренной геометрии камней", heavy=True)
def setting_gems(p, q, sources):
    gems = sources.get("gems") or []
    if not gems:
        raise GeometryError("С закрепкой не связан ни один камень: выделите камни и нажмите «Связать камни»")
    return fix_gems(gems, p, q, sources, Build(loose=True))


@generator("setting_head", "Каст под камень", "SETTING", (
    enum("cut", "Огранка", cuts.options(cuts.HEAD_ORDER), "ROUND", "Камень"),
    mm("stone_w", "Ширина камня", 6, .8, 40, "Камень"),
    mm("stone_l", "Длина камня", 6, .8, 40, "Камень", when=(("cut", lambda v: v not in SAME),)),
) + HEAD_PARAMS, "Отдельный каст по заданному размеру камня",
    presets=(("4 крапана", {}), ("6 крапанов-когтей", {"count": 6, "prong_shape": "CLAW"}), ("Глухой каст", {"fix": "BEZEL"}),
             ("Изумруд, парные", {"cut": "EMERALD", "stone_w": 6, "stone_l": 8, "fix": "PAIRS", "count": 4, "prong_d": .7}),
             ("Принцесса с уголками", {"cut": "PRINCESS", "prong_shape": "V", "prong_d": .9})))
def setting_head(p, q, sources):
    p = {**{x.key: x.default for x in FIX_PARAMS}, **p}
    w, l = stone_size(p)
    g = nominal_gem(p["cut"], w, l, q.n(56, 24, True))
    b = Build(anchors=[Anchor(np.eye(4), w, l, p["cut"])], loose=True)
    fix_gems([(np.eye(4), g)], p, q, sources, b)
    if p["fix"] != "BEZEL":
        b.cutters = []
    return b
