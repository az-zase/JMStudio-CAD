import math

import numpy as np

from ..core import polygon as pg
from ..core.geometry import (MeshData, circle2, cylinder, extrude, lathe, lathe_closed, sphere, sweep, torus, translate, wire)
from ..core.math_utils import TAU, GeometryError, basis, catmull, rot, trans
from ..core.params import Build, cnt, deg, enum, generator, mm, num


def jump_ring(inner, d, q, gap=0.0, wide=None):
    r = inner / 2 + d / 2
    if gap <= .001:
        return torus(r, d / 2, q.n(36, 14), q.n(12, 6))
    g = gap / 2 / r
    a = np.linspace(g, TAU - g, q.n(40, 16))
    return sweep(np.stack([r * np.cos(a), r * np.sin(a), 0 * a], 1), circle2(d / 2, q.n(12, 6)), up=(0, 0, 1))


def bail(width, height, wire_d, q, flat=True):
    a = np.linspace(0, TAU, q.n(48, 20), endpoint=False)
    x, z = width / 2 * np.sin(a) * (1 - .28 * np.cos(a - math.pi) * -1), height / 2 * (1 - np.cos(a))
    c = np.stack([x, 0 * a, z], 1)
    k = 1 + (.9 * np.sin(a / 2) ** 2 if flat else 0 * a)
    return sweep(c, circle2(wire_d / 2, q.n(12, 6)), closed=True, up=(0, 1, 0), scale=np.stack([k, np.ones(len(a))], 1))


@generator("jump_ring", "Соединительное кольцо / ушко", "FINDING", (
    enum("kind", "Элемент", (("RING", "Соединительное кольцо"), ("SPLIT", "Двойное кольцо"), ("BAIL", "Ушко подвески"),
                             ("EYE", "Петля со штифтом")), "RING"),
    mm("inner", "Внутренний диаметр", 4, .8, 30), mm("wire", "Толщина проволоки", 1, .3, 5),
    mm("gap", "Разрез", .1, 0, 5, when=(("kind", ("RING",)),)),
    mm("pin", "Длина штифта", 6, 1, 30, when=(("kind", ("EYE",)),)),
), "Кольца, ушки и петли", presets=(("Кольцо 4 мм", {}), ("Ушко", {"kind": "BAIL", "inner": 5}), ("Двойное", {"kind": "SPLIT", "inner": 5, "wire": .7})))
def jump_ring_gen(p, q, sources):
    b = Build()
    i, d = p["inner"], p["wire"]
    if p["kind"] == "RING":
        b.add("Кольцо", jump_ring(i, d, q, p["gap"]))
    elif p["kind"] == "SPLIT":
        jog = .12 * TAU
        a = np.linspace(.04, 2 * TAU - jog - .04, q.n(96, 36))
        r = i / 2 + d / 2
        z = np.interp(a, [0, TAU - jog, TAU, 2 * TAU], [0, 0, d * 1.06, d * 1.06])
        b.add("Двойное кольцо", sweep(np.stack([r * np.cos(a), r * np.sin(a), z], 1), circle2(d / 2, q.n(12, 6)), up=(0, 0, 1)))
    elif p["kind"] == "BAIL":
        b.add("Ушко", bail(i * .8, i * 1.4, d, q))
    else:
        r = i / 2 + d / 2
        b.add("Петля", torus(r, d / 2, q.n(36, 14), q.n(12, 6)))
        b.add("Штифт", cylinder((r - d * .2, 0, 0), (r + p["pin"], 0, 0), d / 2, seg=q.n(14, 8), bevel=d * .12))
    b.info = {"Длина проволоки, мм": round(math.pi * (i + d), 2)}
    return b


@generator("clasp_lobster", "Карабин", "FINDING", (
    mm("length", "Длина", 12, 6, 40), mm("width", "Ширина", 6, 3, 25), mm("thick", "Толщина", 2.6, 1, 8),
    mm("gate_gap", "Зазор язычка", .15, .05, 1), mm("ring", "Отверстие ушка", 2, .8, 8),
), "Корпус, поворотный язычок, ось и ушко", status="Возвратная пружина не моделируется: предусмотрено место, пружина ставится отдельно",
    presets=(("12 мм", {}), ("Крупный 20 мм", {"length": 20, "width": 10, "thick": 4, "ring": 3})))
def clasp_lobster(p, q, sources):
    L, W, T = p["length"], p["width"], p["thick"]
    bar = W * .24
    c = np.array([[-W * .5 + bar / 2, -L * .22], [-W * .5 + bar / 2, L * .18], [-W * .22, L * .42], [W * .12, L * .43],
                  [W * .5 - bar / 2, L * .24], [W * .5 - bar / 2, L * .10]])
    path = catmull(np.column_stack([c, np.zeros(len(c))]), q.n(8, 4))
    k = np.linspace(1.1, .72, len(path))
    sec = pg.fillet(np.array([[1, -1], [1, 1], [-1, 1], [-1, -1]]) * [T / 2, bar / 2], min(bar, T) * .25, 3)
    b = Build().add("Крюк", sweep(path, sec, scale=np.stack([np.linspace(1, .85, len(path)), k], 1), up=(0, 0, 1), cap="FLAT"))
    body = pg.fillet([[-W * .5, -L * .40], [W * .30, -L * .40], [W * .42, -L * .16], [-W * .5 + bar * 1.1, -L * .12], [-W * .5, -L * .12]], W * .08, 4)
    slot = T * .36
    for s in (1, -1):
        z0, z1 = sorted((s * (slot / 2 + p["gate_gap"]), s * T / 2))
        b.add("Щека корпуса", extrude(body, z0, z1, bevel=.08))
    b.add("Спинка корпуса", extrude(pg.rect_c(-W * .5 + bar * .5, -L * .26, bar * .9, L * .26), -T * .45, T * .45, bevel=.08))
    px, py = W * .12, -L * .24
    tip = np.array([W * .5 - bar * .62, L * .10 - bar * .45])
    rp = slot * .24
    hub = rp + p["gate_gap"] * .5 + slot * .30
    to = np.array([W * .36, -L * .08]) - [px, py]
    st = np.array([px, py]) + to / np.linalg.norm(to) * (rp + p["gate_gap"] * .5 + slot * .22)
    gate = np.array([st, [W * .36, -L * .08], [tip[0], tip[1] - p["gate_gap"]]])
    gp = catmull(np.column_stack([gate, [0, 0, 0]]), 6)
    ri_ = rp + p["gate_gap"] * .5
    b.add("Втулка язычка", lathe_closed(np.array([[ri_, -slot * .46], [hub, -slot * .46], [hub, slot * .46], [ri_, slot * .46]]), q.n(24, 12))
          .transformed(trans(px, py, 0)))
    b.add("Язычок", sweep(gp, circle2(slot / 2, q.n(14, 8), slot / 2), up=(0, 0, 1), cap="FLAT"))
    b.add("Рычажок", extrude(pg.rect_c(W * .5, -L * .13, W * .22, L * .05), -slot * .42, slot * .42, bevel=.06))
    b.add("Ось", cylinder((px, py, -T * .56), (px, py, T * .56), rp, seg=q.n(16, 8), bevel=.04))
    r = p["ring"] / 2 + bar * .42
    b.add("Ушко", torus(r, bar * .42, q.n(32, 14), q.n(12, 6)).transformed(trans(-W * .1, -L * .40 - r + bar * .15, 0)))
    b.warnings.append("Пружина язычка не моделируется; подвижность проверьте на прототипе")
    return b


@generator("clasp_spring_ring", "Шпрингельный замок", "FINDING", (
    mm("diameter", "Наружный диаметр", 7, 4, 25), mm("wire", "Толщина трубки", 1.6, .8, 6),
    deg("opening", "Проём", 55, 20, 100), mm("ring", "Отверстие ушка", 1.6, .6, 8),
), "Трубчатое кольцо с подвижной дужкой и пружиной внутри", presets=(("7 мм", {}), ("10 мм", {"diameter": 10, "wire": 2.2})))
def clasp_spring_ring(p, q, sources):
    d = p["wire"]
    r = p["diameter"] / 2 - d / 2
    if r < d:
        raise GeometryError("Трубка слишком толстая для такого диаметра")
    op = math.radians(p["opening"])
    a0, a1 = op / 2 + math.radians(20), TAU - op / 2 + math.radians(20)
    wall = max(.2, d * .16)
    ri = d / 2 - wall
    a = np.linspace(a0, a1, q.n(96, 36))

    def arc(a):
        return np.stack([r * np.cos(a), r * np.sin(a), 0 * a], 1)
    n = q.n(16, 8)
    from ..core.geometry import loft
    from ..core.math_utils import frames
    P = arc(a)
    t, nn, bb = frames(P, False, (0, 0, 1))
    def rings(rad):
        c = circle2(rad, n)
        return P[:, None] + c[None, :, :1] * nn[:, None] + c[None, :, 1:] * bb[:, None]
    b = Build().add("Трубка", loft(np.vstack([rings(d / 2), rings(ri)[::-1]]), closed=True))
    slide = np.linspace(a1 - TAU - math.radians(70), a0 - .02 / r, q.n(40, 16))
    b.add("Дужка", sweep(arc(slide), circle2(ri - .06, n), up=(0, 0, 1)))
    lever = a1 - TAU - math.radians(8)
    s0, s1 = a1 - TAU - math.radians(75), a1 - TAU - math.radians(200)
    turns = 9
    k = q.n(turns * 18, turns * 8)
    u = np.linspace(0, 1, k)
    base = arc(s0 + (s1 - s0) * u)
    rad = np.stack([np.cos(s0 + (s1 - s0) * u), np.sin(s0 + (s1 - s0) * u), 0 * u], 1)
    sw = ri * .20
    rs = ri - sw - .06
    if rs > sw:
        c = base + rs * (np.cos(u * TAU * turns)[:, None] * rad + np.sin(u * TAU * turns)[:, None] * np.array([0, 0, 1.]))
        b.add("Пружина", sweep(c, circle2(sw, 6)))
    stop = arc(np.array([s1 - sw * 1.6 / r, s1 - sw * 1.6 / r - .16]))
    b.add("Упор пружины", sweep(stop, circle2(ri + wall * .5, n), up=(0, 0, 1)))
    lp = arc(np.array([lever]))[0]
    ld = lp / np.linalg.norm(lp)
    b.add("Рычажок", cylinder(lp, lp + ld * d * 1.15, d * .16, seg=q.n(12, 6), bevel=.03))
    b.cutters.append(sweep(arc(np.linspace(lever - math.radians(62), lever + math.radians(9), q.n(24, 10))) + 0,
                           np.array([[-d * .19, -d], [d * .19, -d], [d * .19, 0], [-d * .19, 0]]), up=(0, 0, 1)))
    e = math.pi + math.radians(20)
    er = p["ring"] / 2 + d * .2
    b.add("Ушко", torus(er, d * .2, q.n(28, 12), q.n(10, 6)).transformed(trans((r + d / 2 - wall * .7 + er + d * .2) * np.array([math.cos(e), math.sin(e), 0]))))
    b.warnings.append("Паз рычажка вырезается булевой операцией. Жёсткость пружины не рассчитывается")
    return b


@generator("clasp_toggle", "Застёжка тогл", "FINDING", (
    mm("ring_d", "Внутренний диаметр кольца", 11, 5, 40), mm("wire", "Толщина", 2, .8, 6), mm("bar", "Длина перекладины", 18, 6, 60),
    mm("eye", "Отверстие ушка", 1.8, .6, 8),
), "Кольцо и Т-образная перекладина", presets=(("Классический", {}),))
def clasp_toggle(p, q, sources):
    d, r = p["wire"], p["ring_d"] / 2 + p["wire"] / 2
    if p["bar"] < p["ring_d"] * 1.25:
        raise GeometryError(f"Перекладина выскочит: нужна длина от {p['ring_d'] * 1.25:.1f} мм")
    b = Build().add("Кольцо", torus(r, d / 2, q.n(64, 24), q.n(16, 8)))
    er, ed = p["eye"] / 2 + d * .28, d * .28
    b.add("Ушко кольца", torus(er, ed, q.n(28, 12), q.n(10, 6)).transformed(trans(-r - d / 2 - er + ed * .5, 0, 0)))
    x = r + d + p["bar"] * .15 + 4
    b.add("Перекладина", wire(np.array([[x, -p["bar"] / 2, 0], [x, 0, 0], [x, p["bar"] / 2, 0]]), d * .85, seg=q.n(16, 8)))
    b.add("Шарик", *[sphere((x, s * p["bar"] / 2, 0), d * .62, q.n(20, 10)) for s in (1, -1)])
    b.add("Ушко перекладины", torus(er, ed, q.n(28, 12), q.n(10, 6)).transformed(trans(x + d * .42 + er - ed * .5, 0, 0)))
    b.info = {"Запас перекладины, мм": round((p["bar"] - p["ring_d"]) / 2, 2)}
    return b


@generator("clasp_hinge", "Шарнир", "FINDING", (
    mm("width", "Ширина", 6, 1.5, 40), mm("tube", "Диаметр трубки", 2, .8, 10), mm("pin", "Диаметр штифта", 1, .3, 6),
    cnt("knuckles", "Петель", 3, 3, 9, desc="Нечётное число"), mm("gap", "Зазор", .08, .02, 1), mm("leaf", "Длина створки", 4, 0, 30),
    deg("angle", "Угол раскрытия", 0, -90, 170),
), "Петли с зазором, штифт и две створки", presets=(("Для браслета", {}),))
def clasp_hinge(p, q, sources):
    R, rp, g = p["tube"] / 2, p["pin"] / 2, p["gap"]
    if R - rp - g < .15:
        raise GeometryError("Стенка трубки тоньше 0.15 мм: уменьшите штифт")
    k = p["knuckles"] + (1 - p["knuckles"] % 2)
    w = p["width"] / k
    b = Build()
    for i in range(k):
        y0, y1 = -p["width"] / 2 + i * w + g / 2, -p["width"] / 2 + (i + 1) * w - g / 2
        tube = lathe_closed(np.array([[rp + g, y0], [R, y0], [R, y1], [rp + g, y1]]), q.n(32, 14)).transformed(basis((0, 0, 0), (0, 1, 0)))
        sg = 1 if i % 2 else -1
        a = math.radians(p["angle"]) if sg > 0 else 0.0
        if p["leaf"] > 0:
            t = R * .8
            leaf = extrude(pg.rect_c(sg * (R * .92 + p["leaf"] / 2), (y0 + y1) / 2, p["leaf"], y1 - y0), -R, -R + t)
            m = MeshData.merge([leaf]).transformed(rot((0, 1, 0), -a))
            b.add("Створка", m)
        b.add("Петля", tube)
    b.add("Штифт", cylinder((0, -p["width"] / 2 - .1, 0), (0, p["width"] / 2 + .1, 0), rp, seg=q.n(24, 10), bevel=.05))
    if p["leaf"] > 0:
        t = R * .8
        for sg in (1, -1):
            a = math.radians(p["angle"]) if sg > 0 else 0.0
            x0 = R + g + p["leaf"] * .35
            b.add("Полотно створки", extrude(pg.rect_c(sg * (x0 + p["leaf"] * .4), 0, p["leaf"] * .8, p["width"]), -R, -R + t)
                  .transformed(rot((0, 1, 0), -a)))
    b.info = {"Стенка трубки, мм": round(R - rp - g, 2)}
    return b


@generator("clasp_box", "Коробчатый замок", "FINDING", (
    mm("length", "Длина", 10, 4, 40), mm("width", "Ширина", 6, 3, 30), mm("height", "Высота", 3, 1.8, 12), mm("wall", "Стенка", .7, .4, 3),
    mm("gap", "Зазор язычка", .12, .05, .6),
), "Коробочка с пазом и сложенный пружинный язычок", status="Пружинящие свойства язычка не рассчитываются", presets=(("10 x 6", {}),))
def clasp_box(p, q, sources):
    L, W, H, w = p["length"], p["width"], p["height"], p["wall"]
    b = Build()
    iw, ih = W - 2 * w, H - 2 * w
    if iw < 1 or ih < .5:
        raise GeometryError("Внутри коробки не остаётся места: уменьшите стенку")
    b.add("Коробка", extrude(pg.rect_c(0, 0, L, W), -H / 2, H / 2, bevel=min(.2, w * .3)))
    b.cutters.append(extrude(pg.rect_c(w, 0, L, iw), -ih / 2, ih / 2))
    g = p["gap"]
    x0 = L / 2 + 3
    t = min(.5, ih * .22)
    prof = catmull(np.array([[x0, 0, -ih / 2 + g + t / 2], [x0 - L * .7, 0, -ih / 2 + g + t / 2], [x0 - L * .78, 0, 0], [x0 - L * .7, 0, ih / 2 - g - t / 2],
                             [x0 - L * .2, 0, ih / 2 - g - t / 2]]), q.n(8, 4))
    tg = sweep(prof, np.array([[1, -1], [1, 1], [-1, 1], [-1, -1]]) * [iw / 2 - g, t / 2], up=(0, 1, 0))
    b.add("Язычок", translate(tg, (L * .9, 0, 0)))
    er = 1 + w * .4
    b.add("Ушко", torus(er, w * .5, q.n(28, 12), q.n(10, 6)).transformed(trans(-L / 2 - er + w * .2, 0, 0)))
    return b


@generator("screw", "Резьбовой элемент", "FINDING", (
    enum("kind", "Элемент", (("BOLT", "Винт"), ("STUD", "Шпилька"), ("NUT", "Гайка")), "BOLT"),
    mm("d", "Наружный диаметр резьбы", 1.4, .6, 10), mm("pitch", "Шаг", .3, .1, 2), mm("length", "Длина резьбы", 4, .5, 30),
    mm("head_d", "Диаметр головки", 2.6, 1, 20, when=(("kind", ("BOLT", "NUT")),)), mm("head_h", "Высота головки", 1, .3, 8, when=(("kind", ("BOLT",)),)),
    mm("gap", "Зазор резьбы на сторону", .05, 0, .5, desc="Гайка увеличивается на зазор", when=(("kind", ("NUT",)),)),
), "Метрический профиль 60° с настоящей винтовой поверхностью", heavy=True, presets=(("M1.4", {}), ("Гайка M1.4", {"kind": "NUT", "length": 1.6})))
def screw(p, q, sources):
    from ..core.geometry import loft
    d, P = p["d"], p["pitch"]
    if P > d * .45:
        raise GeometryError("Шаг слишком велик для этого диаметра")
    nut = p["kind"] == "NUT"
    g = p["gap"] if nut else 0
    ro, ri = d / 2 + g, d / 2 - .6134 * P + g
    seg, per = q.n(36, 16), q.n(10, 6)
    turns = p["length"] / P
    m = int(turns * per) + 1
    a = np.linspace(0, TAU, seg, endpoint=False)
    z = np.linspace(0, p["length"], m)
    ph = np.mod(z[:, None] / P - a[None] / TAU, 1.0)
    tri = np.interp(ph, [0, .0625, .4375, .5625, .9375, 1], [1, 1, 0, 0, 1, 1])
    fade = np.minimum(np.minimum(z / P, (p["length"] - z) / P), 1)[:, None] if not nut else 1.0
    r = ri + (ro - ri) * tri * fade
    if nut:
        R = p["head_d"] / 2
        if R - ro < .3:
            raise GeometryError("Стенка гайки тоньше 0.3 мм: увеличьте наружный диаметр")
        hexr = R / np.cos(np.mod(a, TAU / 6) - TAU / 12)
        hexr = hexr * math.cos(TAU / 12) / 1.0
        inner = np.stack([r * np.cos(a), r * np.sin(a), np.repeat(z[:, None], seg, 1)], -1)
        o0 = np.stack([hexr * np.cos(a), hexr * np.sin(a), 0 * a], -1)
        outer = np.stack([o0, o0 + [0, 0, p["length"]]])
        return Build(info={"Витков": round(turns, 1)}).add("Гайка", loft(np.vstack([inner, outer[::-1]]), closed=True))
    b = Build(info={"Витков": round(turns, 1), "Внутренний диаметр резьбы, мм": round(2 * ri, 3)})
    b.add("Резьба", loft(np.stack([r * np.cos(a), r * np.sin(a), np.repeat(z[:, None], seg, 1)], -1)))
    if p["kind"] == "BOLT":
        if p["head_d"] < d * 1.1:
            raise GeometryError("Головка должна быть шире резьбы")
        h = p["head_h"]
        b.add("Головка", lathe([(p["head_d"] / 2, p["length"] - .05), (p["head_d"] / 2, p["length"] + h * .7), (p["head_d"] * .38, p["length"] + h)], q.n(36, 16)))
        b.cutters.append(extrude(pg.rect_c(0, 0, p["head_d"] * 1.2, max(.25, d * .2)), p["length"] + h * .55, p["length"] + h * 1.2))
    return b


@generator("spring", "Пружина", "FINDING", (
    mm("d", "Наружный диаметр", 3, .8, 20), mm("wire", "Проволока", .4, .1, 3), num("turns", "Витков", 8, 2, 60),
    mm("length", "Длина", 8, 1, 80),
), "Геометрия витой пружины", status="Усилие не рассчитывается", presets=(("Для замка", {}),))
def spring(p, q, sources):
    r = (p["d"] - p["wire"]) / 2
    pitch = (p["length"] - p["wire"]) / p["turns"]
    if r <= p["wire"] / 2:
        raise GeometryError("Проволока слишком толстая для такого диаметра")
    if pitch < p["wire"]:
        raise GeometryError("Витки сомкнуты и пересекаются: увеличьте длину или уменьшите число витков")
    a = np.linspace(0, TAU * p["turns"], q.n(int(p["turns"] * 32), int(p["turns"] * 12)))
    c = np.stack([r * np.cos(a), r * np.sin(a), a / TAU * pitch], 1)
    return Build(info={"Шаг витков, мм": round(pitch, 3), "Просвет, мм": round(pitch - p["wire"], 3)}).add(
        "Пружина", sweep(c, circle2(p["wire"] / 2, q.n(12, 6))))
