import hashlib
import json
import math
import uuid

import bpy
import numpy as np
from mathutils import Matrix

from .i18n import tr
from . import analysis as an
from . import compat, edits, sampling
from . import params as pr
from .geometry import MeshData
from .math_utils import GeometryError, trans
from .track import Skin

COLLECTION = "Jewelmaker"
MOD_CUT = "JMS Seats"
MOD_NOTCH = "JMS Prong notches"
CUT = "JMS cut "
LEGACY = {"JMS Посадочные места": MOD_CUT, "JMS Посадки в крапанах": MOD_NOTCH, "JMS Острые рёбра": "JMS Sharp edges", "JMS Нормали": "JMS Normals"}
LOCAL_CURVES = {"profile_curve", "link_curve", "prong_curve", "profile", "motif_curve"}


def is_product(ob):
    return ob is not None and hasattr(ob, "jms") and ob.jms.generator in pr.REGISTRY


def generator_of(ob):
    return pr.REGISTRY[ob.jms.generator]


def group_of(ob):
    return getattr(ob.jms, "g_" + ob.jms.generator)


def read_values(ob, serial=False):
    g, out = group_of(ob), {}
    for p in generator_of(ob).params:
        if p.kind in ("CURVE", "OBJECT", "COLLECTION", "FONT"):
            if not serial:
                out[p.key] = getattr(g, p.key)
        elif p.kind == "GEMS":
            if not serial:
                out[p.key] = linked_gems([r.obj for r in getattr(g, p.key) if r.obj is not None])
        else:
            out[p.key] = getattr(g, p.key)
    return out


def linked_gems(refs):
    out = []
    for o in refs:
        if not len(o.users_collection):
            continue
        if is_product(o) and o.jms.generator == "distribution":
            out += [k for k in sorted(children_by_role(o, "INSTANCE"), key=lambda k: k.get("jms_index", 0)) if sampling.is_gem(k)]
        elif o not in out:
            out.append(o)
    return out


def gem_refs(gems):
    out, left = [], list(gems)
    for d in {g.jms.owner.name: g.jms.owner for g in gems if g.jms.role == "INSTANCE" and g.jms.owner is not None}.values():
        kids = [k for k in children_by_role(d, "INSTANCE") if sampling.is_gem(k)]
        if all(k in left for k in kids):
            out.append(d)
            left = [g for g in left if g not in kids]
    return out + left


def write_values(ob, values):
    g = group_of(ob)
    gen = generator_of(ob)
    for k, v in values.items():
        p = gen.param(k)
        if p is None or p.kind == "GEMS":
            continue
        if p.kind == "ENUM" and v not in {i[0] for i in p.items}:
            continue
        setattr(g, k, v)


def params_key(ob):
    d = read_values(ob, True)
    g = group_of(ob)
    for p in generator_of(ob).params:
        if p.kind in ("CURVE", "OBJECT", "COLLECTION", "FONT"):
            r = getattr(g, p.key)
            d[p.key] = r.name if r is not None else ""
        elif p.kind == "GEMS":
            d[p.key] = [r.obj.name for r in getattr(g, p.key) if r.obj is not None]
    if ob.jms.edits:
        d["_edits"] = ob.jms.edits
    return hashlib.sha1(json.dumps(d, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:16]


def rename_legacy():
    from ..production import studio
    for x in (bpy.data.collections.get(studio.LEGACY), bpy.data.worlds.get(studio.LEGACY)):
        if x is not None:
            x.name = studio.COLLECTION
    for o in bpy.data.objects:
        for m in o.modifiers if o.type == "MESH" else ():
            if m.name in LEGACY:
                m.name = LEGACY[m.name]
            elif m.name.startswith("JMS вырез "):
                m.name = CUT + m.name[10:]


def children_by_role(ob, role):
    return [o for o in bpy.data.objects if hasattr(o, "jms") and o.jms.owner == ob and o.jms.role == role]


def target_collection(context):
    sc = context.scene
    c = next((c for c in sc.collection.children if c.name.split(".")[0] == COLLECTION), None)
    if c is None:
        c = bpy.data.collections.new(COLLECTION)
        sc.collection.children.link(c)
    return c


def helper_link(owner, ob):
    cols = list(owner.users_collection) or [bpy.context.scene.collection]
    for c in cols:
        if ob.name not in c.objects:
            c.objects.link(ob)


def write_mesh(me, data, angle=None):
    me.clear_geometry()
    me.from_pydata(data.verts.tolist(), [], data.face_list())
    me.update(calc_edges=True)
    n = len(me.polygons)
    if n:
        from . import shading
        smooth, a = shading.settings()
        me.polygons.foreach_set("use_smooth", [smooth] * n)
        if smooth and hasattr(me, "set_sharp_from_angle"):
            me.set_sharp_from_angle(angle=math.radians(a if angle is None else angle))
    me.update()


def boolean_union(parts, solver="EXACT", jitter=0.0):
    if len(parts) < 2:
        return parts[0].verts, parts[0].tris()
    chain = solver == "MANIFOLD"
    rng = np.random.default_rng(7)
    ops = parts if chain else (parts[0], MeshData.merge(parts[1:]))
    sc = bpy.context.scene
    obs, mes = [], []
    try:
        for i, data in enumerate(ops):
            me = bpy.data.meshes.new(f"JMS tmp {i}")
            mes.append(me)
            v = data.verts + rng.uniform(-jitter, jitter, 3) if jitter else data.verts
            me.from_pydata(v.tolist(), [], data.face_list())
            me.update()
            ob = bpy.data.objects.new(f"JMS tmp {i}", me)
            obs.append(ob)
            sc.collection.objects.link(ob)
        for ob in obs[1:]:
            mod = obs[0].modifiers.new("JMS", "BOOLEAN")
            if solver not in compat.enum_ids(mod, "solver"):
                return None
            mod.operation, mod.object, mod.solver = "UNION", ob, solver
            if not chain:
                compat.set_if(mod, "use_self", True)
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        res = bpy.data.meshes.new_from_object(obs[0].evaluated_get(dg), depsgraph=dg)
        mes.append(res)
        v, t = sampling.mesh_arrays(res)
        return (v, t) if len(t) else None
    finally:
        for ob in obs:
            bpy.data.objects.remove(ob, do_unlink=True)
        for me in mes:
            bpy.data.meshes.remove(me)


FUSE_STEPS = (("MANIFOLD", 0.0), ("MANIFOLD", 2e-4), ("EXACT", 0.0), ("EXACT", 2e-4))
CHAIN_LIMIT = 160


def try_fuse(solids, notes):
    from . import analysis as an
    src = MeshData.merge([m for _, m in solids])
    if len(solids) < 2:
        return src
    want = an.union_volume(src.verts, src.tris(), 320)
    why = []
    for solver, jitter in FUSE_STEPS:
        if solver == "MANIFOLD" and len(solids) > CHAIN_LIMIT:
            continue
        r = boolean_union([m for _, m in solids], solver, jitter)
        if r is None:
            why.append(f"{solver}: пусто")
            continue
        v, t, _ = an.topology(*r)
        t = t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])]
        e = an.edge_report(t)
        bad = e["boundary"] + e["nonmanifold"]
        got = an.union_volume(v, t, 320) if not bad else 0.0
        if not bad and abs(got - want) <= max(.02 * want, .05):
            return MeshData(v, t)
        why.append(f"{solver}: " + (f"рёбер с ошибками {bad}" if bad else f"объём {got:.1f} вместо {want:.1f} мм³"))
    notes.append("Сплавление не дало замкнутой оболочки, детали оставлены отдельными (" + "; ".join(why) + ")")
    return src


def world_inverse(ob):
    return np.linalg.inv(sampling.world(ob))


def local_dims(ob):
    if ob.type == "MESH" and len(ob.data.vertices):
        v = np.empty(len(ob.data.vertices) * 3, np.float32)
        ob.data.vertices.foreach_get("co", v)
        return np.ptp(v.reshape(-1, 3), axis=0).astype(float)
    return np.ptp(np.array([list(c) for c in ob.bound_box], float), axis=0)


def object_size(ob):
    d = local_dims(ob) * np.abs(np.array(ob.scale))
    return float(max(d[0], d[1]))


def collect_sources(ob, gen, vals):
    src = {}
    inv = world_inverse(ob)
    for p in gen.params:
        v = vals.get(p.key)
        if p.kind == "CURVE" and v is not None:
            m = None if p.key in LOCAL_CURVES else inv @ sampling.world(v)
            src[p.key] = sampling.curve_splines(v, m)
        elif p.kind == "IMAGE" and v and vals.get("source") == "IMAGE":
            src[p.key] = sampling.image_array(v)
        elif p.kind == "GEMS":
            cache = {}
            src[p.key] = [sampling.measured_gem(g, inv, cache) for g in v if sampling.is_gem(g)]
    if gen.id == "text":
        src["text"] = sampling.text_arrays(vals["body"], vals.get("font"), vals["size"], vals["spacing"], vals["bold"])
    if gen.id == "distribution":
        items = distribution_items(vals)
        if items:
            src["item_size"] = max(object_size(i) for i in items)
            src["item_dims"] = tuple(float(x) for x in np.max([(local_dims(i) * np.abs(np.array(i.scale)))[:2] for i in items], axis=0))
        s = vals.get("surface")
        if s is not None and vals["layout"] == "WRAP":
            src["track"] = track_of(s, inv)
        elif s is not None and vals["layout"] not in ("SURFACE", "RING", "CURVE"):
            src["drape"] = skin_of(s, inv)
        elif s is not None and vals["layout"] == "SURFACE":
            src["surface"] = surface_arrays(s, inv)
        elif s is not None and vals["layout"] == "RING":
            v = surface_arrays(s, inv)[0]
            src["ring_radius"] = float(v[:, 2].max()) if len(v) else 0.0
    return src


def surface_arrays(s, inv):
    from . import unite
    if unite.is_united(s):
        return unite.base_arrays(s, inv)
    cut = s.type == "MESH" and any(m.name == MOD_CUT or m.name.startswith(CUT) for m in s.modifiers)
    return sampling.object_arrays(s, matrix=inv @ sampling.world(s), evaluated=not (cut or is_product(s)))


_skins = {}


def skin_of(s, inv):
    m = inv @ sampling.world(s)
    if is_product(s) and s.type == "MESH":
        key = (params_key(s), tuple(np.round(m, 5).ravel()))
        if _skins.get(s.name, (None,))[0] != key:
            gen, vals = generator_of(s), read_values(s)
            x = build_of(s, True, 1.5, vals)[0].mesh().transformed(m)
            _keep_skin(s.name, key, x.verts, x.tris())
    else:
        v, t = surface_arrays(s, inv)
        key = hashlib.sha1(np.round(v, 4).tobytes() + np.asarray(t).tobytes()).hexdigest()
        if _skins.get(s.name, (None,))[0] != key:
            _keep_skin(s.name, key, v, t)
    return _skins[s.name][1]


def _keep_skin(name, key, v, t):
    if not len(t):
        raise GeometryError(f"У «{name}» нет поверхности")
    while len(_skins) > 7:
        _skins.pop(next(iter(_skins)))
    _skins[name] = (key, Skin(v, t))


def track_of(s, inv):
    from ..generators.chains import CARRIERS
    m = inv @ sampling.world(s)
    if is_product(s) and s.jms.generator in CARRIERS and np.abs(m - np.eye(4)).max() < 1e-5:
        tr = CARRIERS[s.jms.generator](read_values(s))
        if tr is not None:
            return tr
    return skin_of(s, inv)


def attach(ob, base):
    from . import preview
    if base == ob or base.parent == ob:
        raise GeometryError("Деталь нельзя поставить саму на себя")
    old = (ob.parent, Matrix(sampling.world(ob).tolist()))
    with preview.suspended():
        ob.jms.on_base = base
    ob.parent = base
    ob.matrix_parent_inverse.identity()
    try:
        place_on(ob)
    except GeometryError:
        with preview.suspended():
            ob.jms.on_base = None
        ob.parent, ob.matrix_world = old
        raise


def place_on(ob):
    from . import preview, unite
    from .math_utils import basis, rot
    j = ob.jms
    base = j.on_base
    for o in (ob, unite.root_of(ob)):
        unite.release(o)
    tr = track_of(base, np.linalg.inv(sampling.world(base)))
    a, h = math.radians(j.on_angle), 2e-3
    P, N, _u, ok = tr.at(np.array([a, a + h, a - h]), j.on_side)
    if not ok[0]:
        raise GeometryError("В этом месте у изделия нет поверхности: измените угол или сдвиг поперёк")
    t = P[1] - P[2] if ok[1] and ok[2] else np.array([math.cos(a), 0, -math.sin(a)])
    m = basis(P[0] + N[0] * j.on_lift, N[0], t) @ rot((0, 0, 1), math.radians(j.on_spin)) @ rot((1, 0, 0), math.radians(j.on_tilt))
    ob.matrix_basis = Matrix((m @ np.diag([*np.array(ob.scale, float), 1.0])).tolist())
    with preview.suspended():
        j.error = ""


def source_key(ob):
    vals, inv = read_values(ob), world_inverse(ob)
    h = hashlib.sha1()

    def add(a):
        h.update((np.round(np.asarray(a, float), 4) + 0.0).tobytes())
    for p in generator_of(ob).params:
        v = vals.get(p.key)
        if v is None or p.key == "host":
            continue
        if p.kind == "CURVE":
            for pts, closed, rad in sampling.curve_splines(v, None if p.key in LOCAL_CURVES else inv @ sampling.world(v)):
                add(pts)
                add(rad)
                add([closed])
        elif p.kind == "GEMS":
            for g in v:
                add(inv @ sampling.world(g))
                h.update(g.data.name.encode())
        elif p.kind == "OBJECT" and p.key == "surface":
            if is_product(v) and v.type == "MESH" and vals["layout"] not in ("SURFACE", "RING"):
                h.update(params_key(v).encode())
                add(inv @ sampling.world(v))
            else:
                add(surface_arrays(v, inv)[0])
        elif p.kind == "OBJECT":
            add(object_size(v))
            h.update((v.data.name if v.data else "").encode())
        elif p.kind == "COLLECTION":
            for o in distribution_items(vals):
                add(object_size(o))
                h.update(o.name.encode())
    return h.hexdigest()


def distribution_items(vals):
    c, i = vals.get("collection"), vals.get("item")
    if c is not None:
        return [o for o in sorted(c.objects, key=lambda o: o.name) if o.type != "EMPTY" and o.jms.role != "INSTANCE"]
    return [i] if i is not None else []


def build_of(ob, final=False, detail=0.0, vals=None, moved=True):
    gen = generator_of(ob)
    vals = read_values(ob) if vals is None else vals
    raw = pr.run(gen.id, vals, final, collect_sources(ob, gen, vals), detail)
    st = edits.load(ob.jms.edits)
    return edits.apply(raw, st, moved), raw, st


def rebuild(ob, final=False, raise_errors=False):
    from . import parts, preview, unite
    if not is_product(ob):
        return False
    j = ob.jms
    gen = generator_of(ob)
    fresh_uid(ob)
    try:
        if ob.mode == "EDIT":
            raise GeometryError("Выйдите из режима редактирования: иначе ручные правки будут потеряны")
        for o in (ob, unite.root_of(ob)):
            unite.release(o)
        with preview.suspended():
            parts.absorb(ob)
            if final and j.parts:
                j.parts = j.show_seats = False
        vals = read_values(ob)
        build, raw, st = build_of(ob, final, vals=vals, moved=not j.parts)
        notes = list(build.warnings)
        data = None
        if ob.type == "MESH" and j.parts:
            data = parts.body(raw, build)
        elif ob.type == "MESH":
            data = try_fuse(build.solids, notes) if final and j.fuse and len(build.solids) > 1 else build.mesh()
    except GeometryError as e:
        with preview.suspended():
            j.error = str(e)
        if raise_errors:
            raise
        return False
    with preview.suspended():
        if data is not None:
            write_mesh(ob.data, data)
        sync_cutter(ob, build, vals, final)
        sync_notch(ob, build, final)
        sync_holders(ob, build)
        parts.sync(ob, raw, build)
        if gen.category == "DISTRIBUTION":
            sync_instances(ob, build, vals)
        sync_gems(ob, build)
        parts.note(ob, raw, build)
        j.edits = edits.dump(st)
        j.error, j.built_key, j.quality = "", params_key(ob), "FINAL" if final else "PREVIEW"
        j.schema = pr.SCHEMA_VERSION
        j.info = json.dumps({k: str(v) for k, v in build.info.items()}, ensure_ascii=False)
        j.warnings = "\n".join(notes)
        from . import shading
        shading.sync(ob)
        for o in children_by_role(ob, "HOLDER") + [_cut_host(ob, vals)]:
            shading.sync(o)
        preview.track(ob, vals)
    for o in [o for o in bpy.data.objects if o.jms.on_base == ob]:
        try:
            place_on(o)
        except GeometryError as e:
            with preview.suspended():
                o.jms.error = str(e)
    if gen.category == "DISTRIBUTION":
        for o in list(bpy.data.objects):
            if is_product(o) and o.jms.generator == "setting_gems" and any(r.obj == ob for r in group_of(o).gems):
                preview.request(o)
    return True


def fresh_uid(ob):
    j = ob.jms
    if not any(o.jms.uid == j.uid and o != ob and is_product(o) for o in bpy.data.objects):
        return False
    from . import parts, preview
    with preview.suspended():
        j.uid = uuid.uuid4().hex
        j.parts = j.show_seats = False
        seen = {k: r for k, r in parts._seen(ob).items() if k == "G"}
        ob["jms_seen"] = json.dumps(seen, ensure_ascii=False)
        for r in j.gems:
            g = r.obj
            if g is not None and g.jms.owner not in (None, ob):
                n = g.copy()
                helper_link(ob, n)
                n.jms.owner = ob
                r.obj = n
    return True


def _cut_host(ob, vals):
    h = vals.get("host")
    return h if h is not None and h.type == "MESH" else None


def cut_modifier_name(ob, host):
    return MOD_CUT if host == ob else f"{CUT}{ob.jms.uid[:8]}"


def sync_cutter(ob, build, vals, final):
    j = ob.jms
    has_host = any(p.key == "host" for p in generator_of(ob).params)
    host = _cut_host(ob, vals) if has_host else ob
    name = f"{CUT}{j.uid[:8]}"
    if has_host:
        for o in bpy.data.objects:
            if o.type == "MESH" and o != host and name in o.modifiers:
                o.modifiers.remove(o.modifiers[name])
    cu = j.cutter
    if cu is not None and cu.jms.owner != ob:
        cu = j.cutter = None
        if MOD_CUT in ob.modifiers:
            ob.modifiers.remove(ob.modifiers[MOD_CUT])
    if not build.cutters:
        if cu is not None:
            remove_object(cu)
            j.cutter = None
        if host is not None:
            m = host.modifiers.get(cut_modifier_name(ob, host))
            if m is not None:
                host.modifiers.remove(m)
        return
    if cu is None:
        cu = bpy.data.objects.new(f"{ob.name} - {tr('кастеры')}", bpy.data.meshes.new("JMS cutters"))
        helper_link(ob, cu)
        cu.parent = ob
        cu.jms.owner, cu.jms.role = ob, "CUTTER"
        cu.display_type, cu.hide_render = "WIRE", True
        j.cutter = cu
        try:
            cu.hide_set(not bpy.context.scene.jms.show_cutters)
        except RuntimeError:
            pass
    write_mesh(cu.data, build.cutter_mesh())
    if host is None:
        return
    mn = cut_modifier_name(ob, host)
    m = host.modifiers.get(mn)
    if m is None:
        m = host.modifiers.new(mn, "BOOLEAN")
        m.operation = "DIFFERENCE"
    m.object = cu
    s = bpy.context.scene.jms
    m.show_viewport = bool(final or (s.cut_preview and len(build.cutters) <= s.cut_limit))
    m.show_render = True
    cu["jms_exact"] = int(not (m.show_viewport and disjoint(build.cutters)))
    pick_solver(host)


def _shells(m):
    t = m.tris()
    lab, n = an.components(t, len(m.verts))
    return [m] if n < 2 else [MeshData(m.verts, t[lab == i]) for i in range(n)]


def disjoint(cutters):
    if len(cutters) < 4:
        cutters = [x for m in cutters for x in _shells(m)]
    n = len(cutters)
    if n < 2:
        return True
    if n > 400:
        return False
    lo, hi = np.array([m.verts.min(0) for m in cutters]), np.array([m.verts.max(0) for m in cutters])
    if not np.triu((lo[:, None] <= hi[None]).all(-1) & (hi[:, None] >= lo[None]).all(-1), 1).any():
        return True
    from .solid import touching
    return next(iter(touching(cutters, .15)), None) is None


def pick_solver(host):
    mods = [m for m in host.modifiers if m.type == "BOOLEAN" and (m.name in (MOD_CUT, MOD_NOTCH) or m.name.startswith(CUT)) and m.object is not None]
    exact = any(m.object.get("jms_exact", 1) for m in mods if m.show_viewport) or any(m.type == "BOOLEAN" and m not in mods for m in host.modifiers)
    if not exact and not is_product(host):
        key = f"{len(host.data.vertices)}/{len(host.data.polygons)}"
        if host.get("jms_closed", "")[1:] != key:
            v, t = sampling.mesh_arrays(host.data)
            e = an.edge_report(an.topology(v, t)[1]) if len(t) else {"boundary": 1, "nonmanifold": 0}
            host["jms_closed"] = ("0" if e["boundary"] or e["nonmanifold"] else "1") + key
        exact = host["jms_closed"][0] == "0"
    for m in mods:
        compat.solver(m, ("EXACT", "MANIFOLD", "FLOAT", "FAST") if exact else ("MANIFOLD", "EXACT", "FLOAT", "FAST"))


def helper(ob, role, title, wire=True):
    old = children_by_role(ob, role)
    if old:
        return old[0]
    h = bpy.data.objects.new(f"{ob.name} - {tr(title)}", bpy.data.meshes.new("JMS " + tr(title)))
    helper_link(ob, h)
    h.parent = ob
    h.jms.owner, h.jms.role = ob, role
    if wire:
        h.display_type, h.hide_render = "WIRE", True
        try:
            h.hide_set(not bpy.context.scene.jms.show_cutters)
        except RuntimeError:
            pass
    return h


def sync_notch(ob, build, final):
    m = ob.modifiers.get(MOD_NOTCH) if ob.type == "MESH" else None
    if not build.notches:
        if m is not None:
            ob.modifiers.remove(m)
        for o in children_by_role(ob, "NOTCH"):
            remove_object(o)
        return
    h = helper(ob, "NOTCH", "посадки")
    write_mesh(h.data, build.notch_mesh())
    if m is None:
        m = ob.modifiers.new(MOD_NOTCH, "BOOLEAN")
        m.operation = "DIFFERENCE"
    m.object = h
    s = bpy.context.scene.jms
    m.show_viewport = bool(final or (s.cut_preview and len(build.notches) <= s.cut_limit))
    m.show_render = True
    h["jms_exact"] = int(not (m.show_viewport and disjoint(build.notches)))
    pick_solver(ob)


def sync_holders(ob, build):
    old = children_by_role(ob, "HOLDER")
    if not build.holders or ob.jms.parts:
        for o in old:
            remove_object(o)
        return
    h = old[0] if old else None
    if h is None:
        h = bpy.data.objects.new(f"{ob.name} - {tr('корнеры')}", bpy.data.meshes.new("JMS beads"))
        helper_link(ob, h)
        h.parent = ob
        h.jms.owner, h.jms.role = ob, "HOLDER"
        from ..production import materials
        h.jms.metal = ob.jms.metal
        materials.assign(h)
    write_mesh(h.data, build.holder_mesh())


def sync_instances(ob, build, vals):
    items = distribution_items(vals)
    ob.empty_display_size = vals["radius"] if vals["layout"] in ("CIRCLE", "RADIAL", "SPIRAL", "RANDOM") else 2.0
    ob.show_in_front = True
    old = {o.get("jms_index", 0): o for o in children_by_role(ob, "INSTANCE")}
    if not items:
        return
    for i, m in zip(build.keep["I"], build.instances):
        src = items[i % len(items)]
        it = old.pop(i, None)
        if it is not None and it.type != src.type:
            remove_object(it)
            it = None
        if it is not None and it.data != src.data:
            it.data = src.data
            for k in ("gem", "jms_dummy"):
                if k in src:
                    it[k] = src[k].to_dict() if hasattr(src[k], "to_dict") else src[k]
        if it is None:
            it = src.copy()
            it.animation_data_clear()
            it.jms.generator, it.jms.role, it.jms.owner, it.jms.cutter = "", "INSTANCE", ob, None
            it.jms.gems.clear()
            it["jms_index"] = i
            helper_link(ob, it)
            it.parent = ob
            it.hide_render = False
        it.matrix_parent_inverse.identity()
        sc = np.diag([*np.array(src.scale, float), 1.0])
        it.matrix_basis = Matrix((m @ sc).tolist())
    for it in old.values():
        remove_object(it)


def gem_matrix(anchor, gem_ob):
    from ..generators.settings import gem_from_mesh
    v = np.empty(len(gem_ob.data.vertices) * 3, np.float32)
    gem_ob.data.vertices.foreach_get("co", v)
    g = gem_from_mesh(v.reshape(-1, 3).astype(float), 32)
    w, l = g.size
    s = np.array([anchor.w / w, anchor.l / l])
    k = float(s.min())
    return anchor.matrix @ np.diag([s[0], s[1], k, 1]) @ trans(0, 0, -g.z0)


def sync_gems(ob, build, template=None):
    from . import parts
    j = ob.jms
    old = [r.obj for r in j.gems if r.obj is not None]
    if template is None and not old:
        return 0
    template = template or old[0]
    ids = parts._seen(ob).get("G", {}).get("ids", ())
    ids = ids if len(ids) == len(old) else range(len(old))
    mine, spare = dict(zip(ids, old)), []
    want = build.keep.get("G") or list(range(len(build.anchors)))
    spare = [mine.pop(i) for i in list(mine) if i not in set(want)]
    base, refs = None, []
    for i, a in zip(want, build.anchors):
        g = mine.pop(i, None)
        if g is None and spare:
            g = spare.pop(next((k for k, x in enumerate(spare) if sampling.gem_info(x)[0] == a.cut), 0))
        if g is None:
            like = next((x for x in refs + old if sampling.gem_info(x)[0] == a.cut), template)
            g = like if like not in refs + old and like is template else like.copy()
            if g is not like:
                g.jms.role = "GEM"
                g.jms.gems.clear()
            helper_link(ob, g)
        refs.append(g)
        g.jms.owner, g.jms.role = ob, "GEM"
        g.parent = ob
        g.matrix_parent_inverse.identity()
        key = (g.data.name, a.w, a.l)
        if base is None or base[0] != key:
            base = (key, np.linalg.inv(a.matrix) @ gem_matrix(a, g))
        g.matrix_basis = Matrix((a.matrix @ base[1]).tolist())
    for g in spare + list(mine.values()):
        remove_object(g)
    j.gems.clear()
    for g in refs:
        j.gems.add().obj = g
    return len(refs)


def create(context, gen_id, values=None, name=None, matrix=None, final=False, setup=None):
    from . import preview
    gen = pr.REGISTRY[gen_id]
    me = None if gen.category == "DISTRIBUTION" else bpy.data.meshes.new(tr(name or gen.label))
    ob = bpy.data.objects.new(tr(name or gen.label), me)
    try:
        target_collection(context).objects.link(ob)
        if me is None:
            ob.empty_display_type, ob.empty_display_size = "PLAIN_AXES", 2.0
        if matrix is not None:
            ob.matrix_world = matrix
        with preview.suspended():
            ob.jms.generator, ob.jms.uid = gen_id, uuid.uuid4().hex
            write_values(ob, values or {})
            if setup is not None:
                setup(ob, group_of(ob))
        context.view_layer.update()
        rebuild(ob, final, raise_errors=True)
        commit(ob)
        if ob.type == "MESH":
            from ..production import materials
            materials.assign(ob)
    except Exception:
        remove_product(ob)
        raise
    return ob


def commit(ob):
    from . import preview
    with preview.suspended():
        ob.jms.snapshot = json.dumps(read_values(ob, True), ensure_ascii=False)


def remove_object(ob):
    data = ob.data
    bpy.data.objects.remove(ob, do_unlink=True)
    if isinstance(data, bpy.types.Mesh) and data.users == 0:
        bpy.data.meshes.remove(data)


def remove_product(ob):
    from . import preview, unite
    unite.release(ob)
    name = f"{CUT}{ob.jms.uid[:8]}"
    src = read_values(ob).get("item") if ob.jms.generator == "distribution" else None
    if src is not None and src.name in bpy.context.view_layer.objects:
        src.hide_set(False)
        src.hide_render = False
    with preview.suspended():
        for o in bpy.data.objects:
            if o.type == "MESH" and name in o.modifiers:
                o.modifiers.remove(o.modifiers[name])
        kids = [o for r in ("CUTTER", "NOTCH", "HOLDER", "PART", "SEAT", "INSTANCE", "GEM", "MAP") for o in children_by_role(ob, r)]
        for o in kids:
            remove_object(o)
        remove_object(ob)
        if src is not None and "jms_sample" in src and not any(is_product(o) and o.jms.generator == "distribution" and group_of(o).item == src for o in bpy.data.objects):
            remove_object(src)


def dependents(bodies):
    ps = [o for o in bpy.data.objects if is_product(o) and o not in bodies]
    lays = [o for o in ps if o.jms.generator == "distribution" and group_of(o).surface in bodies]
    return lays + [o for o in ps if o.jms.generator == "setting_gems" and len(group_of(o).gems) and all(r.obj in lays for r in group_of(o).gems)]


def bake(ob):
    from . import parts, preview, unite
    if unite.is_united(ob):
        unite.bake(ob)
        return
    parts.finish([ob])
    dg = bpy.context.evaluated_depsgraph_get()
    with preview.suspended():
        if ob.type == "MESH":
            new = bpy.data.meshes.new_from_object(ob.evaluated_get(dg), depsgraph=dg)
            old = ob.data
            ob.modifiers.clear()
            ob.data = new
            new.name = old.name
            if old.users == 0:
                bpy.data.meshes.remove(old)
        for o in children_by_role(ob, "INSTANCE") + children_by_role(ob, "GEM") + children_by_role(ob, "HOLDER"):
            o.jms.owner, o.jms.role = None, ""
        if ob.jms.cutter is not None:
            host = _cut_host(ob, read_values(ob))
            if host is None or host == ob:
                remove_object(ob.jms.cutter)
                ob.jms.cutter = None
        for o in children_by_role(ob, "NOTCH"):
            remove_object(o)
        ob.jms.gems.clear()
        ob.jms.generator = ""


def product_family(ob):
    from . import unite
    root = unite.root_of(ob)
    out, stack = [], [root]
    while stack:
        o = stack.pop()
        if o not in out:
            out.append(o)
            stack += list(o.children)
            stack += [x for x in bpy.data.objects if is_product(x) and _cut_host(x, read_values(x)) == o]
    return out


def is_metal(o):
    return o.type == "MESH" and o.jms.part_of is None and o.jms.role not in {"CUTTER", "NOTCH", "SEAT", "MAP", "GEM", "STUDIO", "CAM"} and not sampling.is_gem(o)
