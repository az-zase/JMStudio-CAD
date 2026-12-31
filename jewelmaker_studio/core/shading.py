import math

import bpy

from . import compat

MOD_SHARP = "JMS Sharp edges"
MOD_NORMAL = "JMS Normals"
GROUP = "JMS Sharp by angle"
OWN = (MOD_SHARP, MOD_NORMAL)
_broken = False


def settings():
    try:
        s = bpy.context.scene.jms
        return s.shade == "SMOOTH", float(s.shade_angle)
    except AttributeError:
        return True, 40.0


def _group():
    g = bpy.data.node_groups.get(GROUP)
    if g is not None and len(g.nodes):
        return g
    g = bpy.data.node_groups.new(GROUP, "GeometryNodeTree")
    try:
        g.interface.new_socket(name="Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        g.interface.new_socket(name="Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        new, link = g.nodes.new, g.links.new
        i, o = new("NodeGroupInput"), new("NodeGroupOutput")
        ang, cmp, sh = new("GeometryNodeInputMeshEdgeAngle"), new("ShaderNodeMath"), new("GeometryNodeSetShadeSmooth")
        for n, x in ((i, -400), (ang, -400), (cmp, -200), (sh, 0), (o, 200)):
            n.location = (x, -200 if n in (ang, cmp) else 0)
        cmp.operation = "GREATER_THAN"
        cmp.name = "Порог"
        compat.set_if(sh, "domain", "EDGE")
        link(ang.outputs[0], cmp.inputs[0])
        link(i.outputs[0], sh.inputs[0])
        link(cmp.outputs[0], sh.inputs[1])
        sh.inputs[2].default_value = False
        link(sh.outputs[0], o.inputs[0])
    except Exception:
        bpy.data.node_groups.remove(g)
        raise
    return g


def set_angle(deg):
    g = bpy.data.node_groups.get(GROUP)
    if g is not None and "Порог" in g.nodes:
        g.nodes["Порог"].inputs[1].default_value = math.radians(deg)


def strip(ob):
    for n in OWN:
        m = ob.modifiers.get(n)
        if m is not None:
            ob.modifiers.remove(m)


def sync(ob):
    global _broken
    if ob is None or ob.type != "MESH" or not hasattr(ob, "modifiers") or ob.jms.source_mesh is not None:
        return
    smooth, deg = settings()
    if not smooth or not len(ob.data.polygons):
        strip(ob)
        return
    names = [m.name for m in ob.modifiers]
    want = [MOD_NORMAL] if _broken else list(OWN)
    if names[-len(want):] == want:
        set_angle(deg)
        return
    strip(ob)
    if not _broken:
        try:
            m = ob.modifiers.new(MOD_SHARP, "NODES")
            m.node_group = _group()
            set_angle(deg)
        except Exception as e:
            _broken = True
            print(f"Jewelmaker: узлы острых рёбер недоступны ({type(e).__name__}: {e}), остаются взвешенные нормали")
            strip(ob)
    m = ob.modifiers.new(MOD_NORMAL, "WEIGHTED_NORMAL")
    if m is not None:
        compat.set_if(m, "mode", "FACE_AREA_WITH_ANGLE")
        compat.set_if(m, "weight", 50)
        compat.set_if(m, "keep_sharp", True)


def working():
    return not _broken


def refresh(context):
    from . import object_manager as om
    smooth, deg = settings()
    hosts = {o.name for o in bpy.data.objects if o.type == "MESH" and any(m.name.startswith("JMS ") and m.type == "BOOLEAN" for m in o.modifiers)}
    for ob in bpy.data.objects:
        if ob.type != "MESH" or not (om.is_product(ob) or ob.jms.role in {"HOLDER", "PART"} or ob.name in hosts):
            continue
        me = ob.data
        if len(me.polygons):
            me.polygons.foreach_set("use_smooth", [smooth] * len(me.polygons))
            if smooth and ob.jms.source_mesh is None and hasattr(me, "set_sharp_from_angle"):
                me.set_sharp_from_angle(angle=math.radians(deg))
            me.update()
        sync(ob)
    set_angle(deg)


def on_change(self, context):
    refresh(context)


def views(context):
    return [a.spaces.active for a in (context.screen.areas if context.screen else []) if a.type == "VIEW_3D"]


def set_view(context, kind):
    n = 0
    for sp in views(context):
        if kind == "WIRE":
            sp.overlay.show_overlays = True
            sp.overlay.show_wireframes = not sp.overlay.show_wireframes
            compat.set_if(sp.overlay, "wireframe_threshold", 1.0)
        else:
            sp.shading.type = kind
        n += 1
    return n
