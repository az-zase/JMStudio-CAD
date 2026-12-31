import json
import math

import bpy
import numpy as np
from mathutils import Matrix

from ..core.i18n import tr
from ..core import compat, sampling, shading
from ..core import object_manager as om
from ..core.math_utils import GeometryError, unit
from . import materials

COLLECTION = "Jewelmaker Studio"
LEGACY = "Jewelmaker Студия"
KEY = "jms_studio_prev"

SOFT = (("Основной", -48, 52, 6.0, 4.2, 4.2, 1.0), ("Заполняющий", 58, 24, 6.5, 3.4, 5.0, .38), ("Контровой", 160, 40, 6.5, 5.0, 2.0, .85), ("Верхний", 0, 88, 5.6, 3.6, 3.6, .55))
STRIP = (("Полоса слева", -72, 28, 6.0, 1.1, 6.0, .70), ("Полоса справа", 74, 30, 6.0, .8, 6.0, .50), ("Контровой", 176, 46, 6.0, 4.5, 1.0, 1.1), ("Верхний", 0, 86, 5.4, 1.6, 1.6, .40))
STYLES = {
    "WHITE": ("Белый каталог", (.86, .86, .87), .35, (.55, 1.0), SOFT, 0.0),
    "GREY": ("Серый градиент", (.20, .21, .23), .28, (.10, .75), SOFT, .1),
    "BLACK": ("Чёрный акрил", (.004, .004, .005), .06, (.0, .42), STRIP, .15),
    "WARM": ("Тёплый беж", (.62, .47, .36), .45, (.30, .90), SOFT, 0.0),
    "DRAMA": ("Контраст, тёмно-синий", (.010, .018, .045), .16, (.0, .22), STRIP, .3),
}
ANGLES = {"THREE": ("Три четверти", 32, 24), "FRONT": ("Анфас", 0, 10), "TOP": ("Сверху", 0, 72), "SIDE": ("Профиль", 90, 12), "LOW": ("Снизу, на каст", 28, -4)}
QUALITY = {"DRAFT": ("Черновик", 64, 1200), "GOOD": ("Хорошо", 256, 2000), "BEST": ("Максимум", 1024, 3000)}
FINISH = {"POLISH": ("Полировка", .07), "SATIN": ("Сатин", .30), "MATTE": ("Мат", .48)}


def targets(context, ob=None):
    if ob is not None and ob.type == "MESH" and ob.jms.role not in {"STUDIO", "CAM", "MAP"}:
        r = [o for o in om.product_family(ob) if o.type == "MESH" and (om.is_metal(o) or sampling.is_gem(o))]
        for o in list(r):
            if om.is_product(o) and o.jms.generator == "setting_gems":
                r += [g for g in om.read_values(o)["gems"] if g not in r]
        if r:
            return r
    return [o for o in context.scene.objects if o.type == "MESH" and o.visible_get() and (om.is_metal(o) or sampling.is_gem(o))]


def bounds(objs):
    P = []
    for o in objs:
        v = sampling.mesh_arrays(o.data)[0]
        if len(v):
            m = sampling.world(o)
            P.append(v @ m[:3, :3].T + m[:3, 3])
    if not P:
        raise GeometryError("Нет изделия для съёмки: создайте или выделите его")
    P = np.vstack(P)
    lo, hi = P.min(0), P.max(0)
    c = (lo + hi) / 2
    return c, float(np.linalg.norm(P - c, axis=1).max()), float(lo[2])


def look_at(pos, target):
    z = unit(np.asarray(pos, float) - target)
    up = np.array([0, 0, 1.0]) if abs(z[2]) < .999 else np.array([0, 1.0, 0])
    x = unit(np.cross(up, z))
    m = np.eye(4)
    m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = x, np.cross(z, x), z, pos
    return Matrix(m.tolist())


def direction(az, el):
    a, e = math.radians(az), math.radians(el)
    return np.array([math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)])


def collection(context, make=True):
    c = bpy.data.collections.get(COLLECTION)
    if c is None and make:
        c = bpy.data.collections.new(COLLECTION)
        context.scene.collection.children.link(c)
    return c


def exists():
    return bpy.data.collections.get(COLLECTION) is not None


def _add(context, name, data):
    o = bpy.data.objects.new(name, data)
    o.jms.role = "STUDIO"
    collection(context).objects.link(o)
    return o


def _state(context):
    sc, r, v = context.scene, context.scene.render, context.scene.view_settings
    return {"engine": r.engine, "x": r.resolution_x, "y": r.resolution_y, "pct": r.resolution_percentage, "film": r.film_transparent, "vt": v.view_transform,
            "look": v.look, "exp": v.exposure, "f0": sc.frame_start, "f1": sc.frame_end, "world": sc.world.name if sc.world else "", "camera": sc.camera.name if sc.camera else ""}


def _put(struct, name, value):
    try:
        setattr(struct, name, value)
        return True
    except (TypeError, AttributeError, ValueError):
        return False


def _restore(context, d):
    sc, r, v = context.scene, context.scene.render, context.scene.view_settings
    for st, k, x in ((r, "engine", "engine"), (r, "resolution_x", "x"), (r, "resolution_y", "y"), (r, "resolution_percentage", "pct"), (r, "film_transparent", "film"),
                     (v, "view_transform", "vt"), (v, "look", "look"), (v, "exposure", "exp"), (sc, "frame_start", "f0"), (sc, "frame_end", "f1")):
        _put(st, k, d[x])
    sc.world = bpy.data.worlds.get(d["world"]) if d["world"] else None
    sc.camera = bpy.data.objects.get(d["camera"]) if d["camera"] else None


def _wipe(context):
    c = collection(context, False)
    if c is None:
        return
    for o in list(c.objects):
        d = o.data
        bpy.data.objects.remove(o, do_unlink=True)
        if d is not None and d.users == 0:
            for pool in (bpy.data.meshes, bpy.data.lights, bpy.data.cameras):
                if any(x == d for x in pool):
                    pool.remove(d)
                    break
    bpy.data.collections.remove(c)


def remove(context):
    if not exists() and KEY not in context.scene:
        raise GeometryError("Студия не создана")
    _wipe(context)
    raw = context.scene.get(KEY)
    if raw:
        _restore(context, json.loads(raw))
        del context.scene[KEY]
    w = bpy.data.worlds.get(COLLECTION)
    if w is not None and w.users == 0:
        bpy.data.worlds.remove(w)
    camera_view(context, False)


def _world(context, sky, color):
    w = bpy.data.worlds.get(COLLECTION) or bpy.data.worlds.new(COLLECTION)
    context.scene.world = w
    if w.node_tree is None:
        compat.set_if(w, "use_nodes", True)
    nt = w.node_tree
    if nt is None:
        raise GeometryError("Blender не создал узлы окружения")
    nt.nodes.clear()
    new, link = nt.nodes.new, nt.links.new
    out, mix, path = new("ShaderNodeOutputWorld"), new("ShaderNodeMixShader"), new("ShaderNodeLightPath")
    refl, cam = new("ShaderNodeBackground"), new("ShaderNodeBackground")
    co, sep, ramp = new("ShaderNodeTexCoord"), new("ShaderNodeSeparateXYZ"), new("ShaderNodeValToRGB")
    for n, x, y in ((co, -900, 0), (sep, -700, 0), (ramp, -500, 0), (refl, -200, 100), (cam, -200, -100), (path, -200, 400), (mix, 100, 0), (out, 300, 0)):
        n.location = (x, y)
    e = ramp.color_ramp.elements
    lo, hi = sky
    e[0].position, e[0].color = .35, (lo, lo, lo, 1)
    e[1].position, e[1].color = .92, (hi, hi, hi * 1.02, 1)
    link(co.outputs["Generated"], sep.inputs[0])
    link(sep.outputs[2], ramp.inputs[0])
    link(ramp.outputs[0], refl.inputs[0])
    refl.inputs[1].default_value = .55
    cam.inputs[0].default_value = (*color, 1.0)
    link(path.outputs[0], mix.inputs[0])
    link(refl.outputs[0], mix.inputs[1])
    link(cam.outputs[0], mix.inputs[2])
    link(mix.outputs[0], out.inputs[0])


def _floor(context, c, R, z, az, color, rough):
    a = np.linspace(0, math.pi / 2, 14)
    k, back = R * 5, R * 9
    prof = np.vstack([[[-R * 16, 0]], np.stack([back + k * np.sin(a), k - k * np.cos(a)], 1), [[back + k, R * 30]]])
    d = -direction(az, 0)
    side = np.array([d[1], -d[0], 0])
    base = np.array([c[0], c[1], z - R * .002])
    path = base + prof[:, :1] * d + prof[:, 1:] * np.array([0, 0, 1.0])
    rows = [path - side * R * 26, path + side * R * 26]
    n = len(path)
    v = np.vstack(rows)
    f = [(i, i + 1, n + i + 1, n + i) for i in range(n - 1)]
    p = v[list(f[0])]
    if np.cross(p[1] - p[0], p[2] - p[0])[2] < 0:
        f = [q[::-1] for q in f]
    me = bpy.data.meshes.new("JMS backdrop")
    me.from_pydata(v.tolist(), [], f)
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.update()
    m = materials.blender_material("JMS Studio backdrop", color, 0.0, rough)
    me.materials.append(m)
    o = _add(context, "JMS Backdrop", me)
    o.hide_select = True
    return o


def build(context, s, ob=None):
    objs = targets(context, ob)
    c, R, zmin = bounds(objs)
    R = max(R, 1.0)
    sc = context.scene
    if KEY not in sc:
        sc[KEY] = json.dumps(_state(context))
    _wipe(context)
    _n, color, rough, sky, rig, expo = STYLES[s.st_style]
    _a, az, el = ANGLES[s.st_angle]
    az, el = az + s.st_turn, el
    for o in objs:
        for m in o.data.materials if om.is_metal(o) else []:
            if m is not None and m.name.startswith("JMS "):
                set_finish(m, FINISH[s.st_finish][1])
    _world(context, sky, color)
    if s.st_floor:
        _floor(context, c, R, zmin, az, color, rough)
    cd = bpy.data.cameras.new("JMS Camera")
    cd.lens, cd.sensor_width = 85.0, 36.0
    res = QUALITY[s.st_quality][2]
    x, y = {"SQUARE": (res, res), "TALL": (int(res * .8), res), "WIDE": (res, int(res * .5625))}[s.st_frame]
    half = math.atan(18 / 85 * min(1.0, y / x if y < x else x / y))
    dist = R * s.st_margin / math.sin(half)
    pos = c + direction(az, el) * dist
    if s.st_floor and pos[2] < zmin + R * .15:
        pos[2] = zmin + R * .15
    cd.clip_start, cd.clip_end = max(.01, dist * .01), dist + R * 80
    cam = _add(context, "JMS Camera", cd)
    cam.matrix_world = look_at(pos, c)
    sc.camera = cam
    power = s.st_light / 100
    for name, a, e, d, w, h, k in rig:
        ld = bpy.data.lights.new("JMS " + tr(name), "AREA")
        compat.set_if(ld, "shape", "RECTANGLE")
        ld.size, ld.size_y = w * R, h * R
        dd = d * R
        ld.energy = 9.0 * dd * dd * k * power
        lo = _add(context, "JMS " + tr(name), ld)
        lo.matrix_world = look_at(c + direction(az + a, e) * dd, c)
        lo.hide_select = True
        compat.set_if(lo, "visible_camera", False)
    if s.st_spin:
        _spin(context, c, cam)
    _render(context, s, x, y, expo)
    return {"objects": len(objs), "radius": R}


def _spin(context, c, cam):
    e = _add(context, "JMS Turntable", None)
    e.location = tuple(float(x) for x in c)
    e.hide_select = True
    context.view_layer.update()
    m = cam.matrix_world.copy()
    cam.parent = e
    cam.matrix_parent_inverse = e.matrix_world.inverted()
    cam.matrix_world = m
    f = e.driver_add("rotation_euler", 2)
    f.driver.type = "SCRIPTED"
    f.driver.expression = "frame * 0.0523598776"
    context.scene.frame_start, context.scene.frame_end = 1, 120


def set_finish(m, rough):
    m.roughness = rough
    if m.node_tree is not None:
        for n in m.node_tree.nodes:
            if n.type == "BSDF_PRINCIPLED" and "Roughness" in n.inputs:
                n.inputs["Roughness"].default_value = rough


def _render(context, s, x, y, expo):
    sc = context.scene
    r, v = sc.render, sc.view_settings
    samples = QUALITY[s.st_quality][1]
    order = ("CYCLES",) if s.st_engine == "CYCLES" else ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT")
    if not any(_put(r, "engine", e) for e in order):
        raise GeometryError("Движок рендера недоступен: включите Cycles в настройках Blender или выберите EEVEE")
    r.resolution_x, r.resolution_y, r.resolution_percentage = x, y, 100
    r.film_transparent = s.st_alpha
    for t in ("AgX", "Filmic", "Standard"):
        if _put(v, "view_transform", t):
            break
    _put(v, "look", "None")
    v.exposure = expo
    cy = getattr(sc, "cycles", None)
    if cy is not None:
        for k, val in (("samples", samples), ("preview_samples", 48), ("use_denoising", True), ("use_preview_denoising", True), ("max_bounces", 24), ("transmission_bounces", 24),
                       ("glossy_bounces", 8), ("caustics_reflective", False), ("caustics_refractive", False)):
            compat.set_if(cy, k, val)
        p = context.preferences.addons.get("cycles")
        if p is not None and getattr(p.preferences, "compute_device_type", "NONE") != "NONE":
            _put(cy, "device", "GPU")
    ev = getattr(sc, "eevee", None)
    if ev is not None:
        for k, val in (("taa_render_samples", min(samples, 256)), ("use_raytracing", True)):
            compat.set_if(ev, k, val)


def camera_view(context, on, shade=None):
    for sp in shading.views(context):
        r3 = getattr(sp, "region_3d", None)
        if r3 is not None:
            if on:
                r3.view_perspective = "CAMERA"
            elif r3.view_perspective == "CAMERA":
                r3.view_perspective = "PERSP"
        if shade:
            sp.shading.type = shade
        elif not on and sp.shading.type == "RENDERED":
            sp.shading.type = "SOLID"
        sp.overlay.show_overlays = not on
