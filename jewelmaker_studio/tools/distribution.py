import math

import numpy as np

from ..core.analysis import tri_normals
from ..core.math_utils import TAU, GeometryError, basis, frames, path_length, rot, sample_at, trans, unit
from ..core.params import Build, cnt, deg, enum, flag, generator, mm, num, pct, src
from ..core.track import lay

LAYOUTS = (("CIRCLE", "По окружности"), ("RING", "По шинке кольца"), ("CURVE", "По кривой"), ("SURFACE", "Россыпью по поверхности"), ("GRID", "Сетка"),
           ("RADIAL", "Радиально, кругами"), ("SPIRAL", "Спираль"), ("SYMMETRY", "Симметрия"), ("RANDOM", "Случайно с ограничениями"),
           ("WRAP", "По изделию (кольцо, браслет)"))
ORDER = ("WRAP", "CIRCLE", "RADIAL", "SPIRAL", "GRID", "SYMMETRY", "RANDOM", "SURFACE", "CURVE")
MANY = ("CIRCLE", "RING", "CURVE", "WRAP")
FLAT = ("CIRCLE", "RADIAL", "SPIRAL", "GRID", "SYMMETRY", "RANDOM")


def _angles(p, r, size):
    a0, a1 = math.radians(p["a0"]), math.radians(p["a1"])
    span = a1 - a0
    full = abs(span) >= TAU - 1e-4
    if p["mode"] == "TOTAL":
        need = 2 * math.asin(min(1.0, (size + p["gap"]) / 2 / r))
        n = p["count"]
        if n * need > TAU + 1e-6:
            raise GeometryError(f"На окружности радиуса {r:.1f} мм помещается только {int(TAU / need + 1e-6)}: увеличьте радиус или уменьшите зазор")
        return (a0 + a1) / 2 + (np.arange(n) - (n - 1) / 2) * need
    if p["mode"] == "GAP":
        need = 2 * math.asin(min(1.0, (size + p["gap"]) / 2 / r))
        n = max(1, int(abs(span) / need + 1e-6) + (0 if full else 1))
        if full:
            return a0 + np.arange(n) * TAU / n
        return (a0 + a1) / 2 + (np.arange(n) - (n - 1) / 2) * need * (1 if span >= 0 else -1)
    n = p["count"]
    return a0 + np.arange(n) * (span / n if full else span / max(1, n - 1)) if n > 1 else np.array([(a0 + a1) / 2])


def sample_surface(v, t, n, rng, cone=None):
    nr, ar = tri_normals(v, t)
    w = ar.copy()
    if cone is not None:
        w[nr[:, 2] < math.cos(cone)] = 0
    if w.sum() <= 0:
        raise GeometryError("На поверхности нет граней с подходящим направлением")
    f = rng.choice(len(t), n, p=w / w.sum())
    a, b = rng.random(n), rng.random(n)
    m = a + b > 1
    a[m], b[m] = 1 - a[m], 1 - b[m]
    q = v[t[f]]
    return q[:, 0] + (q[:, 1] - q[:, 0]) * a[:, None] + (q[:, 2] - q[:, 0]) * b[:, None], nr[f]


@generator("distribution", "Распределение объектов", "DISTRIBUTION", (
    src("item", "Объект", "OBJECT", "Что распределять"), src("collection", "или коллекция", "COLLECTION", "Что распределять", "Объекты коллекции чередуются"),
    enum("layout", "Раскладка", LAYOUTS, "CIRCLE", "Раскладка"),
    src("curve", "Кривая", "CURVE", "Раскладка", when=(("layout", ("CURVE",)),)),
    src("surface", "Кольцо, браслет или поверхность", "OBJECT", "Раскладка", "По этому изделию идёт дорожка. Плоские раскладки опускаются на него сверху", (("layout", ("SURFACE", "RING", "WRAP") + FLAT),)),
    enum("mode", "Количество", (("COUNT", "Число, равномерно по дуге"), ("GAP", "Заполнить с заданным зазором"), ("TOTAL", "Точное число с заданным зазором")), "GAP", "Раскладка", when=(("layout", MANY),)),
    cnt("count", "Штук", 12, 1, 5000, "Раскладка",
        when=lambda g: g("mode") != "GAP" if g("layout") in MANY else g("layout") in ("SURFACE", "SPIRAL", "RANDOM") or g("layout") == "SYMMETRY" and g("sym") == "ROT"),
    mm("gap", "Зазор", .15, -5, 50, "Раскладка", "Между габаритами соседних объектов"),
    mm("radius", "Радиус окружности", 10, .1, 500, "Раскладка", "От центра раскладки до центров камней. У раскладки кругами - радиус внешнего круга",
       lambda g: g("layout") in ("CIRCLE", "RADIAL", "SPIRAL", "RANDOM") or g("layout") == "RING" and g("surface") is None),
    mm("r_in", "Внутренний радиус", 0, 0, 500, "Раскладка", "Радиус самого малого круга. 0 - круги заполняют всё до центра", (("layout", ("RADIAL",)),)),
    flag("center", "Камень в центре", True, "Раскладка", when=(("layout", ("RADIAL",)),)),
    deg("mid", "Середина ряда камней", 0, -360, 360, "Раскладка", "0 - верх изделия, 90 - бок", (("layout", ("WRAP",)), ("mode", ("TOTAL",)))),
    deg("a0", "Начальный угол", -90, -360, 360, "Раскладка", "У кольца и браслета 0 - верх", when=lambda g: g("layout") in ("CIRCLE", "RING") or g("layout") == "WRAP" and g("mode") != "TOTAL"),
    deg("a1", "Конечный угол", 90, -360, 720, "Раскладка", "Весь круг: разница углов 360", when=lambda g: g("layout") in ("CIRCLE", "RING") or g("layout") == "WRAP" and g("mode") != "TOTAL"),
    pct("s0", "Начало на кривой", 0, 0, 100, "Раскладка", when=(("layout", ("CURVE",)),)), pct("s1", "Конец на кривой", 100, 0, 100, "Раскладка", when=(("layout", ("CURVE",)),)),
    cnt("rows", "Рядов / кругов", 1, 1, 60, "Раскладка", when=(("layout", ("CIRCLE", "RING", "CURVE", "GRID", "RADIAL", "WRAP")),)), cnt("cols", "Столбцов", 5, 1, 200, "Раскладка", when=(("layout", ("GRID",)),)),
    flag("stagger", "Шахматный порядок", False, "Раскладка", when=(("layout", ("RING", "CURVE", "GRID", "WRAP")),)),
    mm("side", "Сдвиг поперёк", 0, -30, 30, "Раскладка", "От середины изделия к краю", (("layout", ("WRAP",)),)),
    flag("follow", "Завивать вместе с витком", True, "Раскладка", "На витом браслете дорожка идёт по его грани", (("layout", ("WRAP",)),)),
    num("wind", "Свои витки вокруг изделия", 0, -80, 80, "Раскладка", "Обвить дорожкой любое кольцо или браслет: число оборотов на полный круг. 0 - прямая дорожка", (("layout", ("WRAP",)),)),
    cnt("strands", "Дорожек на витке", 1, 1, 8, "Раскладка", when=(("layout", ("WRAP",)),)),
    deg("phase", "Поворот вокруг сечения", 0, -180, 180, "Раскладка", "Для завитых дорожек", (("layout", ("WRAP",)),)),
    deg("sector", "Заход на бока", 80, 5, 180, "Раскладка", "Места, повёрнутые внутрь сильнее этого угла, не создаются. 180 - обвить полностью", (("layout", ("WRAP",)),)),
    num("turns", "Витков", 3, .25, 40, "Раскладка", when=(("layout", ("SPIRAL",)),)), mm("rise", "Подъём", 0, -200, 200, "Раскладка", when=(("layout", ("SPIRAL",)),)),
    enum("sym", "Тип симметрии", (("ROT", "Поворотная"), ("MIRROR_X", "Зеркало X"), ("MIRROR_Y", "Зеркало Y"), ("MIRROR_XY", "Зеркала X и Y")), "ROT", "Раскладка", when=(("layout", ("SYMMETRY",)),)),
    mm("dist", "Отступ от центра", 6, 0, 300, "Раскладка", when=(("layout", ("SYMMETRY",)),)),
    pct("density", "Плотность", 60, 1, 100, "Раскладка", "Доля попыток размещения", (("layout", ("SURFACE", "RANDOM")),)),
    enum("orient", "Ориентация", (("NORMAL", "По нормали"), ("ALONG", "Вдоль линии"), ("FIXED", "Без поворота")), "NORMAL", "Объекты"),
    deg("spin", "Поворот вокруг своей оси", 0, -180, 180, "Объекты"), deg("spin_rand", "Случайный поворот", 0, 0, 180, "Объекты"), deg("tilt", "Наклон", 0, -90, 90, "Объекты"),
    mm("lift", "Смещение по нормали", 0, -20, 20, "Объекты"), pct("scale0", "Масштаб в начале", 100, 5, 500, "Объекты"), pct("scale1", "Масштаб в конце", 100, 5, 500, "Объекты"),
    pct("scale_rand", "Разброс масштаба", 0, 0, 90, "Объекты"), flag("avoid", "Убирать столкновения", False, "Объекты", "Объекты ближе заданного зазора не создаются"),
    cnt("seed", "Вариант", 1, 1, 9999, "Объекты"),
), "Окружность, кривая, поверхность, сетка, спираль, симметрия, случайное поле",
    presets=(("По верху изделия", {"layout": "WRAP", "a0": -75, "a1": 75}), ("По всему кругу изделия", {"layout": "WRAP", "a0": -180, "a1": 180}), ("По верху кольца", {"layout": "RING", "radius": 10.6}), ("Полный круг", {"a0": 0, "a1": 360}), ("Розетка кругами", {"layout": "RADIAL", "rows": 4, "radius": 8}),
             ("Подсолнух", {"layout": "SPIRAL", "count": 60, "turns": 8}), ("Сетка 5 x 5", {"layout": "GRID", "rows": 5, "cols": 5, "stagger": True})))
def distribution(p, q, sources):
    size = float(sources.get("item_size", 1.5))
    if p["layout"] == "RING" and sources.get("ring_radius"):
        p = {**p, "radius": float(sources["ring_radius"])}
    rng = np.random.default_rng(p["seed"])
    k = p["layout"]
    pitch = size + p["gap"]
    if pitch <= 0:
        raise GeometryError("Отрицательный зазор больше самого объекта")
    if k == "WRAP":
        return _wrap(p, sources, size, rng)
    P, N, T, S = [], [], [], []
    tight = ""

    def add(o, n, t, s=0.5):
        P.append(o)
        N.append(n)
        T.append(t)
        S.append(s)
    if k == "CIRCLE":
        for r in range(p["rows"]):
            rr = p["radius"] + r * pitch
            an = _angles(p, rr, size)
            for i, a in enumerate(an):
                add((rr * math.cos(a), rr * math.sin(a), 0), (0, 0, 1), (-math.sin(a), math.cos(a), 0), i / max(1, len(an) - 1))
    elif k == "RING":
        rows = p["rows"]
        dy = pitch * (math.sqrt(3) / 2 if p["stagger"] and rows > 1 else 1)
        an0 = _angles(p, p["radius"], size)
        st = an0[1] - an0[0] if len(an0) > 1 else 0
        for r in range(rows):
            odd = p["stagger"] and r % 2
            an = an0 + st / 2 if odd else an0
            if odd and abs(p["a1"] - p["a0"]) < 359.9:
                an = an[:-1]
            for i, a in enumerate(an):
                add((p["radius"] * math.sin(a), (r - (rows - 1) / 2) * dy, p["radius"] * math.cos(a)), (math.sin(a), 0, math.cos(a)), (math.cos(a), 0, -math.sin(a)), i / max(1, len(an) - 1))
    elif k == "CURVE":
        sp = sources.get("curve")
        if not sp:
            raise GeometryError("Выберите кривую")
        for c, closed, *_ in sp:
            c = np.asarray(c, float)
            ln = path_length(c, closed)
            t, nn, bb = frames(c, closed, (0, 0, 1) if np.ptp(c[:, 2]) < .2 * max(np.ptp(c[:, 0]), np.ptp(c[:, 1]), 1e-9) else None)
            a, z = p["s0"] / 100 * ln, p["s1"] / 100 * ln
            whole = closed and p["s0"] <= 0 and p["s1"] >= 100
            if z <= a:
                raise GeometryError("Конец на кривой должен быть дальше начала")
            n = max(1, int((z - a) / pitch + 1e-6) + (0 if whole else 1)) if p["mode"] == "GAP" else p["count"]
            if whole:
                s = a + np.arange(n) * (z - a) / n
            elif p["mode"] != "COUNT":
                s = (a + z) / 2 + (np.arange(n) - (n - 1) / 2) * pitch
            else:
                s = np.linspace(a, z, n) if n > 1 else np.array([(a + z) / 2])
            rows = p["rows"]
            for r in range(rows):
                ss = s + (pitch / 2 if p["stagger"] and r % 2 else 0)
                ss = ss if whole else ss[ss <= z + 1e-6]
                o = sample_at(c, ss, closed)
                tt, nz, bz = (unit(sample_at(x, ss, closed)) for x in (np.column_stack([t]), np.column_stack([nn]), np.column_stack([bb])))
                g = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(np.vstack([c, c[:1]]) if closed else c, axis=0), axis=1))])
                f = [np.stack([np.interp(np.mod(ss, ln) if closed else ss, g, (np.vstack([x, x[:1]]) if closed else x)[:, j]) for j in range(3)], 1) for x in (t, nn, bb)]
                for i in range(len(ss)):
                    add(o[i] + unit(f[2][i]) * (r - (rows - 1) / 2) * pitch, unit(f[1][i]), unit(f[0][i]), i / max(1, len(ss) - 1))
    elif k == "GRID":
        dy = pitch * (math.sqrt(3) / 2 if p["stagger"] else 1)
        for r in range(p["rows"]):
            for c in range(p["cols"]):
                add(((c - (p["cols"] - 1) / 2 + (.25 if r % 2 else -.25) * p["stagger"]) * pitch, (r - (p["rows"] - 1) / 2) * dy, 0), (0, 0, 1), (1, 0, 0), (r * p["cols"] + c) / max(1, p["rows"] * p["cols"] - 1))
    elif k == "RADIAL":
        R, r0 = p["radius"], p["r_in"]
        if r0 >= R:
            raise GeometryError("Внутренний радиус должен быть меньше внешнего")
        if R < pitch:
            raise GeometryError(f"Радиус меньше шага камней: нужно от {pitch:.2f} мм")
        rows = max(1, min(p["rows"], int((R - r0) / pitch + 1e-6) + (1 if r0 > 0 else 0)))
        rings = np.linspace(r0, R, rows) if r0 > 0 and rows > 1 else R * np.arange(1, rows + 1) / rows
        if p["center"] and rings[0] >= pitch - 1e-9:
            add((0, 0, 0), (0, 0, 1), (1, 0, 0), 0)
        if rows < p["rows"]:
            tight = f"На радиусе {R:.1f} мм помещается кругов: {rows}. Увеличьте радиус или уменьшите камень"
        for r, rr in enumerate(rings, 1):
            n = int(TAU / (2 * math.asin(min(1, pitch / 2 / rr))) + 1e-6)
            for i in range(n):
                a = TAU * i / n + (math.pi / n if r % 2 else 0)
                add((rr * math.cos(a), rr * math.sin(a), 0), (0, 0, 1), (-math.sin(a), math.cos(a), 0), r / rows)
    elif k == "SPIRAL":
        n = p["count"]
        u = np.sqrt((np.arange(n) + .5) / n) if p["turns"] >= 6 else np.linspace(.08, 1, n)
        a = np.arange(n) * 2.399963 if p["turns"] >= 6 else u * TAU * p["turns"]
        for i in range(n):
            r = p["radius"] * u[i]
            add((r * math.cos(a[i]), r * math.sin(a[i]), p["rise"] * u[i]), (0, 0, 1), (-math.sin(a[i]), math.cos(a[i]), 0), u[i])
    elif k == "SYMMETRY":
        n = p["count"] if p["sym"] == "ROT" else 1
        d = p["dist"]
        if p["sym"] == "ROT":
            for i in range(n):
                a = TAU * i / n
                add((d * math.cos(a), d * math.sin(a), 0), (0, 0, 1), (math.cos(a), math.sin(a), 0), i / max(1, n - 1))
        else:
            base = trans(d, d if p["sym"] == "MIRROR_XY" else 0, 0) if p["sym"] != "MIRROR_Y" else trans(0, d, 0)
            ref = {"MIRROR_X": [(1, 1), (-1, 1)], "MIRROR_Y": [(1, 1), (1, -1)], "MIRROR_XY": [(1, 1), (-1, 1), (1, -1), (-1, -1)]}[p["sym"]]
            b = Build()
            sp = rot((0, 0, 1), math.radians(p["spin"]))
            b.instances = [np.diag([x, y, 1., 1.]) @ base @ sp for x, y in ref]
            if sources.get("drape") is not None:
                z, _n, ok = sources["drape"].drop(np.array([m[:3, 3] for m in b.instances]))
                b.instances = [trans(0, 0, q[2]) @ m for q, m, good in zip(z, b.instances, ok) if good]
            b.info = {"Объектов": len(ref)}
            return b
    else:
        n = p["count"]
        tries = max(n, int(n * (1 + p["density"] / 100 * 30)))
        if k == "SURFACE":
            s = sources.get("surface")
            if s is None:
                raise GeometryError("Выберите поверхность")
            pts, nrm = sample_surface(np.asarray(s[0], float), np.asarray(s[1], int), tries, rng)
        else:
            r, a = p["radius"] * np.sqrt(rng.random(tries)), rng.random(tries) * TAU
            pts, nrm = np.stack([r * np.cos(a), r * np.sin(a), 0 * a], 1), np.tile([0, 0, 1.], (tries, 1))
        keep = np.zeros((0, 3))
        for o, nn in zip(pts, nrm):
            if len(keep) >= n:
                break
            if len(keep) == 0 or np.min(np.linalg.norm(keep - o, axis=1)) >= pitch:
                keep = np.vstack([keep, o])
                add(o, nn, _side(nn), rng.random())
    b = Build(warnings=[tight] if tight else [])
    P, N, T, S = np.array(P, float).reshape(-1, 3), np.array(N, float).reshape(-1, 3), np.array(T, float).reshape(-1, 3), np.array(S, float)
    if sources.get("drape") is not None and k in FLAT and len(P):
        Q, M, ok = sources["drape"].drop(P)
        if not ok.any():
            raise GeometryError("Раскладка не попадает на поверхность: уменьшите радиус или сдвиньте раскладку")
        if not ok.all():
            b.warnings.append(f"Мимо поверхности попало мест: {int((~ok).sum())}. Они не созданы: уменьшите радиус")
        P, N, T, S = Q[ok] + np.outer(P[ok, 2], [0, 0, 1]), M[ok], T[ok], S[ok]
    sc = (p["scale0"] + (p["scale1"] - p["scale0"]) * S) / 100 * (1 + p["scale_rand"] / 100 * rng.uniform(-1, 1, len(P)))
    hit = collisions(P, sc * size, p["gap"])
    if p["avoid"] and len(hit):
        drop = set()
        for i, j in hit:
            if i not in drop and j not in drop:
                drop.add(int(max(i, j)))
        m = np.array([i not in drop for i in range(len(P))])
        P, N, T, sc = P[m], N[m], T[m], sc[m]
        b.info["Убрано из-за столкновений"] = len(drop)
        hit = collisions(P, sc * size, p["gap"])
    for i in range(len(P)):
        M = basis(P[i] + unit(N[i]) * p["lift"], N[i], T[i]) if p["orient"] == "NORMAL" else (
            basis(P[i] + unit(N[i]) * p["lift"], T[i], N[i]) if p["orient"] == "ALONG" else trans(P[i] + unit(N[i]) * p["lift"]))
        w = math.radians(p["spin"] + (rng.uniform(-1, 1) * p["spin_rand"] if p["spin_rand"] else 0))
        M = M @ rot((0, 0, 1), w) @ rot((1, 0, 0), math.radians(p["tilt"]))
        b.instances.append(M @ np.diag([sc[i], sc[i], sc[i], 1]))
    b.info = {"Объектов": len(b.instances), "Размер объекта, мм": round(size, 3), **b.info}
    if len(P) > 1:
        D = np.linalg.norm(P[:, None] - P[None], axis=2) + np.eye(len(P)) * 1e9 if len(P) < 1500 else None
        if D is not None:
            R = (sc[:, None] + sc[None]) * size / 2
            b.info["Наименьший зазор, мм"] = round(float((D - R).min()), 3)
    if len(hit):
        b.warnings.append(f"Ближе заданного зазора стоят {len(hit)} пар объектов")
    if k in ("SURFACE", "RANDOM") and len(P) < p["count"]:
        b.warnings.append(f"Поместилось {len(P)} из {p['count']}: уменьшите зазор или размер объекта")
    return b


def _wrap(p, sources, size, rng):
    tr = sources.get("track")
    if tr is None:
        raise GeometryError("Выберите кольцо, браслет или другую деталь, по которой пойдёт дорожка")
    w, l = sources.get("item_dims", (size, size))
    if 45 < abs(p["spin"]) % 180 < 135:
        w, l = l, w
    spiral = p["wind"] != 0 or p["follow"] and tr.turns != 0
    total = p["count"] if p["mode"] == "TOTAL" else 0
    c = math.radians(p["mid"])
    a0, a1 = (c - math.pi, c + math.pi) if total else (math.radians(p["a0"]), math.radians(p["a1"]))
    spots, notes = lay(tr, a0, a1, w, p["gap"], p["rows"], l, p["stagger"], p["count"] if p["mode"] == "COUNT" else 0,
                       p["side"], spiral, p["wind"], math.radians(p["phase"]), p["strands"] if spiral else 1, math.radians(p["sector"]), total)
    b = Build(warnings=list(notes))
    P = np.array([m[:3, 3] for m, _s, _k in spots])
    S = np.array([s for _m, s, _k in spots])
    sc = (p["scale0"] + (p["scale1"] - p["scale0"]) * S) / 100 * (1 + p["scale_rand"] / 100 * rng.uniform(-1, 1, len(P)))
    keep = np.ones(len(P), bool)
    if p["avoid"]:
        for i, j in collisions(P, sc * min(w, l), p["gap"]):
            if keep[i] and keep[j]:
                keep[j] = False
        b.info["Убрано из-за столкновений"] = int((~keep).sum())
    for i in np.nonzero(keep)[0]:
        m = spots[i][0] @ trans(0, 0, p["lift"])
        if p["orient"] == "ALONG":
            m = basis(m[:3, 3], m[:3, 0], m[:3, 2])
        elif p["orient"] == "FIXED":
            m = trans(m[:3, 3])
        a = math.radians(p["spin"] + (rng.uniform(-1, 1) * p["spin_rand"] if p["spin_rand"] else 0))
        b.instances.append(m @ rot((0, 0, 1), a) @ rot((1, 0, 0), math.radians(p["tilt"])) @ np.diag([sc[i], sc[i], sc[i], 1]))
    b.info = {"Объектов": len(b.instances), "Размер объекта, мм": f"{w:.2f} x {l:.2f}", **b.info}
    if len(P) > 1:
        near = len(collisions(P[keep], sc[keep] * min(w, l), 0))
        if near:
            b.warnings.append(f"Пересекаются соседние объекты: {near}. Увеличьте зазор или уменьшите число рядов и дорожек")
    return b


def _side(n):
    a = np.array([0, 0, 1.]) if abs(n[2]) < .9 else np.array([1., 0, 0])
    return unit(np.cross(a, n))


def collisions(P, d, gap):
    if len(P) < 2:
        return np.zeros((0, 2), int)
    out = []
    for i in range(0, len(P), 512):
        D = np.linalg.norm(P[i:i + 512, None] - P[None], axis=2)
        lim = (d[i:i + 512, None] + d[None]) / 2 + gap - 1e-4 - .002 * d.max()
        a, b = np.nonzero(D < lim)
        a = a + i
        m = a < b
        out.append(np.stack([a[m], b[m]], 1))
    return np.vstack(out)
