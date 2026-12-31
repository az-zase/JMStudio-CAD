import math

import numpy as np

from ..core import polygon as pg
from ..core.geometry import circle2, sphere, sweep
from ..core.math_utils import TAU, GeometryError, frames, path_length, polyline_distance, resample
from ..core.params import Build, cnt, deg, enum, flag, generator, mm, num, src
from .ornaments import leaf_loop, spiral2

KINDS = (("SPIRAL", "Спиральная"), ("LEAF", "Листовая"), ("GEOMETRIC", "Геометрическая"), ("FLORAL", "Растительная"),
         ("MESH", "Сетчатая"), ("OPENWORK", "Ажурная композиция"), ("CUSTOM", "Свой рисунок"))


def _rot(p, a):
    c, s = math.cos(a), math.sin(a)
    return p @ np.array([[c, s], [-s, c]])


def _spirals(n, r0, m, turns=1.75, mirror=False):
    e = math.sin(math.pi / n) * (.5 if mirror else 1.0)
    rc = max(1 / (1 + e), (1 + r0) / 2)
    rho = 1 - rc
    out = []
    for k in range(n):
        for sg in ((1, -1) if mirror else (1,)):
            off = math.asin(min(.95, rho / rc)) if mirror else 0
            c = np.array([rc * math.cos(sg * off), rc * math.sin(sg * off)])
            sp = spiral2((0, 0), rho, rho * .16, 0, turns, m, hold=min(.8, turns * .45))
            sp = sp * [1, sg]
            a0 = math.atan2(0 - c[1], r0 - c[0]) - sg * .9
            sp = _rot(sp, a0) + c
            hub = np.array([r0 * math.cos(0), 0])
            t = np.linspace(0, 1, 10)[:-1, None]
            d = sp[1] - sp[0]
            ctrl = sp[0] - d / np.linalg.norm(d) * np.linalg.norm(sp[0] - hub) * .5
            link = (1 - t) ** 2 * hub + 2 * t * (1 - t) * ctrl + t * t * sp[0]
            out.append((_rot(np.vstack([link, sp]), TAU * k / n), False, 1.0))
    return out


def _circle(r, m):
    a = np.linspace(0, TAU, m, endpoint=False)
    return np.stack([r * np.cos(a), r * np.sin(a)], 1)


def design(p, q, custom=None):
    k, n, m = p["kind"], p["symmetry"], q.n(44, 20, True)
    lines, dots = [], []
    if k == "SPIRAL":
        lines += [(_circle(.17, m), True, 1.0)] + _spirals(n, .17, m * 2, p["turns"], p["mirror"])
    elif k == "LEAF":
        lines.append((_circle(.15, m), True, 1.0))
        w = min(.55, 2 * .60 * math.sin(math.pi / n) * .98)
        for i in range(n):
            a = TAU * i / n
            lines.append((_rot(leaf_loop((.13, 0), (1.0, 0), w, m), a), True, 1.0))
            lines.append((_rot(np.array([[.15, 0], [.5, 0], [.98, 0]]), a), False, .7))
            for x in (.36, .54, .70):
                hw = w / 2 * math.sin(math.pi * ((x + .12 - .13) / .87) ** .8)
                for s in (1, -1):
                    lines.append((_rot(np.array([[x, 0], [x + .06, s * hw * .55], [x + .12, s * hw]]), a), False, .6))
    elif k == "GEOMETRIC":
        st = max(2, min(p["step"], (n - 1) // 2)) if n >= 5 else 1
        v = _circle(.99, n)
        v = _rot(v, math.pi / 2)
        for i in range(n):
            a, b = v[i], v[(i + st) % n]
            lines.append((a + (b - a) * np.linspace(0, 1, 7)[:, None], False, 1.0))
        rr = .99 * math.cos(math.pi * st / n)
        lines.append((_circle(rr * 1.0, m), True, .9))
        for i in range(n):
            a = math.pi / 2 + TAU * i / n
            lines.append((np.outer([rr, (rr + .99) / 2, .99], [math.cos(a), math.sin(a)]), False, .8))
        if rr > .3:
            for i in range(n):
                a = TAU * i / n
                lines.append((_rot(leaf_loop((0.0, 0), (rr, 0), rr * .9 * math.sin(math.pi / n) * 1.2, m), a + math.pi / 2), True, .8))
    elif k == "FLORAL":
        r = .50
        lines.append((_circle(.13, m), True, 1.0))
        w = 2 * r * .62 * math.sin(math.pi / n) * 1.02
        for i in range(n):
            a = TAU * i / n
            t = np.linspace(0, 1, m // 2 + 1)
            h = w / 2 * np.sin(math.pi * t ** 1.25) ** .7
            x = .12 + (r - .12) * t
            loop = np.vstack([np.stack([x, h], 1), np.stack([x, -h], 1)[-2:0:-1]])
            lines.append((_rot(loop, a), True, 1.0))
            dots.append((*_rot(np.array([[.36, 0]]), a)[0], 1.3))
            lines.append((_rot(np.array([[.36, 0], [.43, 0], [r, 0]]), a), False, .7))
        for pth, c, kk in _spirals(n, r, m, 1.4, True):
            lines.append((pth, c, .85))
    elif k == "OPENWORK":
        lines += [(_circle(.12, m), True, 1.0), (_circle(.46, m), True, 1.0)]
        for i in range(n):
            a = TAU * i / n
            lines.append((_rot(leaf_loop((.11, 0), (.46, 0), .30 * math.sin(math.pi / n) * 1.9, m), a), True, .8))
            b = TAU * (i + .5) / n
            lines.append((_rot(leaf_loop((.45, 0), (1.0, 0), min(.42, 1.3 * math.sin(math.pi / n) * .9), m), b), True, 1.0))
            dots.append((*_rot(np.array([[.70, 0]]), b)[0], 1.6))
            lines.append((_rot(np.array([[.45, 0], [.58, 0], [.70, 0]]), b), False, .7))
            rr = min(.17, .82 * math.sin(math.pi / n) * .55)
            lines.append((_rot(_circle(rr, m // 2) + [1 - rr, 0], a), True, .8))
            lines.append((_rot(np.array([[.46, 0], [.6, 0], [1 - 2 * rr, 0]]), a), False, .8))
    elif k == "CUSTOM":
        if not custom:
            raise GeometryError("Выберите кривую с рисунком одного лепестка: центр композиции - начало координат кривой")
        big = max(float(np.linalg.norm(np.asarray(c)[:, :2], axis=1).max()) for c, *_ in custom)
        for i in range(n):
            for c, cl, *_ in custom:
                c2 = np.asarray(c, float)[:, :2] / big * .98
                lines.append((_rot(c2, TAU * i / n), cl, 1.0))
                if p["mirror"]:
                    lines.append((_rot(c2 * [1, -1], TAU * i / n), cl, 1.0))
    return lines, dots


def shape_map(out, c):
    d = out - c
    a = np.arctan2(d[:, 1], d[:, 0])
    r = np.hypot(d[:, 0], d[:, 1])
    o = np.argsort(a)
    a, r = a[o], r[o]
    a = np.concatenate([a - TAU, a, a + TAU])
    r = np.concatenate([r, r, r])
    rm = r.min()

    def f(p):
        p = np.asarray(p, float)
        s = np.hypot(p[:, 0], p[:, 1])
        R = np.interp(np.arctan2(p[:, 1], p[:, 0]), a, r)
        k = np.clip(s, 0, 1) ** 1.5
        return c + p * (rm + (R - rm) * k)[:, None]
    return f


def clip_segments(a, b, poly):
    p, r = poly, np.roll(poly, -1, 0) - poly
    d = b - a
    den = d[0] * r[:, 1] - d[1] * r[:, 0]
    ok = np.abs(den) > 1e-12
    w = p - a
    t = (w[:, 0] * r[:, 1] - w[:, 1] * r[:, 0]) / np.where(ok, den, 1)
    u = (w[:, 0] * d[1] - w[:, 1] * d[0]) / np.where(ok, den, 1)
    ts = np.unique(np.concatenate([[0, 1], t[ok & (u >= 0) & (u <= 1) & (t > 0) & (t < 1)]]))
    out = []
    for x, y in zip(ts[:-1], ts[1:]):
        if y - x > 1e-6 and pg.points_in_polygon((a + d * (x + y) / 2)[None], poly)[0]:
            out.append((a + d * x, a + d * y))
    return out


def clusters(lines, need):
    n = len(lines)
    par = list(range(n))

    def find(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i
    bb = [(np.min(l, 0) - need, np.max(l, 0) + need) for l, _ in lines]
    for i in range(n):
        for j in range(i):
            if find(i) != find(j) and np.all(bb[i][0] <= bb[j][1]) and np.all(bb[j][0] <= bb[i][1]):
                if polyline_distance(lines[i][0], lines[j][0], lines[i][1], lines[j][1]) <= need:
                    par[find(i)] = find(j)
    return len({find(i) for i in range(n)})


@generator("filigree", "Филигрань", "ORNAMENT", (
    enum("kind", "Рисунок", KINDS, "SPIRAL", "Рисунок"),
    src("motif_curve", "Кривая рисунка", "CURVE", "Рисунок", when=(("kind", ("CUSTOM",)),)),
    cnt("symmetry", "Осей симметрии", 6, 2, 24, "Рисунок", when=(("kind", ("SPIRAL", "LEAF", "GEOMETRIC", "FLORAL", "OPENWORK", "CUSTOM")),)),
    cnt("step", "Шаг звезды", 2, 1, 11, "Рисунок", when=(("kind", ("GEOMETRIC",)),)),
    num("turns", "Витков спирали", 1.75, .5, 4, "Рисунок", when=(("kind", ("SPIRAL",)),)),
    flag("mirror", "Зеркальные пары", False, "Рисунок", when=(("kind", ("SPIRAL", "CUSTOM")),)),
    mm("cell", "Шаг сетки", 2.2, .5, 20, "Рисунок", when=(("kind", ("MESH",)),)),
    deg("mesh_angle", "Угол сетки", 45, 0, 90, "Рисунок", when=(("kind", ("MESH",)),)),
    enum("shape", "Форма рамки", tuple(i for i in pg.SHAPES if i[0] not in ("CRESCENT", "CROSS", "STAR")), "CIRCLE", "Рамка"),
    mm("w", "Ширина", 22, 4, 120, "Рамка"), mm("l", "Высота", 22, 4, 120, "Рамка", when=pg.not_circle), flag("frame", "Рамка", True, "Рамка"),
    mm("dome", "Выпуклость", 0, 0, 30, "Рамка"),
    mm("wire", "Толщина проволоки", .7, .2, 4, "Проволока"),
    enum("wire_kind", "Проволока", (("ROUND", "Гладкая круглая"), ("FLAT", "Плющеная"), ("TWIST", "Скань из двух нитей")), "ROUND", "Проволока"),
    num("twist", "Шаг скрутки, диаметров", 3.2, 1.5, 12, "Проволока", when=(("wire_kind", ("TWIST",)),)),
    flag("grains", "Зернь", True, "Проволока"),
), "Спиральная, листовая, растительная, сетчатая и ажурная филигрань", heavy=True,
    presets=(("Спирали", {}), ("Листья", {"kind": "LEAF", "symmetry": 8}), ("Звезда", {"kind": "GEOMETRIC", "symmetry": 8, "step": 3}), ("Цветок", {"kind": "FLORAL"}),
             ("Сетка в капле", {"kind": "MESH", "shape": "PEAR", "w": 18, "l": 28}), ("Ажур", {"kind": "OPENWORK", "symmetry": 8, "w": 28, "l": 28}),
             ("Скань", {"wire_kind": "TWIST", "wire": .9, "symmetry": 5}), ("Сердце", {"shape": "HEART", "mirror": True, "symmetry": 4, "w": 26, "l": 24})))
def filigree(p, q, sources):
    p = pg.one_size(p)
    d = p["wire"]
    out = pg.outline(p["shape"], p["w"], p["l"], q.n(120, 56, True))
    c = (out.min(0) + out.max(0)) / 2
    inner = pg.offset(out, -d * .55)
    b = Build()
    lines, dots = [], []
    if p["kind"] == "MESH":
        diag = math.hypot(p["w"], p["l"])
        for sg in (1, -1):
            a = math.radians(p["mesh_angle"]) * sg if p["mesh_angle"] else (0 if sg > 0 else math.pi / 2)
            if p["mesh_angle"] in (0, 90):
                a = 0 if sg > 0 else math.pi / 2
            u, v = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
            k = int(diag / p["cell"] / 2) + 1
            for i in range(-k, k + 1):
                o = c + v * i * p["cell"]
                for s, e in clip_segments(o - u * diag, o + u * diag, inner):
                    if np.linalg.norm(e - s) > d:
                        lines.append((s + (e - s) * np.linspace(0, 1, 9)[:, None], False, 1.0))
        if not lines:
            raise GeometryError("Сетка не помещается в рамку: уменьшите шаг")
    else:
        f = shape_map(inner, c)
        ln, dots = design(p, q, sources.get("motif_curve"))
        lines = [(f(resample(x, max(len(x), 14), cl) if len(x) < 14 else x), cl, k) for x, cl, k in ln]
        dots = [(*f(np.array([[x, y]]))[0], k) for x, y, k in dots]
    half = np.array([p["w"], p["l"]]) / 2

    def lift(xy):
        r2 = np.sum(((xy - c) / half) ** 2, 1)
        return np.column_stack([xy, p["dome"] * np.clip(1 - r2, 0, 1)])
    items = [(lift(x), cl, k) for x, cl, k in lines]
    if p["frame"]:
        items.append((lift(pg.smooth_closed(pg.offset(out, -d * .55), d * .8)), True, 1.25))

    def put(x, cl, k, name):
        w = d * k
        if p["wire_kind"] == "TWIST":
            ln = path_length(x, cl)
            m = max(16, int(ln / (w * p["twist"]) * (18 if q.final else 9)))
            y = resample(x, m, cl)
            t, nn, bb = frames(y, cl, (0, 0, 1) if p["dome"] == 0 else None)
            turns = ln / (w * p["twist"])
            turns = max(1, round(turns)) if cl else turns
            a = np.linspace(0, TAU * turns, m, endpoint=not cl)
            for j in (0, 1):
                h = w * .25
                z = y + h * (np.cos(a + math.pi * j)[:, None] * nn + np.sin(a + math.pi * j)[:, None] * bb)
                b.add(name, sweep(z, circle2(w * .27, q.n(8, 5)), closed=cl, cap="ROUND", cap_seg=2))
            return
        sec = circle2(w / 2, q.n(10, 6)) if p["wire_kind"] == "ROUND" else np.array([[1, -1], [1, 1], [-1, 1], [-1, -1]]) * [w * .62, w * .30]
        b.add(name, sweep(x, sec, closed=cl, cap="ROUND" if p["wire_kind"] == "ROUND" else "FLAT", up=(0, 0, 1), cap_seg=3))
    for i, (x, cl, k) in enumerate(items):
        put(x, cl, k, "Рамка" if p["frame"] and i == len(items) - 1 else "Проволока")
    if p["grains"]:
        for x, y, k in dots:
            z = lift(np.array([[x, y]]))[0]
            b.add("Зернь", sphere(z, d * k * .75, q.n(14, 8)))
        if p["kind"] in ("SPIRAL", "LEAF", "FLORAL", "OPENWORK"):
            b.add("Зернь", sphere(lift(c[None])[0], max(d * 1.2, .15 * min(half)), q.n(20, 10)))
    n = clusters([(x, cl) for x, cl, _ in items], d * 1.02)
    b.info = {"Проволок": len(items), "Длина проволоки, мм": round(sum(path_length(x, cl) for x, cl, _ in items), 1), "Несвязанных групп": n - 1}
    if n > 1:
        b.warnings.append(f"Рисунок распадается на {n} частей: увеличьте толщину проволоки или включите рамку")
    return b
