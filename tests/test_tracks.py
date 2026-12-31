import math
import unittest

import numpy as np

import _boot
from jewelmaker_studio.core import analysis as an
from jewelmaker_studio.core import params as pr
from jewelmaker_studio.core import solid
from jewelmaker_studio.core.math_utils import GeometryError
from jewelmaker_studio.core.track import Skin, lay
from jewelmaker_studio.generators.chains import bangle_track, tennis_flex, tennis_link
from jewelmaker_studio.core.params import Quality


def vals(gid, **v):
    return {**{p.key: p.default for p in pr.REGISTRY[gid].params}, **v}


def skin(gid, **v):
    m = pr.run(gid, v, True, {}, 1.5).mesh()
    return Skin(m.verts, m.tris())


def near(p, verts, tris):
    a, b, c = (verts[tris[:, i]] for i in range(3))
    out = []
    for q in p:
        d = np.linalg.norm((a + b + c) / 3 - q, axis=1)
        i = np.argsort(d)[:60]
        n = np.cross(b[i] - a[i], c[i] - a[i])
        n /= np.linalg.norm(n, axis=1)[:, None]
        best = 1e9
        for k, j in enumerate(i):
            h = (q - a[j]) @ n[k]
            w = q - h * n[k]
            m = np.stack([b[j] - a[j], c[j] - a[j]], 1)
            u = np.linalg.lstsq(m, w - a[j], rcond=None)[0]
            u = np.clip(u, 0, 1)
            u = u / max(1, u.sum())
            best = min(best, np.linalg.norm(a[j] + m @ u - q))
        out.append(best)
    return np.array(out)


class Track(unittest.TestCase):
    def test_gap_and_full_circle(self):
        t = bangle_track(vals("bangle", section="FLAT", width=6, thick=2.6))
        spots, notes = lay(t, -math.pi, math.pi, 2.0, .2)
        p = np.array([m[:3, 3] for m, _s, _k in spots])
        d = np.linalg.norm(p - np.roll(p, -1, 0), axis=1)
        self.assertGreaterEqual(d.min(), 2.2 - 3e-3)
        self.assertLess(d.max(), 2.3)
        self.assertFalse(notes)

    def test_count(self):
        t = bangle_track(vals("bangle"))
        self.assertEqual(len(lay(t, -1, 1, 1.5, .2, count=9)[0]), 9)

    def test_twist_follows_metal(self):
        v = vals("bangle", section="TWIST", width=7, thick=7, twists=9)
        m = pr.run("bangle", v, True).mesh()
        spots, _ = lay(bangle_track(v), -1.7, 1.7, 2.0, .2, spiral=True, strands=2)
        p = np.array([x[:3, 3] for x, _s, _k in spots])
        self.assertGreater(len(p), 50)
        self.assertLess(near(p[::5], m.verts, m.tris()).max(), .03)
        self.assertGreater(np.ptp(p[:, 1]), 2.0)

    def test_skin_agrees_with_tube(self):
        v = vals("bangle", section="OVAL", width=8, thick=3)
        m = pr.run("bangle", v, True, {}, 2.0).mesh()
        a = np.linspace(-1.2, 1.2, 25)
        for side in (0.0, 1.5):
            P, N, _u, ok = bangle_track(v).at(a, side)
            Q, M, _w, good = Skin(m.verts, m.tris()).at(a, side)
            self.assertTrue(ok.all() and good.all())
            self.assertLess(near(P, m.verts, m.tris()).max(), .02)
            self.assertLess(near(Q, m.verts, m.tris()).max(), .02)
            self.assertGreater(np.sum(N * M, 1).min(), .95)

    def test_edge_and_hinge_are_avoided(self):
        t = bangle_track(vals("bangle", section="FLAT", width=4, thick=2.6))
        with self.assertRaises(GeometryError):
            lay(t, -1, 1, 5.0, .2)
        t = bangle_track(vals("bangle", section="FLAT", width=8, thick=2.6, hinge=True))
        for m, _s, _k in lay(t, -math.pi, math.pi, 2.0, .2)[0]:
            self.assertGreater(abs(m[0, 3]), 2.0)

    def test_any_ring(self):
        for gid in ("ring_band", "ring_signet"):
            s = skin(gid)
            b = pr.run("distribution", {"layout": "WRAP", "a0": -80, "a1": 80, "gap": .2}, sources={"track": s, "item_size": 1.3, "item_dims": (1.3, 1.3)})
            p = np.array([m[:3, 3] for m in b.instances])
            self.assertGreater(len(p), 10)
            self.assertLess(near(p, s.src.v, s.src.t).max(), .03)
            self.assertGreaterEqual(np.linalg.norm(np.diff(p, axis=0), axis=1).min(), 1.5 - .02)

    def test_needs_target(self):
        with self.assertRaises(GeometryError):
            pr.run("distribution", {"layout": "WRAP"}, sources={"item_size": 1.5})


class Radius(unittest.TestCase):
    def test_radius_is_exact(self):
        s = skin("ring_signet")
        for layout in ("CIRCLE", "RADIAL"):
            for r in (2.5, 3.5):
                b = pr.run("distribution", {"layout": layout, "radius": r, "rows": 1 if layout == "CIRCLE" else 5, "a0": 0, "a1": 360}, sources={"drape": s, "item_size": 1.2})
                d = np.array([np.hypot(*m[:2, 3]) for m in b.instances])
                self.assertAlmostEqual(d.max(), r, places=6)
                self.assertGreaterEqual(b.info["Наименьший зазор, мм"], .1)

    def test_inner_radius_and_center(self):
        b = pr.run("distribution", {"layout": "RADIAL", "radius": 8, "r_in": 4, "rows": 3, "center": False}, sources={"item_size": 1.2})
        d = np.array([np.hypot(*m[:2, 3]) for m in b.instances])
        self.assertEqual(sorted(set(np.round(d, 6))), [4, 6, 8])

    def test_off_surface(self):
        s = skin("ring_signet")
        b = pr.run("distribution", {"layout": "CIRCLE", "radius": 9, "a0": 0, "a1": 360}, sources={"drape": s, "item_size": 1.2})
        self.assertTrue(any("Мимо поверхности" in w for w in b.warnings))


class Bangle(unittest.TestCase):
    def test_stones_do_not_collide(self):
        for v in ({"section": "FLAT", "width": 6}, {"section": "OVAL", "width": 8, "stone_w": 1.8, "rows": 3}, {"section": "TWIST", "width": 7, "thick": 7, "twists": 9, "strands": 2},
                  {"section": "FLAT", "width": 8, "cut": "BAGUETTE", "stone_l": 4.0, "turn": True}, {"opening": 28, "section": "ROUND", "width": 4, "thick": 4}):
            for fix in ("PAVE", "CHANNEL", "PRONG", "BEZEL"):
                b = pr.run("bangle", {"stones": True, "stone_w": 2, **v, "fix": fix}, True)
                self.assertGreater(b.info["Наименьший зазор между камнями, мм"], .15, (v, fix))
                self.assertEqual(len(b.anchors), len(b.cutters) if fix != "CHANNEL" else len(b.anchors))
                for _n, m in b.holders:
                    e = an.edge_report(m.tris())
                    self.assertEqual(e["boundary"] + e["nonmanifold"], 0)

    def test_hinged_halves_stay_apart(self):
        for v in ({}, {"section": "TWIST", "width": 6, "thick": 6}, {"section": "FLAT", "width": 20, "thick": 1.2}, {"section": "ROUND", "width": 10, "thick": 10}):
            b = pr.run("bangle", {"hinge": True, **v}, True)
            self.assertEqual(len(solid.clusters([solid.Group([m for _n, m in b.solids])])), 3, v)


class Tennis(unittest.TestCase):
    def test_links_move(self):
        for v in ({}, {"stone_d": 2, "prong_d": .55, "pin_d": .4}, {"stone_d": 5, "prong_d": 1, "pin_d": .8, "clasp": 10}):
            b = pr.run("bracelet_tennis", v, True)
            (ids, _p, mats), (_j, _q, pins) = b.units
            two = [m.transformed(x) for x in mats[:3] for _n, m in zip(ids, b.units[0][1])]
            k = len(two) // 3
            links = [solid.MeshData.merge(two[i * k:(i + 1) * k]) for i in range(3)]
            pin = [b.units[1][1][0].transformed(x) for x in pins[:3]]
            self.assertFalse(list(solid.touching(links + pin)), v)
            self.assertEqual(len(solid.clusters([solid.Group(two)])), 3, v)

    def test_flex(self):
        into, away = tennis_flex(3, .7, .5, .5, .1)
        self.assertGreaterEqual(into, 45)
        self.assertGreaterEqual(away, 15)

    def test_pitch_grows_for_hinge(self):
        self.assertGreater(tennis_link(2, .55, .2, .8, .1, Quality())[2], 2.75)

    def test_union_keeps_joints(self):
        b = pr.run("bracelet_tennis", {"length": 21, "path": "LINE"}, True)
        g = [solid.Group(p, (), copies=m) for _i, p, m in b.units]
        s = solid.assemble(g, step=.1)
        t = s.triangles()
        e = an.edge_report(t)
        self.assertEqual(e["boundary"] + e["nonmanifold"], 0)
        self.assertEqual(an.components(t, len(s.verts))[1], len(b.units[0][2]) + len(b.units[1][2]))

    def test_single_link(self):
        b = pr.run("bracelet_tennis", {"single": True}, True)
        self.assertEqual((len(b.anchors), len(b.units[0][2])), (1, 1))
        self.assertGreater(b.info["Звеньев в браслете"], 30)


if __name__ == "__main__":
    unittest.main()
