import json

import bpy
import numpy as np
from mathutils import Matrix

from .i18n import tr
from . import edits, sampling
from . import object_manager as om
from .geometry import MeshData
from .math_utils import trans
from .params import Anchor

ROLES = ("PART", "SEAT")


def alive(o):
    return o is not None and len(o.users_collection) > 0


def _seen(ob):
    try:
        return json.loads(ob.get("jms_seen", "{}"))
    except ValueError:
        return {}


def note(ob, raw, build):
    d, kinds = {}, "I" if ob.type == "EMPTY" else "GHBUS" if ob.jms.parts else "G"
    for k in kinds:
        if k == "G" and not len(ob.jms.gems) or k == "S" and not ob.jms.show_seats:
            continue
        names, C = edits.items(raw, k)
        if len(C):
            d[k] = {"n": len(C), "ids": list(build.keep[k]), "names": names if any(names) else [], "c": np.round(C, 4).tolist()}
    if "B" in d:
        base = edits.core(raw)
        d["B"]["ids"] = [i for i in d["B"]["ids"] if i not in base]
    text = json.dumps(d, ensure_ascii=False, separators=(",", ":")) if d else ""
    if text:
        ob["jms_seen"] = text
    elif "jms_seen" in ob:
        del ob["jms_seen"]


def key_of(o):
    k = o.get("jms_key", "")
    return (k[0], int(k[1:])) if k else None


def lost(ob):
    seen, gone, moved = _seen(ob), [], {}
    if not seen:
        return gone, moved
    if "G" in seen and len(ob.jms.gems) == len(seen["G"]["ids"]):
        gone += [("G", i) for i, r in zip(seen["G"]["ids"], ob.jms.gems) if not alive(r.obj)]
    if "I" in seen:
        there = {o.get("jms_index", -1) for o in om.children_by_role(ob, "INSTANCE") if alive(o)}
        gone += [("I", i) for i in seen["I"]["ids"] if i not in there]
    if ob.jms.parts:
        there = {key_of(o): o for r in ROLES for o in om.children_by_role(ob, r) if alive(o)}
        for k in "HBUS":
            for i in seen.get(k, {}).get("ids", ()):
                o = there.get((k, i))
                if o is None:
                    gone.append((k, i))
                elif k in "HB":
                    m = sampling.npm(o.matrix_basis) @ trans(*(-np.array(list(o["jms_mid"]), float)))
                    was = np.array(list(o["jms_move"]), float).reshape(4, 4)
                    if np.abs(m - was).max() > 2e-5:
                        moved[k, i] = m
    return gone, moved


def absorb(ob):
    if not om.is_product(ob) or om.fresh_uid(ob):
        return False
    gone, moved = lost(ob)
    if not gone and not moved:
        return False
    change(ob, gone, moved)
    if any(k == "G" for k, _i in gone):
        refs = [r.obj for r in ob.jms.gems]
        ob.jms.gems.clear()
        for o in refs:
            if alive(o):
                ob.jms.gems.add().obj = o
            elif o is not None:
                om.remove_object(o)
    s, cut = _seen(ob), set(gone)
    for k, r in s.items():
        r["ids"] = [i for i in r["ids"] if (k, i) not in cut]
    ob["jms_seen"] = json.dumps(s, ensure_ascii=False, separators=(",", ":"))
    for o in om.children_by_role(ob, "PART"):
        if key_of(o) in moved:
            o["jms_move"] = [float(x) for x in moved[key_of(o)].ravel()]
    return True


def change(ob, gone=(), moved=None):
    st, seen, raw = edits.load(ob.jms.edits), _seen(ob), None
    for what, todo in (("del", {k: None for k in gone}), ("mov", moved or {})):
        for (k, i), m in todo.items():
            if k in seen:
                names, C = seen[k]["names"] or [""] * seen[k]["n"], seen[k]["c"]
            else:
                raw = raw or om.build_of(ob)[1]
                names, C = edits.items(raw, k)
            if i < len(C):
                edits.mark(st, what, k, i, names, C, m)
    ob.jms.edits = edits.dump(st)


def _split(raw, build, seats):
    base, out = edits.core(raw), []
    skip = edits.linked(build)
    own = [x for i, x in enumerate(build.solids) if i not in skip]
    for k, src in (("B", own), ("H", build.holders)):
        for i, (n, m) in zip(build.keep[k], src):
            if k == "B" and i in base:
                continue
            c = (m.verts.min(0) + m.verts.max(0)) / 2
            out.append((k, i, n, MeshData(m.verts - c, m.polys), c, build.moves.get((k, i), np.eye(4))))
    at, left = 0, set(build.keep["U"])
    for ids, parts, mats in raw.units:
        one = MeshData.merge(parts)
        out += [("U", at + c, raw.solids[ids[0]][0], one, np.zeros(3), m) for c, m in enumerate(mats) if at + c in left]
        at += len(mats)
    if seats:
        for i, m in zip(build.keep["S"], build.cutters):
            c = (m.verts.min(0) + m.verts.max(0)) / 2
            out.append(("S", i, "Выемка", MeshData(m.verts - c, m.polys), c, np.eye(4)))
    return out


def body(raw, build):
    base, skip = edits.core(raw), edits.linked(build)
    own = [x for i, x in enumerate(build.solids) if i not in skip]
    return MeshData.merge([m for i, (_n, m) in zip(build.keep["B"], own) if i in base])


def sync(ob, raw, build):
    old = {key_of(o): o for r in ROLES for o in om.children_by_role(ob, r)}
    if ob.jms.parts:
        from ..production import materials
        shared = {}
        for k, i, n, m, c, mat in _split(raw, build, ob.jms.show_seats):
            o = old.pop((k, i), None)
            if k == "U":
                me = shared.get(id(m))
                if me is None:
                    me = o.data if o is not None else bpy.data.meshes.new("JMS " + tr(n))
                    om.write_mesh(me, m)
                    shared[id(m)] = me
            else:
                me = o.data if o is not None else bpy.data.meshes.new("JMS " + tr(n))
                om.write_mesh(me, m)
            if o is None:
                o = bpy.data.objects.new(f"{tr(n)} {i + 1}", me)
                om.helper_link(ob, o)
                o.parent = ob
                o.jms.owner, o.jms.role = ob, "SEAT" if k == "S" else "PART"
                o["jms_key"] = f"{k}{i}"
                if k == "S":
                    o.display_type, o.hide_render = "WIRE", True
                    o.lock_location = o.lock_rotation = o.lock_scale = (True, True, True)
                else:
                    if k == "U":
                        o.lock_location = o.lock_rotation = o.lock_scale = (True, True, True)
                    o.jms.metal = ob.jms.metal
                    materials.assign(o)
            elif o.data != me:
                was, o.data = o.data, me
                if was.users == 0:
                    bpy.data.meshes.remove(was)
            o["jms_mid"] = [float(x) for x in c]
            o["jms_move"] = [float(x) for x in np.asarray(mat, float).ravel()]
            o.matrix_parent_inverse.identity()
            o.matrix_basis = Matrix((mat @ trans(*c)).tolist())
    for o in old.values():
        om.remove_object(o)


def show(ob, state):
    from . import preview
    absorb(ob)
    with preview.suspended():
        ob.jms.parts = bool(state)
        if not state:
            ob.jms.show_seats = False
    om.rebuild(ob, raise_errors=True)


def finish(obs):
    for o in [o for o in obs if om.is_product(o)]:
        if o.jms.parts:
            show(o, False)
        elif absorb(o):
            om.rebuild(o, raise_errors=True)


def stones(ob):
    if ob.jms.generator != "setting_gems":
        return None
    src = om.collect_sources(ob, om.generator_of(ob), om.read_values(ob))
    return [Anchor(np.asarray(m, float), float(g.size[0]), float(g.size[1])) for m, g in src.get("gems") or []]


def remove(ob, stones_=(), what="ALL", parts=()):
    absorb(ob)
    todo = list(parts)
    if len(stones_):
        _b, raw, st = om.build_of(ob)
        gone = {j for _e, j in edits._find(st["del"]["G"], *edits.items(raw, "G"))} if "G" in st["del"] else set()
        near = edits.around(raw, stones_, gone if what == "ALL" else (), stones(ob))
        if what in ("ALL", "GEM"):
            todo += [("G", i) for i in stones_]
        if what in ("ALL", "HOLD"):
            todo += [(k, i) for k in "HBU" for i in near[k]]
        if what in ("ALL", "SEAT"):
            todo += [("S", i) for i in near["S"]]
    before = {k: len(om.build_of(ob)[0].keep[k]) for k in edits.KINDS}
    change(ob, dict.fromkeys(todo))
    om.rebuild(ob, raise_errors=True)
    after = om.build_of(ob)[0].keep
    return sum(before[k] - len(after[k]) for k in edits.KINDS)


def restore(ob, kinds=edits.KINDS, moves=False):
    absorb(ob)
    st = edits.load(ob.jms.edits)
    n = edits.drop(st, "mov") if moves else edits.drop(st, "del", kinds)
    ob.jms.edits = edits.dump(st)
    om.rebuild(ob, raise_errors=True)
    return n
