import math
from dataclasses import replace
from functools import lru_cache

import numpy as np

from ..core import polygon as pg
from ..core.geometry import MeshData, circle2, cylinder, extrude, lathe_closed, sphere, sweep, tile, torus, wire
from ..core.math_utils import TAU, GeometryError, apply_m, basis, frames, path_length, polyline_distance, resample, rot, sample_at, trans, unit
from ..core.params import Anchor, Build, Quality, cnt, curve_points, deg, enum, flag, generator, mm, src
from ..core.solid import touching
from ..core.track import Tube, lay
from ..gems import cuts
from . import settings as st

LINKS = (("ANCHOR", "Якорная"), ("CURB", "Панцирная"), ("RHOMB", "Ромбовидная"), ("ROUND", "Ролло (круглые звенья)"),
         ("BISMARK", "Бисмарк"), ("SNAKE", "Снейк"), ("CORD", "Кордовая"), ("DECOR", "Декоративные звенья"),
         ("CUSTOM", "Своя форма звена"))
WIRES = (("ROUND", "Круглое"), ("OVAL", "Овальное"), ("SQUARE", "Квадратное"), ("FLAT", "Плоское"))


def wire_section(kind, d, n):
    if kind == "OVAL":
        return circle2(d / 2, n, d * .36)
    if kind == "SQUARE":
        return pg.fillet(np.array([[1, -1], [1, 1], [-1, 1], [-1, -1]]) * d * .43, d * .12, 2)
    if kind == "FLAT":
        return pg.fillet(np.array([[1, -1], [1, 1], [-1, 1], [-1, -1]]) * [d * .28, d * .5], d * .1, 2)
    return circle2(d / 2, n)


def link_center(kind, L, W, n, custom=None):
    if kind == "RHOMB":
        p = pg.fillet([[L / 2, 0], [0, W / 2], [-L / 2, 0], [0, -W / 2]], min(L, W) * .16, 6)
        lo, hi = p.min(0), p.max(0)
        p = p / (hi - lo) * [L, W]
    elif kind == "CUSTOM":
        if custom is None or len(custom) < 4:
            raise GeometryError("Выберите замкнутую кривую - форму звена")
        c = pg.ccw(np.asarray(custom, float)[:, :2])
        lo, hi = c.min(0), c.max(0)
        p = (c - (lo + hi) / 2) / (hi - lo) * [L, W]
    elif L > W * 1.02:
        r = W / 2
        a = np.linspace(-math.pi / 2, math.pi / 2, 24)
        e = np.stack([(L / 2 - r) + r * np.cos(a), r * np.sin(a)], 1)
        p = np.vstack([e, -e])
    else:
        p = pg.outline("OVAL", L, W, 64)
    p = resample(p, n, True)
    return np.column_stack([p, np.zeros(n)])


def twist_link(c, angle):
    L = np.ptp(c[:, 0])
    a = c[:, 0] / (L / 2) * angle
    return np.stack([c[:, 0], c[:, 1] * np.cos(a) - c[:, 2] * np.sin(a), c[:, 1] * np.sin(a) + c[:, 2] * np.cos(a)], 1)


def solve_pitch(a, b, need, L):
    p = L * .995
    step = L / 160
    while p > L * .12:
        q = b + [p, 0, 0]
        if polyline_distance(a, q, True, True) >= need and _linked(a, q):
            lo, hi = p, p + step
            for _ in range(14):
                m = (lo + hi) / 2
                q = b + [m, 0, 0]
                if polyline_distance(a, q, True, True) >= need and _linked(a, q):
                    lo = m
                else:
                    hi = m
            return lo
        p -= step
    raise GeometryError("Звенья не помещаются друг в друга: увеличьте размер звена или уменьшите толщину проволоки")


def _linked(a, b):
    a1, b1 = np.roll(a, -1, 0), np.roll(b, -1, 0)
    ma, mb, da, db = (a + a1) / 2, (b + b1) / 2, a1 - a, b1 - b
    r = ma[:, None] - mb[None]
    k = np.sum(np.cross(da[:, None], db[None]) * r, -1) / np.maximum(np.linalg.norm(r, axis=2) ** 3, 1e-12)
    return abs(k.sum() / (4 * math.pi)) > .5


CHAIN_PATH = (
    enum("path", "Укладка", (("LINE", "Прямая"), ("CIRCLE", "Окружность"), ("DRAPE", "На шее"), ("CURVE", "По кривой")), "LINE", "Длина"),
    src("path_curve", "Кривая укладки", "CURVE", "Длина", when=(("path", ("CURVE",)),)),
    mm("length", "Длина", 60, 5, 1200, "Длина", "Для колье обычно 400-550 мм", when=(("path", ("LINE", "CIRCLE", "DRAPE")),)),
)


def chain_path(p, sources):
    L = p["length"]
    if p["path"] == "CURVE":
        c = sources.get("path_curve")
        if not c:
            raise GeometryError("Выберите кривую укладки")
        return np.asarray(c[0][0], float), bool(c[0][1])
    if p["path"] == "CIRCLE":
        a = np.linspace(0, TAU, 256, endpoint=False)
        r = L / TAU
        return np.stack([r * np.sin(a), 0 * a, r * np.cos(a)], 1), True
    if p["path"] == "DRAPE":
        a = np.linspace(-.5, .5, 200)
        x = a * L * .42
        z = L * .30 * (np.cosh(a * 3.6) - 1) / (math.cosh(1.8) - 1)
        c = np.stack([x, 0 * a, z], 1)
        return c * (L / path_length(c)), False
    return np.array([[-L / 2, 0, 0], [L / 2, 0, 0]], float), False


def place_on_path(path, closed, pitch, count, up):
    s = np.arange(count) * pitch + (0 if closed else pitch / 2)
    total = path_length(path, closed)
    if not closed:
        s += (total - count * pitch) / 2
    e = min(pitch * .5, total * .01)
    P = sample_at(path, s, closed)
    T = sample_at(path, s + e, closed) - sample_at(path, s - e, closed)
    T /= np.linalg.norm(T, axis=1, keepdims=True)
    out = []
    for o, t in zip(P, T):
        z = np.asarray(up, float) - (np.asarray(up) @ t) * t
        z = z if np.linalg.norm(z) > 1e-6 else np.array([0., 1., 0.])
        z /= np.linalg.norm(z)
        m = np.eye(4)
        m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = t, np.cross(z, t), z, o
        out.append(m)
    return np.array(out)


@generator("chain", "Цепь", "CHAIN", (
    enum("kind", "Плетение", LINKS, "ANCHOR", "Звено"),
    src("link_curve", "Кривая звена", "CURVE", "Звено", when=(("kind", ("CUSTOM",)),)),
    mm("link_l", "Длина звена", 5, 1, 40, "Звено", "Наружный размер вдоль цепи"),
    mm("link_w", "Ширина звена", 3.6, 1, 40, "Звено", "Наружный размер поперёк"),
    mm("wire", "Толщина проволоки", 1.0, .25, 8, "Звено"),
    enum("wire_shape", "Сечение проволоки", WIRES, "ROUND", "Звено"),
    mm("clearance", "Зазор между звеньями", .12, .02, 2, "Звено", "Минимальный зазор между металлом соседних звеньев"),
    enum("decor", "Форма декора", tuple(i for i in pg.SHAPES if i[0] in ("HEART", "FLOWER", "STAR", "CIRCLE", "MARQUISE", "OCTAGON")),
         "FLOWER", "Звено", when=(("kind", ("DECOR",)),)),
) + CHAIN_PATH, "Цепи с расчётным шагом: звенья сцеплены и не пересекаются", heavy=True,
    status="Бисмарк, снейк и кордовая - литейные упрощения: звенья спаяны или не сцеплены механически",
    presets=(("Якорная", {}), ("Панцирная", {"kind": "CURB", "link_l": 5.6, "link_w": 4.6, "wire": 1.1}),
             ("Ролло", {"kind": "ROUND", "link_l": 4, "link_w": 4, "wire": .9}),
             ("Ромб", {"kind": "RHOMB", "link_l": 7, "link_w": 4.6, "wire": 1}),
             ("Бисмарк", {"kind": "BISMARK", "link_l": 4.2, "link_w": 4.2, "wire": 1}),
             ("Снейк", {"kind": "SNAKE", "link_w": 2.4}), ("Корд", {"kind": "CORD", "link_w": 3, "link_l": 7, "wire": 1.1}),
             ("Цветы", {"kind": "DECOR", "link_l": 7, "link_w": 7, "wire": .9})))
def chain(p, q, sources):
    path, closed = chain_path(p, sources)
    total = path_length(path, closed)
    k, d = p["kind"], p["wire"]
    b = Build()
    up = (0, 1, 0)
    if k == "CORD":
        return _cord(p, q, path, closed, total, b)
    if k == "SNAKE":
        return _snake(p, q, path, closed, total, b, up)
    L, W = p["link_l"] - d, p["link_w"] - d
    if min(L, W) < d * 1.02 and k != "BISMARK":
        raise GeometryError("Просвет звена меньше толщины проволоки: соседнее звено не пройдёт")
    if k == "DECOR":
        return _decor(p, q, path, closed, total, b, up)
    nc = 72 if q.final else 30
    c = link_center({"ROUND": "ANCHOR"}.get(k, k), L, W if k != "ROUND" else L, nc, curve_points(sources, "link_curve"))
    sec = wire_section(p["wire_shape"], d, q.n(12, 6))
    reach = float(np.abs(sec).max()) * 2
    need = reach + p["clearance"]
    if k == "BISMARK":
        tilt = math.radians(38)
        ca = apply_m(rot((0, 0, 1), tilt), apply_m(rot((1, 0, 0), math.radians(62)), c))
        pitch = max(d * 1.25, L * .42)
        n = int(total // pitch)
        m0 = sweep(ca, sec, closed=True)
        for sg in (1, -1):
            mir = m0 if sg > 0 else m0.transformed(np.diag([1., -1, 1, 1]))
            mt = place_on_path(path, closed, total / n if closed else pitch, n, up)
            b.add("Ряд звеньев", tile(mir, mt @ trans(0, sg * L * .36, 0)))
        b.info = {"Звеньев": 2 * n, "Шаг, мм": round(pitch, 3)}
        b.warnings.append("Бисмарк построен как спаянная литейная имитация, звенья неподвижны")
        return b
    flat = k in ("CURB", "RHOMB")
    if flat:
        best = None
        for ang in np.radians(np.arange(24, 62, 3)):
            ct = twist_link(c, ang)
            try:
                pt = solve_pitch(ct, ct, need, L)
            except GeometryError:
                continue
            if best is None or pt > best[0]:
                best = (pt, ang, ct)
        if best is None:
            raise GeometryError("Плоское плетение не собирается с такими размерами: сделайте звено шире или проволоку тоньше")
        pitch, ang, c = best
        c2 = c
    else:
        pitch = solve_pitch(c, apply_m(rot((1, 0, 0), math.pi / 2), c), need, L)
        c2 = apply_m(rot((1, 0, 0), math.pi / 2), c)
    n = int((total if closed else total - (p["link_l"] - pitch)) / pitch + 1e-6)
    if not flat and closed:
        n -= n % 2
    if n < 1 or (closed and n < 4):
        raise GeometryError("Длина слишком мала для такого звена")
    step = total / n if closed else pitch
    if closed and step > pitch * 1.0001:
        n += 1 if flat else 2
        step = total / n
    if total / max(n, 1) < pitch * .8 and closed:
        b.warnings.append("Звенья на окружности стоят плотнее расчётного: измените длину")
    link = sweep(c, sec, closed=True)
    mt = place_on_path(path, closed, step, n, up)
    if not flat:
        mt = np.array([m @ rot((1, 0, 0), math.pi / 2 * (i % 2)) for i, m in enumerate(mt)])
    b.add("Звенья", tile(link, mt))
    dmin = 1e9
    for i in range(min(n, 400) if closed else min(n, 400) - 1):
        dmin = min(dmin, polyline_distance(apply_m(mt[i], c[::3]), apply_m(mt[(i + 1) % n], c[::3]), True, True))
        if i > 24 and p["path"] in ("LINE", "CIRCLE"):
            break
    b.info = {"Звеньев": n, "Шаг, мм": round(step, 3), "Длина цепи, мм": round(step * n if closed else pitch * (n - 1) + p["link_l"], 2)}
    if n > 1:
        b.info["Наименьший зазор между звеньями, мм"] = round(dmin - reach, 3)
        if dmin - reach < 0:
            b.warnings.append("На изгибе соседние звенья соприкасаются: увеличьте зазор или радиус")
    if len(b.solids[0][1].verts) > 1_500_000:
        b.warnings.append("Больше 1.5 млн вершин: для просмотра используйте режим Preview")
    return b


def _cord(p, q, path, closed, total, b):
    D, d = p["link_w"], p["wire"]
    rc = (D - d) / 2
    if rc <= 0:
        raise GeometryError("Ширина кордовой цепи должна быть больше толщины проволоки")
    lead = max(p["link_l"], d * 2)
    turns = max(1, round(total / lead)) if closed else total / lead
    n = max(24, int(total / lead * (30 if q.final else 14)))
    pts = resample(path, n, closed)
    t, nn, bb = frames(pts, closed)
    k = max(2, min(6, int(math.pi / math.asin(min(1, d / (2 * rc) * .98))))) if d < 2 * rc else 2
    ang = np.arange(n) / (n if closed else n - 1) * TAU * turns
    for i in range(k):
        a = ang + TAU * i / k
        c = pts + rc * (np.cos(a)[:, None] * nn + np.sin(a)[:, None] * bb)
        b.add("Прядь", sweep(c, wire_section(p["wire_shape"], d * 1.04, q.n(10, 6)), closed=closed, cap="ROUND"))
    b.info = {"Прядей": k, "Витков": round(turns, 1)}
    b.warnings.append("Кордовая цепь построена как литой витой жгут, без подвижных звеньев")
    return b


def _snake(p, q, path, closed, total, b, up):
    D = p["link_w"]
    w, c = D * .16, p["clearance"]
    pitch = D * .42
    sec = np.array([[D * .5 - w, 0], [D * .5 - w * .25, -D * .10], [D * .5, D * .10], [D * .40, D * .40], [D * .40 - w, D * .33]])
    m = lathe_closed(sec, q.n(24, 10)).transformed(rot((0, 1, 0), math.pi / 2))
    n = int(total / (pitch + c))
    step = total / n if closed else pitch + c
    b.add("Кольца снейка", tile(m, place_on_path(path, closed, step, n, up)))
    b.info = {"Сегментов": n, "Шаг, мм": round(step, 3)}
    b.warnings.append("Снейк: внешняя форма сегментов. Внутреннее зацепление, как у машинной цепи, не моделируется")
    return b


def _decor(p, q, path, closed, total, b, up):
    d, L, W = p["wire"], p["link_l"], p["link_w"]
    shape = p["decor"]
    if shape == "MARQUISE":
        L, W = W, L
    out = pg.outline(shape, L, W, q.n(96, 40, True))
    try:
        hole = [pg.offset(out, -max(d, min(L, W) * .17))]
    except GeometryError:
        hole = []
    e_r = d * .95
    half = np.abs(out[np.abs(out[:, 1]) < W * .2, 0]).max()
    ex = half + e_r * .75
    body = MeshData.merge([extrude(out, -d / 2, d / 2, hole, bevel=d * .18, bevel_seg=2),
                           torus(e_r, d * .32, q.n(24, 12), q.n(10, 6)).transformed(trans(ex, 0, 0)),
                           torus(e_r, d * .32, q.n(24, 12), q.n(10, 6)).transformed(trans(-ex, 0, 0))])
    jw = d * .6
    jr = (d * .32 + jw / 2 + p["clearance"]) * 1.35
    jr = max(jr, d * .75)
    pitch = 2 * ex + 2 * (e_r + jr - d * .32 - jw / 2 - p["clearance"] * .5) - 0.0
    jx = pitch / 2
    n = int(total / pitch)
    if n < 1:
        raise GeometryError("Длина слишком мала для такого звена")
    step = total / n if closed else pitch
    mt = place_on_path(path, closed, step, n, up)
    parts = [("Декор", extrude(out, -d / 2, d / 2, hole, bevel=d * .18, bevel_seg=2)),
             ("Ушко", torus(e_r, d * .32, q.n(24, 12), q.n(10, 6)).transformed(trans(ex, 0, 0))),
             ("Ушко", torus(e_r, d * .32, q.n(24, 12), q.n(10, 6)).transformed(trans(-ex, 0, 0)))]
    for name, m in parts:
        b.add(name, tile(m, mt))
    ring = torus(jr, jw / 2, q.n(28, 14), q.n(10, 6)).transformed(rot((1, 0, 0), math.pi / 2))
    js = place_on_path(path, closed, step, n if closed else n - 1, up) if n > 1 or closed else np.zeros((0, 4, 4))
    if len(js):
        s = (np.arange(len(js)) + 1) * step + (0 if closed else (total - n * step) / 2) - (step / 2 if closed else 0)
        P = sample_at(path, s, closed)
        js[:, :3, 3] = P
        b.add("Соединительное кольцо", tile(ring, js))
    b.info = {"Звеньев": n, "Соединительных колец": len(js), "Шаг, мм": round(step, 3), "Осевой радиус кольца, мм": round(jx - ex, 3)}
    return b


SECTIONS = (("ROUND", "Круглое"), ("OVAL", "Овальное"), ("FLAT", "Плоское"), ("SQUARE", "Квадратное"), ("TWIST", "Витое"))
STONE_FIX = (("PAVE", "Паве / корнеры"), ("CHANNEL", "Канальная"), ("PRONG", "Крапаны"), ("SHARED", "Общие крапаны (ряд)"), ("BEZEL", "Глухая (безель)"),
             ("SEAT", "Только посадочные места"))
_KEEP = ("count", "prong_d", "bite", "above", "tip_shape", "wall", "ledge", "depth", "clearance", "hole", "hole_shape", "azure", "flare")


def _stoned(x):
    return replace(x, group="Закрепка камней", when=lambda g, x=x: g("stones") and x.visible(lambda k: True if k == "seats" else g(k)))


BY = (("ARC", "По дуге", "Заполнить дугу целиком"), ("COUNT", "Точное число", "Поставить ровно столько камней, сколько у вас есть"))
STONES = (
    flag("stones", "Камни на браслете", False, "Камни", "Дорожка камней по внешней стороне. Сами камни ставит кнопка «Расставить камни»"),
    enum("cut", "Огранка", cuts.options(cuts.HEAD_ORDER), "ROUND", "Камни", when=(("stones", (True,)),)),
    mm("stone_w", "Ширина камня", 2, .8, 20, "Камни", when=(("stones", (True,)),)),
    mm("stone_l", "Длина камня", 3, .8, 30, "Камни", when=(("stones", (True,)), ("cut", lambda v: v not in cuts.SAME))),
    flag("turn", "Длинной стороной вдоль браслета", False, "Камни", when=(("stones", (True,)), ("cut", lambda v: v not in cuts.SAME))),
    mm("stone_gap", "Зазор между камнями", .2, .03, 10, "Камни", when=(("stones", (True,)),)),
    enum("by", "Сколько камней", BY, "ARC", "Камни", when=(("stones", (True,)),)),
    cnt("number", "Число камней", 30, 1, 2000, "Камни", "Камни займут середину дуги с заданным зазором", (("stones", (True,)), ("by", ("COUNT",)))),
    deg("arc", "Дуга заполнения", 150, 2, 360, "Камни", "180 - верхняя половина, 360 - весь браслет", (("stones", (True,)), ("by", ("ARC",)))),
    deg("arc_shift", "Сдвиг дуги", 0, -180, 180, "Камни", "0 - камни посередине верха", (("stones", (True,)),)),
    cnt("rows", "Рядов", 1, 1, 12, "Камни", when=(("stones", (True,)),)),
    flag("stagger", "Шахматный порядок", True, "Камни", when=(("stones", (True,)), ("rows", lambda v: v > 1))),
    mm("side", "Сдвиг поперёк", 0, -20, 20, "Камни", when=(("stones", (True,)),)),
    flag("follow", "Завивать вместе с витком", True, "Камни", "Камни идут по грани витого браслета и обвивают его", (("stones", (True,)), ("section", ("TWIST",)))),
    cnt("strands", "Граней с камнями", 1, 1, 4, "Камни", "Сколько граней витка заполнить", (("stones", (True,)), ("section", ("TWIST",)), ("follow", (True,)))),
    deg("phase", "Поворот вокруг сечения", 0, -180, 180, "Камни", "0 - посередине грани, 45 - по ребру", (("stones", (True,)), ("section", ("TWIST",)), ("follow", (True,)))),
    deg("sector", "Заход на бока", 75, 5, 180, "Камни", "Камни, повёрнутые к руке сильнее этого угла, не ставятся. 180 - обвить полностью",
        (("stones", (True,)), ("section", ("TWIST", "ROUND", "OVAL")))),
    mm("lift", "Подъём над поверхностью", 0, -3, 6, "Камни", "Для крапанов и кастов поднимите камень, чтобы под ним остался просвет", (("stones", (True,)),)),
    enum("drill", "Отверстия под камнями", (("AUTO", "Авто", "Насквозь, у витого - глухие"), ("THROUGH", "Насквозь"), ("BLIND", "Глухие")), "AUTO", "Закрепка камней", when=(("stones", (True,)),)),
    enum("fix", "Тип закрепки", STONE_FIX, "PAVE", "Закрепка камней", when=(("stones", (True,)),)),
) + tuple(_stoned(replace(x, default={"prong_d": .5, "depth": 1.2, "hole": 55}.get(x.key, x.default))) for x in st.FIX_PARAMS if x.key in _KEEP)


def _oval(a, h, t):
    t = np.asarray(t, float)
    c = np.stack([a * np.sin(t), 0 * t, h * np.cos(t)], -1)
    return c, unit(np.stack([np.sin(t) / a, 0 * t, np.cos(t) / h], -1)), unit(np.stack([a * np.cos(t), 0 * t, -h * np.sin(t)], -1))


def _along(a, h, t, s):
    c, _n, d = _oval(a, h, t)
    x = t + s / math.hypot(a * math.cos(t), h * math.sin(t))
    for _ in range(8):
        e, _m, k = _oval(a, h, x)
        x -= (float((e - c) @ d) - s) / max(1e-6, float(k @ d) * math.hypot(a * math.cos(x), h * math.sin(x)))
    return x


def _joints(p):
    c, z = math.radians(p["clasp_at"]), math.radians(p["hinge_at"])
    z = c + (z - c) % TAU
    if not math.radians(35) <= z - c <= math.radians(325):
        raise GeometryError("Замок и петля стоят слишком близко: разведите их хотя бы на 35 градусов")
    return c, z


def bangle_body(p, q):
    a, h = p["inner_w"] / 2 + p["thick"] / 2, p["inner_h"] / 2 + p["thick"] / 2
    kind, T, W = p["section"], p["thick"], p["width"]
    box = np.array([[1, -1], [1, 1], [-1, 1], [-1, -1]])
    if kind == "TWIST":
        sec = pg.fillet(box * [T * .36, W * .36], min(T, W) * .1, max(3, q.n(3, 2)))
        part = min(T, W) * .72 / max(6, q.n(8, 5))
        nxt = np.roll(sec, -1, 0)
        sec = np.vstack([a0 + (b0 - a0) * np.arange(m)[:, None] / m for a0, b0 in zip(sec, nxt) for m in [max(1, int(np.linalg.norm(b0 - a0) / part + .5))]])
    elif kind in ("FLAT", "SQUARE"):
        W = T if kind == "SQUARE" else W
        sec = pg.fillet(box * [T / 2, W / 2], min(T, W) * .16, max(3, q.n(3, 2)))
    else:
        sec = circle2(T / 2, q.n(20, 10), (T if kind == "ROUND" else W) / 2)
    n = q.n(180, 72, True)
    if kind == "TWIST":
        n = max(n, q.n(36 * p["twists"], 20 * p["twists"], True))
    op = 0.0 if p["hinge"] else p["opening"]
    closed = op < .05
    if closed:
        t, g = np.linspace(-math.pi, math.pi, n, endpoint=False), 0.0
    else:
        z = math.radians(p["opening_at"])
        g = _along(a, h, z, op / 2) - z
        t = np.linspace(z - TAU + g, _along(a, h, z, -op / 2), n)
    c = np.stack([a * np.sin(t), 0 * t, h * np.cos(t)], 1)
    up = np.stack([np.sin(t) / a, 0 * t, np.cos(t) / h], 1)
    tw = np.arange(n) / (n if closed else n - 1) * TAU * p["twists"] if kind == "TWIST" else None
    return a, h, W, sec, t, c, up, tw, closed, g


def _clasp_size(p):
    T = p["thick"]
    kr = max(1.1, T * (.42 if p["section"] == "TWIST" else .55))
    return max(4.0, T * 1.6), kr, kr + .12


def bangle_track(p):
    a, h, W, sec, t, c, up, tw, closed, g = bangle_body(p, Quality(True, 4))
    T, holes = p["thick"], []
    if p["hinge"]:
        box, _kr, xb = _clasp_size(p)
        at, pin = _joints(p)
        holes = [(at, box / 2 + .3), (pin, xb + T * .3 + .3)]
    elif not closed and p["balls"]:
        r = max(T, W if p["section"] in ("OVAL", "FLAT") else T) * .68
        holes = [(t[0], r), (t[-1], r)]
    return Tube(t, c, closed, up, sec, tw, holes)


CARRIERS = {"bangle": bangle_track}


def bangle_stones(p, q, sources, b):
    w, l = st.stone_size(p)
    long = p["turn"] and w != l
    size, across = (l, w) if long else (w, l)
    tr = bangle_track(p)
    spiral = p["section"] == "TWIST" and p["follow"]
    total = p["number"] if p["by"] == "COUNT" else 0
    half, mid = math.pi if total else math.radians(min(p["arc"], 360)) / 2, math.radians(p["arc_shift"])
    try:
        spots, notes = lay(tr, mid - half, mid + half, size, p["stone_gap"], p["rows"], across, p["stagger"], side=p["side"], spiral=spiral,
                           phase=math.radians(p["phase"]), strands=p["strands"] if spiral else 1, sector=math.radians(p["sector"] if p["section"] not in ("FLAT", "SQUARE") else 80), total=total)
    except GeometryError:
        if p["hinge"] and not total and abs((_joints(p)[0] - mid + math.pi) % TAU - math.pi) * 25 < _clasp_size(p)[0] / 2 + size and p["arc"] < 25:
            raise GeometryError("Эту дугу занимает замок: увеличьте дугу, сдвиньте её или передвиньте замок в группе «Конструкция»") from None
        flat = p["thick"] * .72 if p["section"] == "TWIST" else p["width"] if p["section"] != "SQUARE" else p["thick"]
        raise GeometryError(f"Камень {across:.1f} мм не помещается на браслете: ширина под камни около {flat:.1f} мм. Уменьшите камень или увеличьте сечение") from None
    b.warnings += notes
    gem = st.nominal_gem(p["cut"], w, l, q.n(28, 24, True))
    full = {**{x.key: x.default for x in st.FIX_PARAMS}, **p, "notch": "NONE", "seats": True, "handle": 0.0, "seat_depth": 0.0}
    blind = p["drill"] == "BLIND" or p["drill"] == "AUTO" and p["section"] == "TWIST"
    deep = gem.pavilion + .35 if blind else p["thick"] * (1.05 if p["section"] == "TWIST" else 1) + max(0.0, p["lift"]) + .5
    full["hole_depth"] = deep
    turn = rot((0, 0, 1), math.pi / 2) if long else np.eye(4)
    chains, tmp = {}, Build()
    for m, _s, k in spots:
        chains.setdefault(k, []).append((m @ trans(0, 0, p["lift"] - gem.girdle * .5) @ turn, gem))
    for m, _s, _k in spots:
        b.anchors.append(Anchor(m @ trans(0, 0, p["lift"] - gem.girdle * .5) @ turn, w, l, p["cut"]))
    if p["fix"] in ("CHANNEL", "SHARED"):
        short = 0
        for c in chains.values():
            if len(c) > 1:
                st.fix_gems(c, {**full, "ends": True}, q, sources, tmp)
            else:
                short += 1
        if short or not tmp.solids:
            b.warnings.append("На дорожке из одного камня эта закрепка не строится: увеличьте дугу или выберите крапаны")
    else:
        st.fix_gems([x for c in chains.values() for x in c], full, q, sources, tmp)
    b.holders += tmp.solids
    b.cutters += tmp.cutters
    gap = st.gem_gap([x for c in chains.values() for x in c]) if len(spots) > 1 else p["stone_gap"]
    b.info.update({k: v for k, v in tmp.info.items() if k not in ("Камней", "Наименьший зазор между камнями, мм")})
    b.info["Камней, шт."] = len(spots)
    b.info["Наименьший зазор между камнями, мм"] = round(gap, 3)
    b.warnings += [x for x in dict.fromkeys(tmp.warnings) if not x.startswith(("Камни пересекаются", "Между камнями"))]
    if gap < 0:
        b.warnings.append("Камни соседних рядов или витков пересекаются: уменьшите камень, число рядов или граней")
    elif gap < st.norms.GAP_MIN - .012:
        b.warnings.append(f"Между камнями {gap:.2f} мм: обычно оставляют от {st.norms.GAP_MIN} мм")


@generator("bangle", "Жёсткий браслет", "CHAIN", (
    mm("inner_w", "Внутренняя ширина", 60, 35, 90, "Размер"),
    mm("inner_h", "Внутренняя высота", 50, 30, 90, "Размер"),
    enum("section", "Сечение", SECTIONS, "OVAL", "Сечение"),
    mm("width", "Ширина", 5, 1, 40, "Сечение"), mm("thick", "Толщина", 3, .8, 12, "Сечение"),
    cnt("twists", "Витков", 14, 1, 80, "Сечение", when=(("section", ("TWIST",)),)),
) + STONES + (
    mm("opening", "Разрыв", 0, 0, 45, "Конструкция", "0 - замкнутый браслет, 25-30 мм - разомкнутый", (("hinge", (False,)),)),
    deg("opening_at", "Положение разрыва", 180, -360, 360, "Конструкция", "0 - верх, 90 - бок, 180 - низ", lambda g: g("opening") >= .05 and not g("hinge")),
    flag("balls", "Шарики на концах", True, "Конструкция", when=lambda g: g("opening") >= .05 and not g("hinge")),
    flag("hinge", "Шарнир и замок", False, "Конструкция", "Две половины с петлями, штифтом и язычком замка"),
    deg("clasp_at", "Положение замка", 0, -360, 360, "Конструкция", "0 - верх, 90 - бок, 180 - низ. Камни обходят замок с обеих сторон поровну", (("hinge", (True,)),)),
    deg("hinge_at", "Положение петли", 180, -360, 360, "Конструкция", "0 - верх, 90 - бок, 180 - низ", (("hinge", (True,)),)),
), "Замкнутый, разомкнутый или шарнирный, гладкий, витой, с дорожкой камней", heavy=True,
    presets=(("Овальный", {}), ("Разомкнутый с шариками", {"opening": 28, "section": "ROUND", "width": 4, "thick": 4}),
             ("Витой", {"section": "TWIST", "width": 5, "thick": 5}), ("На шарнире", {"hinge": True, "section": "FLAT", "width": 8, "thick": 2.4}),
             ("Камни сверху, замок сбоку", {"stones": True, "hinge": True, "section": "FLAT", "width": 7, "thick": 2.6, "stone_w": 2.2, "arc": 130, "clasp_at": 90, "hinge_at": -90}),
             ("С дорожкой камней", {"stones": True, "section": "FLAT", "width": 4.4, "thick": 2.4, "stone_w": 2.2}),
             ("Паве в три ряда", {"stones": True, "section": "OVAL", "width": 8, "thick": 2.8, "stone_w": 1.8, "rows": 3, "arc": 170}),
             ("Витой, камни по витку", {"stones": True, "section": "TWIST", "width": 7, "thick": 7, "twists": 9, "stone_w": 2, "arc": 200, "strands": 2, "sector": 90}),
             ("Каналом по кругу", {"stones": True, "section": "FLAT", "width": 5, "thick": 2.6, "stone_w": 2.5, "arc": 360, "fix": "CHANNEL"})))
def bangle(p, q, sources):
    a, h, W, sec, t, c, up, tw, closed, _g = bangle_body(p, q)
    n, T = q.n(180, 72, True), p["thick"]
    b = Build()
    if p["hinge"]:
        box, kr, xb = _clasp_size(p)
        wall = np.ptp(sec, axis=0) if p["section"] != "TWIST" else np.full(2, 1.84 * np.linalg.norm(sec, axis=1).max())
        at, pin = _joints(p)
        for t0, t1 in ((_along(a, h, at, box / 2 - .45), _along(a, h, pin, -xb)), (_along(a, h, pin, xb), _along(a, h, at, -box / 2 - .05) + TAU)):
            ts = np.linspace(t0, t1, max(24, int(max(n, len(c)) * (t1 - t0) / TAU)))
            cc, uu, _d = _oval(a, h, ts)
            m = sweep(cc, sec, up=uu, twist=p["twists"] * (ts + math.pi) if tw is not None else None)
            if t1 > pin:
                o, _n, d = _oval(a, h, at)
                v = m.verts[:len(cc) * len(sec)].reshape(len(cc), -1, 3)
                e = np.linalg.norm(cc - cc[-1], axis=1)
                off = -((v - cc[:, None]) @ d)
                w = np.clip(1 - e / max(1.5, 4 * float(np.abs(off[-1]).max())), 0, 1) ** 2
                v += (off * w[:, None])[..., None] * d
            b.add("Половина", m)
        o, nz, d = _oval(a, h, pin)
        joint = basis(o, nz, d)
        yw, hs = {"FLAT": (W / 2, T * .28), "SQUARE": (W / 2, T * .28), "TWIST": (W * .34, T * .2)}.get(p["section"], (W * .4, T * .27))
        ys = np.linspace(-yw, yw, 4)
        for i in range(3):
            y0, y1 = ys[i] + .04, ys[i + 1] - .04
            pr = np.array([[kr * .42, y0], [kr, y0], [kr, y1], [kr * .42, y1]])
            b.add("Петля шарнира", lathe_closed(pr, q.n(24, 12)).transformed(basis(o, (0, 1, 0))))
            sx, x0, x1 = -1 if i % 2 else 1, kr * .62, xb + T * .3
            b.add("Опора петли", extrude(pg.rect_c(sx * (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, (y1 - y0) * .98), -hs, hs).transformed(joint))
        b.add("Штифт шарнира", cylinder(o + [0, -yw, 0], o + [0, yw, 0], kr * .42 - .05, seg=q.n(16, 8)))
        w, tt = wall[1] * .5, max(.7, T * .34)
        o, _n, d = _oval(a, h, at)
        along = basis(o - d * box / 2, d, (0, 1, 0))
        bw, bh = max(wall[1] + .1, w + 1.1), max(wall[0] + .1, tt + 1.0)
        shell = pg.fillet(pg.rect_c(0, 0, bw, bh), min(bw, bh) * (.16 if p["section"] in ("FLAT", "SQUARE") else .3), q.n(8, 4))
        b.add("Коробочка замка", extrude(shell, 0, box - .4, [pg.rect_c(0, 0, w + .16, tt + .16)], bevel=.1).transformed(along))
        b.add("Коробочка замка", extrude(shell * .995, box - .6, box, bevel=.1).transformed(along))
        b.add("Язычок замка", extrude(pg.rect_c(0, 0, w, tt), -T * .6 - .05, box - .75, bevel=.08).transformed(along))
        b.warnings.append("Замок: язычок входит в коробочку с зазором 0.08 мм. Пружинный фиксатор и предохранитель дорабатываются ювелиром")
    else:
        b.add("Браслет", sweep(c, sec, closed=closed, up=up, twist=tw, cap="FLAT"))
        if not closed and p["balls"]:
            for e in (c[0], c[-1]):
                b.add("Шарик", sphere(e, max(T, W if p["section"] in ("OVAL", "FLAT") else T) * .68, q.n(24, 12)))
    peri = path_length(np.stack([(a - T / 2) * np.sin(np.linspace(0, TAU, 200)), (h - T / 2) * np.cos(np.linspace(0, TAU, 200))], 1))
    b.info = {"Внутренний периметр, мм": round(peri, 1)}
    if p["stones"]:
        bangle_stones(p, q, sources, b)
    return b


JOINTS = (("HINGE", "Шарниры со штифтами", "Звенья подвижны, браслет ложится по руке"), ("BAR", "Жёсткие перемычки", "Цельная дуга: для вида и расчёта массы"))
PINS = (("APART", "Отдельной деталью", "Отверстия насквозь: после сборки штифт запаивают по краям"), ("IN", "Вместе с вилкой", "Для картинки и печати в сборе: отлитые так звенья не соединить"))


def tennis_link(d, pd, gap, pin_d, play, q, apart=True):
    g = st.nominal_gem("ROUND", d, d, q.n(24, 16, True))
    taper, depth = .35, g.pavilion + .5
    head = st.prongs(g, 4, pd, depth, taper=taper, q=q)
    wd = pd * .9
    head += [st.basket_rail(g, pd, -depth * f, depth, taper, .3, wd, q) for f in (.35, .9)]
    zp = -depth * .9
    R = (d / 2 + pd * .2) * (1 - taper * .9 ** .8)
    pr, hole = pin_d / 2, pin_d / 2 + play
    kr = hole + max(.25, d * .09)
    pitch = max(d + pd + gap, 2 * (R + wd / 2 + play + kr))
    wt, wf = max(.5, d * .25), max(.45, d * .17)
    hz = min(1.6 * kr, max(wd, .5))
    seg, parts = q.n(24, 14, True), [("Каст", m) for m in head]

    def arm(y, w, side, r_in):
        inner = math.sqrt(max(R * R - (abs(y) + w / 2) ** 2, (R * .3) ** 2)) - wd * .3
        x0, x1 = inner, pitch / 2 - r_in - (kr - r_in) * .45
        w *= .94
        return extrude(pg.rect_c(side * (x0 + x1) / 2, y, x1 - x0, w), zp - hz / 2, zp + hz / 2, bevel=min(.06, w * .1))

    def knuckle(y, w, side, r):
        pr_ = np.array([[r, y - w / 2], [kr, y - w / 2], [kr, y + w / 2], [r, y + w / 2]])
        return lathe_closed(pr_, seg).transformed(basis((side * pitch / 2, 0, zp), (0, 1, 0)))
    parts += [("Язычок", arm(0, wt, 1, hole)), ("Язычок", knuckle(0, wt, 1, hole))]
    yf = wt / 2 + play + wf / 2
    for sg in (1, -1):
        if apart:
            parts += [("Вилка", arm(sg * yf, wf, -1, hole)), ("Вилка", knuckle(sg * yf, wf, -1, pr + .02))]
        else:
            parts += [("Вилка", arm(sg * yf, wf, -1, hole)), ("Вилка", cylinder((-pitch / 2, sg * yf - wf / 2, zp), (-pitch / 2, sg * yf + wf / 2, zp), kr, seg=seg))]
    half = yf + wf / 2 - (.0 if apart else wf * .4)
    pin = cylinder((-pitch / 2, -half, zp), (-pitch / 2, half, zp), pr, seg=q.n(16, 10, True))
    return parts, pin, pitch, zp


@lru_cache(maxsize=64)
def tennis_flex(d, pd, gap, pin_d, play):
    parts, _pin, pitch, zp = tennis_link(d, pd, gap, pin_d, play, Quality(False))
    a = MeshData.merge([m for _, m in parts])
    axis = trans(pitch / 2, 0, zp)

    def free(deg_):
        b = a.transformed(axis @ rot((0, 1, 0), math.radians(deg_)) @ trans(pitch / 2, 0, -zp))
        return not any(True for _ in touching([a, b], .08))
    out = []
    for sg in (1, -1):
        ok = 0
        for v in (5, 10, 15, 20, 30, 40, 50, 60, 75, 90):
            if not free(sg * v):
                break
            ok = v
        out.append(ok)
    return tuple(out)


@generator("bracelet_tennis", "Браслет с камнями", "CHAIN", (
    mm("stone_d", "Диаметр камня", 3, 1, 12, "Камень"),
    enum("by", "Размер задаёт", (("LENGTH", "Длина"), ("COUNT", "Число камней")), "LENGTH", "Браслет"),
    mm("length", "Длина", 175, 20, 260, "Браслет", "По осям шарниров, вместе с местом под замок", (("by", ("LENGTH",)),)),
    cnt("number", "Число камней", 40, 1, 300, "Браслет", "Длина браслета получится по числу камней", (("by", ("COUNT",)),)),
    mm("gap", "Промежуток между кастами", .5, .2, 4, "Браслет", "Если шарнир не помещается, промежуток увеличится сам"),
    mm("prong_d", "Диаметр крапана", .7, .3, 2, "Камень"),
    enum("path", "Укладка", (("LINE", "Прямая"), ("CIRCLE", "Окружность")), "CIRCLE", "Браслет"),
    enum("joint", "Соединение звеньев", JOINTS, "HINGE", "Сочленения"),
    mm("pin_d", "Диаметр штифта", .5, .3, 2, "Сочленения", when=(("joint", ("HINGE",)),)),
    mm("play", "Зазор в шарнире", .1, .04, .5, "Сочленения", "Между подвижными деталями со всех сторон. Для литья обычно от 0.1 мм", (("joint", ("HINGE",)),)),
    enum("pins", "Штифты", PINS, "APART", "Сочленения", when=(("joint", ("HINGE",)),)),
    mm("clasp", "Место под замок", 0, 0, 40, "Сочленения", "Разрыв внизу, чтобы вставить замок. 0 - сплошной круг", (("joint", ("HINGE",)), ("path", ("CIRCLE",)))),
    deg("clasp_at", "Положение замка", 180, -360, 360, "Сочленения", "0 - верх, 180 - низ", lambda g: g("joint") == "HINGE" and g("path") == "CIRCLE" and g("clasp") > 0),
    flag("single", "Только одно звено", False, "Сочленения", "Для литья и станка: звенья отливают по одному. Сколько их нужно, видно в расчётных данных", (("joint", ("HINGE",)),)),
), "Теннисный браслет: касты на шарнирах со штифтами", heavy=True,
    presets=(("3 мм", {}), ("2 мм", {"stone_d": 2, "prong_d": .55, "pin_d": .4}), ("4 мм, место под замок", {"stone_d": 4, "prong_d": .8, "pin_d": .7, "clasp": 9}),
             ("Одно звено под литьё", {"single": True}), ("Жёсткая дуга", {"joint": "BAR"})))
def bracelet_tennis(p, q, sources):
    if p["joint"] == "BAR":
        return _tennis_bar(p, q)
    d = p["stone_d"]
    key = (d, p["prong_d"], p["gap"], p["pin_d"], p["play"])
    parts, pin, pitch, zp = tennis_link(*key, q, p["pins"] == "APART")
    b, round_ = Build(), p["path"] == "CIRCLE"
    cl = p["clasp"] if round_ else 0.0
    n = _links_of(p, pitch, cl, round_)
    if n < (6 if round_ else 1):
        raise GeometryError("Длина слишком мала для такого камня")
    ang = 0.0
    if p["single"]:
        mats = np.eye(4)[None]
    elif round_:
        r = _round_radius(n, pitch, cl)
        ang = 2 * math.asin(pitch / 2 / r)
        a = -math.pi + math.asin(min(1, cl / 2 / r)) + np.arange(n + 1) * ang
        Q = np.stack([r * np.sin(a), 0 * a, r * np.cos(a)], 1)
        M = (Q[1:] + Q[:-1]) / 2
        mats = np.array([basis(o - u * zp, u, t) for o, u, t in zip(M, unit(M), Q[1:] - Q[:-1])])
        if cl > 0:
            mats = rot((0, 1, 0), math.radians(p["clasp_at"] - 180)) @ mats
    else:
        mats = np.array([trans((i - (n - 1) / 2) * pitch, 0, 0) for i in range(n)])
    pin_mats = mats if not (round_ and cl > 0 or not round_) or p["single"] else mats[1:]
    if p["pins"] == "APART":
        b.repeat(parts, mats)
        if len(pin_mats):
            b.repeat([("Штифт", pin)], pin_mats)
    else:
        b.repeat(parts + [("Штифт", pin)], mats)
    b.anchors = [Anchor(m, d, d) for m in mats]
    if round_ and not p["single"]:
        b.info["Внутренний диаметр, мм"] = round(2 * min(float(np.hypot(m.verts[:, 0], m.verts[:, 2]).min()) for _, m in b.solids), 1)
    into, away = tennis_flex(*key)
    b.info.update({"Камней, шт.": len(mats), "Звеньев в браслете": n, "Шаг, мм": round(pitch, 3), "Длина по шарнирам, мм": round(n * pitch + cl, 1),
                   "Сгиб между звеньями к руке / от руки, градусов": f"{into} / {away}"})
    if pitch > d + p["prong_d"] + p["gap"] + 1e-6:
        b.info["Промежуток между кастами, мм"] = f"{pitch - d - p['prong_d']:.2f} (увеличен под шарнир)"
    if math.degrees(ang) > into:
        b.warnings.append(f"На этой длине звенья сгибаются на {math.degrees(ang):.0f} градусов, а могут на {into}: увеличьте промежуток или длину")
    if p["play"] < .08:
        b.warnings.append("Зазор в шарнире меньше 0.08 мм: после литья звенья могут не разойтись")
    if round_ and cl < .05 and not p["single"]:
        b.warnings.append("Сплошной круг без замка не надеть: задайте «Место под замок» и поставьте замок из раздела «Замки и соединения»")
    return b


def _links_of(p, pitch, cl, round_):
    return p["number"] if p["by"] == "COUNT" else int((p["length"] - cl) / pitch + (.5 if round_ else 1e-6))


def _round_radius(n, pitch, cl):
    lo, hi = max(pitch, cl) / 2, 1e4
    for _ in range(80):
        m = (lo + hi) / 2
        x = n * 2 * math.asin(min(1, pitch / 2 / m)) + 2 * math.asin(min(1, cl / 2 / m))
        lo, hi = (m, hi) if x > TAU else (lo, m)
    return (lo + hi) / 2


def tennis_track(p):
    if p["path"] != "CIRCLE" or p["joint"] != "HINGE" or p["single"]:
        return None
    _parts, _pin, pitch, _z = tennis_link(p["stone_d"], p["prong_d"], p["gap"], p["pin_d"], p["play"], Quality(False))
    t = np.linspace(-math.pi, math.pi, 180, endpoint=False)
    r = _round_radius(_links_of(p, pitch, p["clasp"], True), pitch, p["clasp"])
    u = np.stack([np.sin(t), 0 * t, np.cos(t)], 1)
    return Tube(t, u * r, True, u, circle2(.02, 8))


CARRIERS["bracelet_tennis"] = tennis_track


def _tennis_bar(p, q):
    d = p["stone_d"]
    g = st.nominal_gem("ROUND", d, d, q.n(24, 12, True))
    pitch = d + p["prong_d"] + p["gap"]
    depth = g.pavilion + .5
    head = st.prongs(g, 4, p["prong_d"], depth, taper=.12, q=q)
    head += [st.basket_rail(g, p["prong_d"], -depth * f, depth, .12, .3, p["prong_d"] * .9, q) for f in (.35, .9)]
    grow = TAU * (depth + .6) if p["path"] == "CIRCLE" else 0.0
    length = p["length"] if p["by"] == "LENGTH" else p["number"] * pitch - grow
    if length < pitch:
        raise GeometryError("Для браслета нужно больше камней")
    path, closed = chain_path({"path": p["path"], "length": length}, {})
    path = path * (1 + grow / length)
    total = path_length(path, closed)
    n = p["number"] if p["by"] == "COUNT" else int(total / pitch)
    step = total / n if closed else pitch
    s = np.arange(n) * step + (0 if closed else step / 2 + (total - n * step) / 2)
    P = sample_at(path, s, closed)
    T = sample_at(path, s + .1, closed) - sample_at(path, s - .1, closed)
    up = P if closed else np.tile([0., 0, 1], (n, 1))
    mt = np.array([basis(o, u, t) for o, u, t in zip(P, up, T)])
    b = Build()
    for m in head:
        b.add("Каст", tile(m, mt))
    zl = -depth * .62
    r_out = d / 2 * (1 - .12 * .62) + p["prong_d"] * .2
    lw = max(.45, p["prong_d"] * .7)
    bar = wire(np.array([[r_out - lw * .2, 0, zl], [pitch - r_out + lw * .2, 0, zl]]), lw, seg=q.n(10, 6), cap="FLAT")
    b.add("Перемычка", tile(bar, mt if closed else mt[:-1]))
    b.anchors = [Anchor(m, d, d) for m in mt]
    b.info = {"Камней, шт.": n, "Шаг, мм": round(step, 3)}
    b.warnings.append("Перемычки жёсткие, браслет не гнётся. Подвижные звенья: «Соединение звеньев» - «Шарниры со штифтами»")
    return b
