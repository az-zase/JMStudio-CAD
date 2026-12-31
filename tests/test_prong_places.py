import unittest

import _boot
import numpy as np

from jewelmaker_studio.gems import cuts
from jewelmaker_studio.generators import norms, settings as st


def places(cut, count, w=6.0, turn=False):
    g = st.gem_from_mesh(cuts.build(cut, w, cuts.default_length(cut, w)).verts)
    out = g.outline[:, ::-1] * [1, -1] if turn else g.outline
    p = st._at_outline(out, st.prong_positions(out, count))[0]
    return out, p - (out.min(0) + out.max(0)) / 2


def skew(p, axis):
    m = p.copy()
    m[:, axis] *= -1
    return float(np.linalg.norm(p[:, None] - m[None], axis=2).min(0).max())


class ProngPlaces(unittest.TestCase):
    def test_count(self):
        for cut in cuts.CUTS:
            for n in range(2, 17):
                self.assertEqual(len(places(cut, n)[1]), n, (cut, n))

    def test_left_equals_right(self):
        for cut in ("HEART", "PEAR", "SHIELD", "TRILLION", "TRILLIANT", "TRIANGLE"):
            for n in range(3, 13):
                self.assertLess(skew(places(cut, n)[1], 0), .2, (cut, n))

    def test_some_axis_everywhere(self):
        for cut in cuts.CUTS:
            for n in range(4, 13):
                p = places(cut, n)[1]
                self.assertLess(min(skew(p, 0), skew(p, 1)), .2, (cut, n))

    def test_recommended_heart_and_pear(self):
        for cut in ("HEART", "PEAR"):
            n = norms.prong_count(cut, 6)
            _o, p = places(cut, n)
            left, right, mid = (p[:, 0] < -.3).sum(), (p[:, 0] > .3).sum(), (abs(p[:, 0]) <= .3).sum()
            self.assertEqual((n, left, right, mid), (5, 2, 2, 1), cut)

    def test_tip_is_held(self):
        for cut, tips in (("HEART", 1), ("PEAR", 1), ("MARQUISE", 2)):
            for n in range(3, 9):
                o, p = places(cut, n)
                o = o - (o.min(0) + o.max(0)) / 2
                ends = [o[o[:, 1].argmin()]] if cut == "HEART" else [o[o[:, 1].argmax()], o[o[:, 1].argmin()]][:tips]
                for e in ends:
                    self.assertLess(np.linalg.norm(p - e, axis=1).min(), .4, (cut, n))

    def test_not_crowded(self):
        for cut in ("HEART", "PEAR", "OVAL", "SHIELD"):
            for n in range(3, 8):
                p = places(cut, n)[1]
                d = np.linalg.norm(p[:, None] - p[None], axis=2) + np.eye(n) * 99
                self.assertGreater(d.min(), 1.6, (cut, n))

    def test_stone_lying_sideways(self):
        for cut in ("HEART", "PEAR"):
            self.assertLess(skew(places(cut, 5, turn=True)[1], 1), .2, cut)


if __name__ == "__main__":
    unittest.main()
