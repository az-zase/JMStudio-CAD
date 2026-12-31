import math

import numpy as np

from ..core import polygon as pg
from ..core.geometry import circle2, cylinder, extrude, lathe, lathe_closed, sphere, sweep, torus, wire
from ..core.math_utils import TAU, GeometryError, basis, catmull, rot, trans
from ..core.params import Anchor, Build, cnt, deg, enum, flag, generator, mm, pct
from . import settings as st
from .rings import CUTS
from .settings import SAME, stone_size

POST = (
    mm("post_l", "Длина штифта", 10, 6, 14, "Штифт"), mm("post_d", "Диаметр штифта", .9, .6, 1.4, "Штифт", "Обычно 0.8-1.0 мм"),
    flag("nut", "Гайка-бабочка", True, "Штифт", "Отдельная деталь на штифте"),
)


def post(p, q, z=0.0, at=(0, 0)):
    r, L = p["post_d"] / 2, p["post_l"]
    zz = [z + .3, z - L * .72, z - L * .735, z - L * .775, z - L * .79, z - L + r * .6, z - L]
    rr = [r, r, r * .72, r * .72, r, r, r * .35]
    m = lathe(np.stack([rr, zz], 1)[::-1], q.n(20, 10))
    m.verts += [at[0], at[1], 0]
    return m


def butterfly(p, q, z=0.0):
    d = p["post_d"]
    zc = z - p["post_l"] * .755
    out = [lathe_closed(np.array([[d / 2 + .03, zc - .2], [d * 2.4, zc - .2], [d * 2.4, zc + .2], [d / 2 + .03, zc + .2]]), q.n(32, 14))]
    r = d * 1.02
    a = np.linspace(math.pi / 2, -1.15 * math.pi, q.n(28, 12))
    for s in (1, -1):
        c = np.stack([s * (d * 1.75 + .9 * r * np.cos(a)), 0 * a, zc - .1 - r + r * np.sin(a)], 1)
        out.append(sweep(c, np.array([[1, -1], [1, 1], [-1, 1], [-1, -1]]) * [d * 1.5, .16], up=(0, 1, 0)))
    return out


@generator("earring_stud", "Пусета / гвоздик", "EARRING", (
    enum("head", "Верх", (("STONE", "Камень в крапанах"), ("BEZEL", "Камень в глухом касте"), ("SHAPE", "Плоская форма"), ("BALL", "Шарик"),
                          ("DOME", "Полусфера")), "STONE", "Верх"),
    enum("shape", "Форма", pg.SHAPES, "HEART", "Верх", when=(("head", ("SHAPE",)),)),
    enum("cut", "Огранка", CUTS, "ROUND", "Верх", when=(("head", ("STONE", "BEZEL")),)),
    mm("stone_w", "Ширина", 5, 1.5, 30, "Верх"), mm("stone_l", "Высота", 5, 1.5, 30, "Верх", when=lambda g: g("head") == "SHAPE" and pg.not_circle(g) or g("head") in ("STONE", "BEZEL") and g("cut") not in SAME),
    mm("thick", "Толщина", 1.5, .5, 8, "Верх", when=(("head", ("SHAPE",)),)),
    cnt("prongs", "Крапанов", 4, 3, 10, "Верх", when=(("head", ("STONE",)),)),
    mm("prong_d", "Диаметр крапана", .8, .4, 2, "Верх", when=(("head", ("STONE",)),)),
) + st.prong_params((("head", ("STONE",)),), 35) + POST, "Серьга на штифте", presets=(("Гвоздик с камнем", {}), ("Сердце", {"head": "SHAPE", "stone_w": 8, "stone_l": 7.5}),
                                       ("Шарик", {"head": "BALL"}), ("Глухой каст", {"head": "BEZEL"})))
def earring_stud(p, q, sources):
    b = Build()
    w, l = stone_size(p) if p["head"] in ("STONE", "BEZEL") else (p["stone_w"], p["stone_l"])
    z = 0.0
    if p["head"] in ("STONE", "BEZEL"):
        g = st.nominal_gem(p["cut"], w, l, q.n(48, 24, True))
        depth = g.pavilion + .5
        b.anchors.append(Anchor(np.eye(4), w, l, p["cut"]))
        if p["head"] == "STONE":
            b.add("Каст", *st.prong_head(g, p["prongs"], p["prong_d"], depth, q=q, **st.prong_kw(p, g, sources)))
            nt = st.notch(g, st.report_prongs(b, p, g, p["prongs"]), p["bite"] / 100, p["notch"])
            if nt is not None:
                b.notches.append(nt)
            o = pg.offset(g.outline, .2) * .65
            b.add("Донце", extrude(o, -depth - .5, -depth + .15, bevel=.1))
            z = -depth - .5
        else:
            b.add("Глухой каст", *st.bezel(g, .6, depth, q=q))
            b.add("Донце", extrude(pg.offset(g.outline, .4), -depth - .55, -depth + .15, bevel=.1))
            z = -depth - .55
    elif p["head"] == "SHAPE":
        b.add("Форма", extrude(pg.outline(p["shape"], w, l, q.n(120, 48, True)), 0, p["thick"], bevel=min(.3, p["thick"] * .25), bevel_seg=3))
    elif p["head"] == "BALL":
        b.add("Шарик", sphere((0, 0, w / 2 - .1), w / 2, q.n(40, 16)))
    else:
        a = np.linspace(0, math.pi / 2, q.n(12, 5))
        pr = np.vstack([[[w / 2 - .15, 0]], np.stack([w / 2 * np.cos(a), .2 + w * .42 * np.sin(a)], 1)])
        b.add("Полусфера", lathe(pr, q.n(48, 20)))
    b.add("Штифт", post(p, q, z))
    if p["nut"]:
        b.add("Гайка", *butterfly(p, q, z))
    return b


@generator("earring_hoop", "Кольцо / конго", "EARRING", (
    mm("outer", "Наружный диаметр", 20, 7, 90, "Кольцо"), enum("kind", "Конструкция", (("OPEN", "Со штифтом"), ("HINGED", "Конго с шарниром"),
                                                                                    ("ENDLESS", "Бесконечная дужка")), "HINGED", "Кольцо"),
    enum("section", "Сечение", (("ROUND", "Круглое"), ("OVAL", "Овальное"), ("FLAT", "Плоское")), "ROUND", "Кольцо"),
    mm("width", "Ширина", 2.5, .8, 20, "Кольцо"), mm("thick", "Толщина", 2.5, .8, 12, "Кольцо"),
    pct("swell", "Утолщение книзу", 0, 0, 200, "Кольцо"), cnt("stones", "Камней по лицевой стороне", 0, 0, 60, "Камни"),
    mm("stone_d", "Диаметр камней", 1.3, .7, 5, "Камни"),
), "Серьги-кольца", presets=(("Конго 14 мм", {"outer": 14, "section": "FLAT", "width": 3.2, "thick": 1.8}), ("Большое кольцо", {"outer": 45, "kind": "ENDLESS", "width": 2, "thick": 2}),
                             ("Конго с камнями", {"outer": 15, "section": "FLAT", "width": 2.6, "thick": 2, "stones": 12})))
def earring_hoop(p, q, sources):
    T, W = p["thick"], p["width"] if p["section"] != "ROUND" else p["thick"]
    r = p["outer"] / 2 - T / 2
    if r < T * .8:
        raise GeometryError("Диаметр слишком мал для такой толщины")
    sec = circle2(T / 2, q.n(18, 8), W / 2) if p["section"] != "FLAT" else pg.fillet(
        np.array([[1, -1], [1, 1], [-1, 1], [-1, -1]]) * [T / 2, W / 2], min(T, W) * .15, 3)
    b = Build()
    n = q.n(120, 48)

    def arc(a0, a1, k):
        a = np.linspace(a0, a1, k)
        c = np.stack([r * np.sin(a), 0 * a, r * np.cos(a)], 1)
        return a, c, np.stack([np.sin(a), 0 * a, np.cos(a)], 1)

    def scale(a):
        return 1 + p["swell"] / 100 * ((1 - np.cos(a)) / 2) ** 1.5
    if p["kind"] == "ENDLESS":
        g = math.radians(26)
        a, c, up = arc(g, TAU - .02, n)
        b.add("Дужка", sweep(c, sec, up=up, scale=scale(a)))
        a, c, up = arc(-.10, g + .03, q.n(16, 8))
        b.add("Тонкий конец", sweep(c, circle2(min(T, .9) / 2 * .98, q.n(12, 6)), up=up, cap="ROUND"))
    elif p["kind"] == "OPEN":
        g = math.radians(62)
        a, c, up = arc(g, TAU - math.radians(4), n)
        b.add("Дужка", sweep(c, sec, up=up, scale=scale(a), cap="ROUND"))
        e = np.array([r * math.sin(-math.radians(4)), 0, r * math.cos(math.radians(4))])
        ln = min(11, r * 1.25 + T)
        b.add("Штифт", wire(np.array([e, e + [ln * .5, 0, 0], e + [ln, 0, 0]]), .9, seg=q.n(14, 8)))
    else:
        g = math.asin(min(.9, (T * .5 + .1) / r))
        top = math.radians(58)
        a, c, up = arc(top + g, math.pi * 2 - top * .15, n)
        b.add("Лицевая часть", sweep(c, sec, up=up, scale=scale(a)))
        hp = np.array([r * math.sin(top), 0, r * math.cos(top)])
        kr = max(.8, T * .42)
        k = max(W, 2.0)
        for i, (y0, y1) in enumerate(((-k / 2, -k / 6 - .04), (-k / 6 + .04, k / 6 - .04), (k / 6 + .04, k / 2))):
            b.add("Петля", lathe_closed(np.array([[.42, y0], [kr, y0], [kr, y1], [.42, y1]]), q.n(24, 12)).transformed(basis(hp, (0, 1, 0))))
            if i != 1:
                aa, cc, uu = arc(top + math.atan2(kr * .82, r), top + g + .12, 6)
                b.add("Опора петли", sweep(cc + [0, (y0 + y1) / 2, 0], np.array([[1, -1], [1, 1], [-1, 1], [-1, -1]]) * [min(T, kr * 1.4) * .4, (y1 - y0) / 2], up=uu))
        b.add("Ось", cylinder(hp + [0, -k / 2 - .05, 0], hp + [0, k / 2 + .05, 0], .36, seg=q.n(14, 8)))
        aa, cc, uu = arc(top - math.atan2(kr * .8, r), math.radians(-6), q.n(28, 12))
        b.add("Замковая дужка", sweep(cc, circle2(.45, q.n(12, 6), min(k / 6 - .05, .55)), up=uu))
        e = np.array([r * math.sin(-top * .15), 0, r * math.cos(top * .15)])
        b.warnings.append("Замок конго: дужка входит в паз лицевой части; натяг и фиксатор уточняются на прототипе")
        aa, cc, uu = arc(math.radians(2), math.radians(-14), 8)
        b.cutters.append(sweep(cc, circle2(.52, 12, min(k / 6 - .05, .55) + .08), up=uu))
    if p["stones"]:
        d = p["stone_d"]
        if W < d + .4:
            raise GeometryError(f"Для камней {d} мм нужна ширина не менее {d + .4:.1f} мм")
        if p["swell"] > 0:
            raise GeometryError("Дорожка камней поддерживается без утолщения книзу")
        R = p["outer"] / 2 - .02
        da = 2 * math.asin((d + .15) / 2 / R)
        gem = st.nominal_gem("ROUND", d, d, 16)
        a0 = math.radians(75)
        if a0 + da * p["stones"] > math.radians(325):
            raise GeometryError("Камни не помещаются на дуге: уменьшите количество")
        P, N = [], []
        for i in range(p["stones"]):
            a = a0 + da * i
            u = np.array([math.sin(a), 0, math.cos(a)])
            A = basis(u * R, u, (math.cos(a), 0, -math.sin(a)))
            b.anchors.append(Anchor(A, d, d))
            b.cutters.append(st.cutter(gem, min(T * .8, gem.pavilion + .5), q=q).transformed(A))
            P.append(u * R)
            N.append(u)
        b.hold("Корнеры", *st.beads_between(np.array(P), np.array(N), d, False, q))
    return b


@generator("earring_drop", "Подвесная / многоуровневая", "EARRING", (
    enum("hook", "Крепление", (("WIRE", "Швенза-крючок"), ("POST", "Штифт"), ("LEVER", "Английский замок")), "WIRE", "Крепление"),
    cnt("levels", "Уровней", 2, 1, 6, "Подвес"),
    enum("shape", "Форма элементов", pg.SHAPES, "PEAR", "Подвес"), mm("w", "Ширина первого элемента", 5, 1.5, 40, "Подвес"),
    mm("l", "Высота первого элемента", 8, 1.5, 60, "Подвес", when=pg.not_circle), pct("grow", "Размер каждого следующего", 135, 40, 250, "Подвес"),
    mm("thick", "Толщина элементов", 1.4, .5, 6, "Подвес"), flag("frame", "Рамки вместо сплошных форм", True, "Подвес"),
    mm("frame_w", "Ширина рамки", 1, .4, 6, "Подвес", when=(("frame", (True,)),)), mm("ring", "Соединительные кольца, внутр. диаметр", 1.8, .8, 8, "Подвес"),
), "Несколько подвижных уровней на соединительных кольцах", presets=(("Капли", {}), ("Каскад кругов", {"shape": "CIRCLE", "w": 5, "l": 5, "levels": 3}),
                                                                      ("Один лист", {"shape": "MARQUISE", "levels": 1, "w": 8, "l": 22})))
def earring_drop(p, q, sources):
    p = pg.one_size(p)
    b = Build()
    d = .8
    z = 0.0
    eye = p["ring"] / 2 + d * .15
    ew = .7
    if p["hook"] == "WIRE":
        c = catmull(np.array([[0, 0, -.6], [0, 0, 2.5], [.6, 0, 7], [3.6, 0, 10.2], [7.2, 0, 8], [8.4, 0, 1.5], [8.6, 0, -5], [9.6, 0, -8]]), q.n(10, 5))
        b.add("Швенза", wire(c, .85, seg=q.n(12, 6)))
        b.add("Шарик", sphere((0, 0, .6), 1.0, q.n(20, 10)))
        base = -.6
    elif p["hook"] == "POST":
        for name, mm_ in (("Верх", lathe([(1.8, 0), (2.2, .4), (1.7, 1.1), (.4, 1.5)], q.n(32, 14))), ("Штифт", post({"post_l": 10, "post_d": .9}, q, 0))):
            b.add(name, mm_.transformed(trans(0, 0, 2) @ rot((1, 0, 0), math.pi / 2)))
        base = -.05
    else:
        c = catmull(np.array([[0, 0, 0], [-1.0, 0, 5], [1.5, 0, 9.4], [6, 0, 9.6], [8.6, 0, 5.5], [8.8, 0, 1.2]]), q.n(10, 5))
        b.add("Дужка", wire(c, .95, seg=q.n(12, 6)))
        c2 = catmull(np.array([[0, 0, 0], [3, 0, -1.6], [6.4, 0, -1.4], [9.1, 0, .6], [9.3, 0, 3.2]]), q.n(10, 5))
        b.add("Рычаг", sweep(c2, np.array([[1, -1], [1, 1], [-1, 1], [-1, -1]]) * [1.1, .4], up=(0, 1, 0)))
        b.add("Лицевая", sphere((-.3, 0, .4), 1.5, q.n(24, 12)))
        b.warnings.append("Английский замок: форма дужки и рычага; пружинение рычага проверяется на прототипе")
        base = -.95
    R_eye = eye + ew / 2
    z = base - R_eye + ew * .4
    b.add("Ушко", torus(R_eye, ew / 2, q.n(26, 12), q.n(10, 6)).transformed(trans(0, 0, z) @ rot((1, 0, 0), math.pi / 2)))
    w, l = p["w"], p["l"]
    jr = p["ring"] / 2 + ew / 2 + .25
    z_eye = z
    for i in range(p["levels"]):
        zc = z_eye - R_eye - jr + ew + .06
        b.add("Соединительное кольцо", torus(jr, ew / 2, q.n(26, 12), q.n(10, 6)).transformed(trans(0, 0, zc) @ rot((0, 1, 0), math.pi / 2)))
        z_e2 = zc - jr - R_eye + ew + .06
        out = pg.outline(p["shape"], w, l, q.n(96, 40, True))
        if p["shape"] == "HEART":
            top = out[np.abs(out[:, 0]) < w * .08, 1].max()
        else:
            top = out[np.abs(out[:, 0]) < max(.12 * w, .3), 1].max()
        zt = z_e2 - R_eye + ew * .35
        holes = [pg.offset(out, -p["frame_w"])] if p["frame"] else []
        m = extrude(out, -p["thick"] / 2, p["thick"] / 2, holes, bevel=min(.2, p["thick"] * .2), bevel_seg=2)
        b.add("Элемент", m.transformed(trans(0, 0, zt - top) @ rot((1, 0, 0), math.pi / 2)))
        b.add("Ушко", torus(R_eye, ew / 2, q.n(26, 12), q.n(10, 6)).transformed(trans(0, 0, z_e2) @ rot((1, 0, 0), math.pi / 2)))
        lo = zt - top + out[:, 1].min()
        if i < p["levels"] - 1:
            xb = out[np.abs(out[:, 0]) < max(.12 * w, .3), 1].min()
            z_eye = zt - top + xb - R_eye + ew * .35
            b.add("Ушко", torus(R_eye, ew / 2, q.n(26, 12), q.n(10, 6)).transformed(trans(0, 0, z_eye) @ rot((1, 0, 0), math.pi / 2)))
        w, l = w * p["grow"] / 100, l * p["grow"] / 100
    b.info = {"Длина подвеса, мм": round(-lo, 1)}
    return b


@generator("earring_cuff", "Кафф", "EARRING", (
    mm("inner", "Внутренний диаметр", 11, 6, 25), mm("width", "Ширина", 5, 1, 25), mm("thick", "Толщина", 1.3, .6, 5),
    deg("opening", "Проём", 75, 20, 160), cnt("bands", "Полос", 1, 1, 5), flag("balls", "Шарики на концах", False, desc="Для узкой одиночной полосы",
         when=lambda g: g("bands") == 1 and g("width") <= 1.6 * g("thick")),
), "Разомкнутый кафф без прокола", presets=(("Гладкий", {}), ("С шариками", {"width": 1.8, "thick": 1.6, "balls": True}), ("Тройной", {"bands": 3, "width": 9})))
def earring_cuff(p, q, sources):
    r = p["inner"] / 2 + p["thick"] / 2
    g = math.radians(p["opening"]) / 2
    a = np.linspace(math.pi + g, 3 * math.pi - g, q.n(80, 32))
    k = p["bands"]
    w = (p["width"] - (k - 1) * .6) / k
    if w < .8:
        raise GeometryError("Полосы получаются уже 0.8 мм: увеличьте ширину")
    b = Build()
    sec = pg.fillet(np.array([[1, -1], [1, 1], [-1, 1], [-1, -1]]) * [p["thick"] / 2, w / 2], min(w, p["thick"]) * .3, 4)
    up = np.stack([np.sin(a), 0 * a, np.cos(a)], 1)
    for i in range(k):
        y = (i - (k - 1) / 2) * (w + .6)
        c = np.stack([r * np.sin(a), 0 * a + y, r * np.cos(a)], 1)
        ball = p["balls"] and k == 1 and w <= p["thick"] * 1.6
        b.add("Полоса", sweep(c, sec, up=up, cap="FLAT" if ball else "ROUND"))
        if ball:
            b.add("Шарик", *[sphere(c[j], max(p["thick"], w) * .72, q.n(20, 10)) for j in (0, -1)])
    if p["balls"] and not (k == 1 and w <= p["thick"] * 1.6):
        b.warnings.append("Шарики ставятся только на узкую одиночную полосу")
    if k > 1:
        for j in (2, len(a) // 2, len(a) - 3):
            c = np.array([[r * math.sin(a[j]), y, r * math.cos(a[j])] for y in (-p["width"] / 2 + w * .5, 0, p["width"] / 2 - w * .5)])
            b.add("Перемычка", wire(c, p["thick"] * .9, seg=q.n(12, 6)))
    b.info = {"Просвет для уха, мм": round(2 * (r - p["thick"] / 2) * math.sin(g), 2)}
    return b
