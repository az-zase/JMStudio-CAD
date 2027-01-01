import os
import platform
import shutil
import tempfile
import time
import traceback

import bpy
import numpy as np
from mathutils import Matrix

from ..core import analysis as an
from ..core import compat, shading
from ..core import object_manager as om
from ..core import params as pr
from ..core import parts, preview, project, sampling, solid, unite
from ..core.i18n import tr
from ..core.math_utils import GeometryError
from ..core.report import Report
from ..gems import cuts, library, overlay, stones
from ..gems import manager as gm
from ..generators import settings as st
from ..production import cam, checks, export, materials, passport, studio
from ..tools import modifiers as md

SKIP = {"setting_gems", "distribution"}


class Ctx:
    def __init__(self, context, rep, tmp):
        self.c, self.rep, self.tmp = context, rep, tmp

    def step(self, name, fn):
        t = time.perf_counter()
        try:
            r = fn(self)
            r = tr(str(r or "пройдено"))
            self.rep.ok(f"{tr(name)}: {r} " + tr(f"({time.perf_counter() - t:.1f} с)"))
        except Exception as e:
            tb = traceback.extract_tb(e.__traceback__)[-1]
            self.rep.error(f"{name}: {type(e).__name__}: {e} [{os.path.basename(tb.filename)}:{tb.lineno}]")
            traceback.print_exc()


def closed(ob, evaluated=False):
    v, t = sampling.object_arrays(ob, evaluated=evaluated) if evaluated else sampling.mesh_arrays(ob.data)
    v, t, _ = an.topology(v, t)
    e = an.edge_report(t)
    return e["boundary"] == 0 and e["nonmanifold"] == 0, v, t


def need(cond, text):
    if not cond:
        raise AssertionError(text)


def t_env(x):
    h = [n for n, f in preview.HANDLERS if f in getattr(bpy.app.handlers, n)]
    need(len(h) == len(preview.HANDLERS), "обработчики не зарегистрированы")
    bad = [i for i in ("ADD", "PRESET", "CHECKMARK", "ERROR", "INFO", "TRASH", "EXPORT", "MESH_TORUS") if compat.icon(i) == "NONE"]
    need(not bad, f"нет иконок {bad}")
    return f"Blender {compat.version_text()}, генераторов {len(pr.REGISTRY)}"


def t_generators(x):
    n, bad = 0, []
    for gid, g in pr.REGISTRY.items():
        if gid in SKIP or gid == "text":
            continue
        for name, vals in [("по умолчанию", {})] + list(g.presets):
            try:
                ob = om.create(x.c, gid, vals)
                ok, v, t = closed(ob)
                if not (ok and len(t)):
                    bad.append(f"{g.label}, {name}: сетка не замкнута")
                om.remove_product(ob)
                pr.run(gid, vals, True)
                n += 1
            except Exception as e:
                bad.append(f"{g.label}, {name}: {type(e).__name__}: {e}")
    for b in bad:
        x.rep.error(b)
    need(not bad, f"не построено {len(bad)} из {n + len(bad)}")
    return f"{n} изделий и пресетов замкнуты, Preview и Final"


def t_final(x):
    fused, single, kept = 0, 0, []
    for gid, g in pr.REGISTRY.items():
        if gid in SKIP or gid == "text":
            continue
        for name, vals in [("по умолчанию", {})] + [p for p in g.presets if p[1]]:
            if gid == "chain":
                vals = {**vals, "length": 20}
            elif gid == "bracelet_tennis":
                vals = {**vals, "length": 40, "path": "LINE"}
            ob = om.create(x.c, gid, vals)
            title = f"{g.label}, {name}"
            for w in unite.make(x.c, ob, step=.2):
                kept.append(title)
                x.rep.warn(f"{title}: {w}")
            need(closed(ob)[0], f"{title}: готовая сетка не замкнута")
            if unite.is_united(ob):
                fused += 1
            else:
                single += 1
            om.remove_product(ob)
    return f"слито {fused}, без слияния {single}" + (f", не удалось слить {len(kept)}" if kept else "")


def t_surface(x):
    s, out = x.c.scene.jms, []
    s.fin_level, s.fin_fillet = "NORMAL", .12
    for gid, vals in (("ring_pave", {}), ("ring_solitaire", {"side": 3, "width_top": 2.6, "width_bottom": 2.4, "notch": "FULL"})):
        ob = om.create(x.c, gid, vals)
        shown = {o.name: o.visible_get() for o in om.product_family(ob)}
        base = ob.data
        t0 = time.perf_counter()
        notes = unite.make(x.c, ob, step=.06, raise_errors=True)
        dt = time.perf_counter() - t0
        need(unite.is_united(ob) and not notes and ob.data != base, f"{gid}: модель не собрана")
        ok, v, t = closed(ob)
        need(ok, f"{gid}: готовая сетка не замкнута")
        need(len(an.components(t, len(v))[1:]) and an.components(t, len(v))[1] == 1, f"{gid}: модель распалась на части")
        me = ob.data
        e = np.empty(len(me.edges) * 2, np.int32)
        me.edges.foreach_get("vertices", e)
        e = e.reshape(-1, 2)
        sharp = _sharp_flags(me)
        need(sharp is None or sharp.any(), f"{gid}: острые кромки не отмечены")
        raw = sampling.mesh_arrays(me)
        q = solid.smoothness(raw[0], raw[1], e[sharp] if sharp is not None else [])
        need(q["angle"] > 2 and q["narrow"] < .05, f"{gid}: узкие грани, угол {q['angle']:.1f}, доля {q['narrow']:.2f} %")
        if sharp is not None:
            need(q["bend"] < 45, f"{gid}: поверхность с изломами {q['bend']:.0f} градусов")
        x.c.view_layer.update()
        ev = len(sampling.object_arrays(ob)[1])
        need(ev == len(raw[1]), f"{gid}: модификаторы меняют готовую сетку")
        need(all(not o.visible_get() for o in om.product_family(ob) if o.jms.part_of == ob), f"{gid}: детали видны поверх готовой модели")
        out.append(f"{om.generator_of(ob).label}: {len(raw[0]) // 1000} тыс. точек за {dt:.1f} с, наименьший угол {q['angle']:.0f}, излом {q['bend']:.0f} градусов")
        grp = om.group_of(ob)
        grp.size = grp.size + 1
        preview.flush()
        need(not unite.is_united(ob) and not ob.jms.error, f"{gid}: правка не вернула режим построения")
        need(all(o.visible_get() == shown.get(o.name, True) for o in om.product_family(ob)), f"{gid}: детали не вернулись")
        need(any(m.type == "BOOLEAN" and m.show_viewport for m in ob.modifiers), f"{gid}: вырезы не включились обратно")
        om.remove_product(ob)
    left = [m.name for m in bpy.data.meshes if m.users == 0 and m.name.endswith((" готовая", " finished"))]
    need(not left, f"остались лишние сетки: {left}")
    return "; ".join(out)


def _sharp_flags(me):
    a = np.zeros(len(me.edges), bool)
    try:
        me.edges.foreach_get("use_edge_sharp", a)
    except (AttributeError, TypeError, RuntimeError):
        return None
    return a


def t_params(x):
    changed, refused, same = 0, 0, []
    for gid, g in pr.REGISTRY.items():
        if gid in SKIP or gid == "text":
            continue
        ob = om.create(x.c, gid)
        ptr, count = ob.as_pointer(), len(bpy.data.objects)
        grp = om.group_of(ob)
        for p in g.params:
            if p.kind not in ("FLOAT", "INT", "BOOL", "ENUM") or p.key in ("detail", "smooth") or not p.visible(lambda k: getattr(grp, k)):
                continue
            old = getattr(grp, p.key)
            before = sampling.mesh_arrays(ob.data)[0]
            if p.kind == "ENUM":
                new = next((i[0] for i in reversed(p.items) if i[0] != old and i[0] not in ("CUSTOM", "SOURCE", "IMAGE", "CURVE")), old)
                if new == old:
                    continue
            elif p.kind == "BOOL":
                new = not old
            else:
                new = min(p.hi, old * 1.2 + (1 if p.kind == "INT" else .05))
                new = int(new) if p.kind == "INT" else new
            setattr(grp, p.key, new)
            preview.flush()
            if ob.jms.error:
                need(not ob.jms.error.startswith("Внутренняя"), f"{g.label}, {p.label}: {ob.jms.error}")
                refused += 1
            else:
                after = sampling.mesh_arrays(ob.data)[0]
                if after.shape == before.shape and np.allclose(after, before) and not ob.jms.cutter and p.key != "notch":
                    same.append(f"{g.label}: {p.label}")
                else:
                    changed += 1
            setattr(grp, p.key, old)
            preview.flush()
            need(not ob.jms.error, f"{g.label}, {p.label}: прежнее значение не восстановилось: {ob.jms.error}")
        extra = [o for o in bpy.data.objects if o.jms.role not in ("CUTTER", "NOTCH", "HOLDER")]
        need(ob.as_pointer() == ptr and len(extra) <= count, f"{g.label}: появились дубликаты")
        om.remove_product(ob)
    for s in same[:20]:
        x.rep.info(f"Параметр не изменил сетку в этой конфигурации: {s}")
    return f"изменений {changed}, отклонено с объяснением {refused}"


def t_extremes(x):
    n = 0
    for gid, g in pr.REGISTRY.items():
        if gid in SKIP or gid in ("text", "chain", "bracelet_tennis"):
            continue
        for p in g.params:
            if p.kind not in ("FLOAT", "INT"):
                continue
            for v in (p.lo, min(p.hi, p.default * 6 + 1)):
                try:
                    pr.run(gid, {p.key: v}, False)
                except GeometryError:
                    pass
                n += 1
    return f"{n} крайних значений обработаны без сбоев"


def t_cut(x):
    ob = om.create(x.c, "ring_pave")
    need(ob.jms.cutter is not None and om.MOD_CUT in ob.modifiers, "нет кастеров или модификатора")
    om.rebuild(ob, True, raise_errors=True)
    x.c.view_layer.update()
    base = an.union_volume(*sampling.mesh_arrays(ob.data))
    need(len(om.children_by_role(ob, "HOLDER")) == 1, "нет корнеров")
    ok, v, t = closed(ob, True)
    cut = an.union_volume(v, t)
    need(cut < base * .995, f"вырез не сработал: {base:.1f} -> {cut:.1f} мм³")
    if not ok:
        x.rep.warn("После выреза посадочных мест сетка не полностью замкнута")
    n = len(bpy.data.objects)
    om.rebuild(ob, True)
    need(len(bpy.data.objects) == n, "повторное построение создало объекты")
    om.remove_product(ob)
    return f"объём {base:.1f} -> {cut:.1f} мм³"


def t_gems(x):
    ob = om.create(x.c, "ring_solitaire")
    n = gm.place_gems(x.c, ob, "DIAMOND")
    need(n == 1, "камень не создан")
    g = ob.jms.gems[0].obj
    x.c.view_layer.update()
    _, info = sampling.measured_gem(g, np.eye(4))
    need(abs(info.size[0] - 6) < .05, f"ширина камня {info.size[0]:.3f} вместо 6")
    grp = om.group_of(ob)
    grp.stone_w = 7
    preview.flush()
    x.c.view_layer.update()
    _, info = sampling.measured_gem(ob.jms.gems[0].obj, np.eye(4))
    need(abs(info.size[0] - 7) < .05, "камень не изменил размер вместе с изделием")
    om.remove_product(ob)
    return "камень следует за размером изделия"


def t_gem_on_ring(x):
    ring = om.create(x.c, "ring_band")
    x.c.view_layer.objects.active = ring
    ring.select_set(True)
    need(bpy.ops.jms.gem_add() == {"FINISHED"}, "камень не создан")
    g = x.c.view_layer.objects.active
    x.c.view_layer.update()
    top = sampling.mesh_arrays(ring.data)[0][:, 2].max()
    M, _ = sampling.measured_gem(g, np.eye(4))
    need(g.parent == ring and abs(M[2, 3] - top) < .02, f"камень на высоте {M[2, 3]:.2f} вместо {top:.2f}")
    need(bpy.ops.jms.fasten(fix="PRONG") == {"FINISHED"}, "закрепка не создана")
    fix = x.c.view_layer.objects.active
    need(om.cut_modifier_name(fix, ring) in ring.modifiers, "посадочное место не попало в кольцо")
    om.remove_product(fix)
    om.remove_object(g)
    om.remove_product(ring)
    return "камень на верху кольца, вырез подключён"


def t_fasten(x):
    band = om.create(x.c, "ring_band", {"width_top": 8, "width_bottom": 5, "thick_top": 3})
    out = []
    for fix, *_ in st.FIX:
        gems = []
        for i in range(3):
            g = gm.new_gem(x.c, "ROUND", "DIAMOND", 2, 2)
            a = (i - 1) * .22
            g.matrix_world = Matrix.Rotation(a, 4, "Y") @ Matrix.Translation((0, 0, 11.6)) @ Matrix.Diagonal((*g.scale, 1))
            gems.append(g)
        x.c.view_layer.update()
        ob = gm.fasten(x.c, gems, band, {"fix": fix, "prong_d": .5, "depth": 1, "hole_depth": 2, "count": 4})
        need(om.cut_modifier_name(ob, band) in band.modifiers, f"{fix}: нет выреза в основе")
        if fix != "SEAT":
            need(closed(ob)[0], f"{fix}: закрепка не замкнута")
        k = om.params_key(ob)
        gems[0].location.z += .2
        x.c.view_layer.update()
        before = sampling.mesh_arrays(ob.jms.cutter.data)[0]
        om.rebuild(ob, raise_errors=True)
        need(not np.allclose(before, sampling.mesh_arrays(ob.jms.cutter.data)[0]), "закрепка не следует за камнем")
        need(k == om.params_key(ob), "параметры изменились сами")
        name = om.cut_modifier_name(ob, band)
        om.remove_product(ob)
        need(name not in band.modifiers, "вырез остался после удаления закрепки")
        for g in gems:
            om.remove_object(g)
        out.append(fix)
    om.remove_product(band)
    return ", ".join(out)


def t_library_gems(x):
    for k in cuts.CUTS:
        w, l = 3.0, cuts.default_length(k, 3.0)
        ob = gm.new_gem(x.c, k, "DIAMOND", w, l)
        ok, v, t = closed(ob)
        need(ok and an.volume(v, t) > 0, f"{k}: сетка камня не замкнута или вывернута")
        gm.resize(ob, w * 1.5, l * 1.5)
        x.c.view_layer.update()
        _, g = sampling.measured_gem(ob, np.eye(4))
        need(np.allclose(g.size, [w * 1.5, l * 1.5], atol=.05), f"{k}: размер {g.size} вместо {w * 1.5} x {l * 1.5}")
        if k != "BALL":
            for fn in (lambda: st.prongs(g, 4, .5, 1.5), lambda: [st.cutter(g, 2.5)], lambda: st.bezel(g, .5, 1.5)):
                for m in fn():
                    need(an.edge_report(m.tris())["boundary"] == 0, f"{k}: закрепка не замкнута")
        om.remove_object(ob)
    bad = []
    for k in stones.STONES:
        m = library.material(k)
        if m.node_tree is None or not any(n.bl_idname.startswith("ShaderNodeBsdf") for n in m.node_tree.nodes):
            bad.append(k)
    need(not bad, f"не построены материалы камней: {bad}")
    ob = gm.new_gem(x.c, "ROUND", "DIAMOND", 6.5, 6.5)
    ct = library.describe(ob)["ct"]
    need(.9 < ct < 1.1, f"бриллиант 6.5 мм весит {ct:.2f} карата вместо 1")
    old = bpy.data.meshes.new("чужой камень")
    d = cuts.build("ROUND", 2)
    old.from_pydata(d.verts.tolist(), [], d.face_list())
    ob2 = bpy.data.objects.new("чужой камень", old)
    ob2["gem"] = {"cut": "ROUND", "stone": "RUBY"}
    x.c.scene.collection.objects.link(ob2)
    x.c.view_layer.update()
    need(gm.modernize(x.c, [ob2]) == 1 and library.is_own(ob2), "камень старого образца не обновился")
    overlay.enable()
    lines, labels, _close = overlay._data(x.c)
    overlay.disable()
    need(len(lines) == len(labels) >= 2, "карта камней пуста")
    for o in (ob, ob2):
        om.remove_object(o)
    return f"огранок {len(cuts.CUTS)}, камней {len(stones.STONES)}, бриллиант 6.5 мм = {ct:.2f} кар."


def t_prongs(x):
    ob = om.create(x.c, "ring_solitaire")
    rec = gm.fit(ob)
    om.rebuild(ob, raise_errors=True)
    need("prong_d" in rec and "prongs" in rec, "подбор не вернул размеры крапанов")
    grp = om.group_of(ob)
    for k, _n, _d in st.TIPS:
        grp.tip_shape = k
        preview.flush()
        need(not ob.jms.error and closed(ob)[0], f"кончик {k}: {ob.jms.error or 'не замкнут'}")
    grp.notch = "FULL"
    preview.flush()
    need(om.MOD_NOTCH in ob.modifiers and len(om.children_by_role(ob, "NOTCH")) == 1, "нет выреза посадки")
    om.rebuild(ob, True, raise_errors=True)
    x.c.view_layer.update()
    a = an.union_volume(*sampling.mesh_arrays(ob.data))
    ok, v, t = closed(ob, True)
    b = an.union_volume(v, t)
    need(b < a - .01, f"посадка в крапанах не вырезана: {a:.2f} -> {b:.2f} мм³")
    if not ok:
        x.rep.warn("После выреза посадок в крапанах сетка не полностью замкнута")
    grp.notch = "NONE"
    preview.flush()
    need(om.MOD_NOTCH not in ob.modifiers and not om.children_by_role(ob, "NOTCH"), "вырез посадки не убран")
    om.remove_product(ob)
    return f"форм кончика {len(st.TIPS)}, посадка сняла {a - b:.2f} мм³"


def t_shading(x):
    ob = om.create(x.c, "ring_pave", final=True)
    x.c.view_layer.update()
    names = [m.name for m in ob.modifiers]
    need(names[-1] == shading.MOD_NORMAL, f"модификаторы вида не последние: {names}")
    n0 = len(sampling.object_arrays(ob)[1])
    marked = None
    if hasattr(ob.data, "attributes"):
        ev = ob.evaluated_get(x.c.evaluated_depsgraph_get())
        me = ev.to_mesh()
        at = me.attributes.get("sharp_edge")
        if at is not None:
            buf = np.zeros(len(at.data), bool)
            at.data.foreach_get("value", buf)
            marked = int(buf.sum())
        ev.to_mesh_clear()
        if not marked:
            x.rep.warn("Острые рёбра после вырезов не отмечены: у мест под камни возможны ложные блики")
    if not shading.working():
        x.rep.warn("Узлы острых рёбер в этой версии Blender не построились, работают только взвешенные нормали")
    s = x.c.scene.jms
    s.shade = "FLAT"
    need(not any(m.name in shading.OWN for m in ob.modifiers), "вид «Гранями» не включился")
    s.shade = "SMOOTH"
    need(ob.modifiers[-1].name == shading.MOD_NORMAL, "вид «Гладко» не вернулся")
    x.c.view_layer.update()
    need(len(sampling.object_arrays(ob)[1]) == n0, "вид изменил форму модели")
    om.remove_product(ob)
    return f"острых рёбер отмечено {marked}" if marked is not None else "модификаторы на месте"


def t_studio(x):
    if studio.exists():
        x.rep.info("Проверка студии пропущена: в файле уже есть ваша студия, она не тронута")
        return "пропущено"
    ob = om.create(x.c, "ring_solitaire")
    gm.place_gems(x.c, ob, "RUBY")
    x.c.view_layer.objects.active = ob
    ob.select_set(True)
    s, sc = x.c.scene.jms, x.c.scene
    before = studio._state(x.c)
    for k in studio.STYLES:
        s.st_style = k
        studio.build(x.c, s, ob)
        need(sc.camera is not None and sc.world is not None, f"{k}: нет камеры или окружения")
        need(len([o for o in studio.collection(x.c).objects if o.type == "LIGHT"]) >= 4, f"{k}: не хватает света")
    s.st_quality, s.st_spin = "DRAFT", True
    studio.build(x.c, s, ob)
    s.st_spin = False
    out = "сцена собирается"
    path = os.path.join(x.tmp, "render.png")
    old = sc.render.filepath if hasattr(sc.render, "filepath") else None
    if old is not None:
        try:
            sc.render.filepath = path
            sc.render.resolution_x = sc.render.resolution_y = 128
            compat.set_if(sc.cycles, "samples", 12)
            studio._put(sc.cycles, "device", "CPU")
            t = time.perf_counter()
            bpy.ops.render.render(write_still=True)
            a = sampling.image_array(path)
            need(a.std() > .02 and .02 < a.mean() < .98, f"кадр пустой: среднее {a.mean():.2f}, разброс {a.std():.3f}")
            out = f"пробный кадр {time.perf_counter() - t:.1f} с, яркость {a.mean():.2f}"
        except (RuntimeError, GeometryError) as e:
            x.rep.warn(f"Пробный рендер не выполнен: {e}")
        sc.render.filepath = old
    else:
        x.rep.info("Пробный рендер пропущен: нет движка")
    studio.remove(x.c)
    now = studio._state(x.c)
    need(now == before, f"настройки сцены не вернулись: {[k for k in now if now[k] != before[k]]}")
    need(not [o for o in bpy.data.objects if o.jms.role == "STUDIO"], "остались объекты студии")
    om.remove_product(ob)
    return out


def t_cam(x):
    s = x.c.scene.jms
    out = []
    for gid, mode in (("ring_pave", "WAX"), ("pendant_shape", "METAL")):
        ob = om.create(x.c, gid)
        s.cam_mode = mode
        s.cam_res, s.cam_relief = .05, True
        r = cam.prepare(x.c, ob, s)
        need(r["ring"] == (gid == "ring_pave"), f"{gid}: неверно определено кольцо")
        if not r["closed"]:
            x.rep.warn(f"{om.generator_of(ob).label}: сетка для станка не замкнута")
        o = cam.show(x.c, ob, r)
        need(not ob.visible_get(), "исходное изделие не скрыто")
        need(len(o.data.polygons) > 50, "сетка для станка пуста")
        cam.clear(x.c)
        need(ob.visible_get() and not cam.cam_objects(x.c), "изделие не вернулось после подготовки")
        _rep, files = cam.export_set(x.c, ob, s, os.path.join(x.tmp, "cam " + gid), r)
        need(all(os.path.getsize(f) > 200 for f in files) and any(f.endswith(".tif") for f in files), f"неполный комплект: {[os.path.basename(f) for f in files]}")
        out.append(f"{gid}: файлов {len(files)}, недоступно фрезе {r['miss']:.1f} %")
        om.remove_product(ob)
    s.cam_mode = "WAX"
    s.cam_relief = False
    ob = om.create(x.c, "ring_band")
    v0, t0 = sampling.object_arrays(ob)
    s.cam_remesh, s.cam_voxel, s.cam_limit = True, .12, 20000
    r = cam.prepare(x.c, ob, s)
    a, b = an.union_volume(v0, t0) * r["scale"] ** 3, an.union_volume(r["verts"], r["tris"])
    s.cam_remesh, s.cam_limit = False, 800000
    if len(r["tris"]) == len(t0):
        x.rep.warn("Перестройка сетки не сработала")
    else:
        need(r["closed"], "перестроенная сетка не замкнута")
        need(a < b < a * 1.25, f"объём с припуском {b:.1f} не похож на исходный {a:.1f} мм³")
        need(len(r["tris"]) <= 22000, f"сетка не упрощена: {len(r['tris'])}")
    om.remove_product(ob)
    return "; ".join(out)


def t_passport(x):
    ob = om.create(x.c, "ring_solitaire", {"side": 3, "width_top": 2.6, "width_bottom": 2.4})
    gm.place_gems(x.c, ob, "DIAMOND")
    d = passport.store(x.c, ob, x.c.scene.jms, True)
    need(d["gems"] == 7 and d["carats"] > .7 and d["mass"] > 1, f"камней {d['gems']}, карат {d['carats']:.2f}, масса {d['mass']:.2f}")
    p = passport.save(d, os.path.join(x.tmp, "модель"))
    txt = open(p[0], encoding="utf-8").read()
    need(tr("Диаметр крапана") in txt and tr("Бриллиант") in txt, "в паспорте нет параметров или камней")
    it = project.read_json(p[1])["items"][0]
    need(it["generator"] == "ring_solitaire" and it["params"]["side"] == 3, "параметры из паспорта не читаются")
    name = tr("Паспорт: ") + ob.name
    need(name in bpy.data.texts, "нет текстового блока")
    bpy.data.texts.remove(bpy.data.texts[name])
    om.remove_product(ob)
    return f"{d['mass']:.2f} г, {d['carats']:.2f} кар., разделов {len(d['sections'])}"


def t_library(x):
    ob = om.create(x.c, "ring_pave", name="JMS проверка библиотеки")
    x.c.view_layer.objects.active = ob
    for o in x.c.view_layer.objects:
        o.select_set(o == ob)
    title = "__JMS проверка"
    try:
        need(bpy.ops.jms.library_save(title=title) == {"FINISHED"}, "элемент не сохранён")
        need(bpy.ops.jms.library_insert(title=title) == {"FINISHED"}, "элемент не вставлен")
        two = x.c.view_layer.objects.active
        need(two != ob and om.is_product(two) and two.jms.uid != ob.jms.uid, "вставленный элемент не самостоятелен")
        om.rebuild(two, raise_errors=True)
        need(two.jms.cutter is not None and two.jms.cutter != ob.jms.cutter, "элементы делят один вырез")
        om.remove_product(two)
        need(om.MOD_CUT in ob.modifiers, "удаление копии испортило исходное изделие")
    finally:
        bpy.ops.jms.library_delete(title=title)
    om.remove_product(ob)
    return "сохранение, вставка, удаление"


def t_distribution(x):
    src = om.create(x.c, "jump_ring")
    ob = om.create(x.c, "distribution", {"layout": "CIRCLE", "mode": "COUNT", "count": 9, "a0": 0, "a1": 360, "radius": 20}, setup=lambda o, g: setattr(g, "item", src))
    need(len(om.children_by_role(ob, "INSTANCE")) == 9, "неверное число копий")
    ids = [o.as_pointer() for o in om.children_by_role(ob, "INSTANCE")]
    om.group_of(ob).radius = 25
    preview.flush()
    need(ids == [o.as_pointer() for o in om.children_by_role(ob, "INSTANCE")], "копии пересозданы вместо перемещения")
    om.group_of(ob).count = 5
    preview.flush()
    need(len(om.children_by_role(ob, "INSTANCE")) == 5, "лишние копии не удалены")
    need(all(o.data == src.data for o in om.children_by_role(ob, "INSTANCE")), "копии не используют общую сетку")
    om.remove_product(ob)
    om.remove_product(src)
    return "9 -> 5 копий, общая сетка"


def t_bracelets(x):
    out = []
    for name, vals in (("жёсткий", {"section": "FLAT", "width": 6, "thick": 2.6}), ("витой", {"section": "TWIST", "width": 7, "thick": 7, "twists": 9, "strands": 2, "arc": 200})):
        ob = om.create(x.c, "bangle", {"stones": True, "stone_w": 2, **vals})
        n = gm.place_gems(x.c, ob, "DIAMOND")
        need(n >= 15 and len([1 for g in ob.jms.gems if g.obj]) == n, f"{name}: камней {n}")
        notes = unite.make(x.c, ob, step=.2, raise_errors=True)
        ok, v, t = closed(ob)
        need(unite.is_united(ob) and ok and not notes, f"{name}: готовая модель не собрана {notes}")
        need(an.components(t, len(v))[1] == 1, f"{name}: модель распалась на части")
        out.append(f"{name} {n} камней")
        om.remove_product(ob)
    ob = om.create(x.c, "bracelet_tennis", {"path": "LINE", "length": 40})
    n = gm.place_gems(x.c, ob, "DIAMOND")
    unite.make(x.c, ob, step=.1, raise_errors=True)
    ok, v, t = closed(ob)
    parts = an.components(t, len(v))[1]
    need(ok and parts == 2 * n - 1, f"шарниры склеились: деталей {parts}, ожидалось {2 * n - 1}")
    om.remove_product(ob)
    return ", ".join(out) + f"; на шарнирах {n} звеньев и {n - 1} штифтов, все раздельны"


def t_tracks(x):
    ring = om.create(x.c, "ring_band", {"width_top": 6, "thick_top": 2.4})
    lay, hold = gm.gem_track(x.c, ring, "ROUND", "DIAMOND", 1.5, 1.5, 100, "PAVE")
    g = om.group_of(lay)
    before = len(om.children_by_role(lay, "INSTANCE"))
    g.a0, g.a1, g.rows, g.stagger = -90, 90, 2, True
    preview.flush()
    need(not lay.jms.error and not hold.jms.error, lay.jms.error or hold.jms.error)
    n = len(om.children_by_role(lay, "INSTANCE"))
    need(n > before, "дуга и ряды не изменили раскладку")
    need(len(om.read_values(hold)["gems"]) == n and f'"{n}"' in hold.jms.info, "закрепка не последовала за раскладкой")
    x.c.view_layer.update()
    g.gap = .22
    preview.flush()
    t0 = time.perf_counter()
    x.c.view_layer.update()
    dt = time.perf_counter() - t0
    solver = next((m.solver for m in ring.modifiers if m.type == "BOOLEAN"), "-")
    n = len(om.children_by_role(lay, "INSTANCE"))
    if dt > 2:
        x.rep.warn(f"Вырез {n} мест пересчитывается {dt:.1f} с, решатель {solver}: ползунки будут тормозить")
    top = max(o.matrix_basis.translation.z for o in om.children_by_role(lay, "INSTANCE"))
    om.group_of(ring).size += 2
    preview.flush()
    x.c.view_layer.update()
    om.rebuild(lay, raise_errors=True)
    preview.flush()
    up = max(o.matrix_basis.translation.z for o in om.children_by_role(lay, "INSTANCE")) - top
    need(.85 < up < 1.15, f"кольцо выросло на 1 мм по радиусу, камни поднялись на {up:.2f}")
    need(om.dependents([ring]) == [lay, hold], "дорожка и закрепка не привязаны к кольцу")
    for o in (hold, lay, ring):
        om.remove_product(o)
    seal = om.create(x.c, "ring_signet")
    gem = gm.new_gem(x.c, "ROUND", "DIAMOND", 1.2, 1.2)

    def setup(ob, g):
        g.item, g.surface = gem, seal
        ob.parent = seal
        ob.matrix_parent_inverse.identity()
    lay = om.create(x.c, "distribution", {"layout": "CIRCLE", "a0": 0, "a1": 360, "radius": 2.5}, setup=setup)
    g = om.group_of(lay)
    for want in (2.5, 3.5):
        g.radius = want
        preview.flush()
        p = np.array([list(o.matrix_basis.translation) for o in om.children_by_role(lay, "INSTANCE")])
        need(np.abs(np.hypot(p[:, 0], p[:, 1]) - want).max() < 1e-3, f"радиус {want} не выдержан")
        need(p[:, 2].min() > 5, "камни не легли на печатку")
    for o in (lay, seal):
        om.remove_product(o)
    om.remove_object(gem)
    return f"камней {before} -> {n}, закрепка следует; вырез {dt:.2f} с, решатель {solver}; радиус 2.5 -> 3.5 мм точно"


def _press_x(x, obs):
    names = [o.name for o in obs]
    try:
        with x.c.temp_override(selected_objects=obs, selected_editable_objects=obs, active_object=obs[0]):
            bpy.ops.object.delete(use_global=False)
    except (RuntimeError, AttributeError, TypeError):
        pass
    for o in [bpy.data.objects.get(n) for n in names]:
        for c in list(o.users_collection) if o is not None else ():
            c.objects.unlink(o)


def t_parts(x):
    ob = om.create(x.c, "bangle", {"stones": True, "section": "FLAT", "width": 6, "thick": 2.6, "by": "COUNT", "number": 21})
    need(gm.place_gems(x.c, ob, "DIAMOND") == 21, "камней не 21")
    raw = om.build_of(ob)[1]
    parts.remove(ob, [10], "ALL")
    b = om.build_of(ob)[0]
    need(len([1 for r in ob.jms.gems if r.obj]) == 20 and len(b.cutters) == 20, "камень с выемкой не убран")
    _press_x(x, [ob.jms.gems[0].obj])
    om.rebuild(ob, raise_errors=True)
    need(len([1 for r in ob.jms.gems if parts.alive(r.obj)]) == 19, "удаление клавишей X не запомнилось")
    parts.show(ob, True)
    bits = om.children_by_role(ob, "PART")
    need(len(bits) == len(raw.holders), f"отдельных ножек {len(bits)} вместо {len(raw.holders)}")
    _press_x(x, bits[:4])
    om.rebuild(ob, raise_errors=True)
    need(len(om.children_by_role(ob, "PART")) == len(bits) - 4, "ножки вернулись после удаления")
    o = om.children_by_role(ob, "PART")[5]
    o.matrix_basis = Matrix.Translation((0, .4, 0)) @ o.matrix_basis
    parts.show(ob, False)
    b = om.build_of(ob)[0]
    need(len(b.holders) == len(raw.holders) - 4 and len(b.moves) == 1, f"правки потеряны: ножек {len(b.holders)}, сдвигов {len(b.moves)}")
    om.group_of(ob).width = 6.6
    preview.flush()
    need(len(om.build_of(ob)[0].holders) == len(b.holders), "правки не пережили смену ширины")
    unite.make(x.c, ob, step=.2, raise_errors=True)
    ok, v, t = closed(ob)
    need(ok and unite.is_united(ob), "готовая модель с правками не собрана")
    parts.restore(ob)
    parts.restore(ob, "", True)
    need(not ob.jms.edits and len([1 for r in ob.jms.gems if r.obj]) == 21, "возврат неполный")
    om.remove_product(ob)
    return f"21 камень ровно; убрано 2 камня и 4 ножки из {len(raw.holders)}, одна сдвинута, всё возвращено"


def t_hardware(x):
    ob = om.create(x.c, "bangle", {"hinge": True, "section": "FLAT", "width": 7, "thick": 2.6, "stones": True, "arc": 120})
    g = om.group_of(ob)
    for a in (90, 45, 180):
        g.clasp_at, g.hinge_at = a, a + 180
        preview.flush()
        need(not ob.jms.error and closed(ob)[0], f"замок на {a}°: {ob.jms.error}")
    lock = om.create(x.c, next(k for k, q in pr.REGISTRY.items() if q.category == "FINDING"))
    om.attach(lock, ob)
    for a in (-90, 30):
        lock.jms.on_angle = a
        p = lock.matrix_basis.translation
        at = np.degrees(np.arctan2(p.x, p.z))
        need(abs(at - a) < 6, f"фурнитура стоит на {at:.0f}° вместо {a}°")
    for o in (lock, ob):
        om.remove_product(o)
    return "замок на 90, 45 и 180°, фурнитура едет по окружности"


def t_curves(x):
    cu = bpy.data.curves.new("JMS тест", "CURVE")
    cu.dimensions = "3D"
    sp = cu.splines.new("BEZIER")
    sp.bezier_points.add(2)
    for b, p in zip(sp.bezier_points, ((0, 0, 0), (10, 5, 0), (20, 0, 5))):
        b.co = p
        b.handle_left, b.handle_right = (p[0] - 3, p[1], p[2]), (p[0] + 3, p[1], p[2])
    c = bpy.data.objects.new("JMS тест", cu)
    x.c.scene.collection.objects.link(c)
    x.c.view_layer.update()
    ob = om.create(x.c, "curve_tube", {"curve": "SOURCE"}, setup=lambda o, g: setattr(g, "path", c))
    need(closed(ob)[0], "труба по кривой не замкнута")
    a = sampling.mesh_arrays(ob.data)[0].max(0)
    sp.bezier_points[1].co = (10, 15, 0)
    om.rebuild(ob, raise_errors=True)
    need(sampling.mesh_arrays(ob.data)[0].max(0)[1] > a[1] + 3, "изделие не следует за кривой")
    om.remove_product(ob)
    bpy.data.objects.remove(c, do_unlink=True)
    bpy.data.curves.remove(cu)
    return "изделие следует за кривой Безье"


def t_text(x):
    a = om.create(x.c, "text", {"body": "Аб 18"})
    ok, v, t = closed(a)
    need(len(t) > 20, "текст пуст")
    how = sampling.text_arrays.method
    if not ok:
        x.rep.warn(f"Сетка текста не замкнута, способ: {how}")
    band = om.create(x.c, "ring_band", {"width_top": 6, "width_bottom": 6})
    e = om.create(x.c, "text", {"body": "Навсегда", "mode": "ENGRAVED", "layout": "INNER", "size": 2, "depth": .3}, setup=lambda o, g: setattr(g, "host", band))
    x.c.view_layer.update()
    base = an.union_volume(*sampling.mesh_arrays(band.data))
    got = an.union_volume(*sampling.object_arrays(band))
    need(got < base, "гравировка не вырезана")
    for o in (a, e, band):
        om.remove_product(o)
    return f"гравировка сняла {base - got:.2f} мм³, способ: {how}"


def t_weight(x):
    ob = om.create(x.c, "organic_form", {"kind": "SUPER", "size": 10, "height": 100, "lobes": 4, "sharp": 0})
    x.c.view_layer.update()
    v, t = sampling.object_arrays(ob)
    rep, g = checks.weigh([(ob, v, t)])
    want = an.volume(v, t) * materials.get(ob.jms.metal)["density"] / 1000
    need(abs(g - want) < want * .01, f"масса {g:.3f} вместо {want:.3f}")
    om.remove_product(ob)
    return f"{g:.3f} г, расхождение методов меньше 1 %"


def t_checks(x):
    ob = om.create(x.c, "ring_band")
    x.c.view_layer.update()
    it = checks.gather([ob])
    s = x.c.scene.jms
    r = checks.check_geometry(it)
    need(r.errors == 0, r.as_text())
    for f in (lambda: checks.check_thickness(it, .5, 4, 800), lambda: checks.check_casting(it, s), lambda: checks.check_cnc(it, s)):
        need(f().lines, "пустой отчёт")
    checks.clear_maps()
    need(not [o for o in bpy.data.objects if o.jms.role == "MAP"], "карты не удалены")
    om.remove_product(ob)
    return "геометрия, толщина, литьё, CNC"


def t_modifiers(x):
    ob = om.create(x.c, "ring_band")
    other = om.create(x.c, "organic_form", {"kind": "PEBBLE"})
    done = []
    for k, (n, _m, need2, _p) in md.TOOLS.items():
        if k == "CURVE":
            continue
        m = md.add(x.c, ob, k, other if need2 else None)
        x.c.view_layer.update()
        need(len(sampling.object_arrays(ob)[1]) or k == "INTERSECT", f"{n}: пустой результат")
        ob.modifiers.remove(m)
        done.append(k)
    for e in [o for o in bpy.data.objects if o.parent == ob and o.type == "EMPTY"]:
        bpy.data.objects.remove(e, do_unlink=True)
    om.remove_product(ob)
    om.remove_product(other)
    return f"{len(done)} инструментов"


def t_export(x):
    ob = om.create(x.c, "ring_signet")
    x.c.view_layer.objects.active = ob
    ob.select_set(True)
    s = x.c.scene.jms
    s.exp_scope, s.exp_units, s.exp_place = "SELECTED", "BU", "KEEP"
    out = []
    for f in ("STL", "3MF", "OBJ", "FBX"):
        s.exp_format = f
        try:
            _r, files = export.export(x.c, os.path.join(x.tmp, "тест " + f), s)
            need(os.path.getsize(files[0]) > 200, f"{f}: пустой файл")
            out.append(f)
        except ValueError as e:
            if f != "FBX":
                raise
            x.rep.warn(f"FBX: {e}")
    v, _t = sampling.object_arrays(ob)
    r = export.writers.read_stl(os.path.join(x.tmp, "тест STL.stl")).reshape(-1, 3)
    need(np.allclose(np.ptp(r, axis=0), np.ptp(v, axis=0), atol=1e-3), "размеры STL не совпадают")
    om.remove_product(ob)
    return ", ".join(out)


def t_project(x):
    ob = om.create(x.c, "ring_band", {"size": 18.5, "relief": "ROPE"})
    p = os.path.join(x.tmp, "параметры.json")
    project.write_json(p, [project.describe(ob)])
    it = project.read_json(p)["items"][0]
    need(abs(it["params"]["size"] - 18.5) < 1e-4 and it["params"]["relief"] == "ROPE", "параметры потеряны")
    v0 = sampling.mesh_arrays(ob.data)[0]
    om.group_of(ob).size = 20
    preview.flush()
    import json
    project.apply_values(ob, json.loads(ob.jms.snapshot))
    need(np.allclose(v0, sampling.mesh_arrays(ob.data)[0], atol=1e-4), "откат не вернул форму")
    try:
        project.apply_values(ob, {"size_system": "RU", "size": 80})
        raise AssertionError("недопустимый размер принят")
    except GeometryError:
        need(abs(om.group_of(ob).size - 18.5) < 1e-3, "параметры испорчены после ошибки")
    om.remove_product(ob)
    return "запись, чтение, откат, защита от недопустимых значений"


STEPS = (("Среда", t_env), ("Генераторы", t_generators), ("Крайние значения", t_extremes), ("Изменение параметров", t_params), ("Посадочные места", t_cut), ("Библиотека камней", t_library_gems), ("Камни изделия", t_gems),
         ("Камень на кольце", t_gem_on_ring), ("Крапаны", t_prongs), ("Закрепки", t_fasten), ("Распределение", t_distribution), ("Камни на браслете", t_bracelets), ("Дорожка по изделию", t_tracks), ("Отдельные детали", t_parts), ("Место фурнитуры", t_hardware), ("Кривые", t_curves), ("Текст", t_text), ("Масса", t_weight), ("Проверки", t_checks),
         ("Модификаторы", t_modifiers), ("Экспорт", t_export), ("Параметры и файлы", t_project), ("Вид и блики", t_shading), ("Гладкость готовой модели", t_surface), ("Студия", t_studio), ("Подготовка для ЧПУ", t_cam),
         ("Паспорт", t_passport), ("Свои элементы", t_library), ("Сборка Final", t_final))


def run(context, only=None):
    rep = Report(f"Самодиагностика Jewel Maker Studio CAD {compat.addon_version()}")
    rep.info(f"{platform.system()} {platform.release()}, Blender {compat.version_text()}, фоновый режим: {'да' if bpy.app.background else 'нет'}")
    win = context.window
    old = win.scene if win else None
    before = {o.as_pointer() for o in bpy.data.objects}
    tmp = tempfile.mkdtemp(prefix="jms_")
    sc = None
    if win:
        sc = bpy.data.scenes.new("Самодиагностика Jewelmaker")
        win.scene = sc
    context.scene.jms.live = True
    preview._cost.clear()
    try:
        x = Ctx(context, rep, tmp)
        for name, fn in STEPS:
            if only is None or name in only:
                x.step(name, fn)
        left = [o.name for o in bpy.data.objects if o.as_pointer() not in before]
        if left:
            rep.warn(f"После тестов остались объекты: {', '.join(left[:8])}")
        else:
            rep.ok("Лишних объектов не осталось")
    finally:
        for o in [o for o in bpy.data.objects if o.as_pointer() not in before]:
            bpy.data.objects.remove(o, do_unlink=True)
        if win:
            win.scene = old
            bpy.data.scenes.remove(sc)
        for m in [m for m in bpy.data.meshes if m.users == 0 and (library.MESH_KEY in m or m.name.endswith((" готовая", " finished")))]:
            bpy.data.meshes.remove(m)
        shutil.rmtree(tmp, ignore_errors=True)
    path = os.path.join(project.user_dir(), "selftest_report.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(rep.as_text())
    return rep, path
