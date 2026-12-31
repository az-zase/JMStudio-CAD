import math

import bpy

from ..core.i18n import tr
from ..core import compat
from ..core.math_utils import GeometryError

TOOLS = {
    "UNION": ("Сложение", "BOOLEAN", True, ("operation", "solver", "object")),
    "DIFFERENCE": ("Вычитание", "BOOLEAN", True, ("operation", "solver", "object")),
    "INTERSECT": ("Пересечение", "BOOLEAN", True, ("operation", "solver", "object")),
    "BEVEL": ("Фаска / скругление", "BEVEL", False, ("width", "segments", "limit_method", "angle_limit", "profile")),
    "SOLIDIFY": ("Толщина листа", "SOLIDIFY", False, ("thickness", "offset", "use_even_offset")),
    "OFFSET": ("Смещение поверхности", "DISPLACE", False, ("strength", "mid_level")),
    "SHELL": ("Оболочка", "SOLIDIFY", False, ("thickness", "offset", "use_even_offset", "use_rim")),
    "REMESH": ("Перестройка сетки", "REMESH", False, ("mode", "voxel_size", "adaptivity", "use_smooth_shade")),
    "SMOOTH": ("Сглаживание", "SMOOTH", False, ("factor", "iterations")),
    "SUBSURF": ("Подразделение", "SUBSURF", False, ("subdivision_type", "levels", "render_levels")),
    "MIRROR": ("Зеркало", "MIRROR", False, ("use_axis", "use_clip", "merge_threshold", "mirror_object")),
    "ARRAY": ("Массив", "ARRAY", False, ("count", "use_relative_offset", "relative_offset_displace", "use_constant_offset", "constant_offset_displace")),
    "RADIAL": ("Круговой массив", "ARRAY", False, ("count", "offset_object")),
    "CURVE": ("Изгиб по кривой", "CURVE", True, ("object", "deform_axis")),
    "SHRINKWRAP": ("Прилегание к поверхности", "SHRINKWRAP", True, ("target", "wrap_method", "offset")),
    "PROJECT": ("Проекция на поверхность", "SHRINKWRAP", True, ("target", "offset", "use_negative_direction", "use_positive_direction")),
}
TAG = "JMS "


def add(context, ob, tool, other=None, value=None, count=8, axis="Y"):
    label, kind, need, _ = TOOLS[tool]
    if need and other is None:
        raise GeometryError(f"«{label}»: выделите второй объект, а изменяемый сделайте активным")
    if ob.type != "MESH" and kind in {"BOOLEAN", "REMESH", "DISPLACE"}:
        raise GeometryError("Инструмент работает только с сетками")
    if tool in ("CURVE",) and other.type != "CURVE":
        raise GeometryError("Для изгиба нужна кривая")
    if tool in ("SHRINKWRAP", "PROJECT", "UNION", "DIFFERENCE", "INTERSECT") and other.type != "MESH":
        raise GeometryError("Второй объект должен быть сеткой")
    m = ob.modifiers.new(TAG + tr(label), kind)
    if m is None:
        raise GeometryError(f"Модификатор «{label}» нельзя добавить к этому объекту")
    st = compat.set_if
    if kind == "BOOLEAN":
        m.operation, m.object = tool, other
        compat.solver(m)
        other.display_type, other.hide_render = "WIRE", True
    elif tool == "BEVEL":
        m.width, m.segments = value or .2, 3
        st(m, "limit_method", "ANGLE")
        m.angle_limit = math.radians(40)
    elif tool in ("SOLIDIFY", "SHELL"):
        m.thickness, m.offset = value or .8, -1.0
        st(m, "use_even_offset", True)
    elif tool == "OFFSET":
        m.strength, m.mid_level = value or .1, 0.0
    elif tool == "REMESH":
        st(m, "mode", "VOXEL")
        m.voxel_size = value or max(max(ob.dimensions) / 180, .05)
    elif tool == "SMOOTH":
        m.factor, m.iterations = .5, 4
    elif tool == "SUBSURF":
        m.levels, m.render_levels = 1, 2
    elif tool == "MIRROR":
        m.use_axis = (True, False, False)
    elif tool == "ARRAY":
        m.count = count
    elif tool == "RADIAL":
        e = bpy.data.objects.new("JMS array center", None)
        for c in ob.users_collection:
            c.objects.link(e)
        e.parent = ob
        e.empty_display_size = .5
        e.rotation_euler["XYZ".index(axis)] = 2 * math.pi / count
        m.count, m.use_relative_offset, m.use_object_offset, m.offset_object = count, False, True, e
    elif tool == "CURVE":
        m.object = other
    else:
        m.target = other
        if tool == "PROJECT":
            st(m, "wrap_method", "PROJECT")
            for k in ("use_negative_direction", "use_positive_direction"):
                st(m, k, True)
    return m


def hollow(context, ob, wall):
    if ob.type != "MESH":
        raise GeometryError("Полость строится только в сетке")
    if wall * 2.2 >= min(ob.dimensions):
        raise GeometryError("Стенка слишком толстая: полость исчезнет")
    m = ob.modifiers.new(TAG + "Полость", "SOLIDIFY")
    m.thickness, m.offset = wall, -1.0
    compat.set_if(m, "use_even_offset", True)
    compat.set_if(m, "use_rim", False)
    return m


def repair(ob, eps=1e-4):
    import bmesh
    bm = bmesh.new()
    try:
        bm.from_mesh(ob.data)
        n0 = len(bm.verts)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=eps)
        dup = n0 - len(bm.verts)
        f0 = len(bm.faces)
        bmesh.ops.dissolve_degenerate(bm, dist=eps, edges=bm.edges)
        deg = f0 - len(bm.faces)
        loose = [v for v in bm.verts if not v.link_faces]
        bmesh.ops.delete(bm, geom=loose, context="VERTS")
        holes = [e for e in bm.edges if e.is_boundary]
        if holes:
            bmesh.ops.holes_fill(bm, edges=holes, sides=0)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        left = sum(1 for e in bm.edges if not e.is_manifold)
        bm.to_mesh(ob.data)
        ob.data.update()
        return {"дублей": dup, "вырожденных граней": deg, "лишних вершин": len(loose), "рёбер отверстий": len(holes), "осталось проблемных рёбер": left}
    finally:
        bm.free()
