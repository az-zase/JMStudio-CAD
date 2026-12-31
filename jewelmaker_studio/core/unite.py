import json

import bpy
import numpy as np
from mathutils import Matrix

from .i18n import tr
from . import analysis as an
from . import object_manager as om
from . import parts, preview, sampling, shading, solid
from .geometry import MeshData
from .math_utils import GeometryError

LEVELS = {"DRAFT": ("Черновая", .10, 250_000, .16), "NORMAL": ("Обычная", .06, 500_000, .12), "FINE": ("Точная", .04, 1_500_000, .10)}
SKIP_ROLES = {"CUTTER", "NOTCH", "SEAT", "MAP", "GEM", "STUDIO", "CAM"}


def is_united(ob):
    return ob is not None and ob.type == "MESH" and ob.jms.source_mesh is not None


def root_of(ob):
    seen = set()
    while ob is not None and ob.name not in seen:
        seen.add(ob.name)
        up = ob.parent if ob.parent is not None and ob.parent.type == "MESH" else None
        if up is None and om.is_product(ob):
            up = om._cut_host(ob, om.read_values(ob))
        if up is None:
            break
        ob = up
    return ob


def members(root):
    return [o for o in om.product_family(root) if o.type == "MESH" and o.jms.role not in SKIP_ROLES and not sampling.is_gem(o)]


def options(scene=None):
    s = (scene or bpy.context.scene).jms
    return {"level": s.fin_level, "fillet": float(s.fin_fillet)}


def _ours(m):
    return m.name in {om.MOD_CUT, om.MOD_NOTCH} | set(shading.OWN) or m.name.startswith(om.CUT)


def _shape_modifiers(ob):
    mods = [m for m in ob.modifiers if not _ours(m) and m.show_viewport]
    last = []
    while mods and mods[-1].type == "BOOLEAN" and mods[-1].operation in {"UNION", "DIFFERENCE"} and mods[-1].object is not None and mods[-1].object.type == "MESH":
        last.insert(0, mods.pop())
    ops = [m.operation for m in last]
    if ops != sorted(ops) and ops != sorted(ops, reverse=True):
        return mods + last, []
    return mods, last


def _evaluated(context, obs, off=()):
    mods = [m for o in obs for m in o.modifiers if _ours(m)] + list(off)
    was = [(m, m.show_viewport) for m in mods]
    try:
        for m in mods:
            m.show_viewport = False
        context.view_layer.update()
        dg = context.evaluated_depsgraph_get()
        return {o.name: sampling.object_arrays(o, dg) for o in obs}
    finally:
        for m, x in was:
            m.show_viewport = x
        if mods:
            context.view_layer.update()


def _shell(name, v, t):
    v, t, _ = an.topology(v, t)
    e = an.edge_report(t)
    if e["boundary"] or e["nonmanifold"]:
        raise GeometryError(f"«{name}»: сетка не замкнута, открытых рёбер {e['boundary'] + e['nonmanifold']}")
    return MeshData(v, t if an.volume(v, t) > 0 else t[:, ::-1])


class _Built:
    def __init__(self, ob, step):
        gen, vals = om.generator_of(ob), om.read_values(ob)
        a = om.build_of(ob, True, vals=vals)[0]
        k = solid.detail([m for _, m in a.solids + a.holders], step) if a.solids or a.holders else 1.0
        self.a, self.b = a, om.build_of(ob, True, k, vals)[0] if k > 1.05 else a
        self.host = om._cut_host(ob, vals) if any(p.key == "host" for p in gen.params) else ob

    def groups(self, m, fuse, own, exact=()):
        f = lambda items: [x.transformed(m) for x in items]
        out = []
        link = {i for u in self.b.units for i in u[0]}
        fine, usual = [x for i, (_, x) in enumerate(self.b.solids) if i not in link], [x for i, (_, x) in enumerate(self.a.solids) if i not in link]
        if fine:
            out.append(solid.Group(f(fine), f(self.b.notches) + own, f(usual), fuse, exact))
        for (_i, part, mats), (_j, plain, _m) in zip(self.b.units, self.a.units):
            if own or exact:
                out += [solid.Group([x.transformed(m @ k) for x in part], own, [x.transformed(m @ k) for x in plain], fuse, exact) for k in mats]
            else:
                out.append(solid.Group(part, (), plain, fuse, copies=m @ mats))
        if self.b.holders:
            out.append(solid.Group(f([x for _, x in self.b.holders]), [], f([x for _, x in self.a.holders]), fuse))
        return out


def collect(context, objs, frame, step, seats=True, marks=()):
    inv = np.linalg.inv(frame)
    objs = [o for o in objs if o.jms.role not in {"HOLDER", "PART"}]
    built, plain = {}, []
    for o in objs:
        if om.is_product(o):
            built[o.name] = _Built(o, step)
        elif o.jms.role != "INSTANCE":
            plain.append(o)
    user = {o.name: _shape_modifiers(o) for o in objs if o.name in built or o in plain}
    bent = [o for o in objs if o.name in built and user[o.name][0]]
    for o in bent:
        if not is_united(o):
            om.write_mesh(o.data, built[o.name].a.mesh())
    ready = _evaluated(context, plain + bent, [m for o in plain + bent for m in user[o.name][1]]) if plain or bent else {}
    others = {m.object.name: m.object for _x, last in user.values() for m in last}
    others = {k: _shell(k, *v).transformed(inv) for k, v in _evaluated(context, list(others.values())).items()} if others else {}
    cut = {}
    if seats:
        for o in objs:
            b = built.get(o.name)
            if b is not None and b.b.cutters and b.host is not None:
                m = inv @ sampling.world(o)
                cut.setdefault(b.host.name, []).extend(x.transformed(m) for x in b.b.cutters)
    marks = [x.transformed(inv) for x in marks]
    out = []
    for o in objs:
        own, last = cut.get(o.name, []), user.get(o.name, ((), ()))[1]
        own = own + [others[k.object.name] for k in last if k.operation == "DIFFERENCE"]
        join = [others[k.object.name] for k in last if k.operation == "UNION"]
        if join:
            out.append(solid.Group(join, own if last[-1].operation == "DIFFERENCE" else ()))
        m = inv @ sampling.world(o)
        if o.name in ready:
            v, t = ready[o.name]
            if len(t):
                x = _shell(o.name, v, t).transformed(inv)
                b = built.get(o.name)
                own = own + ([y.transformed(m) for y in b.b.notches] if b else [])
                out.append(solid.Group([x], own, None, bool(o.jms.fuse), marks))
                if b and b.b.holders:
                    out.append(solid.Group([y.transformed(m) for _, y in b.b.holders]))
        elif o.name in built:
            out += built[o.name].groups(m, bool(o.jms.fuse), own, marks)
        elif o.jms.role == "INSTANCE":
            out += _instance(o, m, step, built)
    out = [g for g in out if g.solids]
    if not out:
        raise GeometryError("У изделия нет металлических деталей")
    return out


def _instance(o, m, step, cache):
    items = om.distribution_items(om.read_values(o.jms.owner)) if o.jms.owner is not None else []
    src = items[o.get("jms_index", 0) % len(items)] if items else None
    if src is not None and om.is_product(src) and src.type == "MESH":
        if src.name not in cache:
            cache[src.name] = _Built(src, step)
        b = cache[src.name]
        own = [x.transformed(m) for x in b.b.cutters] if b.host == src else []
        return b.groups(m, bool(src.jms.fuse), own)
    v, t = sampling.object_arrays(o, matrix=np.eye(4))
    return [solid.Group([_shell(o.name, v, t).transformed(m)])] if len(t) else []


def surface(context, objs, frame, level="NORMAL", fillet=.12, seats=True, marks=(), step=None, grow=0.0):
    _n, h, points, worst = LEVELS[level]
    if step:
        h, points, worst = step, 0, 9.0
    for r in {root_of(o).name: root_of(o) for o in objs}.values():
        if is_united(r) and any(not om.is_product(o) or any(not _ours(m) for m in o.modifiers) for o in members(r) if o.jms.role not in {"HOLDER", "PART", "INSTANCE"}):
            release(r)
            context.view_layer.update()
    groups = collect(context, objs, frame, h, seats, marks)
    wm = context.window_manager
    wm.progress_begin(0, 100)
    try:
        s = solid.assemble(groups, h, fillet, points=points, tell=lambda x: wm.progress_update(int(100 * x)), grow=grow)
    finally:
        wm.progress_end()
    if s.info["step"] > worst:
        raise GeometryError(f"Изделие слишком крупное для единой сетки: шаг вышел бы {s.info['step']:.2f} мм при допустимых {worst:.2f}")
    if s.info["open"] > .004:
        raise GeometryError("Одна из деталей не замкнута, поверхность вышла бы с ошибками")
    return s


def write_surface(me, s):
    me.clear_geometry()
    nq, nt = len(s.quads), len(s.tris)
    try:
        me.vertices.add(len(s.verts))
        me.vertices.foreach_set("co", s.verts.astype(np.float32).ravel())
        loops = np.concatenate([s.quads.ravel(), s.tris.ravel()]).astype(np.int32)
        me.loops.add(len(loops))
        me.polygons.add(nq + nt)
        start = np.concatenate([np.arange(nq) * 4, nq * 4 + np.arange(nt) * 3]).astype(np.int32)
        me.polygons.foreach_set("loop_start", start)
        me.polygons.foreach_set("vertices", loops)
    except (AttributeError, TypeError, RuntimeError):
        me.clear_geometry()
        me.from_pydata(s.verts.tolist(), [], s.quads.tolist() + s.tris.tolist())
    me.update(calc_edges=True)
    me.validate()
    smooth, deg = shading.settings()
    me.polygons.foreach_set("use_smooth", [smooth] * len(me.polygons))
    e = np.empty(len(me.edges) * 2, np.int32)
    me.edges.foreach_get("vertices", e)
    e = np.sort(e.reshape(-1, 2), 1).astype(np.int64)
    n = len(s.verts)
    want = np.sort(np.asarray(s.sharp, np.int64).reshape(-1, 2), 1)
    if s.info["soft"] < n:
        want = np.vstack([want, _angle_edges(s, deg)])
    me.edges.foreach_set("use_edge_sharp", np.isin(e[:, 0] * n + e[:, 1], want[:, 0] * n + want[:, 1]))
    me.update()


def _angle_edges(s, deg):
    t = s.triangles()
    t = t[t[:, 0] >= s.info["soft"]]
    n, _a = an.tri_normals(s.verts, t)
    e = np.sort(np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]]), 1).astype(np.int64)
    k = e[:, 0] * len(s.verts) + e[:, 1]
    o = np.argsort(k, kind="stable")
    i = np.nonzero(k[o][1:] == k[o][:-1])[0]
    a, b = o[i], o[i + 1]
    m = np.einsum("ij,ij->i", n[a % len(t)], n[b % len(t)]) < np.cos(np.radians(deg))
    return e[a[m]]


def needed(root, fam):
    if len([o for o in fam if o.jms.role not in {"HOLDER", "PART"}]) > 1 or not om.is_product(root):
        return True
    if any(m.type in {"BOOLEAN", "ARRAY", "MIRROR"} for x in _shape_modifiers(root) for m in x):
        return True
    b = om.build_of(root)[0]
    return len(b.solids) > 1 or bool(b.cutters or b.notches or b.holders)


def make(context, ob, level=None, fillet=None, step=None, raise_errors=False):
    root = root_of(ob)
    if root is None or root.type != "MESH":
        om.rebuild(ob, True, raise_errors=True)
        return []
    release(root)
    preview.flush()
    parts.finish(om.product_family(root))
    opt = options(context.scene)
    fam = members(root)
    if not needed(root, fam):
        om.rebuild(root, True, raise_errors=True)
        return []
    frame = sampling.world(root)
    try:
        s = surface(context, fam, frame, level or opt["level"], opt["fillet"] if fillet is None else fillet, step=step)
    except GeometryError as e:
        if raise_errors:
            raise
        for o in fam:
            if om.is_product(o):
                om.rebuild(o, True, raise_errors=True)
        note = f"Единая сетка не построена: {e}. Детали соединены обычными вырезами Blender"
        with preview.suspended():
            root.jms.warnings = "\n".join([x for x in root.jms.warnings.split("\n") if x] + [note])
        return [note]
    with preview.suspended():
        _attach(root, fam, s)
    context.view_layer.update()
    return []


def _attach(root, fam, s):
    me = bpy.data.meshes.new(root.data.name + tr(" готовая"))
    for m in root.data.materials:
        me.materials.append(m)
    write_surface(me, s)
    j = root.jms
    j.source_mesh = root.data
    root.data = me
    root["jms_mods"] = json.dumps({m.name: [m.show_viewport, m.show_render] for m in root.modifiers})
    for m in root.modifiers:
        m.show_viewport = m.show_render = False
    for o in fam:
        o["jms_was"] = json.dumps({"hide": bool(o.hide_get()) if o.name in bpy.context.view_layer.objects else False, "render": bool(o.hide_render),
                                   "quality": o.jms.quality})
        if om.is_product(o):
            o.jms.quality = "FINAL"
        if o != root:
            o.jms.part_of = root
            o.hide_render = True
            _hide(o, True)
    j.quality = "FINAL"
    i = s.info
    j.surface_info = json.dumps({"step": round(i["step"], 4), "points": len(s.verts), "faces": len(s.quads) + len(s.tris), "pieces": i["pieces"], "plain": i["plain"],
                                 "fillet": i["fillet"], "dust": i["dust"]})


def _hide(o, state):
    try:
        o.hide_set(state)
    except RuntimeError:
        pass


def release(ob):
    root = ob if is_united(ob) else ob.jms.part_of if ob is not None else None
    if root is None:
        return False
    if root.mode == "EDIT":
        raise GeometryError("Выйдите из режима редактирования: иначе ручные правки будут потеряны")
    with preview.suspended():
        j = root.jms
        ready, src = root.data, j.source_mesh
        if src is not None:
            if any(o != root and o.type == "MESH" and (o.data == src or o.jms.source_mesh == src) for o in bpy.data.objects):
                src = src.copy()
            j.source_mesh = None
            root.data = src
            if ready.users == 0:
                bpy.data.meshes.remove(ready)
        try:
            mods = json.loads(root.get("jms_mods", "{}"))
        except ValueError:
            mods = {}
        for m in root.modifiers:
            if m.name in mods:
                m.show_viewport, m.show_render = mods[m.name]
        for o in [x for x in bpy.data.objects if x == root or x.jms.part_of == root]:
            try:
                w = json.loads(o.get("jms_was", "{}"))
            except ValueError:
                w = {}
            if o != root:
                o.jms.part_of = None
                o.hide_render = bool(w.get("render", False))
                _hide(o, bool(w.get("hide", False)))
            if om.is_product(o):
                o.jms.quality = w.get("quality", "PREVIEW") or "PREVIEW"
            for k in ("jms_was", "jms_mods"):
                if k in o:
                    del o[k]
        j.surface_info = ""
    return True


def ensure(context, objs):
    notes, names = [], {o.name for o in objs}
    for o in objs:
        r = root_of(o)
        if om.is_product(o) and o.jms.part_of is None and not is_united(r) and o.jms.quality != "FINAL" and r.name in names:
            notes += make(context, r)
    return [o for o in objs if o.jms.part_of is None], notes


def info(ob):
    try:
        return json.loads(ob.jms.surface_info or "{}")
    except ValueError:
        return {}


def base_arrays(ob, inv):
    v, t = sampling.mesh_arrays(ob.jms.source_mesh)
    m = inv @ sampling.world(ob)
    return v @ m[:3, :3].T + m[:3, 3], t


def bake(ob):
    with preview.suspended():
        src = ob.jms.source_mesh
        parts = [o for o in bpy.data.objects if o.jms.part_of == ob]
        ob.jms.source_mesh = None
        if src is not None and src.users == 0:
            bpy.data.meshes.remove(src)
        ob.modifiers.clear()
        for g in [g for r in [ob] + parts for g in om.children_by_role(r, "GEM")]:
            m = Matrix(sampling.world(g).tolist())
            g.parent, g.matrix_world = ob, m
            g.jms.owner, g.jms.role = None, ""
        for o in [ob] + parts:
            for r in ("CUTTER", "NOTCH"):
                for x in om.children_by_role(o, r):
                    om.remove_object(x)
        for o in parts:
            om.remove_object(o)
        for k in ("jms_was", "jms_mods"):
            if k in ob:
                del ob[k]
        ob.jms.gems.clear()
        ob.jms.cutter = None
        ob.jms.generator, ob.jms.surface_info = "", ""
