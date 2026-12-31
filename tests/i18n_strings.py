import ast
import glob
import os
import re

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "jewelmaker_studio")
CYR = re.compile("[А-Яа-яЁё]")
KEEP = {"Язык / Language", "JMS вырез "}


def template(node):
    return "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in node.values)


def _skip(tree):
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body and isinstance(n.body[0], ast.Expr):
            out.update(id(x) for x in ast.walk(n.body[0]))
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("need", "print"):
            for a in n.args[1:] if n.func.id == "need" else n.args:
                out.update(id(x) for x in ast.walk(a))
    return out


def collect():
    plain, forms = {}, {}
    for f in sorted(glob.glob(os.path.join(ROOT, "**", "*.py"), recursive=True)):
        name = os.path.relpath(f, ROOT)
        if name.endswith("i18n.py"):
            continue
        with open(f, encoding="utf-8") as h:
            tree = ast.parse(h.read())
        skip = _skip(tree)
        for n in ast.walk(tree):
            if isinstance(n, ast.JoinedStr):
                s = template(n)
                if CYR.search(s) and id(n) not in skip:
                    forms.setdefault(s, name)
                skip.update(id(x) for x in n.values if isinstance(x, ast.Constant))
        for n in ast.walk(tree):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in skip and CYR.search(n.value) and n.value not in KEEP:
                plain.setdefault(n.value, name)
    return plain, forms
