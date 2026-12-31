import bpy


class SceneGuard:
    def __init__(self, context, keep_selection=True, rollback=True):
        self.ctx, self.keep, self.rollback = context, keep_selection, rollback

    def __enter__(self):
        c = self.ctx
        self.layer = c.view_layer
        self.active = self.layer.objects.active
        self.selected = [o for o in self.layer.objects if o.select_get()]
        self.cursor = c.scene.cursor.matrix.copy()
        self.objs = {o.as_pointer() for o in bpy.data.objects}
        self.meshes = {m.as_pointer() for m in bpy.data.meshes}
        self.mode = self.active.mode if self.active else "OBJECT"
        if self.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        return self

    def new_objects(self):
        return [o for o in bpy.data.objects if o.as_pointer() not in self.objs]

    def __exit__(self, et, ev, tb):
        if et is not None and self.rollback:
            for o in self.new_objects():
                bpy.data.objects.remove(o, do_unlink=True)
            for m in [m for m in bpy.data.meshes if m.as_pointer() not in self.meshes and m.users == 0]:
                bpy.data.meshes.remove(m)
        self.ctx.scene.cursor.matrix = self.cursor
        if self.keep or et is not None:
            alive = {o.as_pointer() for o in self.layer.objects}
            for o in self.layer.objects:
                if o.select_get():
                    o.select_set(False)
            for o in self.selected:
                if _valid(o) and o.as_pointer() in alive:
                    o.select_set(True)
            if self.active is not None and _valid(self.active) and self.active.as_pointer() in alive:
                self.layer.objects.active = self.active
                if self.mode != "OBJECT":
                    try:
                        bpy.ops.object.mode_set(mode=self.mode)
                    except RuntimeError:
                        pass
        return False


def _valid(o):
    try:
        o.name
        return True
    except ReferenceError:
        return False


def select_only(context, objs, active=None):
    for o in context.view_layer.objects:
        if o.select_get():
            o.select_set(False)
    for o in objs:
        if o.name in context.view_layer.objects:
            o.select_set(True)
    a = active or (objs[0] if objs else None)
    if a is not None and a.name in context.view_layer.objects:
        context.view_layer.objects.active = a
