import math

import numpy as np

from ..core import profiles as pf
from ..core.geometry import bend_to_ring, circle2, heightfield, sweep
from ..core.math_utils import TAU, GeometryError, path_length, smoothstep
from ..core.params import Build, cnt, curve_points, enum, flag, generator, mm, num, pct, src
from . import relief


def blur(a, r):
    if r < 1:
        return a
    k = np.ones(2 * r + 1) / (2 * r + 1)
    for ax in (0, 1):
        for _ in range(2):
            a = np.apply_along_axis(lambda x: np.convolve(np.pad(x, r, mode="edge"), k, mode="valid"), ax, a)
    return a


@generator("relief_plate", "Рельеф / логотип", "ORNAMENT", (
    enum("source", "Источник", (("PATTERN", "Узор"), ("IMAGE", "Изображение")), "PATTERN", "Рельеф"),
    src("image", "Файл изображения", "IMAGE", "Рельеф", "Светлое - выше. Подходит логотип, символ, карта высот", (("source", ("IMAGE",)),)),
    enum("pattern", "Узор", relief.PATTERNS[1:], "SCROLLS", "Рельеф", when=(("source", ("PATTERN",)),)),
    cnt("cols", "Повторений по ширине", 4, 1, 40, "Рельеф", when=(("source", ("PATTERN",)),)), cnt("rows", "Рядов", 3, 1, 30, "Рельеф", when=(("source", ("PATTERN",)),)),
    mm("depth", "Высота рельефа", .6, .02, 10, "Рельеф"), flag("invert", "Инвертировать", False, "Рельеф"), flag("inset", "Углублённый", False, "Рельеф", "Гравировка вместо выступа"),
    cnt("smooth", "Сглаживание", 1, 0, 12, "Рельеф", "Полностью применяется в Final"), cnt("detail", "Точек по ширине", 220, 40, 700, "Рельеф", "Детализация Final"),
    enum("shape", "Форма", (("RECT", "Прямоугольник"), ("DISC", "Медаль")), "RECT", "Пластина"),
    mm("w", "Ширина", 20, 2, 200, "Пластина"), mm("l", "Высота", 14, 2, 200, "Пластина"), mm("thick", "Толщина основы", 1.2, .3, 20, "Пластина"),
    mm("rim", "Бортик", .8, 0, 20, "Пластина", "Ширина ровной кромки"), mm("bend", "Изгиб на внутренний диаметр", 0, 0, 200, "Пластина", "0 - плоская; для кольца укажите его внутренний диаметр"),
), "Пластина или медаль с рельефом из узора либо изображения", heavy=True, presets=(("Завитки", {}), ("Медаль со звёздами", {"shape": "DISC", "w": 22, "l": 22, "pattern": "STARS"}),
                                                                                    ("Накладка на кольцо", {"bend": 17.5, "w": 24, "l": 7, "rows": 1, "pattern": "VINE"})))
def relief_plate(p, q, sources):
    n = p["detail"] if q.final else min(90, p["detail"])
    w, l = p["w"], p["l"]
    m = max(8, int(round(n * l / w)))
    if n * m > 600_000:
        raise GeometryError("Слишком плотная сетка: уменьшите число точек по ширине")
    u, v = np.meshgrid(np.linspace(-1, 1, n), np.linspace(-1, 1, m), indexing="ij")
    if p["shape"] == "DISC":
        x, y = u * np.sqrt(1 - v * v / 2), v * np.sqrt(1 - u * u / 2)
        edge = (1 - np.hypot(x, y)) * min(w, l) / 2
    else:
        x, y = u, v
        edge = np.minimum((1 - np.abs(u)) * w / 2, (1 - np.abs(v)) * l / 2)
    if p["source"] == "IMAGE":
        im = sources.get("image")
        if im is None:
            raise GeometryError("Выберите файл изображения")
        im = np.asarray(im, float)
        fx, fy = (x + 1) / 2 * (im.shape[1] - 1), (y + 1) / 2 * (im.shape[0] - 1)
        i, j = np.floor(fx).astype(int).clip(0, im.shape[1] - 2), np.floor(fy).astype(int).clip(0, im.shape[0] - 2)
        a, b_ = fx - i, fy - j
        H = im[j, i] * (1 - a) * (1 - b_) + im[j, i + 1] * a * (1 - b_) + im[j + 1, i] * (1 - a) * b_ + im[j + 1, i + 1] * a * b_
    else:
        rows = p["rows"]
        vv = (y + 1) / 2 * rows
        cell = np.clip(np.floor(vv), 0, rows - 1)
        H = relief.height(p["pattern"], (x + 1) / 2 + (cell % 2) * .5 / p["cols"], (vv - cell) * 2 - 1, p["cols"], (w / p["cols"]) / (l / rows / 2))
    H = np.clip(blur(H, p["smooth"] if q.final else p["smooth"] // 3), 0, 1)
    H = 1 - H if p["invert"] else H
    H = H * smoothstep(edge, p["rim"], p["rim"] + max(.25, w / n * 2)) * p["depth"]
    if p["inset"]:
        if p["depth"] > p["thick"] - .3:
            raise GeometryError("Гравировка оставляет меньше 0.3 мм металла: увеличьте толщину основы")
        H = -H
    X, Y = x * w / 2, y * l / 2
    top = np.stack([X, Y, p["thick"] + H], -1)
    bot = np.stack([X, Y, 0 * X], -1)
    b = Build(info={"Точек": n * m, "Шаг сетки, мм": round(w / n, 3)})
    mesh = heightfield(top, bot)
    if p["bend"] > 0:
        if w > math.pi * p["bend"] * .97:
            raise GeometryError("Накладка длиннее окружности кольца: уменьшите ширину")
        mesh = bend_to_ring(mesh, p["bend"] / 2)
    if p["depth"] and w / n > .25 and q.final:
        b.warnings.append("Шаг сетки больше 0.25 мм: мелкие детали сгладятся, увеличьте детализацию")
    return b.add("Рельеф", mesh)


@generator("curve_tube", "Профиль по кривой", "ART", (
    enum("curve", "Кривая", (("SOURCE", "Своя кривая"), ("SPIRAL", "Плоская спираль"), ("HELIX", "Винтовая"), ("WAVE", "Волна"), ("ROSE", "Замкнутая розетка"),
                             ("LOOP", "Петли")), "SPIRAL", "Кривая"),
    src("path", "Объект-кривая", "CURVE", "Кривая", when=(("curve", ("SOURCE",)),)),
    mm("size", "Размер", 16, 1, 300, "Кривая", when=(("curve", ("SPIRAL", "HELIX", "WAVE", "ROSE", "LOOP")),)), num("turns", "Витков / волн", 3, .5, 40, "Кривая", when=(("curve", ("SPIRAL", "HELIX", "WAVE", "ROSE", "LOOP")),)),
    mm("rise", "Подъём / амплитуда", 3, 0, 200, "Кривая", when=(("curve", ("HELIX", "WAVE", "LOOP")),)),
    enum("section", "Профиль", (("ROUND", "Круглый"), ("OVAL", "Овальный"), ("RECT", "Прямоугольный"), ("D", "D-образный"), ("DROP", "Каплевидный"), ("KNIFE", "Клиновидный"), ("CUSTOM", "Своя кривая")), "ROUND", "Профиль"),
    src("profile", "Кривая-профиль", "CURVE", "Профиль", when=(("section", ("CUSTOM",)),)),
    mm("w", "Ширина профиля", 1.6, .2, 40, "Профиль"), mm("t", "Толщина профиля", 1.6, .2, 40, "Профиль", when=(("section", lambda v: v != "ROUND"),)),
    pct("start", "Масштаб в начале", 100, 5, 400, "Изменение вдоль кривой"), pct("middle", "Масштаб в середине", 100, 5, 400, "Изменение вдоль кривой"), pct("end", "Масштаб в конце", 100, 5, 400, "Изменение вдоль кривой"),
    num("twist", "Скручивание, оборотов", 0, -60, 60, "Изменение вдоль кривой"), flag("round_caps", "Скруглить концы", True, "Профиль"), flag("use_radius", "Учитывать радиус точек кривой", True, "Изменение вдоль кривой", when=(("curve", ("SOURCE",)),)),
), "Проволока, лента или профиль вдоль любой кривой с переменной толщиной", presets=(("Спираль", {"start": 40}), ("Витая лента", {"curve": "HELIX", "section": "RECT", "w": 3, "t": .8, "twist": 2, "rise": 6}), ("Розетка", {"curve": "ROSE", "turns": 5}), ("Волна", {"curve": "WAVE", "turns": 4, "size": 40})))
def curve_tube(p, q, sources):
    k, S, T = p["curve"], p["size"], p["turns"]
    closed, rad, splines = False, None, None
    n = q.n(int(max(48, T * 64)), 32)
    t = np.linspace(0, 1, n)
    if k == "SOURCE":
        splines = sources.get("path")
        if not splines:
            raise GeometryError("Выберите объект-кривую")
    else:
        if k == "SPIRAL":
            a, r = t * TAU * T, S / 2 * (.06 + .94 * t)
            c = np.stack([r * np.cos(a), r * np.sin(a), p["rise"] * 0 * t], 1)
        elif k == "HELIX":
            a = t * TAU * T
            c = np.stack([S / 2 * np.cos(a), S / 2 * np.sin(a), p["rise"] * T * t], 1)
        elif k == "WAVE":
            c = np.stack([S * (t - .5), p["rise"] * np.sin(TAU * T * t), 0 * t], 1)
        elif k == "LOOP":
            a = t * TAU * T
            r = max(p["rise"], .5)
            c = np.stack([S * (t - .5) - r * np.sin(a), r * (1 - np.cos(a)), .9 * p["t"] * np.sin(a) * .6], 1)
        else:
            t = np.linspace(0, 1, n, endpoint=False)
            m = max(2, int(round(T)))
            a = t * TAU
            r = S / 2 * (.66 + .34 * np.cos(m * a))
            c, closed = np.stack([r * np.cos(a), r * np.sin(a), 0 * a], 1), True
        splines = [(c, closed, None)]
    b = Build()
    total = 0.0
    for item in splines:
        c, closed = np.asarray(item[0], float), item[1]
        rad = item[2] if len(item) > 2 else None
        sec = pf.section(p["section"] if p["section"] != "CUSTOM" else "CUSTOM", p["w"], p["t"], min(p["w"], p["t"]) * .15, 3, custom=curve_points(sources, "profile"),
                         dome_n=q.n(13, 7)) if p["section"] != "ROUND" else circle2(1, q.n(16, 8)) * [p["w"] / 2, p["w"] / 2]
        sec = np.stack([sec[:, 1] - sec[:, 1].mean(), sec[:, 0]], 1)
        s = np.linspace(0, 1, len(c), endpoint=not closed)
        sc = np.interp(s, [0, .5, 1], [p["start"], p["middle"], p["end"]]) / 100
        if closed:
            sc = np.interp(s, [0, .5, 1], [p["start"], p["middle"], p["start"]]) / 100
        if rad is not None and p["use_radius"]:
            sc = sc * np.asarray(rad, float)
        if sc.min() <= 0:
            raise GeometryError("Радиус кривой в одной из точек равен нулю")
        tw = p["twist"] * (round(p["twist"]) / p["twist"] if closed and p["twist"] else 1)
        planar = np.ptp(c[:, 2]) < 1e-6
        b.add("Профиль", sweep(c, sec, closed=closed, scale=sc, twist=s * TAU * tw if tw else None, up=(0, 0, 1) if planar else None,
                               cap="ROUND" if p["round_caps"] else "FLAT"))
        total += path_length(c, closed)
    b.info = {"Длина, мм": round(total, 2)}
    return b
