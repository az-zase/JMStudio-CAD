import math

MODES = (("TOP", "Сверху (Z+)", "Обработка с одной стороны"), ("TWO", "Двусторонняя (Z+ и Z-)", "С переворотом заготовки"),
         ("SIX", "Шесть сторон", "По всем осям"), ("ROT_X", "Поворотная ось X", "Четвёртая ось вдоль X"),
         ("ROT_Y", "Поворотная ось Y", "Четвёртая ось вдоль Y: обычно для колец"), ("ROT_Z", "Поворотная ось Z", "Четвёртая ось вдоль Z"))


def directions(mode, steps=8):
    if mode == "TOP":
        return [(0, 0, 1)]
    if mode == "TWO":
        return [(0, 0, 1), (0, 0, -1)]
    if mode == "SIX":
        return [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]
    out = []
    for i in range(steps):
        a = 2 * math.pi * i / steps
        c, s = math.cos(a), math.sin(a)
        out.append({"ROT_X": (0, c, s), "ROT_Y": (s, 0, c), "ROT_Z": (c, s, 0)}[mode])
    return out
