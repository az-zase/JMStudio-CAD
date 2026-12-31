import math
import unittest

import _boot
import numpy as np
from jewelmaker_studio.core import analysis as an
from jewelmaker_studio.core import edits
from jewelmaker_studio.core import params as pr
from jewelmaker_studio.core import solid
from jewelmaker_studio.core.math_utils import GeometryError, trans

STONES = {"stones": True, "stone_w": 2, "section": "FLAT", "width": 6, "thick": 2.6}


def mark(st, b, kind, *ids, matrix=None):
    n, c = edits.items(b, kind)
    for i in ids:
        edits.mark(st, "mov" if matrix is not None else "del", kind, i, n, c, matrix)


def angles(b):
    return np.degrees([math.atan2(a.matrix[0, 3], a.matrix[2, 3]) for a in b.anchors])


class Edits(unittest.TestCase):
    def test_nothing_changes_without_edits(self):
        b = pr.run("bangle", STONES, True)
        c = edits.apply(b, edits.load(""))
        self.assertEqual([len(getattr(b, k)) for k in ("solids", "holders", "cutters", "anchors")], [len(getattr(c, k)) for k in ("solids", "holders", "cutters", "anchors")])
        self.assertEqual(edits.dump(edits.load("")), "")

    def test_round_trip(self):
        b, st = pr.run("bangle", STONES, True), {}
        mark(st, b, "H", 3, 7)
        mark(st, b, "G", 5)
        st = edits.load(edits.dump(st))
        c = edits.apply(b, st)
        self.assertEqual((len(b.holders) - len(c.holders), len(b.anchors) - len(c.anchors), len(c.cutters)), (2, 1, len(b.cutters)))
        self.assertNotIn(3, c.keep["H"])
        self.assertEqual(c.info["Камней, шт."], len(c.anchors))

    def test_follows_position_when_count_changes(self):
        st = {}
        b = pr.run("bangle", {**STONES, "arc": 100}, True)
        i = int(np.argmin(np.abs(angles(b) - 30)))
        was = angles(b)[i]
        mark(st, b, "G", i)
        for arc in (112, 150, 131, 100):
            b = pr.run("bangle", {**STONES, "arc": arc}, True)
            c = edits.apply(b, st)
            gone = set(range(len(b.anchors))) - set(c.keep["G"])
            self.assertEqual(len(gone), 1)
            self.assertLess(abs(angles(b)[gone.pop()] - was), 5)

    def test_outside_is_remembered(self):
        st = {}
        b = pr.run("bangle", {**STONES, "arc": 150}, True)
        mark(st, b, "G", 0)
        self.assertEqual(len(edits.apply(pr.run("bangle", {**STONES, "arc": 60}, True), st).removed), 0)
        self.assertEqual(edits.apply(b, st).removed, {"G": 1})

    def test_other_fastening_is_not_touched(self):
        st = {}
        mark(st, pr.run("bangle", STONES, True), "H", 0, 1, 2)
        c = edits.apply(pr.run("bangle", {**STONES, "fix": "PRONG"}, True), st)
        self.assertFalse(c.removed)

    def test_move(self):
        b, st = pr.run("bangle", STONES, True), {}
        mark(st, b, "H", 4, matrix=trans(0, .5, .1))
        c = edits.apply(b, edits.load(edits.dump(st)))
        d = c.holders[4][1].verts - b.holders[4][1].verts
        self.assertTrue(np.allclose(d, [0, .5, .1], atol=1e-6))
        self.assertTrue(np.allclose(edits.apply(b, edits.load(edits.dump(st)), moved=False).holders[4][1].verts, b.holders[4][1].verts))

    def test_core_cannot_be_removed(self):
        b, st = pr.run("ring_solitaire", {}, True), {}
        mark(st, b, "B", *range(len(b.solids)))
        self.assertEqual([n for n, _ in edits.apply(b, st).solids], ["Шинка"])

    def test_links(self):
        b, st = pr.run("bracelet_tennis", {}, True), {}
        n = len(b.units[0][2])
        mark(st, b, "U", 4, n + 4)
        c = edits.apply(b, st)
        self.assertEqual([len(u[2]) for u in c.units], [n - 1, n - 1])
        for ids, parts, mats in c.units:
            for i, m in zip(ids, parts):
                self.assertEqual(len(c.solids[i][1].verts), len(m.verts) * len(mats))


class Owners(unittest.TestCase):
    def test_every_part_has_its_stone(self):
        for v in ({"fix": "PRONG"}, {"fix": "BEZEL"}, {"fix": "PAVE"}, {"fix": "SHARED"}, {"fix": "PAVE", "section": "OVAL", "width": 8, "rows": 3, "stone_w": 1.8},
                  {"fix": "PRONG", "section": "TWIST", "width": 8, "thick": 8, "twists": 8}):
            b = pr.run("bangle", {**STONES, **v}, True)
            o = edits.owners(b)
            n = len(b.anchors)
            for i in range(n):
                self.assertEqual(o["S", i], {i}, v)
            for i in range(len(b.holders)):
                self.assertTrue(o["H", i], (v, i))
                self.assertLessEqual(len(o["H", i]), {"PRONG": 1, "BEZEL": 1, "PAVE": 4, "SHARED": 2}[v["fix"]], v)
            if v["fix"] == "PRONG":
                per = len(b.holders) // n
                self.assertEqual(len(edits.around(b, [n // 2])["H"]), per)

    def test_shared_beads_stay(self):
        b = pr.run("bangle", STONES, True)
        n = len(b.anchors)
        self.assertEqual(edits.around(b, [n // 2])["H"], [])
        self.assertEqual(len(edits.around(b, [n // 2, n // 2 + 1])["H"]), 2)

    def test_solitaire_head(self):
        b = pr.run("ring_solitaire", {}, True)
        head = [i for i, (x, _) in enumerate(b.solids) if x == "Каст"]
        self.assertEqual(sorted(edits.around(b, [0])["B"]), head)


class Count(unittest.TestCase):
    def test_exact_and_centered(self):
        for v in ({}, {"section": "OVAL", "width": 8, "rows": 3, "stone_w": 1.8}, {"opening": 28, "opening_at": 180}, {"hinge": True, "width": 7, "clasp_at": 90, "hinge_at": -90}):
            for n in (1, 2, 9, 20, 31):
                b = pr.run("bangle", {**STONES, **v, "by": "COUNT", "number": n}, False)
                self.assertEqual(len(b.anchors), n, v)
                a = angles(b)
                self.assertLess(abs(a.min() + a.max()), 2.6 if v.get("rows") else .3, (v, n))

    def test_says_when_too_many(self):
        b = pr.run("bangle", {**STONES, "by": "COUNT", "number": 500}, False)
        self.assertTrue(any("Помещается только" in w for w in b.warnings))
        self.assertGreater(b.info["Наименьший зазор между камнями, мм"], .15)

    def test_ring_and_tennis(self):
        for n in (5, 12, 21):
            self.assertEqual(len(pr.run("ring_pave", {"by": "COUNT", "number": n}, False).anchors), n)
            self.assertEqual(len(pr.run("bracelet_tennis", {"by": "COUNT", "number": n + 6}, False).anchors), n + 6)
            self.assertEqual(len(pr.run("bracelet_tennis", {"by": "COUNT", "number": n + 6, "joint": "BAR"}, False).anchors), n + 6)


class Clasp(unittest.TestCase):
    def test_any_place(self):
        for v in ({}, {"section": "TWIST", "width": 6, "thick": 6}, {"section": "FLAT", "width": 12, "thick": 1.4}):
            for c, z in ((0, 180), (90, -90), (45, 200), (180, 0)):
                b = pr.run("bangle", {"hinge": True, "clasp_at": c, "hinge_at": z, **v}, True)
                self.assertEqual(len(solid.clusters([solid.Group([m for _n, m in b.solids])])), 3, (v, c, z))
                box = np.vstack([m.verts for n, m in b.solids if n == "Коробочка замка"])
                box = (box.min(0) + box.max(0)) / 2
                self.assertAlmostEqual((math.degrees(math.atan2(box[0] / 31.5, box[2] / 26.5)) - c + 180) % 360 - 180, 0, delta=2)
                for _n, m in b.solids:
                    self.assertGreater(an.volume(m.verts, m.tris()), 0)

    def test_stones_are_symmetric_about_clasp(self):
        b = pr.run("bangle", {**STONES, "width": 8, "hinge": True, "arc": 160}, True)
        a = np.sort(angles(b))
        self.assertAlmostEqual(a[a > 0].min(), -a[a < 0].max(), delta=.05)

    def test_too_close(self):
        with self.assertRaises(GeometryError):
            pr.run("bangle", {"hinge": True, "clasp_at": 0, "hinge_at": 20}, True)


if __name__ == "__main__":
    unittest.main()
