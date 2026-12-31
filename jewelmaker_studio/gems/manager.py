import math

import bpy
import numpy as np
from mathutils import Matrix

from ..core.i18n import tr
from ..core import object_manager as om
from ..core import parts, preview, sampling
from ..core.math_utils import GeometryError, basis
from . import cuts, library


def new_gem(context, cut, stone, w, l):
    return library.create(context, cut, stone, w, w if cut in cuts.SAME else l)


def resize(ob, w, l, h_pct=100.0):
    cut, stone = sampling.gem_info(ob)
    if library.is_own(ob) and cut in cuts.CUTS:
        library.set_gem(ob, cut, stone, w, l)
        ob.scale = (1.0, 1.0, h_pct / 100)
        return
    d = om.local_dims(ob)
    if d.min() <= 0:
        raise GeometryError("Камень не имеет объёма")
    s = (w / d[0], l / d[1])
    ob.scale = (s[0], s[1], min(s) * h_pct / 100)


def modernize(context, gems):
    n = 0
    for ob in gems:
        cut, stone = sampling.gem_info(ob)
        if library.is_own(ob) or cut not in cuts.CUTS:
            continue
        M, g = sampling.measured_gem(ob, np.eye(4))
        w, l = (float(x) for x in g.size)
        library.set_gem(ob, cut, stone if stone != "-" else "DIAMOND", round(w, 3), round(l, 3))
        ob.matrix_world = Matrix(M.tolist())
        n += 1
    return n


def place_gems(context, ob, stone):
    parts.absorb(ob)
    build, raw, _st = om.build_of(ob)
    if raw.anchors and not build.anchors:
        parts.restore(ob, "G")
        build, raw, _st = om.build_of(ob)
    if not build.anchors:
        raise GeometryError("У этого изделия нет мест под камни")
    with preview.suspended():
        for r in list(ob.jms.gems):
            if r.obj is not None:
                om.remove_object(r.obj)
        ob.jms.gems.clear()
        groups = {}
        for a in build.anchors:
            groups.setdefault(a.cut, []).append(a)
        templates = {}
        for cut in groups:
            a = groups[cut][0]
            templates[cut] = new_gem(context, cut, stone, a.w, a.l)
        used = set()
        made = []
        for a in build.anchors:
            t = templates[a.cut]
            g = t if a.cut not in used else t.copy()
            used.add(a.cut)
            if g is not t:
                om.helper_link(ob, g)
            made.append(g)
            ob.jms.gems.add().obj = g
        if "jms_seen" in ob:
            del ob["jms_seen"]
        om.sync_gems(ob, build)
        parts.note(ob, raw, build)
    return len(made)


PLAIN_RINGS = {"ring_band", "ring_signet", "ring_woven", "ring_openwork", "bangle"}


def seat_on_ring(gem, ring):
    top = float(sampling.mesh_arrays(ring.data)[0][:, 2].max())
    v = sampling.mesh_arrays(gem.data)[0] * np.array(gem.scale, float)
    from ..generators.settings import gem_from_mesh
    z = top - gem_from_mesh(v, 32).z0
    s = gem.scale.copy()
    gem.parent = ring
    gem.matrix_parent_inverse.identity()
    gem.matrix_basis = Matrix.Translation((0, 0, z)) @ Matrix.Diagonal((s[0], s[1], s[2], 1))


def selected_gems(context):
    return om.linked_gems([o for o in context.selected_objects if sampling.is_gem(o) or is_layout(o)])


def is_layout(ob):
    return om.is_product(ob) and ob.jms.generator == "distribution"


def layout_of(ob):
    if ob is None or not hasattr(ob, "jms"):
        return None
    if is_layout(ob):
        return ob
    return ob.jms.owner if ob.jms.role == "INSTANCE" and is_layout(ob.jms.owner) else None


def originals(gems):
    out = []
    for g in gems:
        d = layout_of(g)
        src = om.group_of(d).item if d is not None else None
        g = src if src is not None else g
        if g not in out:
            out.append(g)
    return out


def gem_track(context, base, cut, stone, w, l, h_pct, fix):
    gem = new_gem(context, cut, stone, w, l)
    lay = None
    try:
        resize(gem, w, l, h_pct)
        gem.name = tr("Образец камня")

        def setup(ob, g):
            g.item, g.surface = gem, base
            ob.parent = base
            ob.matrix_parent_inverse.identity()
        lay = om.create(context, "distribution", {"layout": "WRAP", "a0": -60, "a1": 60, "gap": .2}, "Дорожка камней", setup=setup)
        gem["jms_sample"] = 1
        gem.hide_set(True)
        gem.hide_render = True
        context.view_layer.update()
        gems = om.linked_gems([lay])
        hold = fasten(context, gems, base, fasten_values(gems, fix)) if fix != "NONE" else None
        return lay, hold
    except Exception:
        if lay is not None:
            om.remove_product(lay)
        else:
            om.remove_object(gem)
        raise


def fasten_values(gems, fix):
    from ..generators import norms
    d = min(min(g.dimensions.x, g.dimensions.y) for g in gems)
    size = sampling.measured_gem(gems[0], np.eye(4))[1]
    vals = {"depth": round(d * .5, 2), "hole_depth": round(max(d * .75, size.pavilion + .3), 2),
            **norms.recommend(fix, sampling.gem_info(gems[0])[0], size.size, size.crown), "fix": fix}
    if fix in ("PRONG", "PAIRS"):
        vals["depth"] = round(size.pavilion + .5, 2)
    return vals


def scene_gems(context):
    return [o for o in context.scene.objects if sampling.is_gem(o) and o.visible_get()]


SELECT = (("ALL", "Все камни"), ("SAME", "Такие же"), ("SIZE", "Того же размера"), ("CUT", "Той же огранки"), ("STONE", "Того же вида"),
          ("OVERLAP", "Пересекающиеся"), ("CLOSE", "Слишком близкие"))


def select_by(context, kind, gap):
    gems = scene_gems(context)
    if kind == "ALL":
        return gems
    if kind in ("OVERLAP", "CLOSE"):
        lim = 0.0 if kind == "OVERLAP" else gap
        bad = [g for g in pair_gaps(gems) if g[2] < lim]
        ids = {o.name for g in bad for o in g[:2]}
        return [g for g in gems if g.name in ids]
    a = context.object
    if not sampling.is_gem(a):
        raise GeometryError("Сделайте активным камень-образец")

    def size(o):
        return tuple(np.round(sampling.measured_gem(o, np.eye(4), None, 24)[1].size, 2))
    ref_info, ref_size = sampling.gem_info(a), size(a)
    test = {"SAME": lambda o: sampling.gem_info(o) == ref_info and size(o) == ref_size, "SIZE": lambda o: size(o) == ref_size,
            "CUT": lambda o: sampling.gem_info(o)[0] == ref_info[0], "STONE": lambda o: sampling.gem_info(o)[1] == ref_info[1]}[kind]
    return [g for g in gems if test(g)]


def snap_to_surface(context, gems, target, depth=0.0):
    dg = context.evaluated_depsgraph_get()
    ev = target.evaluated_get(dg)
    context.view_layer.update()
    inv = target.matrix_world.inverted()
    n3 = target.matrix_world.to_3x3().inverted().transposed()
    done = 0
    for g in gems:
        hit, loc, nor, _ = ev.closest_point_on_mesh(inv @ g.matrix_world.translation)
        if not hit:
            continue
        p = np.array(target.matrix_world @ loc)
        n = np.array(n3 @ nor)
        x = np.array(g.matrix_world.to_3x3().col[0])
        s = g.matrix_world.to_scale()
        n = n / np.linalg.norm(n)
        g.matrix_world = Matrix((basis(p - n * depth, n, x) @ np.diag([s.x, s.y, s.z, 1])).tolist())
        done += 1
    return done


def fasten(context, gems, host, preset):
    root = host

    def setup(ob, g):
        for o in om.gem_refs(gems):
            g.gems.add().obj = o
        g.host = host
        if root is not None:
            ob.parent = root
            ob.matrix_parent_inverse.identity()
    return om.create(context, "setting_gems", preset, "Закрепка", setup=setup)


def fit(ob, gem=None):
    from ..generators import norms
    from ..generators import settings as st
    vals = om.read_values(ob)
    if gem is None:
        if vals.get("gems"):
            gem = sampling.measured_gem(next(g for g in vals["gems"] if sampling.is_gem(g)), np.eye(4))[1]
            cut = sampling.gem_info(vals["gems"][0])[0]
        elif "cut" in vals:
            cut = vals["cut"]
            gem = st.nominal_gem(cut, *st.stone_size(vals))
        else:
            raise GeometryError("У этого изделия нет параметров крапанов")
    fix = vals.get("fix") or {"PRONG": "PRONG", "STONE": "PRONG", "BEZEL": "BEZEL"}.get(vals.get("head"), "PRONG")
    key = "prongs" if "prongs" in vals else "count"
    rec = norms.recommend(fix, cut, gem.size, gem.crown, vals.get(key))
    if "count" in rec:
        rec[key] = rec.pop("count")
    if fix == "BEZEL" and "bezel_wall" in vals:
        rec["bezel_wall"] = rec.pop("wall")
    rec = {k: v for k, v in rec.items() if k in vals}
    with preview.suspended():
        om.write_values(ob, rec)
    return rec


def outline_world(ob, n=48):
    M, g = sampling.measured_gem(ob, np.eye(4), None, n)
    o = np.column_stack([g.outline, np.zeros(len(g.outline)), np.ones(len(g.outline))])
    return (o @ M.T)[:, :3], M, g


def pair_gaps(gems):
    from ..core.math_utils import polyline_distance
    data = [outline_world(g) for g in gems]
    c = np.array([d[1][:3, 3] for d in data])
    r = np.array([np.linalg.norm(d[2].size) / 2 for d in data])
    out = []
    for i in range(len(gems)):
        for j in range(i):
            dist = np.linalg.norm(c[i] - c[j])
            if dist > (r[i] + r[j]) * 1.5:
                continue
            gap = polyline_distance(data[i][0], data[j][0], True, True)
            local = (np.linalg.inv(data[j][1]) @ np.append(c[i], 1))[:3]
            if abs(local[2]) < data[j][2].crown and np.linalg.norm(local[:2]) < min(r[i], r[j]) * .5:
                gap = -abs(gap) - 1e-3
            out.append((gems[i], gems[j], gap))
    return out


def seat_walls(gem, host_caster, rays=32, low=.35):
    M, g = sampling.measured_gem(gem, np.eye(4))
    a = np.linspace(0, 2 * math.pi, rays, endpoint=False)
    d = np.stack([np.cos(a), np.sin(a), 0 * a], 1) @ M[:3, :3].T
    z = -g.girdle / 2 - g.pavilion * low
    o = np.tile((M @ np.array([0, 0, z, 1]))[:3], (rays, 1))
    walls, opened = [], 0
    near = float(np.linalg.norm(g.size)) / 2 * 1.15 + .3
    for t, s in host_caster.hits(o, d, float(np.linalg.norm(g.size)) + 12):
        k = np.nonzero(s < 0)[0]
        if not len(k):
            opened += 1
            continue
        i = k[0]
        if t[i] > near:
            opened += 1
            continue
        depth = 1
        for j in range(i + 1, len(t)):
            depth += 1 if s[j] < 0 else -1
            if depth == 0:
                walls.append(t[j] - t[i])
                break
    return (float(np.percentile(walls, 10)) if walls else None), opened / rays
