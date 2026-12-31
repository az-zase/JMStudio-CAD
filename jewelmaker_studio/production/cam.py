import math
import os

import bpy
import numpy as np

from ..core.i18n import tr
from ..core import analysis as an
from ..core import compat, heightmap, sampling
from ..core import object_manager as om
from ..core import solid, unite
from ..core.geometry import MeshData, lathe
from ..core.math_utils import GeometryError, rot
from ..core.solid import inflate
from ..core.report import Report
from . import checks, materials, writers

SHRINK = {"AG": 2.2, "AU": 1.8}

PRESETS = {
    "WAX": {"cam_stock": .10, "cam_seats": "MARK", "cam_shrink_on": True, "tool_d": .3, "t_min": .7},
    "METAL": {"cam_stock": 0.0, "cam_seats": "MARK", "cam_shrink_on": False, "tool_d": .5, "t_min": .6},
}


def alloy_shrink(key):
    return SHRINK.get(key[:2])


def is_ring(ob):
    return om.is_product(ob) and om.generator_of(ob).category == "RING"


def root_of(ob):
    return unite.root_of(ob)


def through_modifiers(v, t, setup):
    me = bpy.data.meshes.new("JMS tmp cam")
    ob = bpy.data.objects.new("JMS tmp cam", me)
    res = None
    try:
        me.from_pydata(np.asarray(v).tolist(), [], np.asarray(t).tolist())
        me.update()
        bpy.context.scene.collection.objects.link(ob)
        setup(ob)
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        res = bpy.data.meshes.new_from_object(ob.evaluated_get(dg), depsgraph=dg)
        return sampling.mesh_arrays(res)
    finally:
        bpy.data.objects.remove(ob, do_unlink=True)
        for m in (me, res):
            if m is not None:
                bpy.data.meshes.remove(m)


def _seat_modifiers(objs):
    return [m for o in objs for m in o.modifiers if m.type == "BOOLEAN" and (m.name == om.MOD_CUT or m.name.startswith(om.CUT))]


def _anchors(objs):
    out = []
    for o in objs:
        if not om.is_product(o):
            continue
        gen, vals = om.generator_of(o), om.read_values(o)
        M = sampling.world(o)
        if gen.id == "setting_gems":
            left = set(om.build_of(o)[0].keep["S"])
            for i, g in enumerate(vals["gems"]):
                if i not in left:
                    continue
                m, q = sampling.measured_gem(g, np.eye(4))
                out.append((m, float(q.size.min()), q.girdle))
        else:
            b, raw, _st = om.build_of(o, vals=vals)
            left = set(b.keep["S"]) if len(raw.cutters) == len(raw.anchors) else set(range(len(raw.anchors)))
            if b.cutters:
                out += [(M @ a.matrix, float(min(a.w, a.l)), 0.0) for i, a in enumerate(raw.anchors) if i in left]
    return out


def gather(context, ob, seats, rep, grow=0.0):
    root = root_of(ob)
    fam = unite.members(root)
    sprues = [o for o in fam if o.jms.generator == "sprue"]
    if sprues and ob.jms.generator != "sprue":
        fam = [o for o in fam if o not in sprues]
        rep.info("Литник в сетку для станка не включён: на восковку его ставят отдельно")
    s = context.scene.jms
    if seats == "KEEP" and not sprues and not grow:
        for n in [] if unite.is_united(root) else unite.make(context, root):
            rep.warn(n)
        if unite.is_united(root):
            i = unite.info(root)
            rep.ok(f"Единая ровная сетка: ячейка {i.get('step', 0):.2f} мм, кусков {i.get('pieces', 1)}")
            return sampling.object_arrays(root)
    marks = []
    if seats == "MARK":
        for m, d, _g in _anchors(fam):
            r = min(.35, d * .25)
            marks.append(lathe([(r * 1.6, r * .6), (r, 0), (.02, -r)], 24).transformed(m))
    try:
        r = unite.surface(context, fam, np.eye(4), s.fin_level, s.fin_fillet, seats == "KEEP", marks, grow=grow)
    except GeometryError as e:
        rep.warn(f"Единая сетка не построена: {e}. Детали соединены обычным булевым сложением")
        v, t = _old_gather(context, fam, seats, rep)
        return inflate(v, t, grow) if grow else (v, t)
    rep.ok(f"Единая ровная сетка: ячейка {r.info['step']:.2f} мм, кусков {r.info['pieces']}" if r.info["step"] else "Сетка изделия взята без изменений: сливать нечего")
    if marks:
        rep.ok(f"Вместо отверстий поставлены метки центров: {len(marks)}")
    elif seats == "NONE":
        rep.info("Посадочные места не вырезаны: их сделает закрепщик")
    return r.verts, r.triangles()


def _old_gather(context, fam, seats, rep):
    for o in fam:
        if om.is_product(o) and o.jms.quality != "FINAL":
            om.rebuild(o, final=True, raise_errors=True)
    mods = _seat_modifiers(fam) if seats != "KEEP" else []
    was = [(m, m.show_viewport) for m in mods]
    try:
        for m in mods:
            m.show_viewport = False
        context.view_layer.update()
        dg = context.evaluated_depsgraph_get()
        parts = []
        for o in fam:
            v, t = sampling.object_arrays(o, dg)
            if len(t):
                vw, tw, _ = an.topology(v, t)
                parts.append((o.name, MeshData(vw, tw)))
    finally:
        for m, x in was:
            m.show_viewport = x
        context.view_layer.update()
    if not parts:
        raise GeometryError("У изделия нет металлических деталей")
    notes = []
    data = om.try_fuse(parts, notes)
    for n in notes:
        rep.warn(n)
    if mods:
        rep.info("Посадочные места не вырезаны")
    return data.verts, data.tris()


def remesh(v, t, voxel, limit, rep):
    def setup(ob):
        if voxel > 0:
            m = ob.modifiers.new("JMS R", "REMESH")
            compat.set_if(m, "mode", "VOXEL")
            m.voxel_size = voxel
            compat.set_if(m, "adaptivity", 0.0)
    if voxel > 0:
        cells = float(np.prod(np.ptp(v, axis=0) / voxel))
        if cells > 6e8:
            raise GeometryError("Шаг перестройки слишком мелкий для этой модели: увеличьте его")
        v, t = through_modifiers(v, t, setup)
        rep.info(f"Сетка перестроена с шагом {voxel:.3f} мм: детали мельче этого шага теряются")
    if limit and len(t) > limit:
        k, n0 = limit / len(t), len(t)

        def dec(ob):
            m = ob.modifiers.new("JMS D", "DECIMATE")
            compat.set_if(m, "decimate_type", "COLLAPSE")
            m.ratio = k
            compat.set_if(m, "use_collapse_triangulate", True)
        v, t = through_modifiers(v, t, dec)
        rep.info(f"Сетка упрощена: {n0} -> {len(t)} треугольников")
    return v, t


def quality(v, t, s, rep):
    r = an.mesh_report(v, t)
    e = np.ptp(v, axis=0)
    rep.info(f"Габарит: {e[0]:.3f} x {e[1]:.3f} x {e[2]:.3f} мм, треугольников {r['tris']}")
    rep.add("OK" if r["closed"] else "ERROR", "Сетка замкнута, дыр нет" if r["closed"] else f"Сетка разомкнута: открытых рёбер {r['boundary']}, неманифолдных {r['nonmanifold']}")
    if r["inverted_shells"] or r["flipped"]:
        rep.error("Есть грани, вывернутые внутрь")
    if r["self_intersections"] + r["shell_intersections"]:
        rep.warn(f"Пересекающихся граней: {r['self_intersections'] + r['shell_intersections']}. Включите перестройку сетки: она уберёт их")
    p = v[t]
    ln = np.stack([np.linalg.norm(p[:, i] - p[:, i - 1], axis=1) for i in range(3)], 1)
    _n, a = an.tri_normals(v, t)
    h = 2 * a / np.maximum(ln.max(1), 1e-12)
    sliver = 100 * float((h < ln.max(1) * .01).mean())
    if sliver > 5:
        rep.info(f"Игольчатых треугольников {sliver:.0f} %: для рельефных CAM это не мешает, для перестройки поверхности включите «Перестроить сетку»")
    if r["tris"] > 1_500_000:
        rep.warn("Больше 1.5 млн треугольников: старые версии ArtCAM могут не открыть файл, ограничьте число")
    return r


def orient(v, ob, axis):
    root = root_of(ob)
    M = sampling.world(root)
    M[:3, :3] /= np.linalg.norm(M[:3, :3], axis=0)
    inv = np.linalg.inv(M)
    v = v @ inv[:3, :3].T + inv[:3, 3]
    ring = is_ring(root)
    if not ring:
        return v, False
    c = (v[:, 1].min() + v[:, 1].max()) / 2
    return v - [0, c, 0], True


AXIS_TURN = {"Y": np.eye(4), "X": rot((0, 0, 1), -math.pi / 2), "Z": rot((1, 0, 0), math.pi / 2)}


def prepare(context, ob, s):
    rep = Report("Подготовка для ЧПУ: " + ("воск под литьё" if s.cam_mode == "WAX" else "прямая резка металла"))
    root = root_of(ob)
    k = 1 / (1 - s.shrink / 100) if s.cam_shrink_on else 1.0
    v, t = gather(context, root, s.cam_seats, rep, s.cam_stock / k)
    v, ring = orient(v, root, s.cam_axis)
    if s.cam_shrink_on:
        v = v * k
        rep.info(f"Усадка {s.shrink:.2f} %: модель увеличена в {k:.4f} раза")
    elif s.cam_mode == "WAX":
        rep.warn("Усадка металла не учтена: отливка выйдет меньше модели")
    if s.cam_stock > 0:
        rep.info(f"Припуск на опиловку и полировку: {s.cam_stock:.2f} мм на сторону" + (", отверстие под палец меньше на двойной припуск" if ring else ""))
    v, t = remesh(v, t, s.cam_voxel if s.cam_remesh else 0.0, s.cam_limit, rep)
    v, t, _ = an.topology(v, t)
    q = quality(v, t, s, rep)
    if ring:
        out = v @ AXIS_TURN[s.cam_axis][:3, :3].T
        rep.info(f"Ось кольца вдоль {s.cam_axis}, ноль на оси вращения")
    else:
        lo, hi = v.min(0), v.max(0)
        v = v - [(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]]
        out = v
        rep.info("Ноль: центр по X и Y, низ модели на Z=0")
    from .cnc_dirs import directions
    ds = directions("ROT_Y", 16) if ring else directions("TWO")
    got = np.zeros(len(t), bool)
    area = None
    for d in ds:
        ok, area = an.tool_reach(v, t, d, s.tool_d, s.tool_ball, s.tool_reach)
        got |= ok
    if ring:
        n, _ = an.tri_normals(v, t)
        c = v[t].mean(1)
        got |= np.sum(n[:, [0, 2]] * c[:, [0, 2]], 1) < -.6 * np.hypot(c[:, 0], c[:, 2])
    miss = 100 * area[~got].sum() / area.sum()
    rep.add("OK" if miss < 1 else "WARN", f"Фреза {s.tool_d:.2f} мм не достаёт до {miss:.1f} % поверхности" + (" (отверстие под палец не считается)" if ring else ""))
    f, th, _c = an.thickness(v, t, min(s.t_samples, 4000))
    ok = np.isfinite(th) & ~an.sharp_mask(v, t, f)
    if ok.any():
        thin = float(th[ok].min())
        rep.add("WARN" if thin < s.t_min else "OK", f"Самое тонкое место {thin:.2f} мм" + (f", меньше заданных {s.t_min:.2f}" if thin < s.t_min else ""))
    return {"verts": out, "local": v, "tris": t, "ring": ring, "scale": k, "report": rep, "closed": q["closed"], "miss": miss}


def cam_objects(context):
    return [o for o in context.scene.objects if o.jms.role == "CAM"]


def clear(context):
    for o in cam_objects(context):
        for n in o.get("jms_hidden", "").split("\n"):
            x = context.view_layer.objects.get(n) if n else None
            if x is not None:
                x.hide_set(False)
        om.remove_object(o)


def show(context, ob, r):
    clear(context)
    root = root_of(ob)
    me = bpy.data.meshes.new(root.name + " CAM")
    om.write_mesh(me, MeshData(r["verts"], r["tris"]))
    o = bpy.data.objects.new(root.name + " CAM", me)
    o.jms.role = "CAM"
    o.hide_render = True
    om.target_collection(context).objects.link(o)
    me.materials.append(materials.blender_material("JMS Wax CAM", (.16, .42, .72), 0.0, .45))
    hid = []
    for x in om.product_family(root) + [g for g in context.scene.objects if sampling.is_gem(g)]:
        if x != o and x.name in context.view_layer.objects and x.visible_get():
            x.hide_set(True)
            hid.append(x.name)
    o["jms_hidden"] = "\n".join(dict.fromkeys(hid))
    return o


def export_set(context, ob, s, path, r=None):
    r = r or prepare(context, ob, s)
    rep = r["report"]
    base = os.path.splitext(bpy.path.abspath(path))[0]
    os.makedirs(os.path.dirname(base) or ".", exist_ok=True)
    files, sheet = [], []
    v, t = r["verts"], r["tris"]
    writers.write_stl(base + "_CAM.stl", v, t)
    writers.verify(base + "_CAM.stl", v, t)
    files.append(base + "_CAM.stl")
    e = np.ptp(v, axis=0)
    sheet += [f"Модель: {os.path.basename(base)}_CAM.stl", f"Единицы: миллиметры. Габарит X {e[0]:.3f}, Y {e[1]:.3f}, Z {e[2]:.3f}", ""]
    if s.cam_maps:
        sheet += _maps(base, r, s, files)
    sheet += _guide(r, s)
    p = base + tr("_настройка_CAM.txt")
    with open(p, "w", encoding="utf-8-sig") as f:
        f.write("\n".join(tr(x) for x in sheet) + "\n\n" + rep.as_text())
    files.append(p)
    rep.ok(f"Записано файлов: {len(files)}")
    return rep, files


def _maps(base, r, s, files):
    v, t, out = r["local"], r["tris"], []
    maps = []
    if r["ring"]:
        maps.append(("развёртка_снаружи", "Наружная развёртка кольца", heightmap.unroll(v, t, s.cam_res)))
        inner = heightmap.unroll(v, t, s.cam_res, False)
        if inner.range[1] - inner.range[0] > .05:
            maps.append(("развёртка_внутри", "Внутренняя развёртка (отверстие под палец)", inner))
    else:
        maps.append(("рельеф_сверху", "Рельеф сверху", heightmap.flat(v, t, s.cam_res)))
        maps.append(("рельеф_снизу", "Рельеф снизу (заготовка перевёрнута вокруг оси Y)", heightmap.flat(v, t, s.cam_res, False)))
    for tag, title, hm in maps:
        tag = tr(tag)
        p = f"{base}_{tag}.tif"
        lo = min(0.0, hm.range[0])
        top = heightmap.write_tiff16(p, hm, floor=lo)
        files.append(p)
        w, h = hm.size
        out += [f"{title}: {os.path.basename(p)}", f"  размер X {w:.3f} мм, Y {h:.3f} мм, шаг {hm.res_x:.4f} мм",
                f"  высота: чёрный = {lo:.3f} мм, белый = {top:.3f} мм (в ArtCAM поле Max. Z = {top - lo:.3f})"]
        if "diameter" in hm.info:
            out.append(f"  диаметр цилиндра (нулевая высота) {hm.info['diameter']:.3f} мм, длина окружности {hm.info['length']:.3f} мм")
            if hm.info["undercut"] > .02:
                out.append(f"  внимание: на {100 * hm.info['undercut']:.0f} % площади есть пустоты под металлом (каст, ажур). Развёртка показывает только верхнюю поверхность, такие места берите из STL")
        if s.cam_relief:
            m = heightmap.relief_mesh(hm, lo, 1.0, max(1, int(round(max(hm.z.shape) / 1200))))
            q = f"{base}_{tag}.stl"
            writers.write_stl(q, m.verts, m.tris())
            files.append(q)
            out.append(f"  тот же рельеф плитой: {os.path.basename(q)}")
        out.append("")
    return out


def _guide(r, s):
    a = ["Порядок в ArtCAM:"]
    if r["ring"]:
        a += ["1. Через STL: команда «Импорт 3D модели для развёртывания» (место в меню зависит от версии), выберите _CAM.stl.",
              "   Кольцо с осью Y или Z ArtCAM распознаёт сам и предложит выровнять его по оси X: согласитесь.",
              "2. Через карту высот: создайте модель с размером X и Y из этого листа, затем Рельефы > Импорт, выберите .tif и введите Max. Z.",
              "3. Стратегии, фрезы и G-код задаются в ArtCAM. Для 4-й оси нужен постпроцессор вашего станка."]
    else:
        a += ["1. Создайте модель с размером не меньше габарита, затем Рельефы > Импорт 3D модели, выберите _CAM.stl, положение по Z = 0.",
              "2. Либо импортируйте карту высот .tif: Рельефы > Импорт, введите Max. Z из этого листа.",
              "3. Для второй стороны возьмите карту «снизу»: заготовка переворачивается вокруг оси Y."]
    a += ["", f"Режим: {'воск под литьё' if s.cam_mode == 'WAX' else 'прямая резка металла'}. Масштаб x{r['scale']:.4f}, припуск {s.cam_stock:.2f} мм на сторону, фреза для проверки {s.tool_d:.2f} мм.",
          "Усадку и припуск второй раз в CAM не добавляйте."]
    return a
