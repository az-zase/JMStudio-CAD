import json
import os
import re

import bpy

LANGUAGES = (("AUTO", "Авто / Auto", "По языку Blender и системы / Follows Blender and the system"),
             ("ru", "Русский", "Русский интерфейс"), ("en", "English", "English interface"))
CYR = re.compile("[А-Яа-яЁё]")
UNITS = tuple((re.compile(rf"(?<=[\d)]) {a}(?![А-Яа-яЁё])"), " " + b) for a, b in (
    ("мм", "mm"), ("г/см³", "g/cm³"), ("г", "g"), (r"шт\.", "pcs"), (r"кар\.", "ct"), ("с", "s"), ("КБ", "KB")))
SEPARATORS = ("\n", "  ", " · ", " | ", "; ", ". ", ": ", ", ", " - ", " / ", " → ", " ")
BRACKET = re.compile(r"(.+?) \((.+)\)([.:]?)", re.S)
NUMBER = re.compile(r"(\d+\.\s+)(.+)", re.S)
COUNT = re.compile(r"(.+)( [\d.,]+)", re.S)

lang = "ru"
_strings, _patterns, _cache = {}, [], {}
missing = set()


def detect():
    v = getattr(bpy.context.preferences.view, "language", "DEFAULT")
    if v.startswith("ru"):
        return "ru"
    if v not in ("DEFAULT", "en_US", ""):
        return "en"
    try:
        import ctypes
        return "ru" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x19 else "en"
    except (ImportError, AttributeError, OSError):
        return "ru" if os.environ.get("LC_ALL", os.environ.get("LANG", "")).startswith("ru") else "en"


def use(code):
    global lang
    lang = detect() if code == "AUTO" else code
    _strings.clear()
    _patterns.clear()
    _cache.clear()
    missing.clear()
    if lang == "ru":
        return
    with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "locale", lang + ".json"), encoding="utf-8") as f:
        d = json.load(f)
    _strings.update(d["strings"])
    for a, b in d["strings"].items():
        _strings.setdefault(a.strip(" ,;.:"), b.strip(" ,;.:"))
        if a.strip().startswith("(") and a.strip().endswith(")"):
            _strings.setdefault(a.strip(" ()"), b.strip(" ()"))
    for a, b in sorted(d["patterns"].items(), key=lambda x: -len(CYR.findall(x[0]))):
        for x, y in {(a, b), (a.strip(" ,;.:"), b.strip(" ,;.:"))}:
            parts = x.split("{}")
            rx = "".join(re.escape(p) + ("" if i == len(parts) - 1 else "(.*)" if i == len(parts) - 2 else "(.*?)") for i, p in enumerate(parts))
            _patterns.append((re.compile(rx, re.S), y))


def tr(text):
    if lang == "ru" or not isinstance(text, str) or not CYR.search(text):
        return text
    out = _cache.get(text)
    if out is None:
        if len(_cache) > 6000:
            _cache.clear()
        out = _cache[text] = _find(text)
        if CYR.search(out):
            missing.add(text)
    return out


def _find(s, depth=0):
    if not CYR.search(s):
        return s
    if s in _strings:
        return _strings[s]
    a = s.strip()
    if a != s:
        i = s.index(a)
        return s[:i] + _find(a, depth) + s[i + len(a):]
    best = None
    for rx, b in _patterns:
        m = rx.fullmatch(s)
        if m:
            it = iter([_find(g, depth + 1) for g in m.groups()])
            t = re.sub(r"\{\}", lambda _m: next(it), b)
            if not CYR.search(t):
                return t
            if best is None or len(CYR.findall(t)) < len(CYR.findall(best)):
                best = t
    if s[-1] in ".:!…" and s[:-1] in _strings:
        return _strings[s[:-1]] + s[-1]
    if s[0] in "«(" and s[-1] in "»)":
        return ("“" if s[0] == "«" else s[0]) + _find(s[1:-1], depth) + ("”" if s[-1] == "»" else s[-1])
    low = s[0].swapcase() + s[1:]
    if low in _strings:
        t = _strings[low]
        return t[0].swapcase() + t[1:]
    u = s
    for rx, x in UNITS:
        u = rx.sub(x, u)
    if best is None or len(CYR.findall(u)) < len(CYR.findall(best)):
        best = u
    if depth < 7:
        for t in _splits(s, depth):
            if not CYR.search(best):
                break
            if len(CYR.findall(t)) < len(CYR.findall(best)):
                best = t
    return best


def _splits(s, depth):
    m = NUMBER.fullmatch(s)
    if m:
        yield m[1] + _find(m[2], depth + 1)
    m = COUNT.fullmatch(s)
    if m:
        yield _find(m[1], depth + 1) + m[2]
    a, sep, b = s.partition(": ")
    if sep:
        yield _find(a, depth + 1) + sep + _find(b, depth + 1)
    for sep in SEPARATORS[:3]:
        if sep in s:
            yield sep.join(_find(x, depth + 1) for x in s.split(sep))
    m = BRACKET.fullmatch(s)
    if m:
        yield f"{_find(m[1], depth + 1)} ({_find(m[2], depth + 1)}){m[3]}"
    for sep in SEPARATORS[3:]:
        if sep in s:
            t = sep.join(_find(x, depth + 1) for x in s.split(sep))
            if sep != " " or not CYR.search(t):
                yield t


def say(op, kind, text):
    op.report(kind, tr(text))


def _plain(x):
    return object.__getattribute__(x, "_o") if isinstance(x, (Layout, _View)) else x


class Layout:
    __slots__ = ("_o",)
    NEST = {"row", "column", "box", "split", "column_flow", "grid_flow", "menu_pie"}

    def __init__(self, o):
        object.__setattr__(self, "_o", o)

    def __setattr__(self, k, v):
        setattr(self._o, k, v)

    def __getattr__(self, k):
        f = getattr(self._o, k)
        if not callable(f):
            return f

        def call(*a, **kw):
            a, kw = [_plain(x) for x in a], {k: _plain(x) for k, x in kw.items()}
            for x in ("text", "heading"):
                if x in kw:
                    kw[x] = tr(kw[x])
            r = f(*a, **kw)
            if k in self.NEST:
                return Layout(r)
            if k == "panel":
                return Layout(r[0]), Layout(r[1]) if r[1] is not None else None
            return r
        return call


class _View:
    def __init__(self, o):
        object.__setattr__(self, "_o", o)

    @property
    def layout(self):
        return Layout(self._o.layout)

    def __getattr__(self, k):
        return getattr(self._o, k)

    def __setattr__(self, k, v):
        setattr(self._o, k, v)


def _property(p):
    kw = dict(p.keywords)
    for k in ("name", "description"):
        if k in kw:
            kw[k] = tr(kw[k])
    if isinstance(kw.get("items"), (tuple, list)):
        kw["items"] = [(i[0], tr(i[1]), tr(i[2]), *i[3:]) for i in kw["items"]]
    return p.function(**kw)


def localize(cls):
    for c in cls.__mro__:
        if not c.__module__.startswith(__package__.rsplit(".", 1)[0]):
            continue
        d = c.__dict__
        if "_jms_source" not in d:
            c._jms_source = {"bl_label": d.get("bl_label"), "bl_description": d.get("bl_description"), "draw": d.get("draw"), "description": d.get("description"),
                             "props": {k: v for k, v in getattr(c, "__annotations__", {}).items() if hasattr(v, "keywords")}}
        s = c.__dict__["_jms_source"]
        for k in ("bl_label", "bl_description"):
            if s[k] is not None:
                setattr(c, k, tr(s[k]))
        for k, v in s["props"].items():
            c.__annotations__[k] = v if lang == "ru" else _property(v)
        if s["draw"] is not None:
            c.draw = s["draw"] if lang == "ru" else _drawer(s["draw"])
        if s["description"] is not None:
            c.description = s["description"] if lang == "ru" else _tip(s["description"].__func__)


def _drawer(fn):
    def draw(self, context):
        return fn(_View(self), context)
    return draw


def _tip(fn):
    @classmethod
    def description(cls, context, properties):
        return tr(fn(cls, context, properties))
    return description
