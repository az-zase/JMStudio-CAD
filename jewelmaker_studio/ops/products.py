import json

import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty

from ..core.i18n import say, tr
from ..core import object_manager as om
from ..core import params as pr
from ..core import project, unite
from ..core.math_utils import GeometryError
from ..core.report import PASSPORTS, REPORTS, text_block
from ..core.scene_guard import SceneGuard, select_only
from ..core.compat import set_if

ERR = (GeometryError, ValueError, RuntimeError, OSError)


class Op:
    bl_options = {"REGISTER", "UNDO"}

    def fail(self, e):
        say(self, {"ERROR"}, str(e))
        return {"CANCELLED"}


class ProductOp(Op):
    @classmethod
    def poll(cls, context):
        return om.is_product(context.object) and context.mode == "OBJECT"


class JMS_OT_setup_scene(Op, bpy.types.Operator):
    bl_idname = "jms.setup_scene"
    bl_label = "Настроить сцену в миллиметрах"
    bl_description = "Метрическая система, масштаб 0.001 и миллиметры: 1 единица Blender = 1 мм. Геометрия не изменяется"

    def execute(self, context):
        u = context.scene.unit_settings
        u.system, u.scale_length, u.length_unit = "METRIC", .001, "MILLIMETERS"
        for a in context.screen.areas if context.screen else []:
            if a.type == "VIEW_3D":
                sp = a.spaces.active
                set_if(sp, "clip_start", .05)
                set_if(sp, "clip_end", 5000.0)
                set_if(sp.overlay, "grid_scale", .001)
        say(self, {"INFO"}, "Сцена настроена: 1 единица = 1 мм")
        return {"FINISHED"}


class JMS_OT_create(Op, bpy.types.Operator):
    bl_idname = "jms.create"
    bl_label = "Создать изделие"
    generator: StringProperty(options={"HIDDEN"})
    preset: IntProperty(default=-1, options={"HIDDEN"})
    user_preset: StringProperty(options={"HIDDEN"})

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT"

    @classmethod
    def description(cls, context, props):
        g = pr.REGISTRY.get(props.generator)
        return (g.desc + (". " + g.status if g.status else "")) if g else cls.bl_label

    def execute(self, context):
        g = pr.REGISTRY.get(self.generator)
        if g is None:
            return self.fail("Неизвестный тип изделия")
        try:
            vals, name = {}, g.label
            if self.user_preset:
                vals, name = project.load_preset(g.id, self.user_preset), self.user_preset
            elif 0 <= self.preset < len(g.presets):
                name, vals = g.presets[self.preset]
            with SceneGuard(context, keep_selection=False):
                ob = om.create(context, g.id, vals, name)
                select_only(context, [ob])
        except ERR as e:
            return self.fail(e)
        if ob.jms.warnings:
            say(self, {"WARNING"}, ob.jms.warnings.split("\n")[0])
        else:
            say(self, {"INFO"}, f"Создано: {ob.name}")
        return {"FINISHED"}


class JMS_OT_preset_apply(ProductOp, bpy.types.Operator):
    bl_idname = "jms.preset_apply"
    bl_label = "Применить пресет"
    bl_description = "Заменить параметры выбранного изделия значениями пресета"
    preset: IntProperty(default=-1, options={"HIDDEN"})
    user_preset: StringProperty(options={"HIDDEN"})

    def execute(self, context):
        ob = context.object
        g = om.generator_of(ob)
        try:
            v = project.load_preset(g.id, self.user_preset) if self.user_preset else {**g.defaults(), **g.presets[self.preset][1]}
            keep = {p.key for p in g.params if p.kind in ("CURVE", "OBJECT", "COLLECTION", "FONT", "GEMS")}
            project.apply_values(ob, {k: x for k, x in v.items() if k not in keep})
        except ERR as e:
            return self.fail(e)
        return {"FINISHED"}


class JMS_OT_rebuild(ProductOp, bpy.types.Operator):
    bl_idname = "jms.rebuild"
    bl_label = "Построить"
    final: BoolProperty(options={"HIDDEN"})

    @classmethod
    def description(cls, context, props):
        return ("Слить тело, касты, крапаны и корнеры в одну ровную сетку с плавными переходами и чистыми посадочными местами. Крупное изделие считается до минуты"
                if props.final else "Вернуться к построению: быстрая сетка для просмотра, все детали отдельно")

    def execute(self, context):
        obs = [o for o in context.selected_objects if om.is_product(o)] or [context.object]
        roots, notes = [], []
        for ob in obs:
            try:
                r = unite.root_of(ob) if self.final else ob
                if self.final and r not in roots:
                    notes += unite.make(context, r)
                elif not self.final:
                    om.rebuild(ob, raise_errors=True)
                roots.append(r)
            except ERR as e:
                return self.fail(f"{ob.name}: {e}")
        if not self.final:
            say(self, {"INFO"}, "Режим построения: меняйте параметры")
            return {"FINISHED"}
        roots = list(dict.fromkeys(roots))
        select_only(context, roots)
        self.passport(context, roots)
        w = notes + [x for o in obs for x in o.jms.warnings.split("\n") if x and x not in notes]
        i = unite.info(roots[0])
        done = f"Готово: единая сетка, {i['points'] // 1000} тыс. точек, ячейка {i['step']:.2f} мм" if i else f"Построено: {len(roots)}"
        say(self, {"WARNING"} if w else {"INFO"}, w[0] if w else done)
        return {"FINISHED"}

    @staticmethod
    def passport(context, obs):
        from ..production import cam, passport
        for r in {cam.root_of(o).name: cam.root_of(o) for o in obs if o.type == "MESH"}.values():
            try:
                passport.store(context, r, context.scene.jms)
            except ERR as e:
                print(f"Jewelmaker: паспорт «{r.name}» не записан ({e})")


class JMS_OT_commit(ProductOp, bpy.types.Operator):
    bl_idname = "jms.commit"
    bl_label = "Зафиксировать"
    bl_description = "Запомнить текущие параметры: к ним можно вернуться"

    def execute(self, context):
        om.commit(context.object)
        say(self, {"INFO"}, "Параметры зафиксированы")
        return {"FINISHED"}


class JMS_OT_revert(ProductOp, bpy.types.Operator):
    bl_idname = "jms.revert"
    bl_label = "Отменить изменения"
    bl_description = "Вернуть зафиксированные параметры"

    def execute(self, context):
        ob = context.object
        if not ob.jms.snapshot:
            return self.fail("Нет зафиксированных параметров")
        try:
            project.apply_values(ob, json.loads(ob.jms.snapshot))
        except ERR as e:
            return self.fail(e)
        return {"FINISHED"}


class JMS_OT_bake(ProductOp, bpy.types.Operator):
    bl_idname = "jms.bake"
    bl_label = "Превратить в обычную сетку"
    bl_description = "Собрать готовую модель и отсоединить параметры. Дальше объект редактируется вручную, менять размеры кнопками будет нельзя"

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        try:
            if context.object.type == "MESH":
                if unite.root_of(context.object) == context.object:
                    unite.make(context, context.object)
                else:
                    om.rebuild(context.object, True, raise_errors=True)
                context.view_layer.update()
            om.bake(context.object)
        except ERR as e:
            return self.fail(e)
        say(self, {"INFO"}, "Параметры отсоединены, изделие стало обычной сеткой")
        return {"FINISHED"}


class JMS_OT_delete(ProductOp, bpy.types.Operator):
    bl_idname = "jms.delete"
    bl_label = "Удалить изделие"
    bl_description = "Удалить изделие вместе с кастерами, камнями, дорожками на нём и вырезами в других деталях"

    def execute(self, context):
        obs = [o for o in context.selected_objects if om.is_product(o)] or [context.object]
        for ob in om.dependents(obs) + obs:
            om.remove_product(ob)
        return {"FINISHED"}


class JMS_OT_clean_scene(Op, bpy.types.Operator):
    bl_idname = "jms.clean_scene"
    bl_label = "Начать с нуля"
    bl_description = ("Удалить из сцены все изделия и камни Jewelmaker, студию, сетки для станка и паспорта внутри файла, вернуть исходные настройки панелей. "
                      "Другие объекты, ваши пресеты, библиотека и журнал остаются. Отмена: Ctrl+Z")

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT"

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        from ..core import preview, sampling
        from ..production import cam, checks, studio
        sc, n = context.scene, 0
        cam.clear(context)
        checks.clear_maps()
        if studio.exists() and any(c.name == studio.COLLECTION for c in sc.collection.children_recursive):
            studio.remove(context)
        with preview.suspended():
            while True:
                ob = next((o for o in sc.objects if om.is_product(o)), None)
                if ob is None:
                    break
                om.remove_product(ob)
                n += 1
            for g in [o for o in sc.objects if sampling.is_gem(o)]:
                om.remove_object(g)
                n += 1
            for t in [t for t in bpy.data.texts if t.name in REPORTS or any(t.name.startswith(p) and t.name[len(p):] not in bpy.data.objects for p in PASSPORTS)]:
                bpy.data.texts.remove(t)
            for p in sc.jms.bl_rna.properties:
                if p.identifier not in {"rna_type", "name"} and not p.is_readonly:
                    sc.jms.property_unset(p.identifier)
            sc.jms.report.clear()
        say(self, {"INFO"}, f"Сцена очищена, удалено изделий и камней: {n}" if n else "Изделий в сцене не было, настройки панелей исходные")
        return {"FINISHED"}


class JMS_OT_mirror_pair(ProductOp, bpy.types.Operator):
    bl_idname = "jms.mirror_pair"
    bl_label = "Парная серьга"
    bl_description = "Создать вторую серьгу. Параметры независимы, поэтому пара может быть асимметричной"
    mirror: BoolProperty(name="Зеркальная", default=True)

    def execute(self, context):
        ob = context.object
        try:
            m = ob.matrix_world.copy()
            m.translation.x += max(ob.dimensions.x * 1.6, 12)
            with SceneGuard(context, keep_selection=False):
                new = om.create(context, ob.jms.generator, om.read_values(ob, True), ob.name + tr(" (пара)"), m)
                if self.mirror:
                    new.scale.x = -abs(new.scale.x)
                select_only(context, [new])
        except ERR as e:
            return self.fail(e)
        return {"FINISHED"}


class JMS_OT_preset_save(ProductOp, bpy.types.Operator):
    bl_idname = "jms.preset_save"
    bl_label = "Сохранить пресет"
    bl_description = "Сохранить параметры изделия в пользовательскую библиотеку"
    name: StringProperty(name="Название", default="Мой пресет")

    def invoke(self, context, event):
        self.name = context.object.name
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        try:
            project.save_preset(context.object, self.name)
        except ERR as e:
            return self.fail(e)
        say(self, {"INFO"}, f"Пресет «{self.name}» сохранён")
        return {"FINISHED"}


class JMS_OT_preset_delete(Op, bpy.types.Operator):
    bl_idname = "jms.preset_delete"
    bl_label = "Удалить пресет"
    bl_description = "Удалить пользовательский пресет"
    generator: StringProperty(options={"HIDDEN"})
    user_preset: StringProperty(options={"HIDDEN"})

    def execute(self, context):
        try:
            project.delete_preset(self.generator, self.user_preset)
        except ERR as e:
            return self.fail(e)
        return {"FINISHED"}


class JMS_OT_copy_params(ProductOp, bpy.types.Operator):
    bl_idname = "jms.copy_params"
    bl_label = "Копировать параметры на выделенные"
    bl_description = "Перенести параметры активного изделия на остальные выделенные изделия того же типа"

    def execute(self, context):
        a, n = context.object, 0
        v = om.read_values(a, True)
        try:
            for o in context.selected_objects:
                if o != a and om.is_product(o) and o.jms.generator == a.jms.generator:
                    project.apply_values(o, v)
                    n += 1
        except ERR as e:
            return self.fail(e)
        if not n:
            return self.fail("Выделите ещё одно изделие того же типа, источник сделайте активным")
        say(self, {"INFO"}, f"Параметры перенесены: {n}")
        return {"FINISHED"}


class FileOp(Op):
    filepath: StringProperty(subtype="FILE_PATH")
    filter_glob: StringProperty(default="*.json", options={"HIDDEN"})

    def invoke(self, context, event):
        if not self.filepath:
            self.filepath = "jewelmaker.json"
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}


class JMS_OT_params_export(FileOp, bpy.types.Operator):
    bl_idname = "jms.params_export"
    bl_label = "Сохранить параметры в файл"
    bl_description = "Записать параметры выделенных изделий, а если ничего не выделено - всех изделий сцены"
    filepath: StringProperty(subtype="FILE_PATH")
    filter_glob: StringProperty(default="*.json", options={"HIDDEN"})

    def execute(self, context):
        obs = [o for o in context.selected_objects if om.is_product(o)] or [o for o in context.scene.objects if om.is_product(o)]
        if not obs:
            return self.fail("В сцене нет изделий Jewelmaker")
        p = bpy.path.ensure_ext(self.filepath, ".json")
        try:
            project.write_json(p, [project.describe(o) for o in obs])
        except ERR as e:
            return self.fail(e)
        say(self, {"INFO"}, f"Сохранено изделий: {len(obs)}. Связи с кривыми и камнями хранятся только в файле .blend")
        return {"FINISHED"}


class JMS_OT_params_import(FileOp, bpy.types.Operator):
    bl_idname = "jms.params_import"
    bl_label = "Загрузить параметры из файла"
    bl_description = "Создать изделия по сохранённым параметрам"
    filepath: StringProperty(subtype="FILE_PATH")
    filter_glob: StringProperty(default="*.json", options={"HIDDEN"})

    def execute(self, context):
        from mathutils import Matrix
        try:
            items = project.read_json(self.filepath)["items"]
        except ERR as e:
            return self.fail(f"Файл не прочитан: {e}")
        made, skip = [], []
        with SceneGuard(context, keep_selection=False, rollback=False):
            for it in items:
                try:
                    ob = om.create(context, it["generator"], it["params"], it.get("name"), Matrix(it["matrix"]) if "matrix" in it else None)
                    ob.jms.metal, ob.jms.fuse = it.get("metal", "AU585Y"), bool(it.get("fuse", True))
                    made.append(ob)
                except ERR as e:
                    skip.append(f"{it.get('name')}: {e}")
            if made:
                select_only(context, made)
        n = len(made)
        if skip:
            say(self, {"WARNING"}, f"Создано {n}, пропущено {len(skip)}. {skip[0]}")
        else:
            say(self, {"INFO"}, f"Создано изделий: {n}")
        return {"FINISHED"} if n else {"CANCELLED"}


class JMS_OT_select_product(Op, bpy.types.Operator):
    bl_idname = "jms.select_product"
    bl_label = "Выделить изделие"
    bl_description = "Сделать изделие активным, чтобы показать его параметры"
    name: StringProperty(options={"HIDDEN"})

    def execute(self, context):
        ob = context.view_layer.objects.get(self.name)
        if ob is None:
            return self.fail("Изделие не найдено")
        select_only(context, [ob])
        return {"FINISHED"}


class JMS_OT_show_report(bpy.types.Operator):
    bl_idname = "jms.show_report"
    bl_label = "Открыть отчёт"
    bl_description = "Показать полный отчёт в текстовом редакторе"

    def execute(self, context):
        t = text_block(REPORTS, create=False)
        if t is None:
            say(self, {"WARNING"}, "Отчётов ещё нет")
            return {"CANCELLED"}
        for a in context.screen.areas:
            if a.type == "TEXT_EDITOR":
                a.spaces.active.text = t
                return {"FINISHED"}
        bpy.ops.wm.window_new()
        a = context.window_manager.windows[-1].screen.areas[0]
        a.type = "TEXT_EDITOR"
        a.spaces.active.text = t
        return {"FINISHED"}


CLASSES = (JMS_OT_setup_scene, JMS_OT_create, JMS_OT_preset_apply, JMS_OT_rebuild, JMS_OT_commit, JMS_OT_revert, JMS_OT_bake, JMS_OT_delete, JMS_OT_mirror_pair,
           JMS_OT_preset_save, JMS_OT_preset_delete, JMS_OT_copy_params, JMS_OT_params_export, JMS_OT_params_import, JMS_OT_select_product, JMS_OT_clean_scene, JMS_OT_show_report)
