import math
import os
import struct
import tempfile
import unittest

import _boot
import numpy as np
from jewelmaker_studio.core import analysis as an
from jewelmaker_studio.core import heightmap as hmap
from jewelmaker_studio.core import params as pr
from jewelmaker_studio.core.geometry import lathe_closed
from jewelmaker_studio.core.math_utils import GeometryError, rot, trans
from jewelmaker_studio.gems import cuts, stones
from jewelmaker_studio.generators import norms
from jewelmaker_studio.generators import settings as st


class Cuts(unittest.TestCase):
    def test_every_cut_is_a_solid(self):
        for c in cuts.CUTS:
            for w in (1.0, 6.0):
                l = cuts.default_length(c, w)
                m = cuts.build(c, w, l)
                r = an.mesh_report(m.verts, m.tris())
                self.assertTrue(r["closed"], c)
                self.assertEqual(r["flipped"] + r["inverted_shells"] + r["self_intersections"], 0, c)
                np.testing.assert_allclose(np.ptp(m.verts, axis=0)[:2], (w, l), atol=.01 * w, err_msg=c)

    def test_crown_faces_look_up(self):
        for c in cuts.CUTS:
            if c in cuts.SMOOTH:
                continue
            m = cuts.build(c, 6, cuts.default_length(c, 6))
            t = m.tris()
            n, a = an.tri_normals(m.verts, t)
            up = m.verts[t].mean(1)[:, 2] > .15
            self.assertGreaterEqual(n[up & (a > 1e-6), 2].min(), -1e-3, c)

    def test_nominal_matches_mesh(self):
        for c in cuts.CUTS:
            w, l = 5.0, cuts.default_length(c, 5.0)
            a, b = st.nominal_gem(c, w, l, 64), st.gem_from_mesh(cuts.build(c, w, l).verts, 64)
            np.testing.assert_allclose(a.size, b.size, atol=.06, err_msg=c)
            for k in (.3, .5, .7, .9) if cuts.CUTS[c][1] not in ("ROSE", "CABOCHON") else ():
                self.assertAlmostEqual(st.pav_depth(a, k), st.pav_depth(b, k), delta=.05 * 5, msg=(c, k))
            self.assertAlmostEqual(a.crown + a.pavilion, b.crown + b.pavilion, delta=.08, msg=c)

    def test_carats(self):
        v = cuts.build("ROUND", 6.5).volume()
        self.assertAlmostEqual(stones.carats(v, "DIAMOND"), 1.0, delta=.06)
        self.assertAlmostEqual(stones.carats(v, "CUBIC_ZIRCONIA") / stones.carats(v, "DIAMOND"), 5.8 / 3.52, places=4)

    def test_bad_input(self):
        with self.assertRaises(GeometryError):
            cuts.build("PEAR", 5, 4)
        with self.assertRaises(GeometryError):
            cuts.build("НЕТ", 5)


class Prongs(unittest.TestCase):
    def head(self, **k):
        return pr.run("setting_head", {"stone_w": 6, "stone_l": 6, "depth": 4, **k})

    def test_defaults_have_no_remarks(self):
        for d in (1.0, 1.5, 2.0, 3.0, 5.0, 8.0, 12.0):
            g = st.nominal_gem("ROUND", d, d)
            r = norms.recommend("PRONG", "ROUND", g.size, g.crown)
            high = g.crown * r["above"] / 100 + r["prong_d"] * r["tip"] / 200
            self.assertAlmostEqual(high, norms.above(d), delta=.06)
            self.assertEqual(norms.prong_notes(d, r["prong_d"], r["prong_d"], r["prong_d"] * r["bite"] / 100, high, "NONE", r["count"]), [], d)
            if d >= 1.5:
                q = norms.recommend("SHARED", "ROUND", g.size, g.crown)
                self.assertEqual(norms.prong_notes(d, q["prong_d"], q["prong_d"], q["prong_d"] * q["bite"] / 100, high, "FULL", 4, True), [], d)

    def test_notch_cuts_only_the_bite(self):
        b = self.head(notch="FULL", prong_d=1.0, bite=25)
        self.assertEqual(len(b.notches), 1)
        g = st.nominal_gem("ROUND", 6, 6)
        r = np.hypot(*b.notches[0].verts[:, :2].T).max()
        self.assertAlmostEqual(r, g.size[0] / 2, delta=.05)
        self.assertFalse(self.head(notch="NONE").notches)
        mark = self.head(notch="MARK", prong_d=1.0, bite=30).notches[0]
        self.assertAlmostEqual(np.hypot(*mark.verts[:, :2].T).max(), 3 - .3 + .1, delta=.03)

    def test_parameters_change_shape(self):
        base = self.head().mesh()
        for k, v in (("tip_shape", "FLAT"), ("prong_ratio", 60), ("prong_base", 150), ("lean", 10), ("rail_n", 1), ("above_add", .5), ("tip", 60)):
            m = self.head(**{k: v})
            self.assertFalse(m.mesh().verts.shape == base.verts.shape and np.allclose(m.mesh().verts, base.verts), k)
            for n, s in m.solids:
                self.assertEqual(an.edge_report(s.tris())["boundary"], 0, (k, n))

    def test_warnings(self):
        self.assertTrue(any("тоньше" in w for w in self.head(prong_d=.4).warnings))
        self.assertTrue(any("низкие" in w for w in self.head(above=20).warnings))
        self.assertTrue(any("съедает" in w for w in self.head(bite=60, notch="FULL").warnings))

    def test_shared_prongs(self):
        g = st.nominal_gem("ROUND", 2, 2, 40)
        gems = [(trans(i * 2.25, 0, 0), g) for i in range(5)]
        b = pr.run("setting_gems", {"fix": "SHARED", "prong_d": .9, "bite": 25, "depth": 1.2}, sources={"gems": gems})
        self.assertEqual(len(b.solids), 2 * 4 + 4)
        for _n, m in b.solids[:8]:
            near = sum(1 for M, _g in gems if np.hypot(*(m.verts[:, :2] - M[:2, 3]).T).min() < 1.0 - .1)
            self.assertEqual(near, 2)
        ring = [(rot((0, 1, 0), i * math.tau / 30) @ trans(0, 0, 11), g) for i in range(30)]
        self.assertEqual(len(pr.run("setting_gems", {"fix": "SHARED", "prong_d": .9, "depth": 1}, sources={"gems": ring}).solids), 60)

    def test_cutter_options(self):
        g = st.nominal_gem("EMERALD", 4, 6, 48)
        for k in ({}, {"hole_shape": "ROUND"}, {"azure": .8}, {"flare": 20}, {"bottom": .5}, {"clearance": -.05}, {"above": 3}):
            c = st.cutter(g, 3.2, **k)
            r = an.mesh_report(c.verts, c.tris())
            self.assertTrue(r["closed"] and not r["self_intersections"], k)


class HeightMaps(unittest.TestCase):
    def ring(self):
        return lathe_closed(np.array([[8, -2], [10, -2], [11, 0], [10, 2], [8, 2]]), 720).transformed(rot((1, 0, 0), -math.pi / 2))

    def test_unroll_heights(self):
        m = self.ring()
        h = hmap.unroll(m.verts, m.tris(), .05)
        self.assertAlmostEqual(h.info["radius"], 8, delta=.01)
        self.assertAlmostEqual(h.size[0], math.tau * 8, delta=.02)
        mid = h.z[h.z.shape[0] // 2]
        self.assertLess(np.abs(mid - 3).max(), .04)
        self.assertLess(np.abs(np.nanmean(h.z[0]) - 2), .05)
        self.assertTrue(np.isfinite(h.z).all())

    def test_flat_and_refusal(self):
        m = pr.run("pendant_shape", {}).mesh()
        a = hmap.flat(m.verts, m.tris(), .05)
        self.assertAlmostEqual(a.range[1], np.ptp(m.verts[:, 2]), delta=.02)
        with self.assertRaises(GeometryError):
            hmap.unroll(m.verts, m.tris(), .1)

    def test_tiff_is_16_bit_and_metric(self):
        m = self.ring()
        h = hmap.unroll(m.verts, m.tris(), .05)
        p = os.path.join(tempfile.mkdtemp(), "a.tif")
        top = hmap.write_tiff16(p, h)
        d = open(p, "rb").read()
        self.assertEqual(d[:4], b"II*\0")
        off = struct.unpack("<I", d[4:8])[0]
        n = struct.unpack("<H", d[off:off + 2])[0]
        tag = {}
        for i in range(n):
            t, typ, _c, v = struct.unpack("<HHII", d[off + 2 + i * 12:off + 14 + i * 12])
            tag[t] = v & 0xFFFF if typ == 3 else v
        self.assertEqual((tag[258], tag[262]), (16, 1))
        px = np.frombuffer(d[tag[273]:tag[273] + tag[279]], "<u2").reshape(tag[257], tag[256])[::-1]
        np.testing.assert_allclose(px / 65535 * top, h.z, atol=2e-4)
        a, b = struct.unpack("<II", d[tag[282]:tag[282] + 8])
        self.assertAlmostEqual(tag[256] / (a / b) * 10, h.size[0], delta=.01)

    def test_relief_is_closed(self):
        m = self.ring()
        r = hmap.relief_mesh(hmap.unroll(m.verts, m.tris(), .1), step=2)
        e = an.edge_report(r.tris())
        self.assertEqual(e["boundary"] + e["nonmanifold"], 0)
        self.assertGreater(r.volume(), 0)


class NoJewelCraft(unittest.TestCase):
    def test_no_calls_left(self):
        root = os.path.join(_boot.ROOT, "jewelmaker_studio")
        for d, _, files in os.walk(root):
            for f in files:
                if f.endswith(".py"):
                    s = open(os.path.join(d, f), encoding="utf-8").read()
                    self.assertFalse("jewelcraft_" in s or "..bridge" in s, f)


if __name__ == "__main__":
    unittest.main()
