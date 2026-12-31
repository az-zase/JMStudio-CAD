import math

import numpy as np

from ..core import polygon as pg
from ..core.geometry import circle2, ring_map, sweep
from ..core.math_utils import TAU, GeometryError, dedupe, unit
from ..core.params import Build, cnt, enum, flag, generator, mm

MOTIFS = (("SCROLLS", "Завитки"), ("VINE", "Побег с листьями"), ("LATTICE", "Решётка"), ("ARCS", "Арки"),
          ("MEANDER", "Меандр"), ("CIRCLES", "Кольца"), ("WAVE", "Волна"), ("PLAIT", "Плетёнка"))


def soften(p, r, seg=5):
    p = np.asarray(p, float)
    out = [p[:1]]
    for i in range(1, len(p) - 1):
        a, b = p[i - 1] - p[i], p[i + 1] - p[i]
        la, lb = np.linalg.norm(a), np.linalg.norm(b)
        c = min(r, la * .48, lb * .48)
        t = np.linspace(0, 1, seg)[:, None]
        s, e = p[i] + a / la * c, p[i] + b / lb * c
        out.append((1 - t) ** 2 * s + 2 * t * (1 - t) * p[i] + t * t * e)
    out.append(p[-1:])
    return dedupe(np.vstack(out))


def spiral2(c, r0, r1, a0, turns, n=40, sx=1.0, hold=0.0):
    t = np.linspace(0, turns, n)
    a = a0 + TAU * t
    r = r0 + (r1 - r0) * np.clip((t - hold) / max(turns - hold, 1e-6), 0, 1) ** .85
    return np.stack([c[0] + r * np.cos(a) * sx, c[1] + r * np.sin(a)], 1)


def leaf_loop(p0, p1, w, n=24):
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    d = p1 - p0
    nn = np.array([-d[1], d[0]]) / max(np.linalg.norm(d), 1e-9)
    t = np.linspace(0, 1, n // 2 + 1)
    h = w / 2 * np.sin(math.pi * t ** .8)
    a = p0 + d * t[:, None] + nn * h[:, None]
    b = p0 + d * t[:, None] - nn * h[:, None]
    return np.vstack([a, b[-2:0:-1]])


def ribbon_paths(motif, step, h, q, w=0.0):
    n = q.n(40, 18, True)
    y = h / 2
    x = np.linspace(0, step, n)
    if motif == "SCROLLS":
        turns = 1.8 if min(y, step) * .5 * .36 > w * 1.15 else 1.12
        s1 = spiral2((step / 2, y / 2), y / 2, y * (.10 if turns > 1.5 else .24), -math.pi / 2, turns, n, step / max(y, 1e-6), .55)
        s2 = np.array([step, 0]) - s1
        return [(np.vstack([s1[::-1], s2[1:]]), False, 1.0)]
    if motif == "VINE":
        stem = np.stack([x, y * .96 * np.sin(TAU * x / step)], 1)
        out = [(stem, False, 1.0)]
        for sg, x0 in ((1, .25), (-1, .75)):
            root = np.array([x0 * step, sg * y * .96])
            out.append((pg.smooth_closed(leaf_loop(root, root + [step * .02, -sg * y * 1.45], min(step * .30, y * .95), n), w * 1.6), True, .8))
        return out
    if motif == "LATTICE":
        return [(np.array([[0, -y], [step / 2, 0], [step, y]]), False, 1.0), (np.array([[0, y], [step / 2, 0], [step, -y]]), False, 1.0)]
    if motif == "ARCS":
        a = np.linspace(math.pi, 0, n)
        arc = np.stack([step / 2 + step / 2 * np.cos(a), -y + 2 * y * np.sin(a)], 1)
        r = min(step * .2, y * .42)
        b = np.linspace(0, TAU, n, endpoint=False)
        return [(arc, False, 1.0), (np.stack([step / 2 + r * np.cos(b), -y + r + r * np.sin(b)], 1), True, .85),
                (np.array([[step / 2, -y + 2 * r], [step / 2, 0], [step / 2, y]]), False, .8)]
    if motif == "MEANDER":
        p = np.array([[0, -1], [0, .62], [.80, .62], [.80, -.45], [.32, -.45], [.32, .08], [.56, .08]]) * [step, y]
        return [(soften(p, max(min(step, y) * .09, w * .9), 7), False, 1.0), (np.array([[.4 * step, .62 * y], [.4 * step, .8 * y], [.4 * step, y]]), False, 1.0)]
    if motif == "CIRCLES":
        b = np.linspace(0, TAU, n, endpoint=False)
        e = np.stack([np.cos(b), np.sin(b)], 1)
        return [(e * [step / 2, y] + [step / 2, 0], True, 1.0), (e * [step * .22, y * .45] + [step / 2, 0], True, .8),
                (np.array([[0, -y * .0], [step * .14, 0], [step * .28, 0]]), False, .8),
                (np.array([[step * .72, 0], [step * .86, 0], [step, 0]]), False, .8)]
    if motif == "WAVE":
        return [(np.stack([x, y * np.sin(TAU * x / step)], 1), False, 1.0), (np.stack([x, -y * np.sin(TAU * x / step)], 1), False, 1.0)]
    if motif == "PLAIT":
        return [(np.stack([x, y * np.sin(TAU * (x / step + k / 3))], 1), False, 1.0) for k in range(3)]
    raise GeometryError(f"Неизвестный мотив: {motif}")


@generator("ornament_band", "Ленточный орнамент", "ORNAMENT", (
    enum("motif", "Мотив", MOTIFS, "SCROLLS", "Узор"),
    cnt("repeats", "Повторений", 8, 1, 200, "Узор"), mm("step", "Длина раппорта", 6, .8, 60, "Узор", when=(("layout", ("LINE",)),)),
    mm("height", "Ширина ленты", 6, 1, 60, "Узор"), mm("wire", "Ширина линии", .8, .2, 6, "Узор"), mm("thick", "Толщина", 1.2, .3, 10, "Узор"),
    enum("section", "Сечение линии", (("RECT", "Прямоугольное"), ("ROUND", "Круглое")), "RECT", "Узор"),
    flag("rails", "Ободки", True, "Узор"),
    enum("layout", "Укладка", (("LINE", "Прямая лента"), ("RING", "На цилиндре"), ("DISC", "По кругу в плоскости")), "LINE", "Укладка"),
    mm("diameter", "Диаметр", 20, 5, 200, "Укладка", "Внутренний диаметр ленты", (("layout", ("RING", "DISC")),)),
), "Непрерывный узор для шинок, браслетов и рамок",
    presets=(("Завитки", {}), ("Побег на цилиндре", {"motif": "VINE", "layout": "RING"}), ("Меандр по кругу", {"motif": "MEANDER", "layout": "DISC", "repeats": 16, "height": 4}),
             ("Плетёнка", {"motif": "PLAIT", "section": "ROUND", "thick": .9, "wire": .9}), ("Арки", {"motif": "ARCS"})))
def ornament_band(p, q, sources):
    lay, h, n = p["layout"], p["height"], p["repeats"]
    R = p["diameter"] / 2 + (p["thick"] / 2 if lay == "RING" else h / 2)
    step = p["step"] if lay == "LINE" else TAU * R / n
    if lay != "LINE" and n < 3:
        raise GeometryError("Для замкнутой ленты нужно не менее трёх повторений")
    w = p["wire"]
    inner = h - (w if p["rails"] else 0)
    if inner < w * 2:
        raise GeometryError("Линия слишком широкая для такой ленты")

    def place(xy, z=None):
        xy = np.asarray(xy, float)
        z = np.zeros(len(xy)) if z is None else z
        if lay == "LINE":
            return np.column_stack([xy[:, 0] - n * step / 2, xy[:, 1], z]), np.tile([0, 0, 1.], (len(xy), 1))
        if lay == "RING":
            P = ring_map(np.column_stack([xy, z]), R)
            return P, unit(np.stack([P[:, 0], 0 * P[:, 0], P[:, 2]], 1))
        a = xy[:, 0] / R
        r = R + xy[:, 1]
        return np.column_stack([r * np.sin(a), r * np.cos(a), z]), np.tile([0, 0, 1.], (len(xy), 1))
    t = p["thick"] / 2

    def sec(k):
        return circle2(t, q.n(10, 6), w * k / 2) if p["section"] == "ROUND" else np.array([[t, -.5], [t, .5], [-t, .5], [-t, -.5]]) * [1, w * k]
    b = Build()
    for path, closed, k in ribbon_paths(p["motif"], step, inner, q, w):
        z = None
        if p["motif"] == "PLAIT":
            z = .42 * p["thick"] * np.sin(2 * np.arcsin(np.clip(path[:, 1] / (inner / 2), -1, 1)) * np.sign(np.gradient(path[:, 1])))
        for i in range(n):
            P, up = place(path + [i * step, 0], z)
            b.add("Узор", sweep(P, sec(k * .96), closed=closed, up=up))
    if p["rails"]:
        for sg in (1, -1):
            m = q.n(max(48, n * 12), 24)
            x = np.linspace(0, n * step, m, endpoint=lay == "LINE")
            P, up = place(np.column_stack([x, np.full(m, sg * (h - w) / 2)]))
            b.add("Ободок", sweep(P, sec(1.0) * [1.04, 1], closed=lay != "LINE", up=up))
    b.info = {"Раппорт, мм": round(step, 3), "Элементов": len(b.solids)}
    if lay == "RING":
        b.info["Внутренний диаметр, мм"] = p["diameter"]
    return b
