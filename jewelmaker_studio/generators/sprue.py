import numpy as np

from ..core.geometry import lathe, sphere
from ..core.math_utils import GeometryError
from ..core.params import Build, flag, generator, mm, pct


@generator("sprue", "Литник", "PRODUCTION", (
    mm("d", "Диаметр", 2.5, .6, 12, "Литник", "Обычно не тоньше самого толстого места рядом с литником"),
    mm("length", "Длина", 12, 2, 60, "Литник"),
    pct("neck", "Диаметр у изделия", 100, 50, 160, "Литник", "Меньше 100 % - легче срезать, но хуже питает отливку"),
    mm("into", "Заход в изделие", .4, 0, 4, "Литник"),
    mm("cone_d", "Диаметр основания конуса", 7, 1, 40, "Основание"),
    mm("cone_h", "Высота конуса", 4, .5, 30, "Основание"),
    flag("ball", "Питающий шар", False, "Питатель", "Шар рядом с изделием остывает последним и питает отливку"),
    mm("ball_d", "Диаметр шара", 5, 1, 20, "Питатель", when=(("ball", (True,)),)),
), "Литник с конусом. Направление - ось Z детали", presets=(("Обычный", {}), ("С питающим шаром", {"ball": True, "length": 16})))
def sprue(p, q, sources):
    r, n = p["d"] / 2, q.n(32, 16)
    if p["cone_d"] < p["d"]:
        raise GeometryError("Основание конуса должно быть не уже литника")
    rn = r * p["neck"] / 100
    z = p["length"]
    pr = np.array([[rn, -p["into"]], [rn, .3], [r, min(2.0, z * .3)], [r, z], [p["cone_d"] / 2, z + p["cone_h"]]])
    b = Build().add("Литник", lathe(pr, n))
    if p["ball"]:
        if p["ball_d"] <= p["d"]:
            raise GeometryError("Питающий шар должен быть толще литника")
        b.add("Питатель", sphere((0, 0, min(z - .1, p["ball_d"] / 2 + 1.2)), p["ball_d"] / 2, n))
    b.info = {"Сечение, мм²": round(3.14159 * r * r, 2), "Общая длина, мм": round(z + p["cone_h"], 1)}
    if p["neck"] < 80:
        b.warnings.append("Шейка тоньше литника: металл в ней застынет раньше отливки, возможны раковины")
    return b
