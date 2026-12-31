import math

import numpy as np

from ..core.math_utils import TAU, catmull, smoothstep

PATTERNS = (
    ("NONE", "Без рельефа"), ("ROPE", "Витой канат"), ("WAVES", "Волны"), ("FLUTES", "Каннелюры"),
    ("BRAID", "Коса"), ("SCALES", "Чешуя"), ("DIAMONDS", "Ромбы"), ("HAMMER", "Кованая фактура"),
    ("MEANDER", "Греческий меандр"), ("VINE", "Растительный побег"), ("CELTIC", "Кельтская плетёнка"),
    ("SCROLLS", "Завитки"), ("BARK", "Органическая фактура"), ("STARS", "Звёзды"), ("DOTS", "Зернь"),
)


def tile_lines(name):
    if name == "MEANDER":
        a = [(0, -.8), (0, .8), (.8, .8), (.8, -.3), (.35, -.3), (.35, .28), (.56, .28)]
        return [(np.array(a, float), .15), (np.array([(0, -.8), (1, -.8)], float), .15)]
    if name == "VINE":
        t = np.linspace(0, 1, 41)
        stem = np.stack([t, .45 * np.sin(TAU * t)], 1)
        out = [(stem, .15)]
        for x0, sg in ((.25, -1), (.75, 1)):
            th = np.linspace(0, 2.6 * math.pi, 40)
            r = .20 * (1 - th / th[-1] * .82)
            c = np.array([x0 + .02, .45 * math.sin(TAU * x0) + sg * .62])
            s = np.stack([c[0] + r * .9 * np.cos(th - sg * math.pi / 2),
                          c[1] + sg * 1.7 * r * np.sin(th - math.pi / 2)], 1)
            out.append((s, .115))
        for x0, y0, dx, dy in ((.42, .25, .10, .62), (.92, -.25, .10, -.62)):
            u = np.linspace(0, 1, 9)[:, None]
            leaf = np.array([x0, y0]) + u * [dx, dy]
            out.append((leaf, .20))
        return out
    if name == "SCROLLS":
        th = np.linspace(0, 3.2 * math.pi, 56)
        r = .42 * (1 - th / th[-1] * .85)
        s1 = np.stack([.30 + r * .55 * np.cos(th + math.pi), .05 + 1.45 * r * np.sin(th + math.pi)], 1)
        link = catmull(np.array([s1[0], (.0, -.45), (-.08, -.72)]), 8)
        s2 = np.stack([.80 - r * .42 * np.cos(th + math.pi), -.05 - 1.45 * r * np.sin(th + math.pi)], 1)
        link2 = catmull(np.array([s2[0], (.93, .55), (.62, .80), (.45, .66)]), 8)
        return [(s1, .125), (link, .125), (s2, .125), (link2, .125)]
    if name == "STARS":
        a = np.pi / 2 + np.arange(11) * math.pi / 5
        rr = np.where(np.arange(11) % 2 == 0, .62, .27)
        return [(np.stack([.5 + .48 * rr * np.cos(a), rr * np.sin(a)], 1), .13)]
    return []


def _lines_height(name, s, u, aspect):
    x = np.mod(s, 1.0)
    h = np.zeros_like(x)
    for pts, w in tile_lines(name):
        best = np.full(x.shape, np.inf)
        for k in (-1, 0, 1):
            q = (pts + [k, 0]) * [aspect, 1]
            a, b = q[:-1], q[1:]
            d = b - a
            ll = np.maximum(np.sum(d * d, 1), 1e-12)
            px, py = (x * aspect)[..., None], u[..., None]
            t = np.clip(((px - a[:, 0]) * d[:, 0] + (py - a[:, 1]) * d[:, 1]) / ll, 0, 1)
            e = np.hypot(px - a[:, 0] - t * d[:, 0], py - a[:, 1] - t * d[:, 1]).min(-1)
            best = np.minimum(best, e)
        h = np.maximum(h, 1 - smoothstep(best, w * .45, w * 1.45))
    return h


def height(name, s, u, repeats=12, aspect=1.0, seed=1):
    s, u = np.broadcast_arrays(np.asarray(s, float), np.asarray(u, float))
    n = max(1, int(repeats))
    p = s * n
    if name == "NONE":
        return np.zeros_like(p)
    if name == "ROPE":
        return np.sqrt(np.abs(np.sin(math.pi * (p + u * .5))))
    if name == "WAVES":
        return .5 + .5 * np.sin(TAU * (p + .18 * np.sin(math.pi * u)))
    if name == "FLUTES":
        return np.abs(np.cos(math.pi * p))
    if name == "DIAMONDS":
        a, b = np.abs(np.sin(math.pi * (p + u * .5))), np.abs(np.sin(math.pi * (p - u * .5)))
        return np.minimum(a, b)
    if name == "SCALES":
        h = np.zeros_like(p)
        rows = 4
        for k in range(-rows - 1, rows + 2):
            for m in (-1, 0, 1):
                cx = np.floor(p) + m + .5 * (k % 2)
                cy = k * .42
                d = np.hypot((p - cx) / .56, (u - cy) / .60)
                front = u >= cy - .02
                h = np.where((d < 1) & front, np.maximum(h, (1 - d ** 3) * .55 + .45 * (1 - (u - cy) / .6)), h)
        return np.clip(h, 0, 1)
    if name == "BRAID":
        h = np.zeros_like(p)
        for k in range(3):
            ph = TAU * (p + k / 3)
            y, z = .55 * np.sin(ph), .5 + .22 * np.sin(2 * ph)
            d = np.abs(u - y) / .42
            h = np.maximum(h, z + .38 * np.sqrt(np.clip(1 - d * d, 0, 1)) - .30 * (d >= 1) * z)
        return np.clip(h, 0, 1)
    if name == "CELTIC":
        h = np.zeros_like(p)
        for k in range(2):
            ph = TAU * (p / 2 + k / 2) if n % 2 == 0 else TAU * (p + k / 2)
            y, z = .55 * np.sin(ph), .62 + .20 * np.cos(2 * ph + k * math.pi)
            d = np.abs(u - y)
            h = np.maximum(h, z * (1 - smoothstep(d, .16, .30)))
        return h
    if name in ("HAMMER", "BARK", "DOTS"):
        rng = np.random.default_rng(seed)
        if name == "DOTS":
            x = np.abs(np.mod(p, 1) - .5) * aspect
            rr = .42 * min(1, aspect)
            h = np.zeros_like(p)
            for cy in (-.6, 0, .6):
                h = np.maximum(h, np.sqrt(np.clip(1 - (x * x + (u - cy) ** 2) / rr ** 2 / .5, 0, 1)))
            return h
        if name == "BARK":
            h = np.zeros_like(p)
            for k in range(1, 6):
                a, b, c = rng.integers(1, 4) * n * k // 2 + 1, rng.uniform(-3, 3), rng.uniform(0, TAU)
                h += np.sin(TAU * s * a + b * u * k + c) / k
            return .5 + .5 * h / np.abs(h).max() if np.abs(h).max() > 0 else h
        m = n * 3
        cx, cy = (np.arange(m) + rng.uniform(-.35, .35, m)) / m, rng.uniform(-1, 1, m)
        rr = rng.uniform(.75, 1.25, m)
        h = np.ones_like(p)
        for a, b, r in zip(cx, cy, rr):
            dx = np.abs(s - a)
            dx = np.minimum(dx, 1 - dx) * n * aspect
            d = np.hypot(dx, u - b) / (r * .75)
            h = np.minimum(h, .15 + .85 * np.clip(d, 0, 1) ** 2)
        return h
    return _lines_height(name, p, u, aspect)
