import os

import bpy
from bpy.props import EnumProperty, FloatProperty, FloatVectorProperty, IntProperty, StringProperty

from ..core.i18n import say, tr
from ..core import object_manager as om
from ..core import preview
from ..core.math_utils import GeometryError
from ..production import checks, export, materials
from ..tools import modifiers as md
from .products import ERR, Op


class JMS_OT_modifier(Op, bpy.types.Operator):
    bl_idname = "jms.modifier"
    bl_label = "Геометрический инструмент"
    tool: EnumProperty(items=[(k, v[0], v[0]) for k, v in md.TOOLS.items()], options={"HIDDEN"})
    count: IntProperty(name="Количество", default=8, min=2, max=500)
    axis: EnumProperty(name="Ось", items=(("X", "X", ""), ("Y", "Y", ""), ("Z", "Z", "")), default="Y")

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and context.object is not None

    @classmethod
    def description(cls, context, props):
        t = md.TOOLS.get(props.tool)
        return (t[0] if t else "") + ": добавляется модификатором, исходная модель сохраняется" + (". Второй объект выделите первым" if t and t[2] else "")

    def execute(self, context):
        ob = context.object
        other = next((o for o in context.selected_objects if o != ob), None)
        try:
            md.add(context, ob, self.tool, other, count=self.count, axis=self.axis)
        except ERR as e:
            return self.fail(e)
        return {"FINISHED"}


class JMS_OT_hollow(Op, bpy.types.Operator):
    bl_idname = "jms.hollow"
    bl_label = "Полость внутри"
    bl_description = "Сделать изделие полым с заданной стенкой. Отверстия для слива воска или смолы добавьте отдельно"
    wall: FloatProperty(name="Стенка", default=.8, min=.1, max=20, unit="LENGTH", precision=2)

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and context.object is not None and context.object.type == "MESH"

    def execute(self, context):
        try:
            md.hollow(context, context.object, self.wall)
        except ERR as e:
            return self.fail(e)
        say(self, {"WARNING"}, "Полость замкнута: для литья нужны выпускные отверстия")
        return {"FINISHED"}


class JMS_OT_modifier_apply(Op, bpy.types.Operator):
    bl_idname = "jms.modifier_apply"
    bl_label = "Применить модификатор"
    bl_description = "Вписать результат в сетку. У параметрического изделия параметры при этом отсоединятся"
    name: StringProperty(options={"HIDDEN"})

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        ob = context.object
        if ob is None or self.name not in ob.modifiers:
            return self.fail("Модификатор не найден")
        try:
            if ob.data.users > 1:
                ob.data = ob.data.copy()
            bpy.ops.object.modifier_apply(modifier=self.name)
        except ERR as e:
            return self.fail(e)
        if om.is_product(ob):
            with preview.suspended():
                ob.jms.generator = ""
            say(self, {"WARNING"}, "Изделие стало обычной сеткой, параметры отсоединены")
        return {"FINISHED"}


class JMS_OT_modifier_remove(Op, bpy.types.Operator):
    bl_idname = "jms.modifier_remove"
    bl_label = "Убрать модификатор"
    name: StringProperty(options={"HIDDEN"})

    def execute(self, context):
        m = context.object.modifiers.get(self.name) if context.object else None
        if m is None:
            return self.fail("Модификатор не найден")
        context.object.modifiers.remove(m)
        return {"FINISHED"}


class JMS_OT_repair(Op, bpy.types.Operator):
    bl_idname = "jms.repair"
    bl_label = "Исправить сетку"
    bl_description = "Дубли вершин, вырожденные грани, отверстия и нормали. Для параметрического изделия сначала превратите его в сетку"

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and context.object is not None and context.object.type == "MESH"

    def execute(self, context):
        if om.is_product(context.object):
            return self.fail("Сетка изделия строится по параметрам. Для ручного исправления превратите его в обычную сетку")
        r = md.repair(context.object)
        say(self, {"WARNING"} if r["осталось проблемных рёбер"] else {"INFO"}, ", ".join(f"{k}: {v}" for k, v in r.items()))
        return {"FINISHED"}


class CheckOp(Op):
    def items(self, context):
        preview.flush()
        context.view_layer.update()
        s = [o for o in context.selected_objects if o.type == "MESH"]
        obs = []
        for o in s or [o for o in context.scene.objects if o.visible_get()]:
            fam = om.product_family(o) if o.type == "MESH" and om.is_metal(o) else []
            obs += [x for x in fam if x not in obs]
        it = checks.gather(obs)
        if not it:
            raise GeometryError("Нет металлических деталей для проверки")
        return it

    def done(self, context, rep):
        rep.show(context)
        say(self, {"ERROR"} if rep.errors else {"WARNING"} if rep.warnings else {"INFO"}, rep.summary())
        return {"FINISHED"}


class JMS_OT_check(CheckOp, bpy.types.Operator):
    bl_idname = "jms.check"
    bl_label = "Проверка"
    kind: EnumProperty(items=(("GEOMETRY", "Геометрия", "Замкнутость, манифолдность, нормали, пересечения"), ("THICKNESS", "Толщина", "Реальные расстояния между поверхностями, цветная карта"),
                              ("CASTING", "Литьё", "Толщины, массивные участки, усадка"), ("CNC", "CNC", "Заготовка, доступность фрезе, глубина"),
                              ("WEIGHT", "Масса", "Объём и масса по сплавам")), options={"HIDDEN"})

    @classmethod
    def description(cls, context, props):
        return {"GEOMETRY": "Замкнутость, манифолдность, нормали, самопересечения, пересечения деталей", "THICKNESS": "Замер реальных расстояний между поверхностями и цветная карта",
                "CASTING": "Минимальные толщины, массивные участки, усадка и допуск", "CNC": "Заготовка, доступность для фрезы, узкие углубления, глубина. Траектории не рассчитываются",
                "WEIGHT": "Объём и масса по сплавам без камней"}.get(props.kind, "")

    def execute(self, context):
        s = context.scene.jms
        try:
            it = self.items(context)
            if self.kind != "WEIGHT":
                checks.clear_maps()
            if self.kind == "GEOMETRY":
                rep = checks.check_geometry(it)
                rep.info(checks.NOTE)
            elif self.kind == "THICKNESS":
                rep = checks.check_thickness(it, s.t_min, s.t_max, s.t_samples)
            elif self.kind == "CASTING":
                rep = checks.check_casting(it, s)
            elif self.kind == "CNC":
                rep = checks.check_cnc(it, s)
            else:
                rep, _ = checks.weigh(it)
        except ERR as e:
            return self.fail(e)
        return self.done(context, rep)


class JMS_OT_clear_maps(Op, bpy.types.Operator):
    bl_idname = "jms.clear_maps"
    bl_label = "Убрать метки и карты"
    bl_description = "Удалить цветные карты и метки проверок"

    def execute(self, context):
        checks.clear_maps()
        return {"FINISHED"}


class JMS_OT_metal_set(Op, bpy.types.Operator):
    bl_idname = "jms.metal_set"
    bl_label = "Назначить сплав"
    bl_description = "Назначить сплав выделенным деталям"
    key: StringProperty(options={"HIDDEN"})

    def execute(self, context):
        n = 0
        for o in context.selected_objects:
            if om.is_metal(o):
                for x in [o] + om.children_by_role(o, "HOLDER") + om.children_by_role(o, "PART"):
                    x.jms.metal = self.key
                    materials.assign(x)
                n += 1
        if not n:
            return self.fail("Выделите металлические детали")
        return {"FINISHED"}


class JMS_OT_metal_edit(Op, bpy.types.Operator):
    bl_idname = "jms.metal_edit"
    bl_label = "Изменить сплав"
    bl_description = "Плотность, цена и цвет. Новое имя создаёт новый сплав"
    key: StringProperty(options={"HIDDEN"})
    name: StringProperty(name="Название")
    density: FloatProperty(name="Плотность, г/см³", default=13.3, min=.1, max=30, precision=3)
    price: FloatProperty(name="Цена за грамм", default=0, min=0, max=1e7, precision=2)
    color: FloatVectorProperty(name="Цвет", subtype="COLOR", size=3, min=0, max=1, default=(.9, .7, .3))

    def invoke(self, context, event):
        a = materials.get(self.key)
        self.name, self.density, self.price, self.color = tr(a["name"]), a["density"], a["price"], a["color"]
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        lib = materials.library()
        key = self.key
        if key in lib and tr(lib[key]["name"]) == self.name:
            self.name = lib[key]["name"]
        else:
            key = "USER_" + "".join(c if c.isalnum() else "_" for c in self.name).upper()
        try:
            if not self.name.strip():
                raise ValueError("Введите название сплава")
            materials.put(key, self.name.strip(), self.density, self.price, tuple(self.color))
        except ERR as e:
            return self.fail(e)
        say(self, {"INFO"}, f"Сплав «{self.name}» сохранён")
        return {"FINISHED"}


class JMS_OT_metal_remove(Op, bpy.types.Operator):
    bl_idname = "jms.metal_remove"
    bl_label = "Удалить или сбросить сплав"
    bl_description = "Пользовательский сплав удаляется, стандартному возвращаются исходные значения"
    key: StringProperty(options={"HIDDEN"})

    def execute(self, context):
        try:
            materials.remove(self.key)
        except ERR as e:
            return self.fail(e)
        return {"FINISHED"}


class JMS_MT_metals(bpy.types.Menu):
    bl_idname = "JMS_MT_metals"
    bl_label = "Сплав"

    def draw(self, context):
        for k, a in materials.library().items():
            self.layout.operator("jms.metal_set", text=f"{a['name']}  ({a['density']:.2f})").key = k


class JMS_OT_export(Op, bpy.types.Operator):
    bl_idname = "jms.export"
    bl_label = "Экспортировать"
    bl_description = "Построить Final, проверить модель, записать файл и сверить его с моделью"
    bl_options = {"REGISTER"}
    filepath: StringProperty(subtype="FILE_PATH")
    filter_glob: StringProperty(default="*.stl;*.3mf;*.obj;*.fbx;*.blend", options={"HIDDEN"})

    def invoke(self, context, event):
        n = bpy.path.clean_name(context.object.name) if context.object else "jewelry"
        self.filepath = os.path.join(os.path.dirname(bpy.data.filepath), n + export.EXT[context.scene.jms.exp_format])
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        preview.flush()
        try:
            rep, files = export.export(context, self.filepath, context.scene.jms)
        except ERR as e:
            return self.fail(f"Экспорт не выполнен: {e}")
        rep.show(context)
        if files and context.scene.jms.exp_format != "BLEND":
            try:
                with open(os.path.splitext(files[0])[0] + tr("_отчёт.txt"), "w", encoding="utf-8") as f:
                    f.write(rep.as_text())
            except OSError as e:
                rep.warn(f"Отчёт рядом с файлом не записан: {e}")
        if files and context.scene.jms.exp_passport:
            self.passport(context, files, rep)
        say(self, {"WARNING"} if rep.errors or rep.warnings else {"INFO"}, f"Записано файлов: {len(files)}. {rep.summary()}")
        return {"FINISHED"}

    @staticmethod
    def passport(context, files, rep):
        from ..production import passport
        from .visual import passport_object
        ob = passport_object(context)
        if ob is None:
            return
        try:
            d = passport.store(context, ob, context.scene.jms, True)
            passport.save(d, os.path.splitext(files[0])[0])
            passport.log(d, files[0])
        except ERR as e:
            rep.warn(f"Паспорт не записан: {e}")


class JMS_OT_selftest(bpy.types.Operator):
    bl_idname = "jms.selftest"
    bl_label = "Самодиагностика"
    bl_description = "Проверить аддон в этой установке Blender: все генераторы, параметры, вырезы, камни, рендер, экспорт. Работает в отдельной временной сцене. Может потребоваться время, дождитесь окончания"

    def execute(self, context):
        from ..tests import selftest
        rep, path = selftest.run(context)
        rep.show(context)
        say(self, {"ERROR"} if rep.errors else {"INFO"}, f"{rep.summary()}. Отчёт: {path}")
        return {"FINISHED"}


CLASSES = (JMS_OT_modifier, JMS_OT_hollow, JMS_OT_modifier_apply, JMS_OT_modifier_remove, JMS_OT_repair, JMS_OT_check, JMS_OT_clear_maps, JMS_OT_metal_set, JMS_OT_metal_edit,
           JMS_OT_metal_remove, JMS_MT_metals, JMS_OT_export, JMS_OT_selftest)
