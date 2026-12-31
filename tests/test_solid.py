import math
import unittest

import _boot
import numpy as np
from jewelmaker_studio.core import analysis as an
from jewelmaker_studio.core import params as pr
from jewelmaker_studio.core import solid
from jewelmaker_studio.core.geometry import MeshData, lathe, sphere
from jewelmaker_studio.core.math_utils import GeometryError, rot, trans


def box(x, y, z, at=(0, 0, 0)):
    a, b, c = x / 2, y / 2, z / 2
    v = np.array([(i, j, k) for k in (-c, c) for j in (-b, b) for i in (-a, a)], float) + at
    return MeshData(v, [np.array([(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)])])


def cylinder(r, h, n=96):
    return lathe([(r, -h / 2), (r, h / 2)], n)


def closed(s):
    e = an.edge_report(s.triangles())
    return e["boundary"], e["nonmanifold"], e["flipped"], e["touching"]


class Shape(unittest.TestCase):
    def test_box_keeps_its_edges_and_volume(self):
        s = solid.unify([([box(4, 3, 2)], [])], .1, 0)
        self.assertEqual(closed(s), (0, 0, 0, 0))
        self.assertAlmostEqual(an.volume(s.verts, s.triangles()), 24, delta=.02)
        np.testing.assert_allclose(np.ptp(s.verts, axis=0), (4, 3, 2), atol=1e-6)
        ln = np.linalg.norm(s.verts[s.sharp[:, 0]] - s.verts[s.sharp[:, 1]], axis=1).sum()
        self.assertAlmostEqual(ln, 4 * (4 + 3 + 2), delta=.3)

    def test_points_lie_on_the_sphere_not_on_its_facets(self):
        m = sphere((0, 0, 0), 2.0, 40)
        s = solid.unify([([m], [])], .1, 0)
        r = np.linalg.norm(s.verts, axis=1)
        flat = np.linalg.norm(m.verts[m.tris()].mean(1), axis=1).min()
        self.assertLess(2 - r.min(), (2 - flat) * .5)
        self.assertLess(r.max(), 2.002)
        self.assertEqual(len(s.sharp), 0)

    def test_union_and_cut_volumes(self):
        a, b = box(4, 4, 2), sphere((0, 0, 1), 1.0, 96)
        ball = an.volume(b.verts, b.tris())
        s = solid.unify([([a, b], [])], .06, 0)
        self.assertEqual(closed(s), (0, 0, 0, 0))
        self.assertAlmostEqual(an.volume(s.verts, s.triangles()), 32 + ball / 2, delta=.05)
        s = solid.unify([([a], [b])], .06, 0)
        self.assertEqual(closed(s), (0, 0, 0, 0))
        self.assertAlmostEqual(an.volume(s.verts, s.triangles()), 32 - ball / 2, delta=.05)

    def test_hole_rim_is_an_exact_circle(self):
        s = solid.unify([([box(4, 4, 1)], [cylinder(.8, 3)])], .06, 0)
        v = s.verts
        rim = v[np.unique(s.sharp)]
        rim = rim[(np.abs(rim[:, 0]) < 1.5) & (np.abs(rim[:, 1]) < 1.5)]
        self.assertGreater(len(rim), 100)
        self.assertLess(np.abs(np.hypot(rim[:, 0], rim[:, 1]) - .8).max(), .0012)
        self.assertLess(np.abs(np.abs(rim[:, 2]) - .5).max(), 1e-4)

    def test_face_around_the_hole_stays_flat(self):
        s = solid.unify([([box(4, 4, 1)], [cylinder(.8, 3), cylinder(.5, 3).transformed(trans((1.4, 0, 0)))])], .06, 0)
        t = s.triangles()
        n, _ = an.tri_normals(s.verts, t)
        top = (s.verts[t][:, :, 2] > .4999).all(1)
        self.assertGreater(top.sum(), 3000)
        self.assertGreater(n[top, 2].min(), 1 - 1e-9)
        q = solid.smoothness(s.verts, t, s.sharp)
        self.assertGreater(q["angle"], 12)
        self.assertEqual(q["narrow"], 0)
        self.assertLess(q["worst"], 12)

    def test_cutter_spares_other_groups(self):
        s = solid.unify([([box(4, 4, 1)], [cylinder(.8, 3)]), ([box(1.0, .4, 2.0)], [])], .08, 0)
        self.assertEqual(closed(s), (0, 0, 0, 0))
        self.assertAlmostEqual(np.ptp(s.verts[:, 2]), 2.0, delta=1e-4)

    def test_mirrored_and_overlapping_shells(self):
        a = sphere((0, 0, 0), 1.0, 48)
        m = MeshData.merge([a, a.transformed(trans((.7, 0, 0))), a.transformed(np.diag([-1.0, 1, 1, 1]))])
        s = solid.unify([([m], [])], .08, 0)
        self.assertEqual(closed(s), (0, 0, 0, 0))
        self.assertAlmostEqual(an.volume(s.verts, s.triangles()), an.union_volume(m.verts, m.tris(), 500), delta=.03)

    def test_nothing_left_is_explained(self):
        with self.assertRaises(GeometryError):
            solid.unify([([box(1, 1, 1)], [box(2, 2, 2)])], .1, 0)

    def test_narrow_slot_is_filled_wide_one_stays(self):
        def two(gap):
            s = solid.unify([([box(2, 2, 1, (-1 - gap / 2, 0, 0)), box(2, 2, 1, (1 + gap / 2, 0, 0)), box(3, .4, .4, (0, 0, 0))], [])], .08, 0)
            self.assertEqual(closed(s), (0, 0, 0, 0))
            return an.volume(s.verts, s.triangles())
        self.assertGreater(two(.03), 8.03)
        self.assertLess(two(.4), 8.1)


class Fillet(unittest.TestCase):
    def test_post_on_plate(self):
        plate, post = box(5, 5, 1, (0, 0, -.5)), cylinder(.6, 4)
        a = solid.unify([([plate, post], [])], .05, 0)
        b = solid.unify([([plate, post], [])], .05, .2)
        self.assertEqual(closed(b), (0, 0, 0, 0))
        va, vb = an.volume(a.verts, a.triangles()), an.volume(b.verts, b.triangles())
        ring = 2 * math.pi * .65 * .2 ** 2
        self.assertGreater(vb - va, .10 * ring)
        self.assertLess(vb - va, .9 * ring)
        r = np.hypot(b.verts[:, 0], b.verts[:, 1])
        far = (r > 1.1) & (r < 2.2) & (np.abs(b.verts[:, 2]) < .3)
        self.assertLess(np.abs(b.verts[far, 2]).max(), 1e-4)
        up = b.verts[(b.verts[:, 2] > .5) & (b.verts[:, 2] < 1.8)]
        self.assertLess(np.abs(np.hypot(up[:, 0], up[:, 1]) - .6).max(), .002)
        n = lambda s: ((np.hypot(*s.verts[s.sharp].mean(1)[:, :2].T) < .8) & (np.abs(s.verts[s.sharp].mean(1)[:, 2]) < .3)).sum()
        self.assertGreater(n(a), 40)
        self.assertEqual(n(b), 0)
        self.assertLess(solid.smoothness(b.verts, b.triangles(), b.sharp)["worst"], 45)

    def test_small_part_is_not_drowned(self):
        s = solid.unify([([box(4, 4, 1, (0, 0, -.5)), sphere((0, 0, .05), .25, 32)], [])], .04, .5)
        self.assertGreater(s.verts[:, 2].max(), .29)


class Assembly(unittest.TestCase):
    def test_loose_parts_stay_as_they_are(self):
        a, b, c = sphere((0, 0, 0), 1, 32), sphere((1.2, 0, 0), 1, 32), sphere((5, 0, 0), 1, 32)
        s = solid.assemble([solid.Group([a, b, c])], .1, 0)
        self.assertEqual((s.info["pieces"], s.info["plain"]), (2, 1))
        self.assertTrue(np.isin(np.round(c.verts, 9), np.round(s.verts, 9)).all())
        self.assertEqual(solid.assemble([solid.Group([a, b], fuse=False)], .1, 0).info["plain"], 2)

    def test_gap_between_moving_parts_never_closes(self):
        a, b = box(2, 2, 1), box(2, 2, 1, (2.02, 0, 0))
        s = solid.assemble([solid.Group([a, box(.5, .5, 2)]), solid.Group([b, box(.5, .5, 2, (2.02, 0, 0))])], .1, .1)
        self.assertEqual(s.info["pieces"], 2)
        self.assertEqual(an.components(s.triangles(), len(s.verts))[1], 2)

    def test_products_become_one_clean_shell(self):
        for gid, vals in (("ring_pave", {}), ("ring_solitaire", {"side": 3, "width_top": 2.6, "width_bottom": 2.4, "notch": "FULL"}), ("ring_openwork", {}), ("setting_head", {"fix": "BEZEL"})):
            with self.subTest(gid=gid):
                a = pr.run(gid, vals, True)
                k = solid.detail([m for _, m in a.solids + a.holders], .1)
                b = pr.run(gid, vals, True, None, k)
                un = lambda x: [m for _, m in x]
                s = solid.assemble([solid.Group(un(b.solids), b.cutters + b.notches, un(a.solids)), solid.Group(un(b.holders), [], un(a.holders))], .1, .12)
                t = s.triangles()
                self.assertEqual(closed(s), (0, 0, 0, 0))
                self.assertEqual(an.components(t, len(s.verts))[1], 1)
                self.assertEqual(len(an.intersecting_pairs(s.verts, t)), 0)
                q = solid.smoothness(s.verts, t, s.sharp)
                self.assertLess(q["narrow"], .05)
                self.assertEqual(s.info["open"], 0)

    def test_allowance_is_added_before_joining(self):
        plate, hole, mark = box(6, 4, 1), cylinder(.8, 3).transformed(trans((-1.5, 0, 0))), cylinder(.5, 3).transformed(trans((1.5, 0, 0)))
        s = solid.assemble([solid.Group([plate], [hole], exact=[mark])], .06, 0, grow=.1)
        self.assertEqual(closed(s), (0, 0, 0, 0))
        np.testing.assert_allclose(np.ptp(s.verts, axis=0), (6.2, 4.2, 1.2), atol=1e-6)
        for x, r in ((-1.5, .7), (1.5, .5)):
            d = np.hypot(s.verts[:, 0] - x, s.verts[:, 1])
            self.assertAlmostEqual(d[d < 1.2].min(), r, delta=.003)

    def test_touching_finds_thin_contacts(self):
        a, b, c = box(2, 2, 1), box(2, 2, 1, (1.99, 0, 0)), box(2, 2, 1, (0, 0, 1.2))
        self.assertEqual(list(solid.touching([a, b, c])), [(0, 1)])
        self.assertEqual(list(solid.touching([box(4, 4, 4), box(1, 1, 1)])), [(0, 1)])

    def test_step_grows_with_size(self):
        self.assertEqual(solid.pick_step((10, 10, 10), .1), .1)
        self.assertGreater(solid.pick_step((100, 100, 100), .1, 1_000_000), .9)
        self.assertGreater(solid.pick_step((10, 10, 10), .05, area=2000, points=100_000), .15)


if __name__ == "__main__":
    unittest.main()
