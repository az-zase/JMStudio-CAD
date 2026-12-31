import json
import math
from dataclasses import dataclass, field

import numpy as np

SCHEMA_VERSION = 1
REGISTRY = {}

CATEGORIES = [
    ("RING", "Кольца"), ("EARRING", "Серьги"), ("PENDANT", "Подвески"), ("CHAIN", "Цепи и браслеты"),
    ("FINDING", "Замки и соединения"), ("SETTING", "Закрепки"), ("ART", "Художественные формы"),
    ("ORNAMENT", "Орнаменты"), ("DISTRIBUTION", "Распределение"), ("PRODUCTION", "Производство"),
]


@dataclass(frozen=True)
class P:
    key: str
    label: str
    kind: str
    default: object = None
    lo: float = 0.0
    hi: float = 1000.0
    unit: str = ""
    desc: str = ""
    items: tuple = ()
    group: str = "Основные"
    when: object = ()

    def visible(self, get):
        if callable(self.when):
            return bool(self.when(get))
        return all(vals(get(k)) if callable(vals) else get(k) in vals for k, vals in self.when)


def mm(key, label, d, lo, hi, group="Основные", desc="", when=()):
    return P(key, label, "FLOAT", d, lo, hi, "mm", desc, group=group, when=when)


def deg(key, label, d, lo, hi, group="Основные", desc="", when=()):
    return P(key, label, "FLOAT", d, lo, hi, "deg", desc, group=group, when=when)


def num(key, label, d, lo, hi, group="Основные", desc="", when=()):
    return P(key, label, "FLOAT", d, lo, hi, "", desc, group=group, when=when)


def pct(key, label, d, lo, hi, group="Основные", desc="", when=()):
    return P(key, label, "FLOAT", d, lo, hi, "pct", desc, group=group, when=when)


def cnt(key, label, d, lo, hi, group="Основные", desc="", when=()):
    return P(key, label, "INT", d, lo, hi, "", desc, group=group, when=when)


def flag(key, label, d, group="Основные", desc="", when=()):
    return P(key, label, "BOOL", d, desc=desc, group=group, when=when)


def enum(key, label, items, d=None, group="Основные", desc="", when=()):
    items = tuple((i[0], i[1], i[2] if len(i) > 2 else "") for i in items)
    return P(key, label, "ENUM", d or items[0][0], desc=desc, items=items, group=group, when=when)


def src(key, label, kind, group="Источник", desc="", when=()):
    return P(key, label, kind, "" if kind == "IMAGE" else None, desc=desc, group=group, when=when)


@dataclass
class Anchor:
    matrix: np.ndarray
    w: float
    l: float
    cut: str = "ROUND"


@dataclass
class Build:
    solids: list = field(default_factory=list)
    holders: list = field(default_factory=list)
    cutters: list = field(default_factory=list)
    notches: list = field(default_factory=list)
    anchors: list = field(default_factory=list)
    instances: list = field(default_factory=list)
    units: list = field(default_factory=list)
    info: dict = field(default_factory=dict)
    warnings: list = field(default_factory=list)
    loose: bool = False
    keep: dict = field(default_factory=dict)
    moves: dict = field(default_factory=dict)
    removed: dict = field(default_factory=dict)

    def add(self, name, *meshes):
        self.solids += [(name, m) for m in meshes]
        return self

    def repeat(self, parts, mats):
        from .geometry import tile
        i = len(self.solids)
        for name, m in parts:
            self.add(name, tile(m, mats))
        self.units.append((range(i, len(self.solids)), [m for _n, m in parts], np.asarray(mats, float)))
        return self

    def hold(self, name, *meshes):
        self.holders += [(name, m) for m in meshes]
        return self

    def mesh(self):
        from .geometry import MeshData
        return MeshData.merge([m for _, m in self.solids])

    def holder_mesh(self):
        from .geometry import MeshData
        return MeshData.merge([m for _, m in self.holders])

    def cutter_mesh(self):
        from .geometry import MeshData
        return MeshData.merge(self.cutters)

    def notch_mesh(self):
        from .geometry import MeshData
        return MeshData.merge(self.notches)


def curve_points(sources, key):
    c = sources.get(key)
    return np.asarray(c[0][0], float) if c else None


class Quality:
    def __init__(self, final=True, detail=0.0):
        self.final = final
        self.k = detail or (1.0 if final else 0.45)

    def n(self, count, lo=6, even=False):
        v = max(lo, int(round(count * self.k)))
        return v + v % 2 if even else v


@dataclass
class Generator:
    id: str
    label: str
    category: str
    desc: str
    params: tuple
    build: object
    presets: tuple = ()
    heavy: bool = False
    status: str = ""

    def param(self, key):
        return next((p for p in self.params if p.key == key), None)

    def defaults(self):
        return {p.key: p.default for p in self.params}


def generator(id, label, category, params, desc="", presets=(), heavy=False, status=""):
    def deco(fn):
        keys = [p.key for p in params]
        if len(keys) != len(set(keys)):
            raise ValueError(f"{id}: повторяющиеся параметры")
        REGISTRY[id] = Generator(id, label, category, desc or label, tuple(params), fn, tuple(presets), heavy, status)
        return fn
    return deco


def clean(gen, values):
    out, notes = {}, []
    for p in gen.params:
        v = values.get(p.key, p.default)
        try:
            if p.kind == "FLOAT":
                v = float(v)
                if not math.isfinite(v):
                    raise ValueError
                c = min(max(v, p.lo), p.hi)
            elif p.kind == "INT":
                v = int(v)
                c = int(min(max(v, p.lo), p.hi))
            elif p.kind == "BOOL":
                c = v = bool(v)
            elif p.kind == "ENUM":
                c = v if v in {i[0] for i in p.items} else p.default
            elif p.kind in ("STR", "IMAGE"):
                c = v = str(v if v is not None else "")
            else:
                c = v
        except (TypeError, ValueError):
            c = p.default
        if c != v:
            notes.append(f"«{p.label}»: значение {v} вне допустимого, принято {c}")
        out[p.key] = c
    return out, notes


def run(gen_id, values=None, final=True, sources=None, detail=0.0):
    gen = REGISTRY[gen_id]
    p, notes = clean(gen, {**gen.defaults(), **(values or {})})
    b = gen.build(p, Quality(final, detail), sources or {})
    b.warnings = notes + b.warnings
    return b


def to_document(items):
    return {"format": "jewelmaker-params", "version": SCHEMA_VERSION, "items": items}


def migrate(doc):
    if not isinstance(doc, dict) or doc.get("format") != "jewelmaker-params":
        raise ValueError("Это не файл параметров Jewelmaker")
    ver = int(doc.get("version", 0))
    if ver > SCHEMA_VERSION:
        raise ValueError(f"Файл создан более новой версией (формат {ver}), обновите аддон")
    items = []
    for it in doc.get("items", []):
        if it.get("generator") not in REGISTRY:
            continue
        gen = REGISTRY[it["generator"]]
        vals, _ = clean(gen, {k: v for k, v in it.get("params", {}).items() if gen.param(k)})
        items.append({**it, "params": vals})
    return {"format": "jewelmaker-params", "version": SCHEMA_VERSION, "items": items}


def dumps(items):
    return json.dumps(to_document(items), ensure_ascii=False, indent=2)
