import math

import numpy as np

from . import polygon as pg
from .math_utils import GeometryError

PROFILES = (
    ("RECT", "Прямоугольный"), ("SQUARE", "Квадратный", "Ширина равна толщине"),
    ("HALF_ROUND", "Полукруглый"), ("ROUND", "Круглый", "Диаметр равен толщине"), ("OVAL", "Овальный"),
    ("D", "D-образный"), ("COMFORT", "Комфортный", "Выпуклая внутренняя поверхность"),
    ("TRAPEZE", "Трапециевидный"), ("POLY", "Многогранный"), ("DROP", "Каплевидный"),
    ("ASYM", "Асимметричный"), ("KNIFE", "Клиновидный"), ("CUSTOM", "Пользовательский"),
)


def _dome(hw, y0, y1, n, power=1.0):
    a = np.linspace(0, math.pi, n)
    return np.stack([hw * np.cos(a), y0 + (y1 - y0) * np.sin(a) ** power], 1)


def section(kind, w, t, fillet=0.15, seg=3, sides=5, asym=0.4, custom=None, dome_n=17):
    if w <= 0 or t <= 0:
        raise GeometryError("Ширина и толщина должны быть больше нуля")
    if kind == "SQUARE":
        w = t
    if kind == "ROUND":
        w = t
    hw = w / 2
    f = min(fillet, 0.45 * min(w, t))
    if kind in ("RECT", "SQUARE"):
        p = pg.fillet([[-hw, 0], [hw, 0], [hw, t], [-hw, t]], f, seg)
    elif kind in ("ROUND", "OVAL"):
        a = np.linspace(-math.pi / 2, 1.5 * math.pi, dome_n * 2 - 2, endpoint=False)
        p = np.stack([hw * np.cos(a), t / 2 + t / 2 * np.sin(a)], 1)
    elif kind == "HALF_ROUND":
        e = min(0.08 * t, 0.15)
        p = np.vstack([[[-hw, 0], [hw, 0]], _dome(hw, e, t, dome_n)])
    elif kind == "D":
        p = np.vstack([[[-hw, 0], [hw, 0]], _dome(hw, 0.42 * t, t, dome_n, 0.8)])
    elif kind == "COMFORT":
        c = min(0.28 * t, 0.12 * w)
        x = np.linspace(-hw, hw, dome_n)
        inner = np.stack([x, c * (x / hw) ** 2], 1)
        p = np.vstack([inner, _dome(hw, 0.62 * t, t, dome_n, 0.8)])
    elif kind == "TRAPEZE":
        p = pg.fillet([[-hw, 0], [hw, 0], [hw * 0.55, t], [-hw * 0.55, t]], f, seg)
    elif kind == "KNIFE":
        p = pg.fillet([[-hw, 0], [hw, 0], [hw, 0.35 * t], [0, t], [-hw, 0.35 * t]], f, seg)
    elif kind == "POLY":
        k = max(3, int(sides))
        a = np.linspace(0, math.pi, k + 1)
        x, y = np.cos(a), np.sin(a)
        p = np.vstack([[[-hw, 0], [hw, 0]], np.stack([hw * x, 0.3 * t + 0.7 * t * y / y.max()], 1)])
    elif kind == "DROP":
        a = np.linspace(0, 2 * math.pi, dome_n * 2 - 2, endpoint=False) - math.pi / 2
        y = (1 + np.sin(a)) / 2
        p = np.stack([hw * np.cos(a) * (1 - 0.62 * y ** 1.6) * 1.06, t * y], 1)
        p[:, 0] *= hw / np.abs(p[:, 0]).max()
    elif kind == "ASYM":
        k = float(np.clip(asym, 0.1, 0.9))
        p = pg.fillet([[-hw, 0], [hw, 0], [hw, t * (1 - k)], [hw * 0.25, t * (1 - 0.35 * k)], [-hw, t]], f, seg)
    elif kind == "CUSTOM":
        if custom is None or len(custom) < 3:
            raise GeometryError("Для пользовательского профиля выберите замкнутую кривую-профиль")
        q = pg.ccw(np.asarray(custom, float)[:, :2])
        lo, hi = q.min(0), q.max(0)
        if (hi - lo).min() < 1e-6:
            raise GeometryError("Кривая-профиль не имеет площади")
        p = (q - [(lo[0] + hi[0]) / 2, lo[1]]) / (hi - lo) * [w, t]
    else:
        raise GeometryError(f"Неизвестный профиль: {kind}")
    lo, hi = p.min(0), p.max(0)
    return (p - [(lo[0] + hi[0]) / 2, lo[1]]) / (hi - lo) * [w, t]


def subdivide(poly, counts):
    out = []
    for a, b, n in zip(poly, np.roll(poly, -1, 0), counts):
        out.append(a + (b - a) * np.linspace(0, 1, int(n), endpoint=False)[:, None])
    return np.vstack(out)


def edge_counts(poly, step):
    ln = np.linalg.norm(np.roll(poly, -1, 0) - poly, axis=1)
    return np.maximum(1, np.ceil(ln / step - 1e-6)).astype(int)


def outer_height(sec, y):
    a, b = sec, np.roll(sec, -1, 0)
    best = None
    for p, q in zip(a, b):
        lo, hi = min(p[0], q[0]), max(p[0], q[0])
        if lo - 1e-9 <= y <= hi + 1e-9:
            h = max(p[1], q[1]) if hi - lo < 1e-9 else p[1] + (y - p[0]) / (q[0] - p[0]) * (q[1] - p[1])
            best = h if best is None else max(best, h)
    if best is None:
        raise GeometryError("Камни не помещаются по ширине: увеличьте ширину шинки или уменьшите камень")
    return float(best)
