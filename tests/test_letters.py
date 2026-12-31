import unittest

import _boot
import numpy as np
from jewelmaker_studio.core import analysis as an
from jewelmaker_studio.core import letters
from jewelmaker_studio.core import polygon as pg

try:
    from matplotlib.textpath import TextPath
except ImportError:
    TextPath = None


def ok(v, t):
    e = an.edge_report(t)
    return e["boundary"] == e["nonmanifold"] == e["flipped"] == 0


class Letters(unittest.TestCase):
    def test_overlapping_strokes(self):
        a, b = pg.rect_c(0, 0, 1, 6), pg.rect_c(0, 0, 4, 1)
        v, t = letters.solid([a, b], 0, 6)
        self.assertTrue(ok(v, t))
        self.assertAlmostEqual(an.union_volume(v, t), 6 + 4 - 1, delta=.05)

    def test_holes_by_direction_and_by_parity(self):
        o, h = pg.outline("CIRCLE", 6, 6, 40), pg.outline("CIRCLE", 3, 3, 30)
        want = pg.area(o) - pg.area(h)
        for hole in (h, h[::-1]):
            v, t = letters.solid([o, hole], 0, 6)
            self.assertTrue(ok(v, t))
            self.assertAlmostEqual(an.volume(v, t), want, delta=.02)

    def test_slicing_keeps_volume_and_closure(self):
        v, t = letters.solid([pg.outline("STAR", 6, 6, 60), pg.outline("CIRCLE", 1, 1, 20)[::-1]], 0, 6)
        w, s = letters.bendable(v, t, .2)
        self.assertTrue(ok(w, s))
        self.assertGreater(len(s), len(t) * 3)
        self.assertAlmostEqual(an.volume(w, s), an.volume(v, t), places=8)

    @unittest.skipIf(TextPath is None, "нет matplotlib")
    def test_whole_alphabet(self):
        abc = "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯабвгдеёжзийклмнопрстуфхцчшщъыьэюяABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789&@%♥★∞"
        for font in ("DejaVu Sans", "DejaVu Serif"):
            for ch in abc:
                p = [np.asarray(q)[:-1] for q in TextPath((0, 0), ch, size=3, prop={"family": font}).to_polygons(closed_only=True)]
                for bold in (0, .06):
                    v, t = letters.bendable(*letters.solid(p, bold, 3), .4)
                    self.assertTrue(ok(v, t), f"{font} {ch} {bold}")
                    self.assertGreater(an.volume(v, t), 0)


if __name__ == "__main__":
    unittest.main()
