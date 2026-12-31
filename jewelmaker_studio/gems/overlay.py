import bpy
import numpy as np

from . import manager as gm

_handle = None
_cache = {}
PALETTE = ((.20, .75, 1.0), (1.0, .60, .15), (.45, .90, .35), (1.0, .35, .55), (.75, .55, 1.0), (1.0, .90, .25), (.30, .95, .80), (.95, .45, .20))


def _data(context):
    gems = gm.scene_gems(context)[:1500]
    s = context.scene.jms
    key = (tuple((o.name, o.data.name, tuple(round(float(x), 4) for r in o.matrix_world for x in r)) for o in gems), round(s.gem_gap, 4))
    if _cache.get("key") == key:
        return _cache["data"]
    lines, labels, sizes = [], [], {}
    for o in gems:
        p, M, g = gm.outline_world(o, 28)
        size = tuple(np.round(g.size, 2))
        i = sizes.setdefault(size, len(sizes))
        lines.append((p, PALETTE[i % len(PALETTE)]))
        t = f"{size[0]:.2f}" if abs(size[0] - size[1]) < .011 else f"{size[0]:.2f}x{size[1]:.2f}"
        labels.append((M[:3, 3] + M[:3, 2] * g.crown, t))
    close = []
    if len(gems) <= 400:
        for a, b, d in gm.pair_gaps(gems):
            if d < s.gem_gap:
                pa, pb = (np.array(x.matrix_world.translation) for x in (a, b))
                close.append((pa, pb, d))
    _cache.update(key=key, data=(lines, labels, close))
    return _cache["data"]


def _draw():
    context = bpy.context
    try:
        _paint(context)
    except Exception as e:
        print(f"Jewelmaker: карта камней выключена ({type(e).__name__}: {e})")
        bpy.app.timers.register(disable, first_interval=0.01)


def _paint(context):
    import blf
    import gpu
    from bpy_extras.view3d_utils import location_3d_to_region_2d
    from gpu_extras.batch import batch_for_shader
    lines, labels, close = _data(context)
    reg, r3 = context.region, context.region_data
    if reg is None or r3 is None:
        return

    def to2(p):
        return location_3d_to_region_2d(reg, r3, [float(x) for x in p])
    sh = gpu.shader.from_builtin("POLYLINE_UNIFORM_COLOR")
    gpu.state.blend_set("ALPHA")

    def seg(pts, col, width):
        b = batch_for_shader(sh, "LINES", {"pos": [(x, y, 0.0) for x, y in pts]})
        sh.bind()
        sh.uniform_float("viewportSize", (reg.width, reg.height))
        sh.uniform_float("lineWidth", width)
        sh.uniform_float("color", (*col, 1.0))
        b.draw(sh)
    by = {}
    for p, col in lines:
        q = [to2(x) for x in p]
        if any(x is None for x in q):
            continue
        out = by.setdefault(col, [])
        for a, b in zip(q, q[1:] + q[:1]):
            out += [(a[0], a[1]), (b[0], b[1])]
    for col, pts in by.items():
        seg(pts, col, 2.0)
    red = [(to2(a), to2(b), d) for a, b, d in close]
    red = [x for x in red if x[0] is not None and x[1] is not None]
    if red:
        seg([(p[0], p[1]) for a, b, _ in red for p in (a, b)], (1.0, .12, .10), 3.0)
    k = context.preferences.system.ui_scale
    blf.size(0, 12 * k)

    def text(p, t, col):
        blf.color(0, *col, 1.0)
        w, h = blf.dimensions(0, t)
        blf.position(0, p[0] - w / 2, p[1] - h / 2, 0)
        blf.draw(0, t)
    if len(labels) <= 400:
        for p, t in labels:
            q = to2(p)
            if q is not None:
                text(q, t, (1, 1, 1))
    for a, b, d in red:
        text(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + 12 * k), f"{d:.2f}", (1.0, .35, .3))
    gpu.state.blend_set("NONE")


def redraw():
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            if a.type == "VIEW_3D":
                a.tag_redraw()


def enabled():
    return _handle is not None


def enable():
    global _handle
    if _handle is None:
        _cache.clear()
        _handle = bpy.types.SpaceView3D.draw_handler_add(_draw, (), "WINDOW", "POST_PIXEL")
        redraw()


def disable():
    global _handle
    if _handle is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_handle, "WINDOW")
        _handle = None
        redraw()
