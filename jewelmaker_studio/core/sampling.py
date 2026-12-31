import os

import bpy
import numpy as np

from .analysis import split_diagonals
from .letters import bendable, solid
from .math_utils import GeometryError, trans
from .nurbs import bspline


def npm(m):
    return np.array([list(r) for r in m], float)


def world(ob):
    if len(ob.constraints) or ob.animation_data is not None or ob.parent is not None and ob.parent_type != "OBJECT":
        return npm(ob.matrix_world)
    m = npm(ob.matrix_basis)
    return m if ob.parent is None else world(ob.parent) @ npm(ob.matrix_parent_inverse) @ m


def mesh_arrays(me):
    n = len(me.vertices)
    v = np.empty(n * 3, np.float32)
    me.vertices.foreach_get("co", v)
    me.calc_loop_triangles()
    t = np.empty(len(me.loop_triangles) * 3, np.int32)
    me.loop_triangles.foreach_get("vertices", t)
    v, t = v.reshape(-1, 3).astype(float), t.reshape(-1, 3).astype(int)
    if len(t) > len(me.polygons):
        p = np.empty(len(t), np.int32)
        me.loop_triangles.foreach_get("polygon_index", p)
        v, t = split_diagonals(v, t, p)
    return v, t


def object_arrays(ob, depsgraph=None, matrix=None, evaluated=True):
    if ob.type not in {"MESH", "CURVE", "SURFACE", "FONT", "META"}:
        return np.zeros((0, 3)), np.zeros((0, 3), int)
    if ob.type == "MESH" and not evaluated:
        v, t = mesh_arrays(ob.data)
    else:
        src = ob.evaluated_get(depsgraph or bpy.context.evaluated_depsgraph_get())
        me = src.to_mesh()
        try:
            if me is None:
                return np.zeros((0, 3)), np.zeros((0, 3), int)
            v, t = mesh_arrays(me)
        finally:
            src.to_mesh_clear()
    m = world(ob) if matrix is None else matrix
    v = v @ m[:3, :3].T + m[:3, 3]
    if np.linalg.det(m[:3, :3]) < 0:
        t = t[:, ::-1]
    return v, t


def _bezier(sp, res):
    pts = sp.bezier_points
    n = len(pts)
    P, R = [], []
    t = np.linspace(0, 1, res, endpoint=False)[:, None]
    for i in range(n if sp.use_cyclic_u else n - 1):
        a, b = pts[i], pts[(i + 1) % n]
        p0, p1, p2, p3 = (np.array(x) for x in (a.co, a.handle_right, b.handle_left, b.co))
        P.append((1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t * t * p2 + t ** 3 * p3)
        R.append(a.radius + (b.radius - a.radius) * t[:, 0])
    if not sp.use_cyclic_u:
        P.append(np.array(pts[-1].co)[None])
        R.append(np.array([pts[-1].radius]))
    return np.vstack(P), np.concatenate(R)


def curve_splines(ob, matrix=None):
    return data_splines(ob.data, matrix) if ob is not None and ob.type == "CURVE" else []


def data_splines(curve, matrix=None):
    m = np.eye(4) if matrix is None else matrix
    out = []
    for sp in curve.splines:
        res = max(4, min(24, sp.resolution_u))
        if sp.type == "BEZIER":
            if len(sp.bezier_points) < 2:
                continue
            p, r = _bezier(sp, res)
        else:
            c = np.array([list(q.co) for q in sp.points], float)
            if len(c) < 2:
                continue
            r = np.array([q.radius for q in sp.points], float)
            p = c[:, :3]
            if sp.type == "NURBS" and len(c) >= 3:
                p, r = bspline(p, c[:, 3], r, sp.order_u, sp.use_cyclic_u, sp.use_endpoint_u, res)
        k = np.concatenate([[True], np.linalg.norm(np.diff(p, axis=0), axis=1) > 1e-7])
        p, r = p[k], r[k]
        if sp.use_cyclic_u and np.linalg.norm(p[0] - p[-1]) < 1e-7:
            p, r = p[:-1], r[:-1]
        if len(p) >= 2:
            out.append((p @ m[:3, :3].T + m[:3, 3], bool(sp.use_cyclic_u), r))
    return out


def image_array(path, limit=1024):
    path = bpy.path.abspath(path or "")
    if not path or not os.path.isfile(path):
        raise GeometryError("Файл изображения не найден")
    im = bpy.data.images.load(path, check_existing=False)
    try:
        w, h = im.size
        if w < 2 or h < 2:
            raise GeometryError("Изображение не читается")
        if max(w, h) > limit:
            k = limit / max(w, h)
            im.scale(max(2, int(w * k)), max(2, int(h * k)))
            w, h = im.size
        a = np.empty(w * h * 4, np.float32)
        im.pixels.foreach_get(a)
    finally:
        bpy.data.images.remove(im)
    a = a.reshape(h, w, 4).astype(float)
    return (a[..., 0] * .2126 + a[..., 1] * .7152 + a[..., 2] * .0722) * a[..., 3]


def text_arrays(body, font, size, spacing, bold):
    if not body.strip():
        return None
    cu = bpy.data.curves.new("JMS text", "FONT")
    ob = bpy.data.objects.new("JMS text", cu)
    try:
        cu.body = body
        if font is not None:
            cu.font = font
        cu.size, cu.space_character, cu.align_x, cu.resolution_u = size, spacing, "CENTER", 6
        bpy.context.scene.collection.objects.link(ob)
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        try:
            v, t = _text_from_contours(ob, dg, size, bold)
            text_arrays.method = "контуры"
        except (GeometryError, RuntimeError, AttributeError) as e:
            print(f"Jewelmaker: контуры надписи не построены ({e}), используется сетка Blender")
            cu.offset, cu.extrude = bold, .5
            bpy.context.view_layer.update()
            v, t = _text_from_mesh(ob, bpy.context.evaluated_depsgraph_get())
            text_arrays.method = "сетка Blender"
        if not len(t):
            return None
        return bendable(v, t, max(size / 7, .15))
    finally:
        bpy.data.objects.remove(ob, do_unlink=True)
        bpy.data.curves.remove(cu)


text_arrays.method = ""


def _text_from_contours(ob, dg, size, bold):
    cu = ob.to_curve(dg)
    try:
        c = [p[:, :2] for p, closed, _r in data_splines(cu) if closed and len(p) > 2] if cu is not None else []
    finally:
        ob.to_curve_clear()
    if not c:
        raise GeometryError("шрифт не дал замкнутых контуров")
    return solid(c, bold, size)


def _text_from_mesh(ob, dg):
    import bmesh
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg), depsgraph=dg)
    bm = bmesh.new()
    try:
        bm.from_mesh(me)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
        bmesh.ops.triangulate(bm, faces=bm.faces)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(me)
        v, t = mesh_arrays(me)
    finally:
        bm.free()
        bpy.data.meshes.remove(me)
    if len(v):
        v[:, 2] = (v[:, 2] - v[:, 2].min()) / max(float(np.ptp(v[:, 2])), 1e-9)
    return v, t


def is_gem(ob):
    return ob is not None and ob.type == "MESH" and ("gem" in ob or "jms_dummy" in ob)


def gem_info(ob):
    g = ob.get("gem")
    try:
        return str(g["cut"]), str(g["stone"])
    except (TypeError, KeyError, IndexError):
        return str(ob.get("jms_dummy", "ROUND")), "-"


def measured_gem(ob, space, cache=None, n=56):
    from ..generators.settings import gem_from_mesh
    m = space @ world(ob)
    s = np.linalg.norm(m[:3, :3], axis=0)
    if s.min() < 1e-9:
        raise GeometryError(f"У камня «{ob.name}» нулевой масштаб")
    key = (ob.data.name, tuple(np.round(s, 5)), n)
    g = cache.get(key) if cache is not None else None
    if g is None:
        v = np.empty(len(ob.data.vertices) * 3, np.float32)
        ob.data.vertices.foreach_get("co", v)
        g = gem_from_mesh(v.reshape(-1, 3).astype(float) * s, n)
        if cache is not None:
            cache[key] = g
    r = np.eye(4)
    r[:3, :3], r[:3, 3] = m[:3, :3] / s, m[:3, 3]
    if np.linalg.det(r[:3, :3]) < 0:
        r[:3, 0] *= -1
    return r @ trans(0, 0, g.z0), g
