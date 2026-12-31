import ast
import os
import re
import tomllib
import unittest

import _boot

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "jewelmaker_studio")
TAGS = {"3D View", "Add Curve", "Add Mesh", "Animation", "Bake", "Camera", "Compositing", "Development", "Game Engine", "Geometry Nodes", "Grease Pencil", "Import-Export", "Lighting",
        "Material", "Modeling", "Mesh", "Node", "Object", "Paint", "Pipeline", "Physics", "Render", "Rigging", "Scene", "Sculpt", "Sequencer", "System", "Text Editor", "Tracking", "User Interface", "UV"}
KEYS = {"schema_version", "id", "version", "name", "tagline", "maintainer", "type", "website", "copyright", "tags", "blender_version_min", "blender_version_max", "license", "platforms", "wheels", "permissions", "build"}
with open(os.path.join(ROOT, "blender_manifest.toml"), "rb") as _f:
    M = tomllib.load(_f)


def modules():
    for d, _dirs, names in os.walk(ROOT):
        for n in names:
            if n.endswith(".py"):
                with open(os.path.join(d, n), encoding="utf-8") as f:
                    yield os.path.relpath(os.path.join(d, n), ROOT), ast.parse(f.read())


class Manifest(unittest.TestCase):
    def test_required(self):
        for k in ("schema_version", "id", "version", "name", "tagline", "maintainer", "type", "blender_version_min", "license"):
            self.assertTrue(M.get(k), k)
        self.assertEqual(set(M) - KEYS, set())
        self.assertEqual((M["schema_version"], M["type"]), ("1.0.0", "add-on"))
        self.assertRegex(M["id"], r"^[a-z][a-z0-9]*(_[a-z0-9]+)*$")
        for k in ("version", "blender_version_min"):
            self.assertRegex(M[k], r"^\d+\.\d+\.\d+$")
        self.assertGreaterEqual(tuple(map(int, M["blender_version_min"].split("."))), (4, 2, 0))

    def test_short_texts(self):
        for t in (M["tagline"], *M["permissions"].values()):
            self.assertLessEqual(len(t), 64, t)
            self.assertEqual(t, t.strip())
            self.assertTrue(t[-1].isalnum() or t[-1] in ")]}", t)
            self.assertTrue(t.isprintable() and t.isascii(), t)

    def test_nothing_empty(self):
        for k, v in M.items():
            self.assertNotIn(v, ("", [], {}), k)

    def test_lists(self):
        self.assertEqual(set(M["tags"]) - TAGS, set())
        self.assertEqual(M["license"], ["SPDX:GPL-3.0-or-later"])
        self.assertTrue(all(re.fullmatch(r"\d{4}(-\d{4})? \S.*", c) for c in M["copyright"]))
        self.assertTrue(M["website"].startswith("https://"))
        self.assertEqual(set(M["permissions"]), {"files"})
        self.assertNotIn("blender", M["name"].lower())


class Code(unittest.TestCase):
    def test_relative_imports_no_network(self):
        for name, tree in modules():
            for n in ast.walk(tree):
                got = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""] if isinstance(n, ast.ImportFrom) and not n.level else []
                for m in got:
                    self.assertNotIn(m.split(".")[0], {"jewelmaker_studio", "bl_ext", "urllib", "http", "requests", "socket", "subprocess"}, (name, m))

    def test_no_legacy_or_global_changes(self):
        for name, tree in modules():
            for n in ast.walk(tree):
                if isinstance(n, ast.Name):
                    self.assertNotIn(n.id, {"bl_info", "exec", "eval"}, name)
                if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "sys":
                    self.assertNotIn(n.attr, {"path", "modules"}, name)

    def test_file_paths_from_code_are_read_only(self):
        self.assertEqual({name.replace(os.sep, "/") for name, tree in modules() if any(isinstance(n, ast.Name) and n.id == "__file__" for n in ast.walk(tree))}, {"core/i18n.py", "core/compat.py"})


if __name__ == "__main__":
    unittest.main()
