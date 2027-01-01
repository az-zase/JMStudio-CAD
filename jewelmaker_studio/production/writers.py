import os
import struct
import zipfile
from xml.sax.saxutils import escape

import numpy as np

from ..core.analysis import tri_normals


def _drop_degenerate(v, t):
    _, a = tri_normals(v, t)
    return t[a > 1e-14]


def write_stl(path, v, t):
    t = _drop_degenerate(v, t)
    if not len(t):
        raise ValueError("Нет граней для записи")
    n, _ = tri_normals(v, t)
    rec = np.zeros(len(t), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    rec["n"], rec["v"] = n, v[t]
    with open(path, "wb") as f:
        f.write(b"Jewel Maker Studio CAD, units: mm".ljust(80, b" "))
        f.write(struct.pack("<I", len(t)))
        f.write(rec.tobytes())
    return len(t)


def read_stl(path):
    with open(path, "rb") as f:
        f.seek(80)
        n = struct.unpack("<I", f.read(4))[0]
        raw = f.read()
    if len(raw) != n * 50:
        raise ValueError("Размер файла STL не соответствует числу граней")
    return np.frombuffer(raw, dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])["v"].astype(float)


def write_obj(path, items):
    base = 1
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("# Jewel Maker Studio CAD, units: mm\n")
        for name, v, t in items:
            t = _drop_degenerate(v, t)
            f.write(f"o {name.replace(' ', '_')}\n")
            f.write("".join(f"v {x:.6f} {y:.6f} {z:.6f}\n" for x, y, z in v))
            f.write("".join(f"f {a} {b} {c}\n" for a, b, c in t + base))
            base += len(v)
    return sum(len(i[2]) for i in items)


def write_3mf(path, items):
    out, build = [], []
    for i, (name, v, t) in enumerate(items, 1):
        t = _drop_degenerate(v, t)
        vs = "".join(f'<vertex x="{x:.6f}" y="{y:.6f}" z="{z:.6f}"/>' for x, y, z in v)
        ts = "".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in t)
        out.append(f'<object id="{i}" type="model" name="{escape(name, {chr(34): "&quot;"})}"><mesh><vertices>{vs}</vertices><triangles>{ts}</triangles></mesh></object>')
        build.append(f'<item objectid="{i}"/>')
    model = ('<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="ru" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">'
             f'<metadata name="Application">Jewel Maker Studio CAD</metadata><resources>{"".join(out)}</resources><build>{"".join(build)}</build></model>')
    types = ('<?xml version="1.0" encoding="UTF-8"?>\n<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
             '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8"?>\n<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", types)
        z.writestr("_rels/.rels", rels)
        z.writestr("3D/3dmodel.model", model)
    return sum(len(i[2]) for i in items)


def verify(path, v, t, tol=1e-3):
    if os.path.getsize(path) < 134:
        raise ValueError("Файл пуст")
    r = read_stl(path).reshape(-1, 3)
    if np.abs(r.min(0) - v[t].reshape(-1, 3).min(0)).max() > tol or np.abs(r.max(0) - v[t].reshape(-1, 3).max(0)).max() > tol:
        raise ValueError("Габариты в файле не совпадают с моделью")
    return len(r) // 3
