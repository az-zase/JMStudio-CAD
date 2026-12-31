import os

import bpy
from bpy.props import StringProperty

from ..core.i18n import say
from ..core import object_manager as om
from ..core import preview, sampling
from ..core.math_utils import basis
from ..core.scene_guard import SceneGuard, select_only
from ..production import cam, passport
from .products import ERR, Op


def cam_source(context):
    o = context.object
    if o is not None and o.jms.role == "CAM":
        n = (o.get("jms_hidden", "") or "").split("\n")[0]
        o = bpy.data.objects.get(n)
    if o is not None and o.jms.owner is not None:
        o = o.jms.owner
    return cam.root_of(o) if o is not None and o.type == "MESH" and om.is_metal(o) else None


class CamOp(Op):
    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and cam_source(context) is not None


class JMS_OT_cam_prepare(CamOp, bpy.types.Operator):
    bl_idname = "jms.cam_prepare"
    bl_label = "Подготовить и показать"
    bl_description = "Построить отдельную сетку для станка и показать её вместо изделия. Само изделие не меняется, только скрывается"

    def execute(self, context):
        preview.flush()
        try:
            with SceneGuard(context, keep_selection=False):
                ob = cam_source(context)
                r = cam.prepare(context, ob, context.scene.jms)
                o = cam.show(context, ob, r)
                select_only(context, [o])
        except ERR as e:
            return self.fail(e)
        rep = r["report"].show(context)
        say(self, {"ERROR"} if rep.errors else {"WARNING"} if rep.warnings else {"INFO"}, rep.summary())
        return {"FINISHED"}


class JMS_OT_cam_clear(Op, bpy.types.Operator):
    bl_idname = "jms.cam_clear"
    bl_label = "Вернуть изделие"
    bl_description = "Удалить сетку для станка и снова показать изделие"

    def execute(self, context):
        src = cam_source(context)
        cam.clear(context)
        if src is not None:
            select_only(context, [src])
        return {"FINISHED"}


class JMS_OT_cam_export(CamOp, bpy.types.Operator):
    bl_idname = "jms.cam_export"
    bl_label = "Сохранить комплект для ArtCAM"
    bl_description = "STL, карты высот TIFF 16 бит и лист с размерами и порядком импорта. Исходное изделие не меняется"
    bl_options = {"REGISTER"}
    filepath: StringProperty(subtype="FILE_PATH")
    filter_glob: StringProperty(default="*.stl;*.tif", options={"HIDDEN"})

    def invoke(self, context, event):
        self.filepath = os.path.join(os.path.dirname(bpy.data.filepath), bpy.path.clean_name(cam_source(context).name) + ".stl")
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        preview.flush()
        s = context.scene.jms
        try:
            with SceneGuard(context):
                ob = cam_source(context)
                rep, files = cam.export_set(context, ob, s, self.filepath)
                if s.exp_passport:
                    d = passport.store(context, ob, s, True)
                    base = os.path.splitext(bpy.path.abspath(self.filepath))[0]
                    files += passport.save(d, base)
                    passport.log(d, files[0])
        except ERR as e:
            return self.fail(f"Комплект не записан: {e}")
        rep.show(context)
        say(self, {"WARNING"} if rep.errors or rep.warnings else {"INFO"}, f"Записано файлов: {len(files)}. {rep.summary()}")
        return {"FINISHED"}


class JMS_OT_shrink_alloy(Op, bpy.types.Operator):
    bl_idname = "jms.shrink_alloy"
    bl_label = "Усадка по сплаву"
    bl_description = "Поставить обычную усадку для сплава изделия: золото около 1.8 %, серебро около 2.2 %. Точное значение даёт пробная отливка"

    def execute(self, context):
        o = context.object
        key = o.jms.metal if o is not None and hasattr(o, "jms") else ""
        v = cam.alloy_shrink(key)
        if v is None:
            return self.fail("Для этого сплава нет справочной усадки: возьмите её по пробной отливке")
        context.scene.jms.shrink = v
        say(self, {"INFO"}, f"Усадка {v:.1f} %: уточните по своей пробной отливке")
        return {"FINISHED"}


class JMS_OT_sprue(Op, bpy.types.Operator):
    bl_idname = "jms.sprue"
    bl_label = "Добавить литник"
    bl_description = "Литник с конусом внизу изделия. Диаметр подбирается по толщине в этом месте, дальше меняется в «Конструкторе»"

    @classmethod
    def poll(cls, context):
        o = context.object
        return context.mode == "OBJECT" and o is not None and o.type == "MESH" and om.is_metal(o)

    def execute(self, context):
        from mathutils import Matrix
        root = cam.root_of(context.object)
        v = sampling.mesh_arrays(root.data)[0]
        if not len(v):
            return self.fail("У изделия нет сетки")
        z = float(v[:, 2].min())
        low = v[v[:, 2] < z + .05]
        near = v[(abs(v[:, 0]) < 1.5) & (v[:, 2] < z + 6)]
        up = near[near[:, 2] > z + .3]
        thick = float(up[:, 2].min() - z) if len(up) else 2.0
        width = float(low[:, 1].max() - low[:, 1].min()) if len(low) else 2.0
        d = round(max(1.8, min(5.0, max(thick * 1.15, min(width, thick * 1.6)))), 1)
        m = basis((float(low[:, 0].mean()), float(low[:, 1].mean()), z), (0, 0, -1), (1, 0, 0))

        def setup(ob, g):
            ob.parent = root
            ob.matrix_parent_inverse.identity()
            ob.matrix_basis = Matrix(m.tolist())
        try:
            with SceneGuard(context, keep_selection=False):
                ob = om.create(context, "sprue", {"d": d, "cone_d": round(d * 2.6, 1)}, "Литник", setup=setup)
                ob.jms.metal = root.jms.metal
                select_only(context, [ob])
        except ERR as e:
            return self.fail(e)
        say(self, {"INFO"}, f"Литник {d:.1f} мм. Масса и экспорт теперь считаются вместе с ним")
        return {"FINISHED"}


CLASSES = (JMS_OT_cam_prepare, JMS_OT_cam_clear, JMS_OT_cam_export, JMS_OT_shrink_alloy, JMS_OT_sprue)
