import ast
import os
import unittest

import _boot


class NoNestedPopups(unittest.TestCase):
    def test_no_invoke_from_code(self):
        root = os.path.join(_boot.ROOT, "jewelmaker_studio")
        for d, _, files in os.walk(root):
            for f in files:
                if not f.endswith(".py"):
                    continue
                with open(os.path.join(d, f), encoding="utf-8") as h:
                    tree = ast.parse(h.read())
                for n in ast.walk(tree):
                    if isinstance(n, ast.Call) and any(isinstance(a, ast.Constant) and str(a.value).startswith("INVOKE_") for a in n.args):
                        self.fail(f"{f}:{n.lineno}: вызов оператора с INVOKE_ из кода")


if __name__ == "__main__":
    unittest.main()
