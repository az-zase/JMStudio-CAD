import math
import unittest

import _boot
import numpy as np
from jewelmaker_studio.core import analysis as an
from jewelmaker_studio.core import params as pr
from jewelmaker_studio.core.geometry import MeshData
from jewelmaker_studio.core.math_utils import GeometryError
from jewelmaker_studio.gems import cuts
from jewelmaker_studio.generators import settings as st

NEED_SOURCE = {"setting_gems", "distribution", "text"}


def cases():
    for gid, g in pr.REGISTRY.items():
        if gid not in NEED_SOURCE:
            for name, vals in [("по умолчанию", {})] + list(g.presets):
                yield gid, name, vals


def touch(a, b):
    m = MeshData.merge([a, b])
    t, k = m.tris(), len(a.verts)
    x = an.intersecting_pairs(m.verts, t)
    return bool(len(x) and ((t[x[:, 0]].max(1) < k) != (t[x[:, 1]].max(1) < k)).any())


def pieces(b):
    m = MeshData.merge([x for _, x in b.solids + b.holders])
    t = m.tris()
    lab, n = an.components(t, len(m.verts))
    p = list(range(n))

    def find(i):
        while p[i] != i:
            i = p[i]
        return i
    for a, c in an.intersecting_pairs(m.verts, t):
        x, y = find(lab[a]), find(lab[c])
        if x != y:
            p[x] = y
    return len({find(i) for i in range(n)})


class Watertight(unittest.TestCase):
    def test_all_presets_closed_and_oriented(self):
        for gid, name, vals in cases():
            for final in (False, True):
                b = pr.run(gid, vals, final)
                for part, m in b.solids + b.holders + [("кастер", c) for c in b.cutters]:
                    with self.subTest(gid=gid, preset=name, final=final, part=part):
                        t = m.tris()
                        e = an.edge_report(t)
                        self.assertEqual((e["boundary"], e["nonmanifold"], e["flipped"]), (0, 0, 0))
                        lab, n = an.components(t, len(m.verts))
                        self.assertGreater(an.shell_volumes(m.verts, t, lab, n).min(), 0)


class Dimensions(unittest.TestCase):
    def test_inner_diameter_is_exact(self):
        for gid in [g for g in pr.REGISTRY if g.startswith("ring_")]:
            for d in (15.0, 17.5, 21.25):
                m = pr.run(gid, {"size": d}).mesh()
                r = float(np.hypot(m.verts[:, 0], m.verts[:, 2]).min())
                self.assertAlmostEqual(r, d / 2, delta=.03, msg=f"{gid} {d}")

    def test_band_width_and_thickness(self):
        for prof in ("RECT", "HALF_ROUND", "D", "TRAPEZE", "OVAL", "KNIFE", "POLY", "DROP", "ASYM"):
            m = pr.run("ring_band", {"profile": prof, "width_top": 5, "width_bottom": 5, "thick_top": 2, "thick_side": 2, "thick_bottom": 2}).mesh()
            self.assertAlmostEqual(np.ptp(m.verts[:, 1]), 5, delta=.02, msg=prof)
            self.assertAlmostEqual(np.hypot(m.verts[:, 0], m.verts[:, 2]).max(), 8.75 + 2, delta=.06, msg=prof)

    def test_impossible_values_are_explained(self):
        for gid, v in (("ring_band", {"size": 80}), ("ring_pave", {"rows": 7}), ("chain", {"wire": 3}), ("clasp_toggle", {"bar": 6}),
                       ("screw", {"pitch": 1.2}), ("relief_plate", {"inset": True, "depth": 5}), ("spring", {"turns": 40})):
            with self.assertRaises(GeometryError, msg=gid):
                pr.run(gid, v)


class Connectivity(unittest.TestCase):
    ONE = ("ring_signet", "ring_solitaire", "ring_pave", "ring_woven", "ring_openwork", "setting_head", "filigree", "ornament_band", "flower", "leaf", "branch")

    def test_cast_pieces_are_single(self):
        for gid, name, vals in cases():
            if gid in self.ONE:
                with self.subTest(gid=gid, preset=name):
                    self.assertEqual(pieces(pr.run(gid, vals)), 1)

    def test_moving_parts_are_separate(self):
        for gid, vals, n in (("chain", {}, 19), ("earring_drop", {"levels": 2}, 5), ("clasp_hinge", {}, 3), ("clasp_lobster", {}, 2),
                             ("pendant_locket", {}, 3), ("earring_stud", {}, 2)):
            self.assertEqual(pieces(pr.run(gid, vals)), n, gid)

    def test_chain_links_never_touch(self):
        for k in ("ANCHOR", "CURB", "ROUND", "RHOMB"):
            for path in ("LINE", "CIRCLE"):
                b = pr.run("chain", {"kind": k, "path": path, "length": 180, "link_l": 5.6, "link_w": 4.6, "wire": 1})
                m = b.solids[0][1]
                self.assertEqual(len(an.intersecting_pairs(m.verts, m.tris())), 0, f"{k} {path}")
                self.assertGreater(b.info["Наименьший зазор между звеньями, мм"], 0)


class Settings(unittest.TestCase):
    CUTS = ("ROUND", "OVAL", "CUSHION", "PRINCESS", "EMERALD", "PEAR", "MARQUISE", "HEART", "TRILLION", "BAGUETTE")

    def test_gem_is_measured_from_mesh(self):
        for c in self.CUTS:
            w, l = (4, 4) if c in ("ROUND", "PRINCESS") else (4, 6)
            g = st.nominal_gem(c, w, l, 64)
            m = st.gem_from_mesh(cuts.build(c, *g.size).verts + [3, 2, 5], 64)
            np.testing.assert_allclose(m.size, g.size, atol=.06, err_msg=c)
            self.assertAlmostEqual(m.z0, 5, delta=.05)
            self.assertAlmostEqual(m.crown, g.crown, delta=.05)

    def test_prongs_hold_the_gem(self):
        for c in self.CUTS:
            g = st.nominal_gem(c, 5, 5 if c in ("ROUND", "PRINCESS") else 7, 64)
            gm = cuts.build(c, *g.size)
            for pr_ in st.prongs(g, 4, .9, 3):
                self.assertTrue(touch(gm, pr_), c)
                self.assertGreater(pr_.verts[:, 2].max(), g.girdle)

    def test_seat_contains_the_gem(self):
        for c in [k for k in cuts.CUTS if k != "BALL"]:
            g = st.nominal_gem(c, 5, cuts.default_length(c, 5), 64)
            cut = st.cutter(g, g.pavilion + 1, clearance=.05, hole=.6)
            m = MeshData.merge([cut, cuts.build(c, *g.size)])
            r = an.mesh_report(cut.verts, cut.tris())
            self.assertTrue(r["closed"] and not r["flipped"] and not r["inverted_shells"], c)
            v = an.union_volume(cut.verts, cut.tris(), 500)
            self.assertLess(an.union_volume(m.verts, m.tris(), 500) - v, .012 * v, c)

    def test_seats_remove_metal(self):
        b = pr.run("ring_pave", {})
        s = b.mesh()
        c = b.cutter_mesh()
        both = MeshData.merge([s, c])
        v = an.union_volume(s.verts, s.tris())
        left = an.union_volume(both.verts, both.tris()) - an.union_volume(c.verts, c.tris())
        self.assertLess(left, v * .97)
        self.assertGreater(left, v * .5)

    def test_beads_survive_the_cut(self):
        for gid, v in (("ring_pave", {}), ("ring_pave", {"rows": 3, "width_top": 6.2, "stone_d": 1.4, "arc": 100}), ("ring_solitaire", {"side": 4}),
                       ("pendant_shape", {"inside": "PAVE", "stone_w": 1.5}), ("ring_pave", {"fix": "CHANNEL", "width_top": 4, "stone_d": 2, "thick_top": 2.2, "profile": "RECT"})):
            b = pr.run(gid, v)
            self.assertFalse([n for n, _ in b.solids if "Корнер" in n or "Борт" in n])
            h = b.holder_mesh()
            small = [a for a in b.anchors if a.w < 3]
            for a in small[1:-1]:
                g = cuts.build("ROUND", a.w).transformed(a.matrix)
                self.assertTrue(touch(h, g), gid)

    def test_all_fixings(self):
        g = st.nominal_gem("ROUND", 2, 2, 40)
        gems = []
        for i in range(4):
            M = np.eye(4)
            M[0, 3] = i * 2.2
            gems.append((M, g))
        for f, *_ in st.FIX:
            b = pr.run("setting_gems", {"fix": f, "prong_d": .5}, sources={"gems": gems})
            for n, m in b.solids:
                e = an.edge_report(m.tris())
                self.assertEqual(e["boundary"] + e["nonmanifold"], 0, f"{f} {n}")
            self.assertEqual(len(b.cutters), 4)


class Distribution(unittest.TestCase):
    def test_gap_is_respected(self):
        for v in ({"layout": "CIRCLE", "a0": 0, "a1": 360}, {"layout": "RING", "rows": 3, "stagger": True}, {"layout": "RADIAL", "rows": 4}, {"layout": "GRID", "rows": 6},
                  {"layout": "RANDOM", "count": 40}):
            b = pr.run("distribution", {"gap": .2, **v}, sources={"item_size": 1.5})
            self.assertGreaterEqual(b.info["Наименьший зазор, мм"], .19, v)

    def test_no_reflection_except_mirror(self):
        for k, _ in __import__("jewelmaker_studio.tools.distribution", fromlist=["LAYOUTS"]).LAYOUTS:
            if k in ("CURVE", "SURFACE", "SYMMETRY"):
                continue
            from jewelmaker_studio.generators.chains import bangle_track
            t = bangle_track({**{p.key: p.default for p in pr.REGISTRY["bangle"].params}, "section": "TWIST"}) if k == "WRAP" else None
            for m in pr.run("distribution", {"layout": k}, sources={"item_size": 1.5, "track": t}).instances:
                self.assertAlmostEqual(np.linalg.det(m[:3, :3]), 1, places=6)

    def test_curve_and_surface(self):
        a = np.linspace(0, math.pi, 60)
        c = np.stack([10 * np.cos(a), 10 * np.sin(a), 0 * a], 1)
        b = pr.run("distribution", {"layout": "CURVE", "gap": .1}, sources={"item_size": 1.5, "curve": [(c, False, None)]})
        self.assertEqual(len(b.instances), int(math.pi * 10 / 1.6 + 1e-6) + 1)
        from jewelmaker_studio.core.geometry import sphere
        s = sphere((0, 0, 0), 8, 40)
        b = pr.run("distribution", {"layout": "SURFACE", "count": 50}, sources={"item_size": 1.5, "surface": (s.verts, s.tris())})
        for m in b.instances:
            self.assertAlmostEqual(np.linalg.norm(m[:3, 3]), 8, delta=.12)
            self.assertGreater(m[:3, 2] @ m[:3, 3] / 8, .97)


if __name__ == "__main__":
    unittest.main()
