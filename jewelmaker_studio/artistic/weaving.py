import math

import numpy as np

from ..core.geometry import circle2, sweep, torus
from ..core.math_utils import TAU, arc_lengths, polyline_distance
from ..core.params import Build, cnt, enum, flag, generator, mm, pct


def self_distance(P, closed, skip):
    s = arc_lengths(P, closed)
    q = P[::max(1, len(P) // 700)]
    a = s[:len(P)][::max(1, len(P) // 700)]
    D = np.linalg.norm(q[:, None] - q[None], axis=2)
    ds = np.abs(a[:, None] - a[None])
    if closed:
        ds = np.minimum(ds, s[-1] - ds)
    return float(np.where(ds > skip, D, np.inf).min())


@generator("weave", "Узел / плетение", "ORNAMENT", (
    enum("kind", "Узор", (("TREFOIL", "Трикветр"), ("TORUS", "Торический узел"), ("TURK", "Турецкая голова"), ("ROSETTE", "Розетка"),
                          ("PLAIT", "Прямая коса"), ("INFINITY", "Бесконечность")), "TREFOIL", "Узор"),
    cnt("p", "Обходов по кругу", 2, 1, 9, "Узор", when=(("kind", ("TORUS", "TURK")),)), cnt("q", "Лепестков", 5, 2, 24, "Узор", when=(("kind", ("TORUS", "TURK", "ROSETTE")),)),
    cnt("strands", "Прядей", 3, 2, 5, "Узор", when=(("kind", ("PLAIT",)),)), cnt("waves", "Повторений", 5, 1, 60, "Узор", when=(("kind", ("PLAIT",)),)),
    mm("size", "Размер", 20, 4, 200, "Размер"), mm("width", "Ширина косы", 6, 1, 60, "Размер", when=(("kind", ("PLAIT",)),)),
    mm("wire", "Толщина", 1.6, .3, 10, "Размер"), pct("flat", "Уплощение", 100, 40, 200, "Размер", "Ширина сечения относительно толщины"),
    pct("depth", "Высота переплетения", 135, 60, 400, "Размер", "Относительно толщины проволоки"), flag("auto", "Разводить пряди автоматически", True, "Размер", "Увеличить высоту переплетения, если пряди врезаются друг в друга"),
    flag("ring", "Кольцо вокруг", False, "Размер"),
), "Трикветр, торические узлы, коса, розетка", presets=(("Трикветр", {"ring": True}), ("Узел 3-7", {"kind": "TURK", "p": 3, "q": 7}), ("Розетка", {"kind": "ROSETTE", "q": 8}),
                                                         ("Коса", {"kind": "PLAIT", "size": 40}), ("Бесконечность", {"kind": "INFINITY", "size": 26, "wire": 2})))
def weave(p, q, sources):
    n, d, S = q.n(260, 100), p["wire"], p["size"]
    t = np.linspace(0, TAU, n, endpoint=False)
    amp = d * p["depth"] / 100 / 2
    sec = circle2(d / 2, q.n(14, 7), d / 2 * p["flat"] / 100)
    b = Build()
    k = p["kind"]
    paths = []
    if k == "TREFOIL":
        xy = np.stack([np.sin(t) + 2 * np.sin(2 * t), np.cos(t) - 2 * np.cos(2 * t)], 1) / 3.0
        paths = [(np.column_stack([xy, -np.sin(3 * t)]), True)]
    elif k in ("TORUS", "TURK"):
        g = math.gcd(p["p"], p["q"])
        a, c = p["p"], p["q"]
        t = np.linspace(0, TAU, n * max(1, a // g), endpoint=False)
        rr = .34 if k == "TURK" else .45
        for i in range(g):
            ph = TAU * i / g / max(1, a // g) if g > 1 else 0
            u = t * (a // g)
            r = 1 - rr + rr * np.cos(t * (c // g) + TAU * i / g)
            z = np.sin(t * (c // g) + TAU * i / g)
            paths.append((np.column_stack([r * np.cos(u + ph), r * np.sin(u + ph), z]), True))
    elif k == "ROSETTE":
        c = p["q"]
        t = np.linspace(0, TAU, n * 2, endpoint=False)
        r = .62 + .38 * np.cos(c * t)
        paths = [(np.column_stack([r * np.cos(t), r * np.sin(t), 0 * t]), True),
                 (np.column_stack([(.62 - .38 * np.cos(c * t)) * np.cos(t), (.62 - .38 * np.cos(c * t)) * np.sin(t), np.cos(c * t + math.pi / 2)]), True)]
    elif k == "INFINITY":
        s = 1 + np.sin(t) ** 2
        paths = [(np.column_stack([np.cos(t) / s, np.sin(t) * np.cos(t) / s * 1.15, np.sin(t)]), True)]
    else:
        m = q.n(p["waves"] * 40, 40)
        x = np.linspace(-.5, .5, m)
        for i in range(p["strands"]):
            ph = TAU * (x * p["waves"] + i / p["strands"])
            z = np.cos(ph) if p["strands"] == 2 else np.sin(2 * ph)
            paths.append((np.column_stack([x, np.sin(ph) * p["width"] / 2 / S, z]), False))
    out = []
    if p["auto"]:
        r = max(np.abs(np.vstack([a[:, :2] for a, _ in paths])).max(), 1e-9)
        xy = S if k == "PLAIT" else (S - d) / 2 / r
        for _ in range(24):
            Q = [(pth * [xy, xy, amp], cl) for pth, cl in paths]
            m = min([self_distance(P, cl, d * 3) for P, cl in Q] +
                    [polyline_distance(Q[i][0], Q[j][0], Q[i][1], Q[j][1]) for i in range(len(Q)) for j in range(i)])
            if m >= d * 1.01 or amp > d * (.75 if k == "PLAIT" else 1.6):
                break
            amp *= 1.07
    for pth, cl in paths:
        if k != "PLAIT":
            r = max(np.abs(np.vstack([a[:, :2] for a, _ in paths])).max(), 1e-9)
            P = pth * [(S - d) / 2 / r, (S - d) / 2 / r, amp]
        else:
            P = pth * [S, S, amp]
        out.append((P, cl))
        b.add("Прядь", sweep(P, sec, closed=cl, up=(0, 0, 1), cap="ROUND"))
    if p["ring"] and k != "PLAIT":
        b.add("Кольцо", torus(S / 2 * (.72 if k == "TREFOIL" else 1.0), d / 2, q.n(96, 36), q.n(14, 7)))
    if len(out) > 1:
        dm = min(polyline_distance(out[i][0], out[j][0], out[i][1], out[j][1]) for i in range(len(out)) for j in range(i))
        b.info["Расстояние между осями прядей, мм"] = round(dm, 2)
    near = min(self_distance(P, cl, d * 3) for P, cl in out)
    if near < d * .98:
        b.warnings.append(f"Прядь врезается сама в себя на {d - near:.2f} мм: для раздельных прядей увеличьте высоту переплетения, иначе в Final они сплавятся")
    b.info["Толщина узла, мм"] = round(2 * amp + d, 2)
    return b
