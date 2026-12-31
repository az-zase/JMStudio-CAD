import math

import numpy as np

from ..core import polygon as pg
from ..core.geometry import MeshData, circle2, heightfield, lathe, loft, sheet, sphere, sweep
from ..core.math_utils import TAU, GeometryError, basis, catmull, frames, rot, smoothstep, trans, unit
from ..core.params import Anchor, Build, cnt, deg, enum, generator, mm, num, pct


def disc_grid(nu, nv):
    u, v = np.meshgrid(np.linspace(-1, 1, nu), np.linspace(-1, 1, nv), indexing="ij")
    return u * np.sqrt(1 - v * v / 2), v * np.sqrt(1 - u * u / 2)


def disc_sheet(fn, x, y, up, low):
    e = 1e-4
    g = fn(x, y)
    n = unit(np.cross(fn(x + e, y) - fn(x - e, y), fn(x, y + e) - fn(x, y - e)))
    return heightfield(g + n * np.asarray(up)[..., None], g - n * np.asarray(low)[..., None])


def _bend(s, base, curl, L):
    k = np.linspace(-.02, 1.02, 260)
    th = np.radians(base + curl * np.clip(k, 0, None) ** 1.4)
    dx = L * (k[1] - k[0])
    X = np.concatenate([[0], np.cumsum(np.cos((th[1:] + th[:-1]) / 2) * dx)])
    Z = np.concatenate([[0], np.cumsum(np.sin((th[1:] + th[:-1]) / 2) * dx)])
    X, Z = X - np.interp(0, k, X), Z - np.interp(0, k, Z)
    return np.interp(s, k, X), np.interp(s, k, Z), np.interp(s, k, th)


def petal(L, W, t, q, base=20., curl=-50., cup=.35, tip="ROUND", ruffle=.0, waves=4, r0=0.0, thin=.45):
    x, y = disc_grid(q.n(30, 12), q.n(21, 9) | 1)
    shapes = {"ROUND": lambda s: .42 + .68 * smoothstep(s, -.05, .62), "HEART": lambda s: .34 + .80 * smoothstep(s, -.05, .70),
              "POINT": lambda s: (.55 + .55 * smoothstep(s, 0, .4)) * (1.06 - s) ** .55 * 1.25, "NARROW": lambda s: .75 + .3 * smoothstep(s, 0, .6)}
    f = shapes[tip]

    def fn(x, y):
        s = (x + 1) / 2
        w = y * f(s) * W / 2
        if tip == "HEART":
            s = s - .15 * np.exp(-(y / .30) ** 2) * smoothstep(x, .2, 1)
        X, Z, th = _bend(s, base, curl, L)
        h = cup * W / 2 * y * y * np.sin(math.pi * np.clip(s * .85 + .08, 0, 1)) + ruffle * W * .07 * np.sin(y * math.pi * waves / 2 + .6) * s ** 2 * np.abs(y)
        return np.stack([r0 + X - h * np.sin(th), w, Z + h * np.cos(th)], -1)
    r = np.hypot(x, y)
    thick = t * (1 - (1 - thin) * r ** 4 * smoothstep(x, -.8, .2)) / 2
    return disc_sheet(fn, x, y, thick, thick)


def leaf(L, W, t, q, bend=25., fold=.25, veins=5, vein_h=.35, serr=0, detail=1.0):
    x, y = disc_grid(q.n(int(96 * detail), 24), q.n(int(56 * detail), 14) | 1)

    def half(s):
        return .5 * W * np.clip(1.32 * (1 - .62 * s) * (.55 + .45 * smoothstep(s, 0, .28)), 0, None)

    def fn(x, y):
        s = (x + 1) / 2
        w = half(s)
        e = 1.0
        if serr:
            e = 1 - .15 * (.5 - .5 * np.cos(TAU * s * serr)) * np.hypot(x, y) ** 8 * np.sin(math.pi * np.clip(s, 0, 1))
        X, Z, th = _bend(s, bend / 2, -bend, L)
        h = fold * w * (np.sqrt(y * y + .06) - .245)
        return np.stack([X - h * np.sin(th), y * w * e, Z + h * np.cos(th)], -1)
    s = (x + 1) / 2
    r = np.hypot(x, y)
    vw = max(W * .045, .16)
    h = np.exp(-(y * half(s) / (vw * (1.25 - .7 * s))) ** 2) * (1 - .6 * s)
    if veins:
        k = np.mod((s - np.abs(y) * .20) * (veins + 1), 1) - .5
        side = np.exp(-(k * L / (veins + 1) / (vw * .8)) ** 2) * (1 - np.abs(y)) ** .5 * smoothstep(s, .04, .12) * (1 - smoothstep(s, .86, .95))
        h = np.maximum(h, .65 * side)
    th_ = t * (1 - .5 * r ** 4) / 2
    return disc_sheet(fn, x, y, th_ + vein_h * t * h * (1 - r ** 6), th_)


@generator("flower", "Цветок", "ART", (
    cnt("petals", "Лепестков в слое", 5, 3, 16, "Лепестки"), cnt("layers", "Слоёв", 2, 1, 6, "Лепестки"),
    enum("tip", "Форма лепестка", (("ROUND", "Округлый"), ("POINT", "Острый"), ("HEART", "С выемкой"), ("NARROW", "Узкий")), "ROUND", "Лепестки"),
    mm("diameter", "Диаметр", 20, 4, 100, "Лепестки"), pct("width", "Ширина лепестка", 90, 25, 160, "Лепестки"), mm("thick", "Толщина", 1.0, .3, 5, "Лепестки"),
    deg("open", "Раскрытие", 18, -20, 85, "Изгиб", "Угол подъёма лепестка у основания"), deg("curl", "Отгиб кончика", -45, -160, 120, "Изгиб"),
    num("cup", "Вогнутость", .35, -1, 1.5, "Изгиб"), num("ruffle", "Волнистость края", .3, 0, 2, "Изгиб"), pct("shrink", "Размер внутренних слоёв", 72, 30, 100, "Лепестки"),
    enum("center", "Сердцевина", (("BALL", "Гладкая"), ("GRAINS", "Зернь"), ("STONE", "Место под камень"), ("STAMENS", "Тычинки")), "GRAINS", "Сердцевина"),
    mm("center_d", "Диаметр сердцевины", 4, .8, 30, "Сердцевина"), mm("stem", "Ножка", 0, 0, 80, "Сердцевина", "Длина стебля вниз"),
), "Цветок из объёмных лепестков", presets=(("Пятилистник", {}), ("Роза", {"petals": 5, "layers": 4, "open": 35, "curl": 40, "cup": .8, "center_d": 2.5, "width": 120, "center": "BALL"}),
                                            ("Ромашка", {"petals": 14, "layers": 1, "tip": "NARROW", "width": 40, "center_d": 6}),
                                            ("Лотос", {"petals": 8, "layers": 3, "tip": "POINT", "open": 40, "curl": 10, "width": 70, "center": "STONE"})))
def flower(p, q, sources):
    b = Build()
    R, cd = p["diameter"] / 2, p["center_d"]
    if cd > R * 1.3:
        raise GeometryError("Сердцевина больше самого цветка")
    z = 0.0
    for i in range(p["layers"]):
        k = (p["shrink"] / 100) ** i
        r0 = cd * .22
        L = R * k - r0
        if L < cd * .3:
            b.warnings.append("Внутренние слои скрыты сердцевиной")
            break
        W = 2 * math.pi * R * k * .55 / p["petals"] * p["width"] / 100 * 1.35
        m = petal(L, min(W, L * 1.6), p["thick"], q, p["open"] + i * 12, p["curl"], p["cup"], p["tip"], p["ruffle"], r0=r0)
        for j in range(p["petals"]):
            a = TAU * (j + .5 * (i % 2)) / p["petals"]
            b.add("Лепесток", m.transformed(trans(0, 0, z) @ rot((0, 0, 1), a)))
        z += p["thick"] * .55
    zc = z + cd * .12
    if p["center"] in ("BALL", "STAMENS"):
        b.add("Сердцевина", sphere((0, 0, zc), cd / 2, q.n(28, 14), .7))
        if p["center"] == "STAMENS":
            for j in range(9):
                a = TAU * j / 9
                e = np.array([math.cos(a) * cd * .62, math.sin(a) * cd * .62, zc + cd * .75])
                b.add("Тычинка", sweep(catmull(np.array([[0, 0, zc], [e[0] * .4, e[1] * .4, zc + cd * .55], e]), 5), circle2(max(.22, cd * .06), q.n(8, 5))))
                b.add("Тычинка", sphere(e, max(.38, cd * .11), q.n(12, 8)))
    elif p["center"] == "GRAINS":
        b.add("Сердцевина", sphere((0, 0, zc - cd * .05), cd / 2 * .86, q.n(24, 12), .55))
        n = q.n(24, 10)
        for j in range(n):
            h = 1 - (j + .5) / n * .95
            a = j * 2.399963
            r = math.sqrt(1 - h * h) * cd / 2 * .86
            b.add("Зернь", sphere((r * math.cos(a), r * math.sin(a), zc - cd * .05 + h * cd / 2 * .86 * .55), cd * .115, q.n(12, 6)))
    else:
        from ..generators import settings as st
        g = st.nominal_gem("ROUND", cd, cd, q.n(36, 18, True))
        M = trans(0, 0, z + g.pavilion + .3)
        b.add("Каст", *[m.transformed(M) for m in st.bezel(g, .55, g.pavilion + p["thick"] + .3, q=q)])
        b.anchors.append(Anchor(M, cd, cd))
    b.add("Донце", lathe([(cd * .45, -p["thick"] * .9), (cd * .5, -p["thick"] * .2), (cd * .42, z)], q.n(28, 12)))
    if p["stem"]:
        c = catmull(np.array([[0, 0, 0], [0, 0, -p["stem"] * .3], [p["stem"] * .08, 0, -p["stem"] * .65], [0, 0, -p["stem"]]]), q.n(12, 5))
        b.add("Стебель", sweep(c, circle2(max(.6, cd * .16), q.n(12, 6)), cap="ROUND"))
    return b


@generator("leaf", "Лист / перо", "ART", (
    enum("kind", "Вид", (("LEAF", "Лист"), ("SERRATED", "Зубчатый лист"), ("PETAL", "Отдельный лепесток"), ("FEATHER", "Перо")), "LEAF"),
    mm("length", "Длина", 20, 3, 120), mm("width", "Ширина", 9, 1, 80), mm("thick", "Толщина", 1.0, .3, 6), deg("bend", "Изгиб", 35, -180, 180),
    num("fold", "Складка", .3, -1.5, 1.5), cnt("veins", "Боковых жилок", 6, 0, 30), num("vein_h", "Высота жилок", .4, 0, 2), mm("stem", "Черенок", 4, 0, 60),
), "Лист с жилками", presets=(("Лист", {}), ("Зубчатый", {"kind": "SERRATED"}), ("Перо", {"kind": "FEATHER", "length": 32, "width": 8})))
def leaf_gen(p, q, sources):
    b = Build()
    L, W, t = p["length"], p["width"], p["thick"]
    if p["kind"] == "PETAL":
        return b.add("Лепесток", petal(L, W, t, q, 10, p["bend"], p["fold"], "ROUND", .3))
    if p["kind"] == "FEATHER":
        n = q.n(34, 14)
        s = np.linspace(0, 1, 40)
        th = np.radians(p["bend"]) * (s - .3) * .6
        ax = np.stack([np.cumsum(np.cos(th)), np.cumsum(np.sin(th)), 0 * s], 1) * L / 40
        b.add("Стержень", sweep(ax, circle2(t * .55, q.n(10, 6)), scale=np.linspace(1, .4, 40), cap="ROUND"))
        for i in range(n):
            u = .16 + .82 * i / n
            o = np.array([np.interp(u, s, ax[:, k]) for k in range(3)])
            a = np.interp(u, s, th)
            ln = W / 2 * math.sin(math.pi * (u - .1) ** .75) ** .6 * 1.25
            if ln < t:
                continue
            for sg in (1, -1):
                e = np.linspace(0, 1, 7)
                x, y = ln * e * .95, sg * ln * (e ** .8)
                c = o + np.stack([x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a), .10 * ln * e ** 2], 1)
                b.add("Бородка", sweep(c, np.array([[.42, -.5], [.42, .5], [-.42, .5], [-.42, -.5]]) * [t, L * .82 / n * .95], up=(0, 0, 1),
                                       scale=np.linspace(1, .5, 7)))
        return b
    b.add("Лист", leaf(L, W, t, q, p["bend"], p["fold"], p["veins"], p["vein_h"], 14 if p["kind"] == "SERRATED" else 0))
    if p["stem"]:
        a = math.radians(p["bend"]) * .5
        c = np.array([[L * .10, 0, L * .10 * math.sin(a)], [0, 0, 0], [-p["stem"] * .5, 0, -p["stem"] * .5 * math.sin(a) - p["stem"] * .06], [-p["stem"], 0, -p["stem"] * math.sin(a) - p["stem"] * .22]])
        b.add("Черенок", sweep(catmull(c, 6), circle2(t * .55, q.n(10, 6)), cap="ROUND"))
    return b


@generator("branch", "Ветвь / венок", "ART", (
    enum("layout", "Композиция", (("LINE", "Ветвь"), ("WREATH", "Венок"), ("RING", "Кольцо-ветвь")), "LINE", "Композиция"),
    mm("length", "Длина / диаметр", 40, 5, 300, "Композиция", "Длина ветви, диаметр венка или внутренний диаметр кольца"), num("wavy", "Извилистость", .6, 0, 3, "Композиция"),
    mm("stem", "Толщина стебля", 1.4, .4, 8, "Композиция"), cnt("leaves", "Листьев", 12, 0, 120, "Листья"), mm("leaf_l", "Длина листа", 7, 1.5, 50, "Листья"),
    mm("leaf_w", "Ширина листа", 3.2, .8, 30, "Листья"), mm("leaf_t", "Толщина листа", .9, .3, 4, "Листья"), deg("angle", "Угол листа", 48, 5, 110, "Листья"),
    cnt("berries", "Ягод", 5, 0, 80, "Ягоды"), mm("berry_d", "Диаметр ягод", 1.8, .5, 12, "Ягоды"), cnt("seed", "Вариант", 1, 1, 999, "Композиция"),
), "Стебель с листьями и ягодами", heavy=True, presets=(("Ветвь", {}), ("Лавровый венок", {"layout": "WREATH", "length": 30, "leaves": 34, "berries": 9, "wavy": .2, "stem": 1.2}),
                                                         ("Кольцо-ветвь", {"layout": "RING", "length": 17.5, "leaves": 9, "berries": 3, "stem": 1.8, "leaf_l": 6, "wavy": .5})))
def branch(p, q, sources):
    rng = np.random.default_rng(p["seed"])
    lay = p["layout"]
    closed = lay != "LINE"
    n = q.n(110, 50)
    ph = rng.uniform(0, TAU, 2)
    b = Build()
    if lay == "LINE":
        s = np.linspace(-.5, .5, n)
        c = np.stack([s * p["length"], p["wavy"] * p["length"] * .05 * np.sin(TAU * 1.3 * s + ph[0]), p["wavy"] * .5 * np.sin(TAU * 2 * s + ph[1])], 1)
        up = np.tile([0, 0, 1.], (n, 1))
        total = p["length"]
    else:
        a = np.linspace(0, TAU, n, endpoint=False)
        r = p["length"] / 2 + (p["stem"] / 2 if lay == "RING" else 0)
        if lay == "WREATH":
            rr = r * (1 + p["wavy"] * .03 * np.sin(5 * a + ph[0]))
            c, up = np.stack([rr * np.cos(a), rr * np.sin(a), .3 * p["wavy"] * np.sin(4 * a)], 1), np.tile([0, 0, 1.], (n, 1))
        else:
            c = np.stack([r * np.sin(a), p["wavy"] * .9 * np.sin(3 * a + ph[0]), r * np.cos(a)], 1)
            up = np.stack([np.sin(a), 0 * a, np.cos(a)], 1)
        total = TAU * r
    knots = 1 + .10 * np.sin(np.linspace(0, TAU * round(total / 4 + 1), n, endpoint=False))
    if not closed:
        knots = knots * np.interp(np.linspace(0, 1, n), [0, .6, 1], [1.1, .9, .45])
    b.add("Стебель", sweep(c, circle2(p["stem"] / 2, q.n(14, 7)), closed=closed, scale=knots, up=up, cap="ROUND"))
    t, nn, bb = frames(c, closed, up)
    lf = leaf(p["leaf_l"], p["leaf_w"], p["leaf_t"], q, 40, .25, 4, .35, detail=.6)
    k = p["leaves"]
    arc = (.44 if lay == "RING" else 1.0)

    def at(f):
        if lay == "RING":
            f = (f - .5) * arc % 1.0
        i = int(np.clip(f * (n if closed else n - 1), 0, n - 1)) % n
        return i
    for i in range(k):
        f = (i + .5) / k
        j = at(f)
        sg = 1 if i % 2 else -1
        a = math.radians(p["angle"] + rng.uniform(-9, 9)) * sg
        if i == k - 1 and not closed:
            a = 0.0
            j = n - 2
        d = t[j] * math.cos(a) + bb[j] * math.sin(a)
        tilt = rng.uniform(.05, .28)
        d = unit(d + nn[j] * tilt)
        z = unit(nn[j] - (nn[j] @ d) * d)
        M = basis(c[j] - d * p["stem"] * .15, z, d)
        sc = rng.uniform(.82, 1.1) * (1 if closed else np.interp(f, [0, .7, 1], [1.05, .95, .7]))
        b.add("Лист", lf.transformed(M @ np.diag([sc, sc, sc, 1])))
    for i in range(p["berries"]):
        j = at((i + 1) / (p["berries"] + 1))
        sg = 1 if i % 2 else -1
        o = c[j] + bb[j] * sg * (p["stem"] / 2 + p["berry_d"] * .75) + nn[j] * p["berry_d"] * .45
        b.add("Черешок", sweep(np.array([c[j], (c[j] + o) / 2 + nn[j] * .15, o]), circle2(max(.3, p["stem"] * .22), q.n(8, 5))))
        b.add("Ягода", sphere(o, p["berry_d"] / 2, q.n(20, 10)))
    if lay == "RING":
        from ..core import sizes
        b.info = {"Размеры": sizes.summary(p["length"])}
        inside = min(float(np.hypot(m.verts[:, 0], m.verts[:, 2]).min()) for _, m in b.solids)
        if inside < p["length"] / 2 - .05:
            b.warnings.append(f"Декор заходит внутрь кольца на {p['length'] / 2 - inside:.2f} мм: увеличьте стебель или уменьшите листья")
    return b


def superformula(a, m, n1, n2, n3):
    r = (np.abs(np.cos(m * a / 4)) ** n2 + np.abs(np.sin(m * a / 4)) ** n3) ** (-1 / n1)
    return np.minimum(r, 4)


@generator("organic_form", "Свободная форма", "ART", (
    enum("kind", "Форма", (("SUPER", "Биоморфное тело"), ("PEBBLE", "Галька"), ("DROP", "Капля"), ("SHELL", "Раковина"), ("RIBBON", "Скрученная лента"),
                           ("WAVE", "Волнистая поверхность")), "SUPER", "Форма"),
    mm("size", "Размер", 14, 2, 120, "Форма"), pct("height", "Высота", 70, 10, 300, "Форма", "Относительно размера"),
    cnt("lobes", "Долей", 5, 1, 16, "Форма", when=(("kind", ("SUPER",)),)), num("sharp", "Острота долей", .5, 0, 1, "Форма", when=(("kind", ("SUPER",)),)),
    num("rough", "Неровность", .35, 0, 1.2, "Форма", when=(("kind", ("PEBBLE", "WAVE")),)), cnt("seed", "Вариант", 1, 1, 999, "Форма", when=(("kind", ("PEBBLE", "WAVE")),)),
    num("twist", "Закручивание", 0, -2, 2, "Форма", "Оборотов по высоте", (("kind", ("SUPER", "DROP")),)),
    cnt("half_turns", "Полуоборотов ленты", 1, 0, 12, "Форма", "1 - лента Мёбиуса", (("kind", ("RIBBON",)),)),
    mm("band", "Ширина ленты", 5, .8, 60, "Форма", when=(("kind", ("RIBBON",)),)), mm("thick", "Толщина", 1.2, .3, 10, "Форма", when=(("kind", ("RIBBON", "WAVE")),)),
), "Биоморфные тела, галька, капля, раковина, лента Мёбиуса, волнистый лист",
    presets=(("Морская звезда", {"lobes": 5, "sharp": .7, "height": 45}), ("Галька", {"kind": "PEBBLE"}), ("Капля", {"kind": "DROP", "height": 160, "size": 8}), ("Раковина", {"kind": "SHELL"}),
             ("Лента Мёбиуса", {"kind": "RIBBON", "size": 20}), ("Волна", {"kind": "WAVE", "size": 24})))
def organic_form(p, q, sources):
    k, S, H = p["kind"], p["size"], p["height"] / 100
    nu, nv = q.n(120, 44, True), q.n(60, 22)
    a = np.linspace(0, TAU, nu, endpoint=False)
    b = Build()
    if k in ("SUPER", "PEBBLE", "DROP"):
        f = np.linspace(-math.pi / 2, math.pi / 2, nv + 1)
        f = f * (1 - 1e-2)
        if k == "SUPER":
            e = 1.2 + (1 - p["sharp"]) * 6
            r1 = superformula(a, p["lobes"], e * .6, e, e)
            r1 = r1 / r1.max()
            r = np.cos(f)[:, None] * (1 + (r1[None] - 1) * np.cos(f)[:, None] ** .5)
            z = np.sin(f)[:, None] * np.ones((1, nu)) * (.45 + .55 * r1[None])
        elif k == "PEBBLE":
            rng = np.random.default_rng(p["seed"])
            X = np.stack([np.cos(f)[:, None] * np.cos(a), np.cos(f)[:, None] * np.sin(a), np.sin(f)[:, None] * np.ones(nu)], -1)
            g = np.zeros(X.shape[:2])
            for _ in range(7):
                d = unit(rng.normal(size=3))
                g += rng.uniform(.4, 1) * np.sin((X @ d) * rng.uniform(1.5, 3.2) + rng.uniform(0, TAU))
            s = 1 + p["rough"] * .13 * g
            V = X * s[..., None] * [S / 2, S / 2 * .82, S / 2 * H]
            return b.add("Галька", loft(V))
        else:
            u = (f / math.pi + .5)
            t = math.pi * (1 - u)
            pr = np.sin(t) * np.sin(t / 2)
            r = (pr / pr.max())[:, None] * np.ones((1, nu)) + 2e-3
            z = np.cos(t)[:, None] * np.ones((1, nu))
            if p["twist"]:
                r = r * (1 + .10 * np.cos(4 * a)[None])
        tw = p["twist"] * TAU * (np.linspace(0, 1, nv + 1))[:, None]
        V = np.stack([r * np.cos(a + tw) * S / 2, r * np.sin(a + tw) * S / 2, z * S / 2 * H], -1)
        return b.add("Форма", loft(V))
    if k == "SHELL":
        n = q.n(220, 80)
        t = np.linspace(0, 1, n)
        g = .06 ** (1 - t)
        ang = t * TAU * 3.4
        c = np.stack([g * np.cos(ang), g * np.sin(ang), -g * 1.5 * H], 1) * S * .33
        rr = g * S * .19
        rib = 1 + .055 * np.sin(ang * 9)
        sec = circle2(1.0, q.n(28, 12))
        return b.add("Раковина", sweep(c, sec, scale=np.maximum(rr * rib, .12), up=(0, 0, 1), cap="FLAT"))
    if k == "RIBBON":
        W, t0 = p["band"], p["thick"]
        if W > S * .9:
            raise GeometryError("Лента шире кольца: уменьшите ширину ленты")
        sec = pg.fillet(np.array([[t0 / 2, -W / 2], [t0 / 2, W / 2], [-t0 / 2, W / 2], [-t0 / 2, -W / 2]]), min(t0, W) * .3, 3)
        n = q.n(180, 80)
        th = np.linspace(0, TAU, n, endpoint=False)
        h = p["half_turns"]
        N = np.stack([np.cos(th), np.sin(th), 0 * th], 1)
        Z = np.array([0, 0, 1.])
        w = th * h / 2
        A = N * np.cos(w)[:, None] + Z * np.sin(w)[:, None]
        B = -N * np.sin(w)[:, None] + Z * np.cos(w)[:, None]
        ring = N[:, None] * (S / 2) + sec[None, :, :1] * A[:, None] + sec[None, :, 1:] * B[:, None]
        m = loft(ring, closed=True)
        if h % 2:
            K = len(sec)
            last = (n - 1) * K
            fix = []
            for j in range(K):
                j1 = (j + 1) % K
                fix.append([last + j, last + j1, (j1 + K // 2) % K, (j + K // 2) % K])
            i, j = np.arange(n - 1)[:, None], np.arange(K)[None]
            body = np.stack([i * K + j, i * K + (j + 1) % K, (i + 1) * K + (j + 1) % K, (i + 1) * K + j], -1).reshape(-1, 4)
            f0 = np.vstack([body, np.array(fix)])
            m = MeshData(ring.reshape(-1, 3), [f0]).oriented()
        return b.add("Лента", m)
    rng = np.random.default_rng(p["seed"])
    n = q.n(70, 28)
    u, v = np.meshgrid(np.linspace(-1, 1, n), np.linspace(-1, 1, n), indexing="ij")
    x, y = u * np.sqrt(1 - v * v / 2), v * np.sqrt(1 - u * u / 2)
    z = 0
    for i in range(5):
        d = rng.normal(size=2)
        d /= np.linalg.norm(d)
        z = z + np.sin((x * d[0] + y * d[1]) * rng.uniform(2, 5) + rng.uniform(0, TAU)) / (i + 1)
    e = 1 + .06 * np.sin(7 * np.arctan2(y, x)) * np.hypot(x, y) ** 2
    return b.add("Поверхность", sheet(np.stack([x * e * S / 2, y * e * S / 2, z * p["rough"] * S * .14 * H], -1), p["thick"]))
