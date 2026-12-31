import math

import numpy as np

from ..artistic import relief
from ..core import polygon as pg
from ..core import profiles as pf
from ..core import sizes
from ..core.geometry import MeshData, circle2, loft, ring_map, sweep
from ..core.math_utils import (TAU, GeometryError, basis, polyline_distance, smoothstep, trans)
from ..core.params import Anchor, Build, cnt, curve_points, deg, enum, flag, generator, mm, num, pct, src
from ..gems.cuts import RING_ORDER, options
from . import settings as st
from .settings import SAME, stone_size

SIZE = (
    enum("size_system", "Система размеров", sizes.SYSTEMS, "RU", "Размер",
         "В какой системе задан размер кольца"),
    num("size", "Размер", 17.5, 0.5, 90, "Размер",
        "Число в выбранной системе: RU - диаметр, EU - длина окружности, US и JP - номер, UK - A=1, B=2"),
)


def inner_diameter(p):
    d = sizes.to_diameter(p["size_system"], p["size"])
    if not 8.0 <= d <= 40.0:
        raise GeometryError(f"Внутренний диаметр {d:.1f} мм вне пределов 8-40 мм: проверьте систему размеров")
    return d


def bell(a, half):
    return 1 - smoothstep(np.abs(a), half * 0.25, half)


SHANK = (
    enum("profile", "Профиль сечения", pf.PROFILES, "D", "Сечение"),
    src("profile_curve", "Кривая-профиль", "CURVE", "Сечение", "Замкнутая плоская кривая: X - ширина, Y - толщина",
        (("profile", ("CUSTOM",)),)),
    cnt("sides", "Число граней", 5, 3, 12, "Сечение", when=(("profile", ("POLY",)),)),
    num("asym", "Асимметрия", 0.4, 0.1, 0.9, "Сечение", when=(("profile", ("ASYM",)),)),
    mm("width_top", "Ширина вверху", 3.0, 0.8, 25, "Шинка"),
    mm("width_bottom", "Ширина внизу", 2.6, 0.8, 25, "Шинка"),
    mm("thick_top", "Толщина вверху", 1.8, 0.6, 8, "Шинка", "По центральной оси изделия"),
    mm("thick_side", "Толщина по бокам", 1.7, 0.6, 8, "Шинка"),
    mm("thick_bottom", "Толщина внизу", 1.5, 0.6, 8, "Шинка"),
    mm("fillet", "Скругление кромок", 0.2, 0.01, 3, "Сечение", "Радиус скругления углов сечения",
       (("profile", ("RECT", "SQUARE", "TRAPEZE", "KNIFE", "ASYM")),)),
    deg("transition", "Длина перехода", 120, 20, 180, "Шинка",
        "Угол, на котором верхняя часть переходит в нижнюю"),
)


class Shank:
    def __init__(self, p, q, sources, step=None, thetas=None):
        self.p, self.q = p, q
        self.R = inner_diameter(p) / 2
        self.custom = curve_points(sources, "profile_curve")
        self.n = q.n(128, 40, True)
        self.th = np.linspace(-math.pi, math.pi, self.n, endpoint=False) if thetas is None else thetas
        base = self.raw(0.0)
        wmax = max(p["width_top"], p["width_bottom"])
        big = self._sec(wmax, max(p["thick_top"], p["thick_side"], p["thick_bottom"]))
        self.counts = np.ones(len(base), int)
        if step is not None:
            mid = (big[:, 1] + np.roll(big[:, 1], -1)) / 2
            self.counts = np.where(mid > .4 * big[:, 1].max(), pf.edge_counts(big, step), self.counts)

    def dims(self, a):
        p = self.p
        k = bell(a, math.radians(p["transition"]))
        w = p["width_bottom"] + (p["width_top"] - p["width_bottom"]) * k
        c = np.cos(a)
        t = np.where(c >= 0, p["thick_side"] + (p["thick_top"] - p["thick_side"]) * smoothstep(c),
                     p["thick_side"] + (p["thick_bottom"] - p["thick_side"]) * smoothstep(-c))
        return float(w), float(t)

    def _sec(self, w, t):
        p = self.p
        return pf.section(p["profile"], w, t, p["fillet"], 2 if not self.q.final else 4, p["sides"], p["asym"],
                          self.custom, 9 if not self.q.final else 17)

    def raw(self, a):
        return self._sec(*self.dims(a))

    def sec(self, a):
        return pf.subdivide(self.raw(a), self.counts)

    def surface(self, a, y=0.0):
        return self.R + pf.outer_height(self.raw(a), y)

    def mesh(self, shape=None, closed=True):
        secs = np.stack([self.sec(a) for a in self.th])
        if shape is not None:
            secs = shape(self.th, secs)
        r = self.R + secs[..., 1]
        th = self.th[:, None]
        return loft(np.stack([r * np.sin(th), secs[..., 0], r * np.cos(th)], -1), closed=closed)

    def info(self):
        a = [self.dims(x) for x in (0.0, math.pi / 2, math.pi)]
        d = 2 * self.R
        return {"Размеры": sizes.summary(d), "Внутренний диаметр, мм": round(d, 3),
                "Наружный диаметр по горизонтали, мм": round(d + 2 * a[1][1], 3),
                "Габарит по высоте, мм": round(d + a[0][1] + a[2][1], 3)}


RELIEF = (
    enum("relief", "Узор", relief.PATTERNS, "NONE", "Рельеф"),
    cnt("relief_count", "Повторений", 18, 1, 120, "Рельеф", when=(("relief", tuple(i[0] for i in relief.PATTERNS[1:])),)),
    mm("relief_depth", "Высота рельефа", 0.35, 0.02, 3, "Рельеф",
       when=(("relief", tuple(i[0] for i in relief.PATTERNS[1:])),)),
    flag("relief_inset", "Углублённый", False, "Рельеф", "Узор врезается в поверхность вместо выступа",
         when=(("relief", tuple(i[0] for i in relief.PATTERNS[1:])),)),
    pct("relief_width", "Зона узора по ширине", 78, 20, 100, "Рельеф",
        when=(("relief", tuple(i[0] for i in relief.PATTERNS[1:])),)),
    cnt("seed", "Вариант фактуры", 1, 1, 999, "Рельеф", when=(("relief", ("HAMMER", "BARK")),)),
)


def relief_shape(p, R):
    def shape(th, secs):
        x, h = secs[..., 0], secs[..., 1]
        hw = np.abs(x).max(1, keepdims=True)
        tmax = h.max(1, keepdims=True)
        zone = p["relief_width"] / 100
        u = x / (hw * zone)
        s = (th[:, None] + math.pi) / TAU
        asp = TAU * (R + float(tmax.mean())) / p["relief_count"] / float(hw.mean() * zone)
        H = relief.height(p["relief"], s, np.clip(u, -1, 1), p["relief_count"], asp, p["seed"])
        mask = smoothstep(h / tmax, 0.45, 0.72) * (1 - smoothstep(np.abs(u), 0.88, 1.05))
        d = H * mask * p["relief_depth"]
        if p["relief_inset"]:
            if p["relief_depth"] > float(tmax.min()) - 0.5:
                raise GeometryError("Глубина узора оставляет меньше 0.5 мм металла: уменьшите высоту рельефа")
            d = -d
        out = secs.copy()
        out[..., 1] = h + d
        return out
    return shape


@generator("ring_band", "Шинка / обручальное", "RING", SIZE + SHANK + (
    deg("gap", "Разрез регулируемого кольца", 0, 0, 90, "Шинка", "0 - цельное кольцо, больше нуля - разомкнутое снизу"),
    cnt("parts", "Число колец в наборе", 1, 1, 7, "Набор"),
    mm("parts_gap", "Зазор между кольцами", 0.3, -1.0, 5, "Набор", "Отрицательный зазор - кольца спаяны внахлёст", (("parts", lambda v: v > 1),)),
) + RELIEF, "Гладкие, рельефные, регулируемые и наборные кольца",
    presets=(("Классическое обручальное", {"profile": "HALF_ROUND", "width_top": 4, "width_bottom": 4, "thick_top": 1.6,
                                           "thick_side": 1.6, "thick_bottom": 1.6}),
             ("Комфортная посадка 6 мм", {"profile": "COMFORT", "width_top": 6, "width_bottom": 6, "thick_top": 1.9,
                                          "thick_side": 1.9, "thick_bottom": 1.9}),
             ("Массивное", {"profile": "RECT", "width_top": 10, "width_bottom": 7, "thick_top": 2.6, "thick_side": 2.2,
                            "thick_bottom": 1.8, "fillet": .5}),
             ("Регулируемое", {"gap": 35, "profile": "D"}),
             ("Кованое", {"profile": "RECT", "width_top": 5, "width_bottom": 5, "relief": "HAMMER", "relief_inset": True,
                          "relief_depth": .25, "relief_width": 100, "relief_count": 14}),
             ("Меандр", {"profile": "RECT", "width_top": 6, "width_bottom": 6, "thick_top": 1.6, "thick_side": 1.6,
                         "thick_bottom": 1.6, "relief": "MEANDER", "relief_count": 14}),
             ("Тройное наборное", {"parts": 3, "width_top": 2, "width_bottom": 2, "parts_gap": 0.2}),
             ("Растительный узор", {"profile": "RECT", "width_top": 7, "width_bottom": 7, "relief": "VINE",
                                    "relief_count": 9, "relief_depth": .4})))
def ring_band(p, q, sources):
    has = p["relief"] != "NONE"
    if p["profile"] in ("SQUARE", "ROUND"):
        p = {**p, "width_top": p["thick_top"], "width_bottom": p["thick_bottom"]}
    fine = p["relief"] in ("VINE", "SCROLLS", "MEANDER", "STARS", "CELTIC")
    step = (.085 if fine else .13) if q.final else .35
    s = Shank(p, q, sources, step=step if has else None)
    closed = p["gap"] <= 0.01
    n = s.n
    if has:
        n = int(np.clip(TAU * (s.R + p["thick_side"]) / step, 120, 1600))
    lim = math.pi - math.radians(p["gap"]) / 2
    s.th = np.linspace(-math.pi, math.pi, n, endpoint=False) if closed else np.linspace(-lim, lim, n)
    m = s.mesh(relief_shape(p, s.R) if has else None, closed)
    b = Build(info=s.info())
    k = p["parts"]
    w = max(p["width_top"], p["width_bottom"]) + p["parts_gap"]
    if k > 1 and w <= 0.2:
        raise GeometryError("Кольца набора полностью перекрываются: увеличьте зазор")
    for i in range(k):
        b.add(f"Шинка {i + 1}" if k > 1 else "Шинка", MeshData(m.verts + [0, (i - (k - 1) / 2) * w, 0], m.polys))
    if not closed:
        b.info["Разрез, мм"] = round(2 * s.R * math.sin(math.radians(p["gap"]) / 2), 2)
    return b


SIGNET_SHAPES = tuple(i for i in pg.SHAPES if i[0] in
                      ("OVAL", "CIRCLE", "SQUARE", "RECT", "CUSHION", "OCTAGON", "HEXAGON", "MARQUISE", "SHIELD"))


@generator("ring_signet", "Печатка", "RING", SIZE + (
    enum("shape", "Форма площадки", SIGNET_SHAPES, "OVAL", "Площадка"),
    mm("plate_l", "Размер вдоль пальца", 12, 4, 30, "Площадка", when=pg.not_circle),
    mm("plate_w", "Размер поперёк пальца", 13, 4, 30, "Площадка", "Для круга - диаметр"),
    mm("rise", "Высота над пальцем", 2.6, 1.0, 10, "Площадка", "От внутренней поверхности до площадки"),
    mm("edge", "Высота бортика площадки", 0.7, 0.1, 4, "Площадка"),
    mm("dish", "Выпуклость площадки", 0.0, -0.6, 1.5, "Площадка", "Плюс - выпуклая, минус - вогнутая"),
    mm("width_bottom", "Ширина шинки внизу", 3.5, 1.5, 15, "Шинка"),
    mm("thick_bottom", "Толщина шинки внизу", 1.6, 0.8, 5, "Шинка"),
    mm("shoulder", "Толщина плеч", 2.0, 0.8, 6, "Шинка"),
), "Печатка с плоской, выпуклой или вогнутой площадкой",
    presets=(("Овальная классическая", {}), ("Квадратная мужская", {"shape": "CUSHION", "plate_l": 14, "plate_w": 14, "rise": 3}),
             ("Щит", {"shape": "SHIELD", "plate_l": 15, "plate_w": 13}),
             ("Женская круглая", {"shape": "CIRCLE", "plate_l": 9, "plate_w": 9, "width_bottom": 2.2, "size": 16.5})))
def ring_signet(p, q, sources):
    p = pg.one_size(p, "plate_w", "plate_l")
    R = inner_diameter(p) / 2
    zt = R + p["rise"]
    out = pg.outline(p["shape"], p["plate_w"], p["plate_l"], 240)
    hx = p["plate_w"] / 2
    if hx > zt * math.tan(math.radians(62)):
        raise GeometryError("Площадка слишком велика поперёк пальца для этого размера: уменьшите её")
    xs = hx * np.sin(np.linspace(-math.pi / 2, math.pi / 2, q.n(56, 24, True) + 1))

    def bounds(x):
        a, b = out, np.roll(out, -1, 0)
        lo, hi = np.minimum(a[:, 0], b[:, 0]), np.maximum(a[:, 0], b[:, 0])
        m = (lo <= x + 1e-9) & (hi >= x - 1e-9)
        d = b[m, 0] - a[m, 0]
        t = np.where(np.abs(d) < 1e-9, 0, (x - a[m, 0]) / np.where(np.abs(d) < 1e-9, 1, d))
        y = np.concatenate([a[m, 1] + np.clip(t, 0, 1) * (b[m, 1] - a[m, 1]), b[m, 1][np.abs(d) < 1e-9]])
        return y.min(), y.max()

    yy = np.array([bounds(np.clip(x, -hx * .9995, hx * .9995)) for x in xs])
    mid = (yy[:, 0] + yy[:, 1]) / 2
    yy = np.stack([np.minimum(yy[:, 0], mid - .06), np.maximum(yy[:, 1], mid + .06)], 1)
    ae = math.atan2(hx, zt)
    rest = np.linspace(ae, TAU - ae, q.n(96, 36) + 2)[1:-1]
    n_top, n_side = q.n(12, 5), q.n(9, 5)
    rings = []

    def ring(a, y0, y1, r_top, ws, side_t, edge, dome, s0=0.0):
        t = np.linspace(0, 1, n_top)
        y = y0 + (y1 - y0) * t
        u = 2 * t - 1
        top = np.stack([y, r_top(y) + dome * (1 - u * u)], 1)

        def side(ye, sg):
            ztop = float(r_top(np.array([ye]))[0]) - edge
            ztop = max(ztop, R + side_t * 0.5)
            yb = sg * ws
            ph = np.linspace(.14 * s0, math.pi / 2, n_side)
            v = np.stack([ye + (yb - ye) * np.sin(ph), ztop + (R + min(side_t * .45, (ztop - R) * .6) - ztop) * (1 - np.cos(ph))], 1)
            return v
        sr, sl = side(y1, 1), side(y0, -1)
        inner = np.stack([np.linspace(-ws, ws, n_top), np.full(n_top, R)], 1)
        sec = np.vstack([inner, sr[::-1], top[::-1], sl])
        return np.stack([sec[:, 1] * math.sin(a), sec[:, 0], sec[:, 1] * math.cos(a)], 1)

    wb = p["width_bottom"] / 2
    full = p["plate_l"] / 2
    for x, (y0, y1) in zip(xs, yy):
        a = math.atan2(x, zt)
        k = abs(x) / hx
        ws = wb + (min(full, max(-out[:, 1].min(), out[:, 1].max())) * 0.93 - wb) * (1 - 0.45 * k ** 2)
        ws = max(ws, wb)
        dome = p["dish"] * (1 - k * k) * math.sqrt(max(0.0, min(1.0, (y1 - y0) / (2 * full))))
        rings.append(ring(a, y0, y1, lambda y, c=math.cos(a): np.full(np.shape(y), zt / c), ws, p["shoulder"],
                          min(p["edge"], p["rise"] * .6), dome))
    y0e, y1e = yy[-1]
    we = max(wb + (full * 0.93 - wb) * .55, wb)
    r_end = zt / math.cos(ae)
    for a in rest:
        side = 1 if a <= math.pi else -1
        k = min(a, TAU - a)
        s = smoothstep(k, ae, ae + math.radians(75))
        s2 = float(smoothstep(k, ae, ae + math.radians(28)))
        ws = we + (wb - we) * float(s)
        t_c = (p["shoulder"] + (p["thick_bottom"] - p["shoulder"]) * float(smoothstep(k, ae, math.pi * .8)))
        r_t = r_end + (R + t_c - r_end) * s2
        half = (y1e - y0e) / 2 + (ws * .62 - (y1e - y0e) / 2) * s2
        c = (y0e + y1e) / 2 * (1 - s2)
        dome_r = 0.12 * t_c * s2
        rings.append(ring(a, c - half, c + half, lambda y, r=r_t: np.full(np.shape(y), r - dome_r), ws, t_c,
                          p["edge"] * (1 - s2), dome_r, s2))
    m = loft(np.stack(rings), closed=True)
    b = Build().add("Печатка", m)
    b.info = {"Размеры": sizes.summary(2 * R), "Площадка, мм": f"{p['plate_w']:.1f} x {p['plate_l']:.1f}",
              "Толщина под площадкой, мм": round(p["rise"] + min(0, p["dish"]), 2),
              "Высота площадки по оси Z, мм": round(zt, 3)}
    if p["rise"] + min(0, p["dish"]) < 1.2:
        b.warnings.append("Под площадкой меньше 1.2 мм: для гравировки может не хватить металла")
    return b


CUTS = options(RING_ORDER)

STONE = (
    enum("cut", "Огранка", CUTS, "ROUND", "Камень", "Контур, корона и павильон берутся из библиотеки огранок"),
    mm("stone_w", "Ширина камня", 6.0, 0.8, 30, "Камень"),
    mm("stone_l", "Длина камня", 6.0, 0.8, 30, "Камень", "Вдоль оси пальца", (("cut", lambda v: v not in SAME),)),
)


@generator("ring_solitaire", "Солитер / коктейльное", "RING", SIZE + SHANK + STONE + (
    enum("head", "Каст", (("PRONG", "Крапановый"), ("BEZEL", "Глухой (безель)")), "PRONG", "Каст"),
    cnt("prongs", "Крапанов", 6, 2, 16, "Каст", when=(("head", ("PRONG",)),)),
    mm("prong_d", "Диаметр крапана", 1.0, 0.4, 3, "Каст", when=(("head", ("PRONG",)),)),
) + st.prong_params((("head", ("PRONG",)),), 45) + (
    mm("bezel_wall", "Стенка каста", 0.7, 0.3, 3, "Каст", when=(("head", ("BEZEL",)),)),
    mm("head_gap", "Подъём камня над шинкой", 0.8, 0.0, 8, "Каст", "Расстояние от калетты до верха шинки"),
    cnt("halo", "Камней в ореоле", 0, 0, 60, "Ореол", "0 - без ореола"),
    mm("halo_d", "Диаметр камней ореола", 1.3, 0.7, 4, "Ореол", when=(("halo", lambda v: v > 0),)),
    cnt("side", "Боковых камней с каждой стороны", 0, 0, 14, "Боковые камни"),
    mm("side_d", "Диаметр боковых камней", 1.6, 0.8, 5, "Боковые камни", when=(("side", lambda v: v > 0),)),
), "Помолвочное, солитер, коктейльное с ореолом, с боковыми камнями",
    presets=(("Солитер 6 крапанов", {}), ("Принцесса 4 крапана", {"cut": "PRINCESS", "stone_w": 5.5, "prongs": 4}),
             ("Глухой каст", {"head": "BEZEL", "stone_w": 5}),
             ("С боковыми камнями", {"side": 5, "width_top": 2.6, "width_bottom": 2.2}),
             ("Коктейльное с ореолом", {"cut": "OVAL", "stone_w": 9, "stone_l": 11, "halo": 22, "halo_d": 1.5, "prongs": 8})))
def ring_solitaire(p, q, sources):
    s = Shank(p, q, sources)
    b = Build(info=s.info())
    b.add("Шинка", s.mesh())
    w, l = stone_size(p)
    gem = st.nominal_gem(p["cut"], w, l, q.n(48, 24, True))
    top = s.surface(0.0)
    zg = top + p["head_gap"] + gem.pavilion
    M = trans(0, 0, zg)
    b.anchors.append(Anchor(M, w, l, p["cut"]))
    if p["head"] == "PRONG":
        head = st.prong_head(gem, p["prongs"], p["prong_d"], depth=gem.pavilion + p["head_gap"] + min(.5, p["thick_top"] * .35),
                             q=q, **st.prong_kw(p, gem, sources))
        rad = st.report_prongs(b, p, gem, p["prongs"])
        nt = st.notch(gem, rad, p["bite"] / 100, p["notch"])
        if nt is not None:
            b.notches.append(nt.transformed(M))
    else:
        head = st.bezel(gem, p["bezel_wall"], depth=gem.pavilion + p["head_gap"] + min(.4, p["thick_top"] * .3), q=q)
        b.cutters.append(st.cutter(gem, depth=gem.pavilion + p["head_gap"] * .5, q=q).transformed(M))
    for m in head:
        b.add("Каст", m.transformed(M))
    if p["halo"]:
        ring = pg.offset(gem.outline, p["halo_d"] / 2 + .25 + (p["prong_d"] * .35 if p["head"] == "PRONG" else p["bezel_wall"]))
        from ..core.math_utils import path_length, resample
        need = p["halo"] * (p["halo_d"] + .12)
        ln = path_length(ring, True)
        if need > ln:
            raise GeometryError(f"Камни ореола не помещаются: максимум {int(ln / (p['halo_d'] + .12))} шт. диаметром {p['halo_d']} мм")
        pts = resample(ring, p["halo"], True)
        small = st.nominal_gem("ROUND", p["halo_d"], p["halo_d"], 16)
        zh = zg - .15
        path = np.column_stack([resample(ring, q.n(72, 32), True), np.full(q.n(72, 32), zh - small.pavilion * .55)])
        plate = sweep(path, np.array([[.45, -1], [.45, 1], [-.55, 1], [-.55, -1]]) * [small.pavilion * 1.1, p["halo_d"] / 2 + .22],
                      closed=True, up=(0, 0, 1))
        b.add("Ореол", plate)
        cut = st.cutter(small, depth=small.pavilion + .8, q=q)
        for x, y in pts:
            A = trans(x, y, zh)
            b.anchors.append(Anchor(A, p["halo_d"], p["halo_d"]))
            b.cutters.append(cut.transformed(A))
        b.hold("Корнеры ореола", *st.beads_between(np.column_stack([pts, np.full(len(pts), zh)]), np.tile([0, 0, 1.], (len(pts), 1)),
                                                  p["halo_d"], True, q))
    if p["side"]:
        _side_stones(b, s, p, q, w)
    b.info["Высота до площадки камня, мм"] = round(zg + gem.crown - s.R, 2)
    return b


def _side_stones(b, s, p, q, w):
    d, gap = p["side_d"], .15
    Rs = s.surface(0.6)
    a0 = math.asin(min(.95, (w / 2 + .5) / Rs)) + math.asin(min(.95, d / 2 / Rs))
    da = 2 * math.asin((d + gap) / 2 / Rs)
    if a0 + da * (p["side"] - 1) > math.radians(115):
        raise GeometryError("Боковая дорожка заходит на низ шинки: уменьшите число или диаметр камней")
    small = st.nominal_gem("ROUND", d, d, 16)
    for sg in (1, -1):
        pts, nr = [], []
        for i in range(p["side"]):
            a = sg * (a0 + da * i)
            if s.dims(a)[0] < d + .5:
                b.warnings.append("Шинка уже дорожки камней: оставьте не менее 0.25 мм металла с каждой стороны")
            A = surface_matrix(s, a, 0.0, -small.girdle * .5)
            b.anchors.append(Anchor(A, d, d))
            b.cutters.append(st.cutter(small, depth=small.pavilion + .4, q=q).transformed(A))
            pts.append(A[:3, 3])
            nr.append(A[:3, 2])
        if len(pts) > 1:
            b.hold("Корнеры", *st.beads_between(np.array(pts), np.array(nr), d, False, q))
    b.warnings = list(dict.fromkeys(b.warnings))


def surface_matrix(s, a, y, lift):
    r = s.surface(a, y) + lift
    n = np.array([math.sin(a), 0, math.cos(a)])
    dy = min(.2, s.dims(a)[0] / 2 - abs(y) - 1e-3)
    if dy > .02 and abs(y) > 1e-6:
        g = (s.surface(a, y + dy) - s.surface(a, y - dy)) / (2 * dy)
        n = n - np.array([0, g, 0])
    t = np.array([math.cos(a), 0, -math.sin(a)])
    return basis([r * math.sin(a), y, r * math.cos(a)], n, t)


@generator("ring_pave", "Дорожка и паве", "RING", SIZE + SHANK + (
    mm("stone_d", "Диаметр камней", 1.5, 0.7, 5, "Камни"),
    mm("stone_gap", "Зазор между камнями", 0.15, 0.03, 2, "Камни"),
    cnt("rows", "Рядов", 1, 1, 7, "Камни"),
    flag("stagger", "Шахматный порядок", True, "Камни", when=(("rows", (2, 3, 4, 5, 6, 7)),)),
    enum("by", "Сколько камней", (("ARC", "По дуге", "Заполнить дугу целиком"), ("COUNT", "Точное число", "Поставить ровно столько камней, сколько у вас есть")), "ARC", "Камни"),
    cnt("number", "Число камней", 15, 1, 500, "Камни", "Камни займут середину верха с заданным зазором", (("by", ("COUNT",)),)),
    deg("arc", "Дуга заполнения", 180, 10, 360, "Камни", "360 - камни по всей окружности, зазор подбирается точно", (("by", ("ARC",)),)),
    enum("fix", "Закрепка", (("BEADS", "Корнеры"), ("CHANNEL", "Канал"), ("NONE", "Только посадочные места")), "BEADS", "Камни"),
    mm("bead_d", "Диаметр корнера", 0.45, 0.2, 1.5, "Камни", when=(("fix", ("BEADS",)),)),
    mm("hole_depth", "Глубина сквозного отверстия", 3.0, 0.3, 8, "Камни",
       "От рундиста вниз; больше толщины шинки - отверстие сквозное"),
), "Одна или несколько дорожек камней с посадочными местами", heavy=True,
    presets=(("Полудорожка 1.5 мм", {}), ("Вечность", {"arc": 360, "stone_d": 2, "width_top": 2.8, "width_bottom": 2.8, "thick_bottom": 1.8}),
             ("Паве 3 ряда", {"rows": 3, "width_top": 6.2, "width_bottom": 3.5, "stone_d": 1.4, "arc": 150, "profile": "HALF_ROUND",
                              "thick_top": 2.2, "thick_side": 2}),
             ("Канал", {"fix": "CHANNEL", "stone_d": 2, "width_top": 4, "width_bottom": 3, "profile": "RECT", "thick_top": 2.2})))
def ring_pave(p, q, sources):
    s = Shank(p, q, sources)
    d, rows = p["stone_d"], p["rows"]
    gem = st.nominal_gem("ROUND", d, d, q.n(20, 10, True))
    pitch = d + p["stone_gap"]
    step_y = pitch * (math.sqrt(3) / 2 if p["stagger"] and rows > 1 else 1)
    span = (rows - 1) * step_y + d
    w0, _ = s.dims(0.0)
    if span + .4 > w0:
        raise GeometryError(f"Для {rows} ряд. камней {d} мм нужна ширина не менее {span + .4:.2f} мм, сейчас {w0:.2f}")
    lift = -gem.girdle * .5
    b = Build(info=s.info())
    grid, count = [], 0
    if p["by"] == "COUNT":
        odd = rows // 2 if p["stagger"] else 0
        count = math.ceil((p["number"] + odd) / rows)
        wide = math.degrees(count * 2 * math.asin(min(1, pitch / 2 / (s.surface(0.0, 0.0) + lift))))
        low = min(s.surface(x, 0.0) for x in np.linspace(0, math.radians(min(wide, 360)) / 2, 9)) + lift
        wide = math.degrees(count * 2 * math.asin(min(1, pitch / 2 / low)))
        p = {**p, "arc": 360.0 if wide > 360 else max(10.0, wide)}
    for r in range(rows):
        y = (r - (rows - 1) / 2) * step_y
        rg = s.surface(0.0, y) + lift
        full = p["arc"] >= 359.9
        arc = math.radians(p["arc"])
        need = 2 * math.asin(min(1, pitch / 2 / (low if count else rg)))
        off = .5 if p["stagger"] and r % 2 else 0
        if full:
            rmin = min(s.surface(x, y) for x in (0.0, math.pi / 2, math.pi)) + lift
            k = int(TAU / (2 * math.asin(min(1, pitch / 2 / rmin))))
            an = (np.arange(k) + off) * TAU / k
        else:
            k = count or max(1, int((arc - need) / need + 1e-6) + 1)
            k -= 1 if off and k > 1 else 0
            an = (np.arange(k) - (k - 1) / 2) * need
        row = []
        for a in (an + math.pi) % TAU - math.pi:
            if s.dims(a)[0] < span + .3:
                if "Шинка сужается" not in "".join(b.warnings):
                    b.warnings.append("Шинка сужается под камнями: увеличьте ширину внизу или уменьшите дугу")
                if abs(y) + d / 2 > s.dims(a)[0] / 2:
                    continue
            row.append((abs(float(a)), surface_matrix(s, float(a), y, lift)))
        grid.append(row)
    if count:
        near = sorted((x[0], r, i) for r, row in enumerate(grid) for i, x in enumerate(row))[:p["number"]]
        grid = [[x for i, x in enumerate(row) if (x[0], r, i) in near] for r, row in enumerate(grid)]
        if len(near) < p["number"]:
            b.warnings.append(f"Помещается только {len(near)} камней из {p['number']}: уменьшите камень, зазор или добавьте ряд")
    grid = [[A for _a, A in row] for row in grid]
    cut = st.cutter(gem, depth=p["hole_depth"], q=q)
    for row in grid:
        for A in row:
            b.anchors.append(Anchor(A, d, d))
            b.cutters.append(cut.transformed(A))
    if not b.anchors:
        raise GeometryError("На заданной дуге не помещается ни одного камня")
    b.add("Шинка", s.mesh())
    if p["fix"] == "BEADS":
        P = np.array([a.matrix[:3, 3] for a in b.anchors])
        N = np.array([a.matrix[:3, 2] for a in b.anchors])
        b.hold("Корнеры", *st.pave_beads(P, N, d, p["stone_gap"], p["bead_d"], q))
    elif p["fix"] == "CHANNEL":
        if rows > 1:
            raise GeometryError("Канальная закрепка рассчитана на один ряд")
        half = math.radians(min(p["arc"], 360)) / 2
        full = p["arc"] >= 359.9
        n = q.n(96, 32)
        an = np.linspace(-math.pi, math.pi, n, endpoint=False) if full else np.linspace(-half, half, n)
        for sg in (1, -1):
            yc = sg * (d / 2 + .22)
            rings = []
            for a in an:
                r = s.surface(a, 0.0) + lift
                sec = np.array([[yc - .32, -.25], [yc + .32, -.25], [yc + .32, gem.crown * .55 + .1], [yc - .32, gem.crown * .55 + .1]])
                rings.append(np.stack([(r + sec[:, 1]) * math.sin(a), sec[:, 0], (r + sec[:, 1]) * math.cos(a)], 1))
            b.hold("Борт канала", loft(np.stack(rings), closed=full))
    b.info["Камней, шт."] = len(b.anchors)
    b.info["Посадочных мест"] = len(b.cutters)
    return b


@generator("ring_woven", "Переплетённое", "RING", SIZE + (
    cnt("strands", "Прядей", 3, 2, 5, "Плетение", "2 - жгут, 3 - классическая коса; 4 и 5 требуют большей высоты переплетения"),
    cnt("waves", "Повторений", 7, 2, 40, "Плетение"),
    mm("wire", "Толщина проволоки", 1.3, 0.5, 4, "Плетение"),
    mm("width", "Ширина плетения", 6, 1.5, 20, "Плетение", "По осям прядей"),
    mm("depth", "Высота переплетения", 1.1, 0.2, 5, "Плетение", "Размах прядей по высоте"),
    flag("rails", "Боковые ободки", False, "Плетение"),
), "Коса или жгут из нескольких прядей",
    presets=(("Коса из трёх", {}), ("Жгут из двух", {"strands": 2, "width": 2.2, "depth": 1.1, "waves": 9, "wire": 1.5}),
             ("Коса с ободками", {"width": 8, "wire": 1.4, "waves": 8, "depth": 1.4, "rails": True})))
def ring_woven(p, q, sources):
    R = inner_diameter(p) / 2
    n = q.n(p["waves"] * 36, 90)
    th = np.linspace(0, TAU, n, endpoint=False)
    k, w = p["strands"], p["wire"]
    seg = q.n(12, 6)
    rc = R + w / 2 * math.cos(math.pi / seg) + p["depth"] / 2
    b = Build()
    paths = []
    for i in range(k):
        ph = p["waves"] * th + TAU * i / k
        y = p["width"] / 2 * np.sin(ph)
        z = p["depth"] / 2 * (np.cos(ph) if k == 2 else np.sin(2 * ph))
        pth = np.stack([(rc + z) * np.sin(th), y, (rc + z) * np.cos(th)], 1)
        paths.append(pth)
        up = np.stack([np.sin(th), np.zeros(n), np.cos(th)], 1)
        b.add("Прядь", sweep(pth, circle2(w / 2, seg), closed=True, up=up))
    dmin = min(polyline_distance(paths[i], paths[j], True, True) for i in range(k) for j in range(i))
    b.info = {"Размеры": sizes.summary(2 * R), "Наименьшее расстояние между осями прядей, мм": round(dmin, 2)}
    if dmin < w * .55:
        b.warnings.append("Пряди сильно врезаются друг в друга: увеличьте высоту переплетения или уменьшите проволоку")
    if dmin > w:
        b.warnings.append("Пряди не касаются друг друга: добавьте ободки или увеличьте толщину проволоки")
    if p["rails"]:
        for sg in (1, -1):
            y = sg * (p["width"] / 2 + w * .1)
            c = np.stack([rc * np.sin(th), np.full(n, y), rc * np.cos(th)], 1)
            b.add("Ободок", sweep(c, circle2(w * .45, q.n(10, 6)), closed=True, up=(0, 1, 0)))
    return b


@generator("ring_openwork", "Ажурное", "RING", SIZE + (
    enum("motif", "Мотив", (("SCROLLS", "Завитки"), ("VINE", "Побег с листьями"), ("LATTICE", "Решётка"),
                            ("ARCS", "Арки"), ("MEANDER", "Меандр"), ("CIRCLES", "Кольца")), "SCROLLS", "Узор"),
    cnt("repeats", "Повторений", 10, 3, 60, "Узор"),
    mm("width", "Ширина кольца", 8, 2.5, 25, "Узор"),
    mm("wire", "Ширина линии узора", 0.8, 0.3, 3, "Узор"),
    mm("height", "Толщина узора", 1.4, 0.5, 4, "Узор"),
    mm("rail", "Ширина ободков", 0.9, 0.4, 4, "Узор"),
), "Ажурный узор между двумя ободками",
    presets=(("Завитки", {}), ("Решётка", {"motif": "LATTICE", "repeats": 16}), ("Арки", {"motif": "ARCS", "repeats": 14, "width": 6})))
def ring_openwork(p, q, sources):
    from ..artistic.ornaments import ribbon_paths
    R = inner_diameter(p) / 2
    H, w = p["height"], p["width"]
    rm = R + H / 2
    b = Build(info={"Размеры": sizes.summary(2 * R)})
    n = q.n(128, 48)
    th = np.linspace(0, TAU, n, endpoint=False)
    for sg in (1, -1):
        y = sg * (w - p["rail"]) / 2
        c = np.stack([rm * np.sin(th), np.full(n, y), rm * np.cos(th)], 1)
        sec = pg.fillet([[-H / 2, -p["rail"] / 2], [H / 2, -p["rail"] / 2], [H / 2, p["rail"] / 2], [-H / 2, p["rail"] / 2]], .15, 2)
        b.add("Ободок", sweep(c, sec, closed=True, up=np.stack([np.sin(th), 0 * th, np.cos(th)], 1)))
    step = TAU * rm / p["repeats"]
    inner = w - 2 * p["rail"]
    if inner < p["wire"] * 2:
        raise GeometryError("Между ободками не осталось места для узора: увеличьте ширину кольца")
    sec = np.array([[H * .43, -.5], [H * .43, .5], [-H * .43, .5], [-H * .43, -.5]]) * [1, p["wire"]]
    for path, closed, k in ribbon_paths(p["motif"], step, inner + p["rail"] * .7, q, p["wire"]):
        for i in range(p["repeats"]):
            pp = np.column_stack([path[:, 0] + i * step, path[:, 1], np.zeros(len(path))])
            P3 = ring_map(pp, rm)
            up = np.stack([P3[:, 0], 0 * P3[:, 0], P3[:, 2]], 1)
            b.add("Узор", sweep(P3, sec * [1, k], closed=closed, up=up))
    b.info["Элементов узора"] = len(b.solids) - 2
    return b
