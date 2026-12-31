import math

import numpy as np

from ..core.geometry import MeshData, circle2, ring_map, sweep, torus
from ..core.math_utils import GeometryError, trans
from ..core.params import P, Build, deg, enum, flag, generator, mm, num, src


@generator("text", "Текст / гравировка", "ORNAMENT", (
    P("body", "Надпись", "STR", "Навсегда", desc="Текст, логотип символами или символы установленного шрифта", group="Текст"),
    P("font", "Шрифт", "FONT", None, desc="Пусто - встроенный шрифт Blender", group="Текст"),
    mm("size", "Кегль", 3, .3, 100, "Текст"), num("spacing", "Межбуквенный интервал", 1, .5, 3, "Текст"), mm("bold", "Утолщение букв", 0, -1, 2, "Текст"),
    enum("mode", "Вид", (("RAISED", "Выпуклая"), ("ENGRAVED", "Углублённая")), "RAISED", "Рельеф"),
    mm("depth", "Высота / глубина", .5, .02, 20, "Рельеф"), mm("sink", "Заглубление основания", .15, 0, 5, "Рельеф", "Чтобы буквы надёжно слились с основой"),
    enum("layout", "Укладка", (("FLAT", "На плоскости"), ("OUTER", "Снаружи кольца"), ("INNER", "Внутри кольца")), "FLAT", "Укладка"),
    mm("diameter", "Диаметр поверхности", 17.5, 5, 200, "Укладка", "Диаметр поверхности, на которую ложится текст", (("layout", ("OUTER", "INNER")),)),
    deg("angle", "Положение на кольце", 0, -180, 180, "Укладка", when=(("layout", ("OUTER", "INNER")),)),
    src("host", "Изделие", "OBJECT", "Укладка", "Из него вычитается углублённая надпись"),
    flag("bar", "Планка с ушками", False, "Именная подвеска", "Связывает буквы в одну деталь", (("mode", ("RAISED",)), ("layout", ("FLAT",)))),
    mm("bar_t", "Толщина планки", 1.1, .3, 8, "Именная подвеска", when=(("bar", (True,)),)),
), "Объёмный текст с выбором шрифта; для кольца буквы изгибаются по поверхности", presets=(
    ("Имя на планке", {"body": "Анна", "size": 9, "depth": 1.6, "sink": 0, "bar": True, "bold": .12}), ("Гравировка внутри кольца", {"mode": "ENGRAVED", "layout": "INNER", "size": 1.8, "depth": .25}),
    ("Выпуклая на кольце", {"layout": "OUTER", "size": 2.6, "depth": .35, "diameter": 20.9})))
def text(p, q, sources):
    m = sources.get("text")
    if m is None or not len(m[0]):
        raise GeometryError("Введите текст надписи")
    v = np.asarray(m[0], float).copy()
    f = np.asarray(m[1], int)
    eng, d, lay = p["mode"] == "ENGRAVED", p["depth"], p["layout"]
    lo, hi = (-d, max(.05, d * .3)) if eng else (-p["sink"], d)
    v[:, 2] = lo + (hi - lo) * v[:, 2]
    w = float(np.ptp(v[:, 0]))
    b = Build(info={"Длина надписи, мм": round(w, 2)})
    if lay != "FLAT":
        R = p["diameter"] / 2
        if w > 2 * math.pi * R * .98:
            raise GeometryError(f"Надпись {w:.1f} мм длиннее окружности {2 * math.pi * R:.1f} мм: уменьшите кегль")
        s = v[:, 0] + math.radians(p["angle"]) * R
        if lay == "OUTER":
            v = ring_map(np.column_stack([s, v[:, 1], v[:, 2]]), R)
        else:
            v = ring_map(np.column_stack([-s, v[:, 1], -v[:, 2]]), R)
    mesh = MeshData(v, f)
    if mesh.volume() < 0:
        mesh = mesh.flipped()
    if eng:
        b.cutters.append(mesh)
        if d > .5:
            b.warnings.append("Гравировка глубже 0.5 мм: проверьте остаточную толщину металла")
        return b
    b.add("Текст", mesh)
    if p["bar"] and lay == "FLAT":
        x0, x1 = v[:, 0].min(), v[:, 0].max()
        t = p["bar_t"]
        y = t * .35
        z = (lo + hi) / 2
        path = np.array([[x0 - t * .2, y, z], [(x0 + x1) / 2, y, z], [x1 + t * .2, y, z]])
        b.add("Планка", sweep(path, circle2(t / 2, q.n(14, 8), (hi - lo) * .42)[:, ::-1] * [1, 1], up=(0, 0, 1)))
        r = .9 + t * .4
        for sx, x in ((-1, x0), (1, x1)):
            b.add("Ушко", torus(r, t * .4, q.n(26, 12), q.n(12, 6)).transformed(trans(x + sx * (r + t * .05), y, z)))
    return b
