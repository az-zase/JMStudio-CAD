import json
import os
import re
import sys
import unittest

import _boot
import i18n_strings

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "blender_stub"))
import fakebpy
from jewelmaker_studio.core import i18n

CYR = re.compile("[А-Яа-яЁё]")
with open(os.path.join(i18n_strings.ROOT, "locale", "en.json"), encoding="utf-8") as _f:
    EN = json.load(_f)


class Translation(unittest.TestCase):
    def tearDown(self):
        i18n.use("ru")

    def test_everything_is_translated(self):
        plain, forms = i18n_strings.collect()
        self.assertGreater(len(plain), 1500)
        self.assertEqual([(k, f) for k, f in plain.items() if k not in EN["strings"]], [])
        self.assertEqual([(k, f) for k, f in forms.items() if k not in EN["patterns"]], [])

    def test_no_leftovers(self):
        plain, forms = i18n_strings.collect()
        self.assertEqual([k for k in EN["strings"] if k not in plain], [])
        self.assertEqual([k for k in EN["patterns"] if k not in forms], [])

    def test_english_is_english(self):
        for part in EN.values():
            for k, v in part.items():
                self.assertFalse(CYR.search(v), (k, v))
                self.assertTrue(v.strip() or not k.strip(), k)

    def test_placeholders(self):
        for k, v in EN["patterns"].items():
            self.assertEqual(k.count("{}"), v.count("{}"), k)

    def test_blender_name_limit(self):
        import ast
        import glob
        for f in glob.glob(os.path.join(i18n_strings.ROOT, "**", "*.py"), recursive=True):
            with open(f, encoding="utf-8") as h:
                for n in ast.walk(ast.parse(h.read())):
                    if isinstance(n, ast.keyword) and n.arg in ("name", "bl_label") and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str):
                        self.assertLess(len(EN["strings"].get(n.value.value, "").encode()), 64, n.value.value)

    def test_russian_is_untouched(self):
        i18n.use("ru")
        for k in list(EN["strings"])[:200]:
            self.assertIs(i18n.tr(k), k)

    def test_composed(self):
        i18n.use("en")
        for a, b in (("Шинка / обручальное · Preview", "Band / wedding ring · Preview"), ("Масса 3.2 г", "Mass 3.2 g"), ("Золото 585 жёлтое  (13.30)", None),
                     ("2. Выбрать кольцо или браслет. Свои пресеты тоже здесь", None), ("Убрано вручную: мест раскладки 1", "Removed by hand: layout positions 1")):
            t = i18n.tr(a)
            self.assertFalse(CYR.search(t), t)
            if b:
                self.assertEqual(t, b)
        self.assertEqual(i18n.missing, set())

    def test_user_names_survive(self):
        i18n.use("en")
        t = i18n.tr("Выделить «Кольцо для Анны»")
        self.assertIn("Кольцо для Анны", t)
        self.assertNotIn("Выделить", t)


if __name__ == "__main__":
    unittest.main()
