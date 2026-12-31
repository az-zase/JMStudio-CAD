import os

import bpy
from bpy.props import EnumProperty, StringProperty

from ..core.i18n import say
from ..core import object_manager as om
from ..core import preview, project, shading, unite
from ..core.scene_guard import SceneGuard, select_only
from ..production import passport, studio
from .products import ERR, Op

VIEWS = (("SOLID", "Обычный", "Быстрый вид без материалов"), ("MATERIAL", "Материалы", "Металл и камни без студийного света"),
         ("RENDERED", "Рендер", "Вид с настоящим светом сцены"), ("WIRE", "Сетка", "Показать или убрать рёбра сетки поверх модели"))


class JMS_OT_view(bpy.types.Operator):
    bl_idname = "jms.view"
    bl_label = "Вид"
    kind: EnumProperty(items=VIEWS, options={"HIDDEN"})

    @classmethod
    def description(cls, context, props):
        return next(d for i, _n, d in VIEWS if i == props.kind)

    def execute(self, context):
        if not shading.set_view(context, self.kind):
            say(self, {"WARNING"}, "Нет открытого 3D-окна")
        return {"FINISHED"}


class JMS_OT_studio_build(Op, bpy.types.Operator):
    bl_idname = "jms.studio_build"
    bl_label = "Настроить студию"
    bl_description = "Свет, окружение, фон, камера, материалы и настройки рендера вокруг изделия. Прежние настройки сцены запоминаются"

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT"

    def execute(self, context):
        preview.flush()
        a = context.object
        obs = [a] if a is not None and a.select_get() else []
        try:
            unite.ensure(context, [o for o in context.scene.objects if om.is_metal(o) and o.visible_get()])
            r = studio.build(context, context.scene.jms, obs[0] if obs else None)
            studio.camera_view(context, True, "RENDERED")
        except ERR as e:
            return self.fail(e)
        if obs:
            select_only(context, obs)
        say(self, {"INFO"}, f"Студия готова, деталей в кадре: {r['objects']}. Для картинки нажмите «Рендер в файл»")
        return {"FINISHED"}


class JMS_OT_studio_remove(Op, bpy.types.Operator):
    bl_idname = "jms.studio_remove"
    bl_label = "Убрать студию"
    bl_description = "Удалить свет, фон и камеру студии и вернуть прежние настройки сцены"

    def execute(self, context):
        try:
            studio.remove(context)
        except ERR as e:
            return self.fail(e)
        return {"FINISHED"}


class JMS_OT_studio_view(bpy.types.Operator):
    bl_idname = "jms.studio_view"
    bl_label = "Кадр / модель"
    bl_description = "Переключить окно между кадром камеры и обычным видом для работы"

    @classmethod
    def poll(cls, context):
        return studio.exists()

    def execute(self, context):
        v = shading.views(context)
        on = not any(getattr(x, "region_3d", None) is not None and x.region_3d.view_perspective == "CAMERA" for x in v)
        studio.camera_view(context, on, "RENDERED" if on else "SOLID")
        return {"FINISHED"}


def passport_object(context):
    o = context.object
    if o is not None and hasattr(o, "jms") and o.jms.owner is not None:
        o = o.jms.owner
    return o if o is not None and o.type == "MESH" and om.is_metal(o) else None


class JMS_OT_passport(Op, bpy.types.Operator):
    bl_idname = "jms.passport"
    bl_label = "Сохранить паспорт"
    bl_description = "Записать технический паспорт: HTML для печати и JSON со всеми параметрами. Из JSON изделие можно восстановить"
    bl_options = {"REGISTER"}
    filepath: StringProperty(subtype="FILE_PATH")
    filter_glob: StringProperty(default="*.html;*.json", options={"HIDDEN"})

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and passport_object(context) is not None

    def invoke(self, context, event):
        self.filepath = os.path.join(os.path.dirname(bpy.data.filepath), bpy.path.clean_name(passport_object(context).name) + ".html")
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        preview.flush()
        base = os.path.splitext(bpy.path.abspath(self.filepath))[0].removesuffix("_паспорт").removesuffix("_passport")
        try:
            d = passport.store(context, passport_object(context), context.scene.jms, True)
            p = passport.save(d, base)
        except ERR as e:
            return self.fail(e)
        say(self, {"INFO"}, f"Паспорт записан: {', '.join(os.path.basename(x) for x in p)}")
        return {"FINISHED"}


class JMS_OT_passport_text(Op, bpy.types.Operator):
    bl_idname = "jms.passport_text"
    bl_label = "Обновить паспорт в проекте"
    bl_description = "Записать паспорт текстовым блоком внутрь файла .blend. После сборки Final это делается само"

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and passport_object(context) is not None

    def execute(self, context):
        preview.flush()
        try:
            d = passport.store(context, passport_object(context), context.scene.jms, True)
        except ERR as e:
            return self.fail(e)
        say(self, {"INFO"}, f"Текстовый блок «Паспорт: {d['title']}» обновлён: откройте его в редакторе Text Editor")
        return {"FINISHED"}


def library_dir():
    return project.user_dir("library")


def library_items():
    return sorted(f[:-6] for f in os.listdir(library_dir()) if f.endswith(".blend"))


def _family(objs):
    out, stack = [], list(objs)
    while stack:
        o = stack.pop()
        if o in out:
            continue
        out.append(o)
        stack += list(o.children) + [x for x in bpy.data.objects if x.jms.owner == o]
    return out


class JMS_OT_library_save(Op, bpy.types.Operator):
    bl_idname = "jms.library_save"
    bl_label = "Сохранить в библиотеку"
    bl_description = "Записать выделенные детали как свой элемент: каст, накладку, шинку. Элемент доступен во всех проектах"
    title: StringProperty(name="Название")

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and bool(context.selected_objects)

    def invoke(self, context, event):
        self.title = context.object.name if context.object else "Элемент"
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        try:
            p = os.path.join(library_dir(), project.safe_name(self.title) + ".blend")
            for o in list(context.selected_objects):
                unite.release(o)
            bpy.data.libraries.write(p, set(_family(context.selected_objects)), fake_user=True)
            if not os.path.isfile(p):
                raise ValueError("Blender не записал элемент")
        except ERR as e:
            return self.fail(e)
        say(self, {"INFO"}, f"Элемент «{self.title}» сохранён")
        return {"FINISHED"}


class JMS_OT_library_insert(Op, bpy.types.Operator):
    bl_idname = "jms.library_insert"
    bl_label = "Вставить из библиотеки"
    bl_description = "Поставить элемент в 3D-курсор"
    title: StringProperty(options={"HIDDEN"})

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT"

    def execute(self, context):
        try:
            p = os.path.join(library_dir(), project.safe_name(self.title) + ".blend")
            if not os.path.isfile(p):
                raise ValueError("Элемент не найден")
            with SceneGuard(context, keep_selection=False), preview.suspended():
                with bpy.data.libraries.load(p, link=False) as (src, dst):
                    dst.objects = list(src.objects)
                obs = [o for o in dst.objects if o is not None]
                c = om.target_collection(context)
                for o in obs:
                    c.objects.link(o)
                context.view_layer.update()
                for o in obs:
                    if o.jms.role in {"CUTTER", "NOTCH"}:
                        o.hide_set(not context.scene.jms.show_cutters)
                root = [o for o in obs if o.parent is None]
                pos = context.scene.cursor.location
                for o in root:
                    o.location = tuple(a + b for a, b in zip(o.location, pos))
                for o in obs:
                    if om.is_product(o):
                        om.fresh_uid(o)
                select_only(context, root or obs)
        except ERR as e:
            return self.fail(e)
        say(self, {"INFO"}, f"Вставлено: {self.title}")
        return {"FINISHED"}


class JMS_OT_library_delete(Op, bpy.types.Operator):
    bl_idname = "jms.library_delete"
    bl_label = "Удалить из библиотеки"
    bl_description = "Удалить файл элемента. Уже вставленные копии остаются"
    title: StringProperty(options={"HIDDEN"})

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        p = os.path.join(library_dir(), project.safe_name(self.title) + ".blend")
        if os.path.isfile(p):
            os.remove(p)
        return {"FINISHED"}


class JMS_MT_library(bpy.types.Menu):
    bl_idname = "JMS_MT_library"
    bl_label = "Мои элементы"

    def draw(self, context):
        it = library_items()
        if not it:
            self.layout.label(text="Пока пусто: выделите деталь и сохраните её")
        for n in it:
            self.layout.operator("jms.library_insert", text=n).title = n
        if it:
            self.layout.separator()
            for n in it:
                self.layout.operator("jms.library_delete", text=f"Удалить «{n}»").title = n


CLASSES = (JMS_OT_view, JMS_OT_studio_build, JMS_OT_studio_remove, JMS_OT_studio_view, JMS_OT_passport, JMS_OT_passport_text,
           JMS_OT_library_save, JMS_OT_library_insert, JMS_OT_library_delete, JMS_MT_library)
