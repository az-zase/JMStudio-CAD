import json
import os
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile

import _boot
import numpy as np
from jewelmaker_studio.core import analysis as an
from jewelmaker_studio.core import params as pr
from jewelmaker_studio.production import writers


class Files(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        m = pr.run("ring_signet", {}).mesh()
        self.v, self.t = m.verts, m.tris()

    def test_stl_roundtrip(self):
        p = os.path.join(self.d, "кольцо.stl")
        n = writers.write_stl(p, self.v, self.t)
        self.assertEqual(writers.verify(p, self.v, self.t), n)
        q = writers.read_stl(p)
        v, t, _ = an.weld(q.reshape(-1, 3), np.arange(len(q) * 3).reshape(-1, 3), 1e-4)
        e = an.edge_report(t)
        self.assertEqual(e["boundary"], 0)
        self.assertAlmostEqual(an.volume(v, t), an.volume(self.v, self.t), delta=.05)

    def test_empty_is_rejected(self):
        with self.assertRaises(ValueError):
            writers.write_stl(os.path.join(self.d, "x.stl"), np.zeros((3, 3)), np.array([[0, 1, 2]]))

    def test_3mf_is_valid(self):
        p = os.path.join(self.d, "a.3mf")
        writers.write_3mf(p, [('Кольцо "А" & Б', self.v, self.t)])
        with zipfile.ZipFile(p) as z:
            self.assertIsNone(z.testzip())
            self.assertIn("[Content_Types].xml", z.namelist())
            r = ET.fromstring(z.read("3D/3dmodel.model"))
        ns = "{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}"
        self.assertEqual(r.get("unit"), "millimeter")
        self.assertEqual(len(r.findall(f".//{ns}vertex")), len(self.v))

    def test_obj(self):
        p = os.path.join(self.d, "a.obj")
        writers.write_obj(p, [("A", self.v, self.t), ("B", self.v + 30, self.t)])
        s = open(p, encoding="utf-8").read().splitlines()
        self.assertEqual(sum(x.startswith("v ") for x in s), 2 * len(self.v))
        self.assertLessEqual(max(int(i) for x in s if x.startswith("f ") for i in x.split()[1:]), 2 * len(self.v))


class Params(unittest.TestCase):
    def test_roundtrip_and_cleaning(self):
        d = json.loads(pr.dumps([{"generator": "ring_band", "params": {"size": 18, "width_top": 1e9, "profile": "НЕТ", "лишнее": 1}}, {"generator": "нет такого"}]))
        r = pr.migrate(d)["items"]
        self.assertEqual(len(r), 1)
        self.assertEqual(r[0]["params"]["width_top"], 25)
        self.assertEqual(r[0]["params"]["profile"], "D")
        self.assertNotIn("лишнее", r[0]["params"])

    def test_foreign_and_future_files(self):
        for d in ({}, {"format": "x"}, {"format": "jewelmaker-params", "version": 99}):
            with self.assertRaises(ValueError):
                pr.migrate(d)

    def test_schema_is_consistent(self):
        for g in pr.REGISTRY.values():
            keys = {p.key for p in g.params}
            for p in g.params:
                self.assertLess(len(p.label) + 3, 64)
                d = g.defaults()
                self.assertIsInstance(p.visible(lambda k: d[k]), bool)
                for k, _ in () if callable(p.when) else p.when:
                    self.assertIn(k, keys, f"{g.id}.{p.key}")
                if p.kind in ("FLOAT", "INT"):
                    self.assertTrue(p.lo <= p.default <= p.hi, f"{g.id}.{p.key}")
            for name, v in g.presets:
                self.assertLessEqual(set(v), keys, f"{g.id}: {name}")
                c, notes = pr.clean(g, {**g.defaults(), **v})
                self.assertEqual(notes, [], f"{g.id}: {name}")


if __name__ == "__main__":
    unittest.main()
