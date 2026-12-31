import math
import unittest

import _boot
import numpy as np
from jewelmaker_studio.core import analysis as an
from jewelmaker_studio.core import geometry as g
from jewelmaker_studio.core import polygon as pg
from jewelmaker_studio.core import sizes
from jewelmaker_studio.core.nurbs import bspline


class Reference(unittest.TestCase):
    def test_torus_volume(self):
        m = g.torus(9, 1, 256, 64)
        self.assertAlmostEqual(m.volume(), 2 * math.pi ** 2 * 9, delta=.35)

    def test_union_volume_of_overlapping_spheres(self):
        a, b = g.sphere((0, 0, 0), 2, 64), g.sphere((1.5, .1, .2), 2, 64)
        m = g.MeshData.merge([a, b])
        d = math.sqrt(1.5 ** 2 + .05)
        lens = math.pi * (8 + d) * (4 - d) ** 2 / 12
        self.assertAlmostEqual(an.union_volume(m.verts, m.tris()), a.volume() + b.volume() - lens, delta=.25)

    def test_thickness_of_plate(self):
        m = g.box((0, 0, 0), (10, 10, 1))
        n, _ = an.tri_normals(m.verts, m.tris())
        f, th, _ = an.thickness(m.verts, m.tris())
        flat = np.abs(n[f][:, 2]) > .9
        np.testing.assert_allclose(th[flat], 1.0, atol=1e-3)

    def test_thickness_ignores_overlap(self):
        m = g.MeshData.merge([g.box((0, 0, 0), (10, 10, 1)), g.box((0, 0, .6), (10.2, 10.2, 1))])
        _, th, _ = an.thickness(m.verts, m.tris())
        n, _ = an.tri_normals(m.verts, m.tris())
        self.assertAlmostEqual(np.nanmax(th[np.abs(n[:, 2]) > .9]), 1.6, delta=.01)

    def test_tool_does_not_enter_narrow_groove(self):
        p = np.array([[-5, -5], [5, -5], [5, 5], [.2, 5], [.2, 0], [-.2, 0], [-.2, 5], [-5, 5]], float)
        m = g.extrude(p, -3, 3)
        t = m.tris()
        n, _ = an.tri_normals(m.verts, t)
        bottom = (n[:, 1] > .9) & (np.abs(m.verts[t].mean(1)[:, 0]) < .2)
        self.assertTrue(an.tool_reach(m.verts, t, (0, 1, 0), .3, ball=False)[0][bottom].all())
        self.assertFalse(an.tool_reach(m.verts, t, (0, 1, 0), .8, ball=False)[0][bottom].any())

    def test_defects_are_found(self):
        m = g.box((0, 0, 0), (2, 2, 2))
        t = m.tris()
        self.assertGreater(an.mesh_report(m.verts, t[1:])["boundary"], 0)
        f = t.copy()
        f[0] = f[0][::-1]
        self.assertGreater(an.mesh_report(m.verts, f)["flipped"], 0)
        self.assertEqual(an.mesh_report(m.verts, t[:, ::-1])["inverted_shells"], 1)
        x = g.MeshData.merge([m, g.box((1, .1, .2), (2, 2, 2))])
        self.assertGreater(an.mesh_report(x.verts, x.tris())["shell_intersections"], 0)


class Diagonals(unittest.TestCase):
    V = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0], [0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1], [.5, -.05, 1.05]], float)

    def cube(self):
        faces = {0: [(3, 2, 1), (3, 1, 0)], 1: [(4, 8, 5), (4, 5, 6), (4, 6, 7)], 2: [(5, 8, 4), (0, 1, 5), (0, 5, 4)],
                 3: [(1, 2, 6), (1, 6, 5)], 4: [(2, 3, 7), (2, 7, 6)], 5: [(3, 0, 4), (3, 4, 7)]}
        t = np.array([x for k in faces for x in faces[k]])
        return t, np.array([k for k in faces for _ in faces[k]])

    def test_shared_diagonal_is_split(self):
        t, p = self.cube()
        e = an.edge_report(t)
        self.assertEqual((e["boundary"], e["nonmanifold"], e["touching"]), (0, 0, 1))
        v, s = an.split_diagonals(self.V, t, p)
        e = an.edge_report(s)
        self.assertEqual((e["boundary"], e["nonmanifold"], e["flipped"], e["touching"]), (0, 0, 0, 0))
        self.assertAlmostEqual(an.volume(v, s), an.volume(self.V, t))

    def test_several_diagonals_in_one_triangle(self):
        import itertools
        base = np.array([[0, 0, 0], [4, 0, 0], [0, 4, 0]], float)
        for k in (1, 2, 3):
            for sides in itertools.combinations(range(3), k):
                ring, v = [], list(base)
                for i in range(3):
                    ring.append(i)
                    if i in sides:
                        v.append((base[i] + base[(i + 1) % 3]) / 2)
                        ring.append(len(v) - 1)
                t = an._fan(ring, set(range(3, len(v))))
                a = np.array(v)[np.array(t)]
                c = np.cross(a[:, 1] - a[:, 0], a[:, 2] - a[:, 0])[:, 2] / 2
                self.assertTrue((c > 1e-9).all(), sides)
                self.assertAlmostEqual(c.sum(), 8)

    def test_real_defects_are_not_hidden(self):
        t, p = self.cube()
        v, s = an.split_diagonals(self.V, t[1:], p[1:])
        self.assertGreater(an.edge_report(s)["boundary"], 0)
        x = np.vstack([t, [[0, 6, 8]]])
        self.assertGreater(an.edge_report(x)["boundary"], 0)
        fin = np.array([[0, 1, 2], [1, 0, 3], [0, 1, 4]])
        self.assertEqual(an.edge_report(fin)["nonmanifold"], 1)


class Polygons(unittest.TestCase):
    def test_triangulation_preserves_area(self):
        for k, _ in pg.SHAPES:
            p = pg.outline(k, 8, 11, 96)
            t = pg.triangulate(p)
            a = sum(pg.area(p[x]) for x in t)
            self.assertAlmostEqual(a, pg.area(p), places=6, msg=k)

    def test_holes(self):
        out = pg.outline("SQUARE", 10, 10, 40)
        holes = [pg.outline("CIRCLE", 1.5, 1.5, 20) + [x, y] for x in (-3, 0, 3) for y in (-3, 0, 3)]
        t = pg.triangulate(out, holes)
        allp = np.vstack([out] + holes)
        self.assertAlmostEqual(sum(pg.area(allp[x]) for x in t), 100 - 9 * pg.area(holes[0]), places=6)

    def test_aligned_holes_with_rounding_noise(self):
        rng = np.random.default_rng(3)
        hexa = pg.outline("HEXAGON", 2.2 * 1.1547, 2.2, 12)[:, ::-1][::-1]
        out = pg.outline("HEXAGON", 20, 20, 120)
        holes = [hexa + [(i + j % 2 / 2) * 2.82, j * 2.82 * math.sqrt(3) / 2] for j in range(-2, 3) for i in range(-2, 2)]
        want = pg.area(out) - len(holes) * abs(pg.area(hexa))
        for noise in (0, 1e-16, 1e-15, 1e-12, 1e-9, 1e-7):
            for _ in range(6):
                o, h = ([p * (1 + rng.normal(size=p.shape) * noise) for p in q] for q in ([out], holes))
                t = pg.triangulate(o[0], h)
                p = np.vstack(o + h)[t]
                a = np.abs(np.cross(np.pad(p[:, 1] - p[:, 0], ((0, 0), (0, 1))), np.pad(p[:, 2] - p[:, 0], ((0, 0), (0, 1))))[:, 2]).sum() / 2
                self.assertAlmostEqual(a, want, places=4)

    def test_nearly_collinear_chains(self):
        rng = np.random.default_rng(5)
        o = pg.outline("FLOWER", 6.1, 6.1, 44)
        h = pg.offset(o, -1.19)
        for noise in (0, 1e-15, 1e-10, 1e-8):
            for _ in range(20):
                a, b = (p * (1 + rng.normal(size=p.shape) * noise) for p in (o, h))
                self.assertEqual(len(pg.triangulate(a, [b])), 88)

    def test_offsets_have_no_loops(self):
        for k, _ in pg.SHAPES:
            for n in (64, 120, 160):
                p = pg.outline(k, 20, 26, n)
                for d in (-.6, -.4, -.1, .1, .4, .6):
                    self.assertEqual(len(pg.crossings(pg.offset(p, d))[0]), 0, f"{k} {n} {d}")

    def test_offset_of_square_is_exact(self):
        p = pg.outline("SQUARE", 10, 10, 64)
        self.assertAlmostEqual(pg.area(pg.offset(p, -1)), 64, delta=.05)
        q = pg.offset(p, 1)
        self.assertAlmostEqual(np.ptp(q[:, 0]), 12, delta=1e-6)


class Misc(unittest.TestCase):
    def test_ring_sizes(self):
        self.assertAlmostEqual(sizes.to_diameter("US", 8), 18.13, places=2)
        self.assertAlmostEqual(sizes.to_diameter("JP", 1), 13.0)
        self.assertAlmostEqual(sizes.to_diameter("EU", 55), 55 / math.pi)
        for s, _ in sizes.SYSTEMS:
            self.assertAlmostEqual(sizes.to_diameter(s, sizes.from_diameter(s, 17.5)), 17.5)

    def test_nurbs_circle(self):
        w = math.sqrt(.5)
        p = np.array([[1, 0, 0], [1, 1, 0], [0, 1, 0]], float)
        q, _ = bspline(p, [1, w, 1], np.ones(3), 3, False, True, 16)
        np.testing.assert_allclose(np.linalg.norm(q, axis=1), 1, atol=1e-9)


if __name__ == "__main__":
    unittest.main()
