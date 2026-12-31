import math

import numpy as np

from ..core import polygon as pg
from ..core.geometry import circle2, cylinder, extrude, lathe_closed, sweep, torus, wire
from ..core.math_utils import TAU, GeometryError, basis, rot, trans
from ..core.params import Anchor, Build, cnt, deg, enum, flag, generator, mm, pct
from . import settings as st
from .clasps import bail
from .rings import CUTS
from .settings import stone_size

BAIL = (
    enum("bail", "Подвес", (("RING", "Ушко и кольцо"), ("LOOP", "Петля"), ("SIDE", "Два боковых ушка"), ("NONE", "Нет")), "RING", "Подвес"),
    mm("bail_d", "Внутренний диаметр ушка", 3, 1, 14, "Подвес"),
)


def top_y(out, x=0.0):
    a, b = out, np.roll(out, -1, 0)
    m = (np.minimum(a[:, 0], b[:, 0]) <= x + 1e-9) & (np.maximum(a[:, 0], b[:, 0]) >= x - 1e-9)
    d = b[m, 0] - a[m, 0]
    t = np.where(np.abs(d) < 1e-9, 0, (x - a[m, 0]) / np.where(np.abs(d) < 1e-9, 1, d))
    return float((a[m, 1] + np.clip(t, 0, 1) * (b[m, 1] - a[m, 1])).max())


def add_bail(b, p, q, out, thick):
    if p["bail"] == "NONE":
        return
    d = max(.8, min(1.4, thick * .7))
    if p["bail"] == "SIDE":
        x = np.abs(out[:, 0]).max() * .62
        for s in (1, -1):
            y = top_y(out, s * x)
            r = p["bail_d"] / 2 + d / 2
            b.add("Ушко", torus(r, d / 2, q.n(30, 14), q.n(12, 6)).transformed(trans(s * x, y + r - d * .45, 0)))
        return
    y = top_y(out)
    if p["bail"] == "LOOP":
        b.add("Петля", bail(p["bail_d"] * 1.15 + d, p["bail_d"] * 1.7 + d, d, q).transformed(
            trans(0, y - d * .25, 0) @ rot((0, 1, 0), math.pi / 2) @ rot((1, 0, 0), -math.pi / 2)))
        return
    r1 = d * .75 + d / 2
    ye = y + r1 - d * .45
    if p["shape"] == "HEART":
        ye = max(ye, out[:, 1].max() + r1 * .15)
        b.add("Ножка ушка", cylinder((0, y - d * .4, 0), (0, ye - r1 + d * .1, 0), d * .42, seg=q.n(12, 6)))
    b.add("Ушко", torus(r1, d * .42, q.n(26, 12), q.n(10, 6)).transformed(trans(0, ye, 0)))
    r2 = p["bail_d"] / 2 + d * .42
    r2 = max(r2, d * 1.1)
    b.add("Кольцо подвеса", torus(r2, d * .42, q.n(34, 14), q.n(10, 6)).transformed(
        trans(0, ye + r1 + r2 - d * .84 - .08, 0) @ rot((0, 1, 0), math.pi / 2)))


def domed(out, thick, dome, q, face=None):
    c = (out.min(0) + out.max(0)) / 2
    if not pg.points_in_polygon(c[None], out)[0]:
        raise GeometryError("Для этой формы выпуклая поверхность не строится: выберите плоскую")
    from ..core.geometry import loft
    k = q.n(12, 6)
    a = np.linspace(0, math.pi / 2, k)
    st_ = [(1.0, -thick / 2), (1.0, thick / 2)] + [(math.cos(x), thick / 2 + dome * math.sin(x)) for x in a[1:-1]] + [(.03, thick / 2 + dome)]
    return loft([np.column_stack([c + (out - c) * s, np.full(len(out), z)]) for s, z in st_])


@generator("pendant_shape", "Подвеска", "PENDANT", (
    enum("shape", "Форма", pg.SHAPES, "HEART", "Форма"), cnt("points", "Лучей / лепестков", 5, 3, 24, "Форма", when=(("shape", ("STAR", "FLOWER")),)),
    mm("w", "Ширина", 18, 3, 90, "Форма"), mm("l", "Высота", 18, 3, 120, "Форма", when=pg.not_circle), mm("thick", "Толщина", 1.8, .5, 12, "Форма"),
    mm("dome", "Выпуклость", 0, 0, 15, "Форма", "Объёмный кулон"), mm("bevel", "Скругление кромки", .4, 0, 3, "Форма"),
    enum("inside", "Внутри", (("SOLID", "Сплошная"), ("FRAME", "Рамка"), ("STONE", "Камень в центре"), ("PAVE", "Паве"),
                              ("PIERCED", "Сквозной узор")), "SOLID", "Наполнение"),
    mm("frame_w", "Ширина рамки", 2, .5, 20, "Наполнение", when=(("inside", ("FRAME", "PIERCED", "PAVE")),)),
    enum("cut", "Огранка", CUTS, "ROUND", "Наполнение", when=(("inside", ("STONE",)),)),
    mm("stone_w", "Ширина камня", 5, 1, 40, "Наполнение", when=(("inside", ("STONE", "PAVE")),)),
    mm("stone_l", "Длина камня", 5, 1, 40, "Наполнение", when=(("inside", ("STONE",)),)),
    mm("cell", "Размер ячейки", 2.2, .8, 12, "Наполнение", when=(("inside", ("PIERCED",)),)),
) + BAIL, "Геометрические, объёмные, с камнями и сквозным узором",
    presets=(("Сердце", {}), ("Объёмное сердце", {"dome": 3.2, "thick": 1.2}), ("Капля с камнем", {"shape": "PEAR", "w": 14, "l": 22, "inside": "STONE", "stone_w": 6}),
             ("Рамка-круг", {"shape": "CIRCLE", "inside": "FRAME"}), ("Крест", {"shape": "CROSS", "w": 16, "l": 26, "thick": 2.4}),
             ("Соты", {"shape": "HEXAGON", "inside": "PIERCED", "w": 20, "l": 20}), ("Паве-сердце", {"inside": "PAVE", "stone_w": 1.5, "frame_w": 1.2}),
             ("Полумесяц", {"shape": "CRESCENT", "bail": "LOOP"})))
def pendant_shape(p, q, sources):
    p = pg.one_size(p)
    out = pg.outline(p["shape"], p["w"], p["l"], q.n(160, 64, True), p["points"])
    t = p["thick"]
    b = Build()
    bev = min(p["bevel"], t * .45)
    ins = p["inside"]
    if p["dome"] > 0 and ins != "SOLID":
        b.warnings.append("Выпуклость применяется только к сплошной форме")
    if ins == "SOLID":
        b.add("Основа", domed(out, t, p["dome"], q) if p["dome"] > 0 else extrude(out, -t / 2, t / 2, bevel=bev, bevel_seg=q.n(4, 2)))
    elif ins == "FRAME":
        b.add("Рамка", extrude(out, -t / 2, t / 2, [pg.offset(out, -p["frame_w"])], bevel=min(bev, p["frame_w"] * .3), bevel_seg=q.n(4, 2)))
    elif ins == "PIERCED":
        c, wall = p["cell"], max(.6, p["cell"] * .28)
        inner = pg.offset(out, -p["frame_w"])
        holes = []
        dx, dy = c + wall, (c + wall) * math.sqrt(3) / 2
        ny, nx = int(p["l"] / dy) + 1, int(p["w"] / dx) + 1
        base = pg.outline("HEXAGON", c * 1.1547, c, 12)
        base = np.stack([base[:, 1], base[:, 0]], 1)[::-1]
        for j in range(-ny, ny + 1):
            for i in range(-nx, nx + 1):
                o = np.array([(i + (j % 2) * .5) * dx, j * dy])
                if pg.points_in_polygon(o[None], inner)[0] and pg.distance_to_polyline(o[None], inner)[0] > c * .60:
                    holes.append(base + o)
        if not holes:
            raise GeometryError("Ни одна ячейка не помещается: уменьшите ячейку или рамку")
        b.add("Основа", extrude(out, -t / 2, t / 2, holes, bevel=min(bev, wall * .25)))
        b.info["Отверстий"] = len(holes)
    elif ins == "STONE":
        w, l = stone_size(p)
        g = st.nominal_gem(p["cut"], w, l, q.n(48, 24, True))
        c0 = (out.min(0) + out.max(0)) / 2
        if p["shape"] == "PEAR":
            c0 = np.array([0, out[:, 1].min() + p["w"] / 2])
        z = t / 2 + g.girdle
        M = trans(c0[0], c0[1], z)
        if pg.distance_to_polyline(c0[None], out)[0] < max(w, l) / 2 + .5:
            raise GeometryError("Камень не помещается в форму: увеличьте подвеску или уменьшите камень")
        b.add("Основа", extrude(out, -t / 2, t / 2, bevel=bev, bevel_seg=q.n(4, 2)))
        b.add("Глухой каст", *[m.transformed(M) for m in st.bezel(g, .6, g.girdle / 2 + t * .8, q=q)])
        b.cutters.append(st.cutter(g, g.pavilion + t, q=q).transformed(M))
        b.anchors.append(Anchor(M, w, l, p["cut"]))
    else:
        d = p["stone_w"]
        inner = pg.offset(out, -p["frame_w"] * .5)
        g = st.nominal_gem("ROUND", d, d, q.n(20, 10, True))
        pt = []
        dx, dy = d + .15, (d + .15) * math.sqrt(3) / 2
        for j in range(-int(p["l"] / dy), int(p["l"] / dy) + 1):
            for i in range(-int(p["w"] / dx), int(p["w"] / dx) + 1):
                pt.append(((i + (j % 2) * .5) * dx, j * dy))
        pt = np.array(pt)
        ok = pg.points_in_polygon(pt, inner)
        ok[ok] = pg.distance_to_polyline(pt[ok], inner) > d * .5
        pt = pt[ok]
        if not len(pt):
            raise GeometryError("Ни один камень не помещается: уменьшите диаметр")
        P = np.column_stack([pt, np.full(len(pt), t / 2 - .02)])
        b.add("Основа", extrude(out, -t / 2, t / 2, bevel=min(bev, .25), bevel_seg=2))
        cut = st.cutter(g, max(t * .75, g.girdle), q=q)
        for x in P:
            b.anchors.append(Anchor(trans(x), d, d))
            b.cutters.append(cut.transformed(trans(x)))
        b.hold("Корнеры", *st.pave_beads(P, np.tile([0, 0, 1.], (len(P), 1)), d, .15, max(.35, d * .28), q))
        b.info["Камней, шт."] = len(P)
    add_bail(b, p, q, out, t)
    return b


@generator("pendant_locket", "Медальон", "PENDANT", (
    enum("shape", "Форма", tuple(i for i in pg.SHAPES if i[0] in ("OVAL", "CIRCLE", "CUSHION", "OCTAGON", "HEART")), "OVAL", "Форма"),
    mm("w", "Ширина", 18, 8, 70, "Форма"), mm("l", "Высота", 23, 8, 90, "Форма", when=pg.not_circle), mm("depth", "Глубина половины", 2.6, 1.2, 12, "Форма"),
    mm("wall", "Стенка", .8, .4, 3, "Форма"), deg("angle", "Раскрытие", 0, 0, 170, "Шарнир"), mm("gap", "Зазор половин", .06, .02, .5, "Шарнир"),
) + BAIL, "Две полые створки на шарнире с защёлкой", status="Натяг защёлки не рассчитывается",
    presets=(("Овальный", {}), ("Раскрытый", {"angle": 110}), ("Сердце", {"shape": "HEART", "w": 21, "l": 20})))
def pendant_locket(p, q, sources):
    p = pg.one_size(p)
    from ..core.geometry import loft
    out = pg.outline(p["shape"], p["w"], p["l"], q.n(120, 48, True))
    D, w, g = p["depth"], p["wall"], p["gap"] / 2
    if D - w < .5:
        raise GeometryError("Полость получается мельче 0.5 мм: увеличьте глубину половины")
    c = (out.min(0) + out.max(0)) / 2
    k = q.n(8, 4)
    a = np.linspace(0, math.pi / 2, k)

    def ring(s, off, z):
        return np.column_stack([c + (pg.offset(out, off) - c) * s, np.full(len(out), z)])
    outer = [ring(max(.05, 1 - (1 - math.cos(x)) * .98), 0, g + D * .45 + D * .55 * math.sin(x)) for x in a][::-1]
    lip = [ring(1, 0, g), ring(1, -w, g)]
    iD = D - w
    inner = [ring(max(.05, 1 - (1 - math.cos(x)) * .98), -w, g + iD * .45 + iD * .55 * math.sin(x)) for x in a]
    half = loft(outer + lip + inner)
    b = Build()
    R = max(.9, w * 1.2)
    iw = int(np.argmax(out[:, 0]))
    y0c = float(out[iw, 1]) if p["shape"] == "HEART" else 0.0
    ln = min(p["l"] * (.24 if p["shape"] == "HEART" else .34), 9)
    turned = np.stack([-out[:, 1], out[:, 0]], 1)[::-1]
    left = max(-top_y(turned * [1, -1], -y) for y in (y0c - ln / 2, y0c, y0c + ln / 2))
    hx = -(np.abs(out[:, 0]).max() + R * .55)
    reach = left - hx + w * .6
    A = trans(hx, 0, 0) @ rot((0, 1, 0), -math.radians(p["angle"])) @ trans(-hx, 0, 0)
    b.add("Лицевая створка", half.transformed(A))
    b.add("Задняя створка", half.transformed(np.diag([1., 1, -1, 1])))
    ys = y0c + np.linspace(-ln / 2, ln / 2, 4)
    for i in range(3):
        y0, y1 = ys[i] + .04, ys[i + 1] - .04
        M = A if i % 2 else np.eye(4)
        s = 1 if i % 2 else -1
        b.add("Петля", lathe_closed(np.array([[R * .45, y0], [R, y0], [R, y1], [R * .45, y1]]), q.n(24, 12)).transformed(basis((hx, 0, 0), (0, 1, 0))))
        web = extrude(pg.rect_c(hx + R * .45 + (reach - R * .45 + w) / 2, (y0 + y1) / 2, reach - R * .45 + w, y1 - y0), *sorted((s * (g + .02), s * (R * .8 + g))))
        b.add("Опора петли", web.transformed(M))
    b.add("Штифт", cylinder((hx, y0c - ln / 2, 0), (hx, y0c + ln / 2, 0), R * .45 - .05, seg=q.n(16, 8)))
    xr = np.abs(out[:, 0]).max()
    b.add("Язычок защёлки", extrude(pg.rect_c(xr - w * .5, y0c, w * .5, 2.2), -D * .32, D * .3, bevel=.05))
    b.warnings.append("Защёлка - посадка по кромке; усилие и ресурс проверяются на прототипе")
    add_bail(b, p, q, out, D)
    return b


@generator("pendant_tiers", "Многоуровневая подвеска", "PENDANT", (
    enum("shape", "Форма", pg.SHAPES, "CIRCLE", "Форма"), cnt("levels", "Уровней", 3, 1, 7, "Форма"),
    mm("w", "Ширина верхнего", 8, 2, 60, "Форма"), pct("grow", "Размер следующего", 80, 40, 200, "Форма"), pct("ratio", "Высота / ширина", 100, 50, 300, "Форма", when=pg.not_circle),
    mm("thick", "Толщина", 1.4, .5, 8, "Форма"), flag("stones", "Камни в центре", True, "Форма"), pct("stone_k", "Размер камня", 40, 15, 70, "Форма", when=(("stones", (True,)),)),
) + BAIL, "Подвижные звенья друг под другом", presets=(("Каскад", {}), ("Растущие капли", {"shape": "PEAR", "ratio": 150, "grow": 130, "w": 5})))
def pendant_tiers(p, q, sources):
    b = Build()
    w, t, y = p["w"], p["thick"], 0.0
    d = max(.7, t * .55)
    R = d * 1.25
    J = d * 1.55
    for i in range(p["levels"]):
        out = pg.outline(p["shape"], w, w * p["ratio"] / 100, q.n(96, 40, True))
        yt = top_y(out)
        if i:
            ye = y - R + d * .35
            b.add("Ушко", torus(R, d / 2, q.n(26, 12), q.n(10, 6)).transformed(trans(0, ye, 0)))
            yj = ye - R - J + d + .06
            b.add("Соединительное кольцо", torus(J, d / 2, q.n(26, 12), q.n(10, 6)).transformed(trans(0, yj, 0) @ rot((0, 1, 0), math.pi / 2)))
            ye2 = yj - J - R + d + .06
            b.add("Ушко", torus(R, d / 2, q.n(26, 12), q.n(10, 6)).transformed(trans(0, ye2, 0)))
            y = ye2 - R + d * .35
        o = out + [0, y - yt]
        first = o if i == 0 else None
        b.add("Уровень", extrude(o, -t / 2, t / 2, bevel=min(.3, t * .25), bevel_seg=2))
        if first is not None:
            add_bail(b, p, q, o, t)
        if p["stones"]:
            s = w * p["stone_k"] / 100
            cy = y - yt + ((out[:, 1].min() + w / 2) if p["shape"] == "PEAR" else 0)
            if s < 1:
                b.warnings.append("Камни мельче 1 мм на нижних уровнях")
            g = st.nominal_gem("ROUND", s, s, q.n(28, 14, True))
            M = trans(0, cy, t / 2 + g.girdle)
            if pg.distance_to_polyline(np.array([[0, cy]]), o)[0] < s / 2 + .55:
                raise GeometryError("Камень не помещается в форму уровня: уменьшите размер камня")
            b.add("Каст", *[m.transformed(M) for m in st.bezel(g, .5, g.girdle / 2 + t * .8, q=q)])
            b.cutters.append(st.cutter(g, g.pavilion + t, q=q).transformed(M))
            b.anchors.append(Anchor(M, s, s))
        y = o[:, 1].min() if p["shape"] != "HEART" else o[:, 1].min()
        w *= p["grow"] / 100
    b.info = {"Высота, мм": round(-y + p["w"] * .5, 1)}
    return b


@generator("name_bar", "Основа именной подвески", "PENDANT", (
    mm("length", "Длина", 32, 8, 120), mm("bar", "Толщина планки", 1.4, .5, 6), mm("sag", "Прогиб", 2, -10, 20),
    mm("eye", "Отверстие ушек", 1.8, .6, 8), enum("ends", "Концы", (("EYES", "Ушки"), ("SCROLL", "Завитки с ушками")), "SCROLL"),
), "Планка с ушками, которая связывает буквы надписи в одну деталь", presets=(("Под имя 32 мм", {}),))
def name_bar(p, q, sources):
    L, d = p["length"], p["bar"]
    x = np.linspace(-L / 2, L / 2, q.n(60, 24))
    c = np.stack([x, -p["sag"] * (1 - (2 * x / L) ** 2), 0 * x], 1)
    b = Build().add("Планка", sweep(c, circle2(d / 2, q.n(14, 8)), up=(0, 0, 1), cap="ROUND"))
    r = p["eye"] / 2 + d * .4
    for s in (1, -1):
        b.add("Ушко", torus(r, d * .4, q.n(28, 12), q.n(12, 6)).transformed(trans(s * (L / 2 + r - d * .3), 0, 0)))
        if p["ends"] == "SCROLL":
            a = np.linspace(0, 1.7 * TAU, q.n(64, 28))
            rr = L * .07 * (1 - a / a[-1] * .8)
            sp = np.stack([s * (L / 2 - L * .11 + rr * np.sin(a)), L * .07 - rr * np.cos(a) * 1 , 0 * a], 1)
            b.add("Завиток", wire(sp, d * .7, seg=q.n(12, 6)))
    b.warnings.append("Надпись добавляется инструментом «Текст» и объединяется с планкой булевым сложением")
    return b
