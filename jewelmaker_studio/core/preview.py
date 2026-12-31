import time
import traceback
from contextlib import contextmanager

import bpy
from bpy.app.handlers import persistent

FAST = 0.035
_busy = 0
_pending = {}
_cost = {}
_links = {}
_keys = {}
_count = {}
_edited = set()


@contextmanager
def suspended():
    global _busy
    _busy += 1
    try:
        yield
    finally:
        _busy -= 1


def delay():
    from ..preferences import get
    p = get()
    return p.delay / 1000 if p is not None else 0.22


def param_changed(ob):
    if _busy or not isinstance(ob, bpy.types.Object):
        return
    from . import object_manager as om
    if om.is_product(ob):
        request(ob)


def place_changed(ob):
    if _busy or not isinstance(ob, bpy.types.Object) or ob.jms.on_base is None:
        return
    from . import object_manager as om
    from .math_utils import GeometryError
    try:
        om.place_on(ob)
    except GeometryError as e:
        with suspended():
            ob.jms.error = str(e)


def request(ob):
    if not (bpy.context.scene.jms.live and ob.jms.live):
        return
    if _cost.get(ob.jms.uid, 0.0) < FAST:
        _run(ob)
        return
    _pending[ob.name] = time.perf_counter() + delay()
    if not bpy.app.timers.is_registered(_tick):
        bpy.app.timers.register(_tick, first_interval=delay())


def _run(ob):
    from . import object_manager as om
    _edited.discard(ob.name)
    t = time.perf_counter()
    try:
        om.rebuild(ob)
    except Exception as e:
        traceback.print_exc()
        with suspended():
            ob.jms.error = f"Внутренняя ошибка: {type(e).__name__}: {e}"
    _cost[ob.jms.uid] = time.perf_counter() - t


def _tick():
    now = time.perf_counter()
    for name in [n for n, t in _pending.items() if t <= now]:
        _pending.pop(name, None)
        ob = bpy.data.objects.get(name)
        if ob is not None:
            _run(ob)
    return 0.05 if _pending else None


def flush():
    for _ in range(6):
        for name in list(_pending):
            _pending.pop(name, None)
            ob = bpy.data.objects.get(name)
            if ob is not None:
                _run(ob)
        if not _pending:
            break


def track(ob, vals):
    from . import object_manager as om
    _keys.pop(ob.name, None)
    for s in _links.values():
        s.discard(ob.name)
    for k, v in vals.items():
        if k == "host":
            continue
        for o in v if isinstance(v, list) else [v]:
            if isinstance(o, bpy.types.Object):
                _links.setdefault(o.name, set()).add(ob.name)
                _keys[ob.name] = ""
    for r in getattr(om.group_of(ob), "gems", ()):
        if r.obj is not None:
            _links.setdefault(r.obj.name, set()).add(ob.name)
    if ob.name in _keys:
        _keys[ob.name] = om.source_key(ob)
    for k in [k for k, s in _links.items() if not s]:
        del _links[k]


def relink():
    from . import object_manager as om
    _links.clear()
    _keys.clear()
    om.rename_legacy()
    for ob in bpy.data.objects:
        if om.is_product(ob):
            track(ob, om.read_values(ob))


def _deleted(scene):
    from . import object_manager as om
    from . import parts
    hit = set()
    for name, deps in _links.items():
        if not parts.alive(bpy.data.objects.get(name)):
            hit |= deps
    for o in scene.objects:
        if "jms_seen" in o and om.is_product(o) and parts.lost(o)[0]:
            hit.add(o.name)
            _edited.add(o.name)
    return hit


@persistent
def on_depsgraph(scene, depsgraph=None):
    if _busy or depsgraph is None:
        return
    n, was = len(scene.objects), _count.get(scene.name, 0)
    _count[scene.name] = n
    if not _links and n >= was:
        return
    hit = _deleted(scene) if n < was else set()
    for u in depsgraph.updates:
        if isinstance(u.id, bpy.types.Object) and (u.is_updated_geometry or u.is_updated_transform):
            hit |= _links.get(u.id.name, set())
            if u.is_updated_transform and u.id.name in _keys and u.id.type == "EMPTY":
                hit.add(u.id.name)
    from . import object_manager as om
    for name in hit:
        ob = bpy.data.objects.get(name)
        if ob is not None and scene.jms.live and ob.jms.live and om.is_product(ob) and (name in _edited or om.source_key(ob) != _keys.get(name)):
            _pending[name] = time.perf_counter() + delay()
    if _pending and not bpy.app.timers.is_registered(_tick):
        bpy.app.timers.register(_tick, first_interval=delay())


@persistent
def on_undo(*_args):
    from . import object_manager as om
    relink()
    for ob in bpy.data.objects:
        if om.is_product(ob) and ob.jms.live and not ob.jms.error and ob.jms.built_key != om.params_key(ob):
            _pending[ob.name] = time.perf_counter()
    if _pending and not bpy.app.timers.is_registered(_tick):
        bpy.app.timers.register(_tick, first_interval=0.01)


@persistent
def on_load(*_args):
    _pending.clear()
    _count.clear()
    _edited.clear()
    _cost.clear()
    relink()


def show_cutters(context):
    from . import object_manager as om
    for o in context.view_layer.objects:
        if o.jms.role in {"CUTTER", "NOTCH"}:
            o.hide_set(not context.scene.jms.show_cutters)


HANDLERS = (("depsgraph_update_post", on_depsgraph), ("undo_post", on_undo), ("redo_post", on_undo), ("load_post", on_load))


def register():
    for name, fn in HANDLERS:
        h = getattr(bpy.app.handlers, name)
        if fn not in h:
            h.append(fn)


def unregister():
    for name, fn in HANDLERS:
        h = getattr(bpy.app.handlers, name)
        while fn in h:
            h.remove(fn)
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)
    _pending.clear()
    _count.clear()
    _edited.clear()
    _cost.clear()
    _links.clear()
    _keys.clear()
