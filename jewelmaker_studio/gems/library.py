import bpy

from ..core.i18n import tr
from ..core import object_manager as om
from ..core import sampling
from ..core.compat import set_if
from ..production import materials
from . import cuts, stones

MESH_KEY = "jms_gem"


def _key(cut, stone, w, l):
    return f"{cut}|{stone}|{w:.3f}|{l:.3f}"


def mesh_for(cut, stone, w, l):
    l = w if cut in cuts.SAME else l
    key = _key(cut, stone, w, l)
    for me in bpy.data.meshes:
        if me.get(MESH_KEY) == key and len(me.vertices):
            return me
    data = cuts.build(cut, w, l)
    size = f"{w:.2f}" if abs(w - l) < 1e-6 else f"{w:.2f}x{l:.2f}"
    me = bpy.data.meshes.new(f"{cuts.CUTS[cut][0]} {size} {stones.info(stone)[0]}")
    me.from_pydata(data.verts.tolist(), [], data.face_list())
    me.update(calc_edges=True)
    if len(me.polygons):
        me.polygons.foreach_set("use_smooth", [cut in cuts.SMOOTH] * len(me.polygons))
    if cut in cuts.SMOOTH and hasattr(me, "set_sharp_from_angle"):
        me.set_sharp_from_angle(angle=.9)
    me.update()
    me[MESH_KEY] = key
    me.materials.append(material(stone))
    return me


def is_own(ob):
    return ob.type == "MESH" and ob.data is not None and MESH_KEY in ob.data


def set_gem(ob, cut, stone, w, l):
    me = mesh_for(cut, stone, w, l)
    old = ob.data
    if old != me:
        ob.data = me
        if old is not None and old.users == 0:
            bpy.data.meshes.remove(old)
    for k in ("jms_dummy", "gem"):
        if k in ob:
            del ob[k]
    ob["gem"] = {"cut": cut, "stone": stone}


def create(context, cut, stone, w, l):
    me = mesh_for(cut, stone, w, l)
    ob = bpy.data.objects.new(f"{tr(stones.info(stone)[0])} {tr(cuts.CUTS[cut][0]).split(' (')[0].lower()}", me)
    ob["gem"] = {"cut": cut, "stone": stone}
    om.target_collection(context).objects.link(ob)
    return ob


def material(stone):
    name, _d, ior, disp, color, kind = stones.info(stone)
    title = tr("JMS Камень ") + tr(name)
    m = bpy.data.materials.get(title)
    if m is not None:
        return m
    m = bpy.data.materials.new(title)
    m.diffuse_color = (*color, 1.0)
    m.metallic, m.roughness = 0.0, .05
    if m.node_tree is None:
        set_if(m, "use_nodes", True)
    if m.node_tree is not None:
        try:
            _nodes(m, ior, disp, color, kind, stone)
        except (KeyError, RuntimeError, TypeError, AttributeError, IndexError) as e:
            print(f"Jewelmaker: материал «{title}» упрощён ({e})")
    set_if(m, "use_raytrace_refraction", True)
    set_if(m, "use_screen_refraction", True)
    return m


def _nodes(m, ior, disp, color, kind, stone):
    nt = m.node_tree
    if kind != "T":
        p = materials.principled(m)
        for k, v in (("Base Color", (*color, 1.0)), ("Metallic", .85 if stone == "HEMATITE" else 0.0), ("Roughness", .22 if kind == "M" else .12), ("IOR", ior),
                     ("Transmission Weight", .55 if kind == "M" else 0.0), ("Coat Weight", .6 if stone == "PEARL" else .2), ("Subsurface Weight", .0)):
            if k in p.inputs:
                p.inputs[k].default_value = v
        return
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (600, 0)
    c = [max(x, 0.0) ** .5 for x in color]
    parts = [(0, ior - disp * .5), (1, ior), (2, ior + disp * .5)] if disp > .012 else [(None, ior)]
    last = None
    for i, (ch, n) in enumerate(parts):
        g = nt.nodes.new("ShaderNodeBsdfGlass")
        g.location = (0, 200 - i * 200)
        col = [c[k] if ch is None or k == ch else 0.0 for k in range(3)]
        g.inputs["Color"].default_value = (*col, 1.0)
        g.inputs["Roughness"].default_value = 0.0
        g.inputs["IOR"].default_value = n
        if last is None:
            last = g
        else:
            a = nt.nodes.new("ShaderNodeAddShader")
            a.location = (200 * i, 100)
            nt.links.new(last.outputs[0], a.inputs[0])
            nt.links.new(g.outputs[0], a.inputs[1])
            last = a
    nt.links.new(last.outputs[0], out.inputs[0])


def describe(ob, depsgraph=None):
    import numpy as np

    from ..core import analysis as an
    cut, stone = sampling.gem_info(ob)
    _m, g = sampling.measured_gem(ob, np.eye(4), None, 32)
    v, t = sampling.object_arrays(ob, depsgraph, evaluated=False)
    w, l = (float(x) for x in g.size)
    vol = abs(an.volume(v, t))
    return {"cut": cut, "stone": stone, "cut_name": cuts.CUTS[cut][0] if cut in cuts.CUTS else cut.title(), "stone_name": stones.info(stone)[0] if stone != "-" else "не указан",
            "w": w, "l": l, "h": g.crown + g.pavilion, "ct": stones.carats(vol, stone)}


def table(gems):
    rows, cache = {}, {}
    for o in gems:
        k0 = (o.data.name, tuple(round(x, 4) for x in o.matrix_world.to_scale()), str(sampling.gem_info(o)))
        d = cache.get(k0)
        if d is None:
            d = cache[k0] = describe(o)
        k = (d["stone"], d["cut"], round(d["w"], 2), round(d["l"], 2))
        r = rows.setdefault(k, [d, 0, 0.0])
        r[1] += 1
        r[2] += d["ct"]
    return [tuple(r) for _, r in sorted(rows.items(), key=lambda x: -x[1][0]["w"])]
