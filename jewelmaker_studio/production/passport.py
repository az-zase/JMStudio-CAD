import csv
import html
import json
import os
import time

import bpy
import numpy as np

from ..core.i18n import tr
from ..core import analysis as an
from ..core import compat, project, sampling, sizes, unite
from ..core import object_manager as om
from ..core.report import PASSPORTS, text_block
from ..gems import library
from . import materials

UNIT = {"mm": " мм", "deg": "°", "pct": " %"}
JOURNAL = ("Дата", "Название", "Тип", "Размер", "Габарит, мм", "Металл", "Масса, г", "Камней", "Карат", "Файл Blender", "Файл экспорта")


def _fmt(p, v):
    if p.kind == "BOOL":
        return "да" if v else "нет"
    if p.kind == "ENUM":
        return next((n for i, n, _ in p.items if i == v), str(v))
    if p.kind == "FLOAT":
        return f"{v:.3f}".rstrip("0").rstrip(".") + UNIT.get(p.unit, "")
    if p.kind in ("CURVE", "OBJECT", "COLLECTION", "FONT"):
        return v.name if v is not None else "не выбрано"
    if p.kind == "GEMS":
        return f"{len(v)} шт."
    return str(v)


def parameters(ob):
    
    vals, grp, out = om.read_values(ob), om.group_of(ob), {}
    for p in om.generator_of(ob).params:
        if p.visible(lambda k: getattr(grp, k)):
            out.setdefault(p.group, []).append((p.label, _fmt(p, vals[p.key])))
    return list(out.items())


def collect(context, ob, s, deep=True):
    
    root = unite.root_of(ob)
    context.view_layer.update()
    dg = context.evaluated_depsgraph_get()
    fam = om.product_family(root)
    metal, gems = [], []
    for o in fam:
        if sampling.is_gem(o):
            gems.append(o)
        elif om.is_metal(o):
            v, t = sampling.object_arrays(o, dg)
            if len(t):
                metal.append((o, v, t))
    for o in fam:
        if om.is_product(o) and o.jms.generator == "setting_gems":
            gems += [g for g in om.read_values(o)["gems"] if g not in gems]
    d = {"title": root.name, "date": time.strftime("%d.%m.%Y %H:%M"), "addon": compat.addon_version(), "blender": compat.version_text(),
         "file": os.path.basename(bpy.data.filepath) or "проект не сохранён", "sections": [], "tables": [], "warnings": [], "items": []}
    gen = om.generator_of(root) if om.is_product(root) else None
    d["type"] = gen.label if gen else "Сетка"
    d["quality"] = {"FINAL": "Final", "PREVIEW": "Preview"}.get(root.jms.quality, "-")
    sec = d["sections"]
    main = [("Тип", d["type"]), ("Построение", d["quality"])]
    size = ""
    if gen and gen.category == "RING":
        vals = om.read_values(root, True)
        if "size" in vals:
            dia = sizes.to_diameter(vals.get("size_system", "RU"), vals["size"])
            size = sizes.summary(dia)
            main += [("Размер кольца", size), ("Внутренний диаметр", f"{dia:.2f} мм"), ("Длина окружности", f"{dia * np.pi:.2f} мм")]
    d["ring_size"] = size
    d["mass"], d["metal"], d["volume"], d["bbox"], d["carats"], d["gems"] = 0.0, materials.get(root.jms.metal)["name"], 0.0, (0, 0, 0), 0.0, len(gems)
    if metal:
        from .checks import merged
        inv = np.linalg.inv(sampling.world(root))
        v, t = merged(metal)
        lv = v @ inv[:3, :3].T + inv[:3, 3]
        e = np.ptp(lv, axis=0) * np.linalg.norm(sampling.world(root)[:3, :3], axis=0)
        d["bbox"] = tuple(round(float(x), 3) for x in e)
        main.append(("Габарит (X x Y x Z)", f"{e[0]:.2f} x {e[1]:.2f} x {e[2]:.2f} мм"))
        vw, tw, _ = an.topology(v, t)
        r = an.edge_report(tw)
        closed = r["boundary"] == 0 and r["nonmanifold"] == 0
        sec.append(("Изделие", main))
        if closed:
            vol = an.union_volume(vw, tw)
            a = materials.get(root.jms.metal)
            _n, ar = an.tri_normals(vw, tw)
            d["volume"], d["mass"] = vol, vol * a["density"] / 1000
            k = 1 / (1 - s.shrink / 100)
            m = [("Сплав", a["name"]), ("Объём", f"{vol:.2f} мм³"), ("Масса без камней", f"{d['mass']:.3f} г"), ("Площадь поверхности", f"{ar.sum():.1f} мм²"),
                 ("Масса восковки", f"{vol * k ** 3 * materials.get('WAX')['density'] / 1000:.3f} г (с усадкой {s.shrink:.2f} %)")]
            if a["price"]:
                m.append(("Стоимость металла", f"{d['mass'] * a['price']:.2f}"))
            sec.append(("Металл", m))
            d["tables"].append(("Масса в других сплавах", ("Сплав", "Плотность, г/см³", "Масса, г"),
                                [(x["name"], f"{x['density']:.2f}", f"{vol * x['density'] / 1000:.3f}") for key, x in materials.library().items() if key != "WAX"]))
        else:
            d["warnings"].append("Сетка не замкнута: объём и масса не рассчитаны")
        tech = [("Усадка", f"{s.shrink:.2f} %"), ("Масштаб мастер-модели", f"x{1 / (1 - s.shrink / 100):.4f}")]
        if deep:
            f, th, _c = an.thickness(vw, tw, 2500)
            ok = np.isfinite(th) & ~an.sharp_mask(vw, tw, f)
            if ok.any():
                tech += [("Наименьшая толщина", f"{th[ok].min():.2f} мм"), ("Толщина, медиана", f"{np.median(th[ok]):.2f} мм")]
        tech += [("Сетка", f"{len(v)} вершин, {len(t)} треугольников"), ("Замкнутость", "да" if closed else "нет")]
        sec.append(("Производство", tech))
    else:
        sec.append(("Изделие", main))
    if gems:
        tb = library.table(gems)
        d["carats"] = float(sum(x[2] for x in tb))
        d["tables"].append((f"Камни: {len(gems)} шт., {d['carats']:.3f} карат", ("Камень", "Огранка", "Размер, мм", "Высота, мм", "Штук", "Карат за штуку", "Карат всего"),
                            [(g["stone_name"], g["cut_name"], f"{g['w']:.2f} x {g['l']:.2f}", f"{g['h']:.2f}", str(n), f"{g['ct']:.4f}", f"{ct:.3f}") for g, n, ct in tb]))
    for o in fam:
        if not om.is_product(o):
            continue
        name = o.name if o != root else "Параметры"
        for gr, rows in parameters(o):
            sec.append((f"{name}: {gr.lower()}" if o != root else f"Параметры: {gr.lower()}", rows))
        try:
            info = json.loads(o.jms.info or "{}")
        except ValueError:
            info = {}
        if info:
            sec.append(("Расчётные данные" + ("" if o == root else f": {o.name}"), list(info.items())))
        d["warnings"] += [w for w in o.jms.warnings.split("\n") if w]
        d["items"].append(project.describe(o))
    d["warnings"] = [tr(w) for w in dict.fromkeys(d["warnings"])]
    d["type"], d["metal"], d["file"] = tr(d["type"]), tr(d["metal"]), tr(d["file"])
    d["sections"] = [(tr(n), [(tr(a), tr(str(b))) for a, b in rows]) for n, rows in sec]
    d["tables"] = [(tr(n), tuple(tr(h) for h in head), [tuple(tr(str(c)) for c in r) for r in rows]) for n, head, rows in d["tables"]]
    return d


def to_text(d):
    out = [tr(f"ТЕХНИЧЕСКИЙ ПАСПОРТ: {d['title']}"), tr(f"{d['date']}, проект: {d['file']}, Jewel Maker Studio CAD {d['addon']}, Blender {d['blender']}"), "=" * 64]
    for name, rows in d["sections"]:
        out += ["", name.upper()] + [f"  {a}: {b}" for a, b in rows]
    for name, head, rows in d["tables"]:
        w = [max(len(str(x[i])) for x in [head] + rows) for i in range(len(head))]
        out += ["", name.upper()] + ["  " + "  ".join(str(c).ljust(k) for c, k in zip(x, w)).rstrip() for x in [head] + rows]
    if d["warnings"]:
        out += ["", tr("ЗАМЕЧАНИЯ")] + ["  - " + w for w in d["warnings"]]
    return "\n".join(out) + "\n"


CSS = """body{font:12pt/1.45 "Times New Roman",Times,serif;color:#111;background:#fff;max-width:190mm;margin:12mm auto;padding:0 6mm;text-align:justify}
h1{font-size:18pt;margin:0 0 2mm}h2{font-size:13pt;margin:7mm 0 2mm;border-bottom:1px solid #999}p.m{color:#444;margin:0}
table{border-collapse:collapse;width:100%;text-align:left}td,th{border:1px solid #bbb;padding:1.2mm 2mm;vertical-align:top}th{background:#f1f1f1}
td.k{width:45%;color:#333}tr{page-break-inside:avoid}li{margin:1mm 0}@media print{body{margin:0;max-width:none}}"""


def to_html(d):
    e = html.escape
    out = [tr(f"<!DOCTYPE html><html lang=\"ru\"><head><meta charset=\"utf-8\"><title>{e(d['title'])}: паспорт</title><style>{CSS}</style></head><body>"),
           tr(f"<h1>Технический паспорт: {e(d['title'])}</h1><p class=\"m\">{e(d['date'])}, проект: {e(d['file'])}, Jewel Maker Studio CAD {e(d['addon'])}, Blender {e(d['blender'])}</p>")]
    first = [x for x in d["sections"] if not x[0].startswith((tr("Параметры"), tr("Расчётные"))) and ": " not in x[0]]
    rest = [x for x in d["sections"] if x not in first]

    def kv(name, rows):
        return f"<h2>{e(name)}</h2><table>" + "".join(f"<tr><td class=\"k\">{e(str(a))}</td><td>{e(str(b))}</td></tr>" for a, b in rows) + "</table>"
    out += [kv(*x) for x in first]
    for name, head, rows in d["tables"]:
        out.append(f"<h2>{e(name)}</h2><table><tr>" + "".join(f"<th>{e(h)}</th>" for h in head) + "</tr>"
                   + "".join("<tr>" + "".join(f"<td>{e(str(c))}</td>" for c in r) + "</tr>" for r in rows) + "</table>")
    out += [kv(*x) for x in rest]
    if d["warnings"]:
        out.append(tr("<h2>Замечания</h2><ul>") + "".join(f"<li>{e(w)}</li>" for w in d["warnings"]) + "</ul>")
    out.append(tr("<p class=\"m\">Плотности и показатели камней справочные. Масса рассчитана по модели без литников и потерь.</p></body></html>"))
    return "".join(out)


def text_name(ob):
    return tr("Паспорт: ") + ob.name


def store(context, ob, s, deep=False):
    
    d = collect(context, ob, s, deep)
    tx = text_block(PASSPORTS, d["title"])
    tx.clear()
    tx.write(to_text(d))
    return d


def save(d, base):
    
    base = os.path.splitext(base)[0]
    p = [base + tr("_паспорт.html"), base + tr("_паспорт.json")]
    with open(p[0], "w", encoding="utf-8") as f:
        f.write(to_html(d))
    doc = {k: v for k, v in d.items() if k != "items"}
    from ..core import params as pr
    doc["parameters"] = pr.to_document(d["items"])
    with open(p[1], "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2, default=str)
    return p


def journal_path():
    return os.path.join(project.user_dir(), tr("журнал_моделей.csv"))


def log(d, exported=""):
    
    p = journal_path()
    new = not os.path.isfile(p)
    with open(p, "a", encoding="utf-8-sig" if new else "utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";")
        if new:
            w.writerow([tr(x) for x in JOURNAL])
        w.writerow([d["date"], d["title"], d["type"], d["ring_size"], " x ".join(f"{x:.2f}" for x in d["bbox"]), d["metal"], f"{d['mass']:.3f}".replace(".", ","),
                    d["gems"], f"{d['carats']:.3f}".replace(".", ","), bpy.data.filepath, exported])
    return p
