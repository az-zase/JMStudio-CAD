import os

import bpy
import numpy as np

from ..core import analysis as an
from ..core import compat
from ..core import object_manager as om
from ..core import sampling, solid, unite
from ..core.geometry import MeshData
from ..core.math_utils import GeometryError
from ..core.report import Report
from . import checks, writers

EXT = {"STL": ".stl", "3MF": ".3mf", "OBJ": ".obj", "FBX": ".fbx", "BLEND": ".blend"}


def scope_objects(context, s):
    if s.exp_scope == "SELECTED":
        return list(context.selected_objects)
    if s.exp_scope == "PRODUCT":
        out = []
        for o in context.selected_objects or ([context.object] if context.object else []):
            if o.type == "MESH":
                out += [x for x in om.product_family(o) if x not in out]
            elif om.is_product(o):
                out += [x for x in om.children_by_role(o, "INSTANCE") if x not in out]
        return out
    if s.exp_scope == "COLLECTION":
        return list(context.collection.all_objects)
    return [o for o in context.scene.objects if o.visible_get() or o.jms.role == ""]


def unit_factor(context, s):
    if s.exp_units == "BU":
        return 1.0
    u = context.scene.unit_settings
    return u.scale_length * 1000 if u.system != "NONE" else 1.0


def collect(context, s, rep):
    objs = [o for o in scope_objects(context, s) if o.type == "MESH" and (om.is_metal(o) or s.exp_gems and sampling.is_gem(o))]
    if not objs:
        raise ValueError("Нечего экспортировать: выделите изделие")
    objs, notes = unite.ensure(context, objs)
    for n in notes:
        rep.warn(n)
    alone = [o for o in objs if om.is_product(o) and o.jms.quality != "FINAL"]
    items = []
    for o in alone:
        r = unite.surface(context, [o], np.eye(4), s.fin_level, s.fin_fillet)
        items.append((o, r.verts, r.triangles()))
    for o in objs:
        if unite.is_united(o):
            rep.info(f"{o.name}: готовая модель единой сеткой, ячейка {unite.info(o).get('step', 0):.2f} мм")
    context.view_layer.update()
    dg = context.evaluated_depsgraph_get()
    for o in objs:
        if o in alone or alone and o.jms.role in {"HOLDER", "PART"} and o.jms.owner in alone:
            continue
        v, t = sampling.object_arrays(o, dg, evaluated=s.exp_modifiers)
        if len(t):
            items.append((o, v, t))
    if not items:
        raise ValueError("У выбранных объектов нет поверхности")
    k = unit_factor(context, s)
    if s.exp_shrink:
        k /= 1 - s.shrink / 100
        rep.info(f"Учтена усадка {s.shrink:.2f} %: масштаб x{k:.4f}")
    allv = np.vstack([i[1] for i in items])
    lo, hi = allv.min(0), allv.max(0)
    shift = {"KEEP": np.zeros(3), "CENTER": -(lo + hi) / 2, "FLOOR": -np.array([(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]])}[s.exp_place]
    return [(o, (v + shift) * k, t) for o, v, t in items]


def fuse(items, rep, s):
    metal = [i for i in items if om.is_metal(i[0])]
    rest = [i for i in items if not om.is_metal(i[0])]
    if len(metal) < 2:
        return items
    _n, h, points, worst = unite.LEVELS[s.fin_level]
    try:
        r = solid.assemble([solid.Group([MeshData(*an.topology(v, t)[:2])]) for _, v, t in metal], h, s.fin_fillet, points=points)
        if r.info["open"] <= .004 and r.info["step"] <= worst:
            rep.ok(f"Детали слиты в одну ровную поверхность, отдельных кусков {r.info['pieces']}")
            return [(metal[0][0], r.verts, r.triangles())] + rest
    except GeometryError:
        pass
    parts = []
    for _, v, t in metal:
        vw, tw, _ = an.topology(v, t)
        parts.append(("", MeshData(vw, tw)))
    notes = []
    m = om.try_fuse(parts, notes)
    for n in notes:
        rep.warn(n)
    if not notes:
        rep.ok("Детали сплавлены в одну оболочку")
    return [(metal[0][0], m.verts, m.tris())] + rest if metal else items


def export(context, path, s):
    rep = Report("Экспорт " + s.exp_format)
    root, _ = os.path.splitext(bpy.path.abspath(path))
    if not os.path.basename(root):
        raise ValueError("Укажите имя файла")
    ext = EXT[s.exp_format]
    os.makedirs(os.path.dirname(root) or ".", exist_ok=True)
    if s.exp_format == "BLEND":
        bpy.ops.wm.save_as_mainfile(filepath=root + ext, copy=True)
        if not os.path.isfile(root + ext):
            raise ValueError("Blender не сохранил файл проекта")
        return rep.ok(f"Проект сохранён: {root + ext}"), [root + ext]
    items = collect(context, s, rep)
    if s.exp_check:
        checks.check_geometry(items, rep, marks=False)
    if s.exp_fuse and len(items) and s.exp_format != "FBX":
        items = fuse(items, rep, s)
    files = []
    if s.exp_format == "FBX":
        files.append(_fbx(context, root + ext, items, s, rep))
    else:
        jobs = [(root + "_" + bpy.path.clean_name(o.name), [(o, v, t)]) for o, v, t in items] if s.exp_split else [(root, items)]
        for p, it in jobs:
            named = [(o.name, v, t) for o, v, t in it]
            if s.exp_format == "STL":
                v, t = checks.merged(it)
                writers.write_stl(p + ext, v, t)
                n = writers.verify(p + ext, v, t)
            elif s.exp_format == "OBJ":
                n = writers.write_obj(p + ext, named)
            else:
                n = writers.write_3mf(p + ext, named)
            if not os.path.getsize(p + ext):
                raise ValueError("Записан пустой файл")
            files.append(p + ext)
            rep.ok(f"{os.path.basename(p + ext)}: {n} треугольников, {os.path.getsize(p + ext) / 1024:.0f} КБ")
    allv = np.vstack([i[1] for i in items])
    e = np.ptp(allv, axis=0)
    rep.info(f"Габарит в файле: {e[0]:.3f} x {e[1]:.3f} x {e[2]:.3f} мм")
    u = context.scene.unit_settings
    if s.exp_units == "BU" and u.system != "NONE" and abs(u.scale_length - .001) > 1e-9:
        rep.warn("Масштаб сцены не равен 0.001: на экране размеры подписаны иначе, в файле 1 единица = 1 мм")
    return rep, files


def _fbx(context, path, items, s, rep):
    from ..core.scene_guard import SceneGuard, select_only
    for idn in ("wm.fbx_export", "export_scene.fbx"):
        r = compat.operator_rna(idn)
        if r is None:
            continue
        args = {"filepath": path}
        for k in ("export_selected_objects", "use_selection"):
            if k in r.properties:
                args[k] = True
        for k in ("apply_modifiers", "use_mesh_modifiers"):
            if k in r.properties:
                args[k] = s.exp_modifiers
        mod, fn = idn.split(".")
        with SceneGuard(context):
            select_only(context, [i[0] for i in items])
            getattr(getattr(bpy.ops, mod), fn)(**args)
        if not os.path.isfile(path) or not os.path.getsize(path):
            raise ValueError("Экспортёр FBX не создал файл")
        rep.ok(f"{os.path.basename(path)}: {os.path.getsize(path) / 1024:.0f} КБ")
        rep.warn("FBX пишется экспортёром Blender в исходном положении и масштабе объектов: усадка и сдвиг не применяются")
        return path
    raise ValueError("В этой сборке Blender нет экспортёра FBX: включите дополнение FBX format или выберите OBJ")
