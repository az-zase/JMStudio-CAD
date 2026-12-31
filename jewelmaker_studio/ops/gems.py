import bpy
import numpy as np
from bpy.props import EnumProperty, FloatProperty, StringProperty
from mathutils import Matrix

from ..core.i18n import say
from ..core import object_manager as om
from ..core import preview, sampling
from ..core.report import Report
from ..core.scene_guard import SceneGuard, select_only
from ..gems import cuts, library, overlay
from ..gems import manager as gm
from ..generators.chains import STONE_FIX
from ..generators.settings import FIX
from ..production import checks
from ..tools.distribution import FLAT
from .products import ERR, Op


class JMS_OT_gem_add(Op, bpy.types.Operator):
    bl_idname = "jms.gem_add"
    bl_label = "Добавить камень"
    bl_description = "Гранёный камень из библиотеки Jewelmaker. Если выбрано кольцо, камень встанет на его верх, иначе - в 3D-курсор"

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT"

    def execute(self, context):
        s = context.scene.jms
        a = context.object
        ring = a if om.is_product(a) and a.select_get() and a.jms.generator in gm.PLAIN_RINGS else None
        try:
            with SceneGuard(context, keep_selection=False):
                ob = gm.new_gem(context, s.cut, s.stone, s.gem_w, s.gem_l)
                gm.resize(ob, s.gem_w, s.gem_l, s.gem_h)
                if ring is not None:
                    gm.seat_on_ring(ob, ring)
                else:
                    ob.matrix_world = context.scene.cursor.matrix @ ob.matrix_basis
                select_only(context, [ob])
        except ERR as e:
            return self.fail(e)
        where = f"Камень стоит на верху «{ring.name}». Дальше: раздел «Закрепки»" if ring is not None else "Камень стоит в 3D-курсоре"
        say(self, {"INFO"}, where)
        return {"FINISHED"}


class GemsOp(Op):
    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and any(sampling.is_gem(o) or gm.is_layout(o) for o in context.selected_objects)


class JMS_OT_gem_resize(GemsOp, bpy.types.Operator):
    bl_idname = "jms.gem_resize"
    bl_label = "Применить размер к выделенным"
    bl_description = "Задать выделенным камням размер из полей выше. Связанные закрепки перестроятся"

    def execute(self, context):
        s = context.scene.jms
        gems = gm.originals(gm.selected_gems(context))
        try:
            for g in gems:
                gm.resize(g, s.gem_w, s.gem_l, s.gem_h)
        except ERR as e:
            return self.fail(e)
        say(self, {"INFO"}, f"Изменено камней: {len(gems)}. Копии в раскладках меняются вслед за образцом")
        return {"FINISHED"}


class JMS_OT_gem_replace(GemsOp, bpy.types.Operator):
    bl_idname = "jms.gem_replace"
    bl_label = "Заменить огранку выделенных"
    bl_description = "Поставить вместо выделенных камней выбранную огранку и камень с сохранением места, размера и связей"

    def execute(self, context):
        s = context.scene.jms
        gems = gm.originals(gm.selected_gems(context))
        try:
            with SceneGuard(context):
                for g in gems:
                    M, m = sampling.measured_gem(g, np.eye(4))
                    w, l = float(m.size[0]), float(m.size[1])
                    if s.cut in cuts.SAME:
                        w = l = min(w, l)
                    elif s.cut in ("PEAR", "MARQUISE") and l < w * 1.05:
                        l = cuts.default_length(s.cut, w)
                    library.set_gem(g, s.cut, s.stone, w, l)
                    g.matrix_world = Matrix(M.tolist())
        except ERR as e:
            return self.fail(e)
        say(self, {"INFO"}, f"Заменено камней: {len(gems)}")
        return {"FINISHED"}


class JMS_OT_gem_modernize(Op, bpy.types.Operator):
    bl_idname = "jms.gem_modernize"
    bl_label = "Обновить старые камни"
    bl_description = "Заменить заглушки и камни из JewelCraft собственными сетками Jewelmaker. Место, размер и связи с закрепками сохраняются"

    def execute(self, context):
        gems = [o for o in bpy.data.objects if sampling.is_gem(o)]
        try:
            n = gm.modernize(context, gems)
        except ERR as e:
            return self.fail(e)
        say(self, {"INFO"}, f"Обновлено камней: {n}" if n else "Все камни уже из библиотеки Jewelmaker")
        return {"FINISHED"}


class JMS_OT_gem_select(Op, bpy.types.Operator):
    bl_idname = "jms.gem_select"
    bl_label = "Выделить камни"
    bl_description = "Выделить камни сцены по признаку. Образец - активный камень"
    kind: EnumProperty(items=[(i, n, n) for i, n in gm.SELECT], default="ALL")

    def execute(self, context):
        try:
            gems = gm.select_by(context, self.kind, context.scene.jms.gem_gap)
        except ERR as e:
            return self.fail(e)
        if not gems:
            say(self, {"INFO"}, "Таких камней нет")
            return {"FINISHED"}
        a = context.object
        select_only(context, gems, a if a in gems else gems[0])
        say(self, {"INFO"}, f"Выделено камней: {len(gems)}")
        return {"FINISHED"}


class JMS_OT_gem_map(bpy.types.Operator):
    bl_idname = "jms.gem_map"
    bl_label = "Карта камней"
    bl_description = "Показать поверх модели контуры камней, их размеры и слишком малые зазоры. Цвет - размер камня"

    def execute(self, context):
        overlay.disable() if overlay.enabled() else overlay.enable()
        return {"FINISHED"}


class JMS_OT_gem_table(Op, bpy.types.Operator):
    bl_idname = "jms.gem_table"
    bl_label = "Ведомость камней"
    bl_description = "Количество, размеры и масса в каратах по видам камней"

    def execute(self, context):
        gems = gm.selected_gems(context) or gm.scene_gems(context)
        if not gems:
            return self.fail("В сцене нет камней")
        rep, total = Report("Ведомость камней"), 0.0
        for d, n, ct in library.table(gems):
            total += ct
            rep.info(f"{d['stone_name']}, {d['cut_name']}, {d['w']:.2f} x {d['l']:.2f} мм: {n} шт., {ct:.3f} кар. ({d['ct']:.4f} за штуку)")
        rep.ok(f"Всего {len(gems)} шт., {total:.3f} карата")
        rep.info("Масса рассчитана по объёму модели и справочной плотности")
        rep.show(context)
        say(self, {"INFO"}, f"Камней {len(gems)}, {total:.3f} карата")
        return {"FINISHED"}


class JMS_OT_fit_setting(Op, bpy.types.Operator):
    bl_idname = "jms.fit_setting"
    bl_label = "Подобрать под камень"
    bl_description = "Поставить обычные для такого камня размеры: диаметр и высоту крапанов, заход, стенку, отверстие. Дальше их можно менять вручную"

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and om.is_product(context.object) and om.generator_of(context.object).param("prong_d") is not None

    def execute(self, context):
        ob = context.object
        old = om.read_values(ob, True)
        try:
            rec = gm.fit(ob)
            om.rebuild(ob, raise_errors=True)
        except ERR as e:
            with preview.suspended():
                om.write_values(ob, old)
                ob.jms.error = ""
            return self.fail(e)
        gen = om.generator_of(ob)
        say(self, {"INFO"}, "Подобрано: " + ", ".join(f"{gen.param(k).label.lower()} {v:g}" for k, v in rec.items()))
        return {"FINISHED"}


class JMS_OT_gem_snap(Op, bpy.types.Operator):
    bl_idname = "jms.gem_snap"
    bl_label = "Посадить на поверхность"
    bl_description = "Выделите камни, затем изделие: камни встанут на его поверхность по нормали"
    depth: FloatProperty(name="Глубина посадки", default=0, min=-5, max=10, unit="LENGTH", precision=3)

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and context.object is not None and context.object.type == "MESH" and len(context.selected_objects) > 1

    def execute(self, context):
        gems = [g for g in gm.selected_gems(context) if g != context.object]
        if not gems or sampling.is_gem(context.object):
            return self.fail("Активным должно быть изделие, выделенными - камни")
        try:
            n = gm.snap_to_surface(context, gems, context.object, self.depth)
        except ERR as e:
            return self.fail(e)
        say(self, {"INFO"}, f"Посажено камней: {n}")
        return {"FINISHED"}


class JMS_OT_place_gems(Op, bpy.types.Operator):
    bl_idname = "jms.place_gems"
    bl_label = "Расставить камни по местам"
    bl_description = "Поставить камни во все посадочные места изделия. При изменении параметров они переместятся вместе с ним"

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and om.is_product(context.object)

    def execute(self, context):
        try:
            with SceneGuard(context):
                n = gm.place_gems(context, context.object, context.scene.jms.stone)
        except ERR as e:
            return self.fail(e)
        say(self, {"INFO"}, f"Расставлено камней: {n}")
        return {"FINISHED"}


class JMS_OT_fasten(GemsOp, bpy.types.Operator):
    bl_idname = "jms.fasten"
    bl_label = "Создать закрепку"
    bl_description = "Закрепка и посадочные места по геометрии выделенных камней. Активная сетка без камня станет основой для выреза"
    fix: EnumProperty(name="Тип", items=[(i, n, n) for i, n in FIX], default="PRONG")

    def execute(self, context):
        gems = gm.selected_gems(context)
        a = context.object
        host = a if a is not None and a.type == "MESH" and not sampling.is_gem(a) and a.select_get() else None
        if host is None:
            p = {g.jms.owner for g in gems if g.jms.owner is not None and g.jms.owner.type == "MESH"} | {g.parent for g in gems if g.parent is not None and g.parent.type == "MESH"}
            host = p.pop() if len(p) == 1 else None
        if host is None:
            lay = {gm.layout_of(g) for g in gems}
            host = om.group_of(lay.pop()).surface if len(lay) == 1 and None not in lay else None
        if not gems:
            return self.fail("В этой раскладке нет камней")
        try:
            with SceneGuard(context, keep_selection=False):
                ob = gm.fasten(context, gems, host, gm.fasten_values(gems, self.fix))
                select_only(context, [ob])
        except ERR as e:
            return self.fail(e)
        if host is None:
            say(self, {"WARNING"}, "Закрепка создана. Основа для посадочных мест не выбрана: укажите её в параметрах")
        else:
            say(self, {"INFO"}, f"Закрепка для {len(gems)} камней, вырез в «{host.name}»")
        return {"FINISHED"}


class JMS_OT_link_gems(Op, bpy.types.Operator):
    bl_idname = "jms.link_gems"
    bl_label = "Связать выделенные камни"
    bl_description = "Заменить список камней активной закрепки выделенными камнями"

    @classmethod
    def poll(cls, context):
        o = context.object
        return om.is_product(o) and o.jms.generator == "setting_gems" and context.mode == "OBJECT"

    def execute(self, context):
        gems = gm.selected_gems(context)
        if not gems:
            return self.fail("Выделите камни вместе с закрепкой")
        g = om.group_of(context.object)
        with preview.suspended():
            g.gems.clear()
            for o in om.gem_refs(gems):
                g.gems.add().obj = o
        try:
            om.rebuild(context.object, raise_errors=True)
        except ERR as e:
            return self.fail(e)
        say(self, {"INFO"}, f"Связано камней: {len(gems)}")
        return {"FINISHED"}


class JMS_OT_distribute(Op, bpy.types.Operator):
    bl_idname = "jms.distribute"
    bl_label = "Распределить активный объект"
    bl_description = "Создать управляемую раскладку копий активного объекта. Выделите вместе с ним кольцо или браслет, и копии лягут на поверхность"
    layout_kind: StringProperty(default="CIRCLE", options={"HIDDEN"})

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and context.object is not None and context.object.type != "EMPTY"

    def execute(self, context):
        a = context.object
        others = [o for o in context.selected_objects if o != a]
        stones = [o for o in others if sampling.is_gem(o)]
        if stones and not sampling.is_gem(a):
            if len(stones) > 1:
                return self.fail("Выделите изделие и один камень: он станет образцом")
            a, others = stones[0], [o for o in others if o != stones[0]] + [a]
        curve = next((o for o in others if o.type == "CURVE"), None)
        kind = self.layout_kind
        if gm.layout_of(a) is not None:
            return self.fail("Это камень готовой раскладки: её параметры уже показаны в «Конструкторе»")
        surf = next((o for o in others if o.type == "MESH" and not sampling.is_gem(o)), None)
        if surf is None and a.parent is not None and a.parent.type == "MESH":
            surf = a.parent
        if curve is not None:
            kind = "CURVE"
        if kind == "RING" and surf is not None:
            kind = "WRAP"
        if kind == "WRAP" and surf is None:
            return self.fail("Выделите вместе кольцо или браслет и камень, затем нажмите ещё раз")
        vals = {"layout": kind}
        flat = kind in FLAT and surf is not None
        if flat:
            size = om.object_size(a)
            half = np.abs(sampling.mesh_arrays(surf.data)[0][:, :2]).max(0)
            vals["radius"] = round(max(size * 1.2, min(8.0, (float(half.min()) - size / 2) * .8)), 2)
            vals["dist"], vals["count"] = vals["radius"], 8
        if kind == "CIRCLE":
            vals.update(a0=0, a1=360)
        if kind == "WRAP":
            vals.update(a0=-60, a1=60, gap=.2)

        def setup(ob, g):
            g.item, g.curve = a, curve
            if surf is not None and (kind in ("WRAP", "SURFACE") or flat):
                g.surface = surf
            if kind == "WRAP" or flat:
                ob.parent = surf
                ob.matrix_parent_inverse.identity()
        try:
            with SceneGuard(context, keep_selection=False):
                ob = om.create(context, "distribution", vals, "Распределение", setup=setup)
                select_only(context, [ob])
                a.hide_set(True)
                a.hide_render = True
        except ERR as e:
            return self.fail(e)
        say(self, {"INFO"}, f"Размещено объектов: {len(om.children_by_role(ob, 'INSTANCE'))}. Радиус, дуга и количество - в «Конструкторе»")
        return {"FINISHED"}


class JMS_OT_gem_track(Op, bpy.types.Operator):
    bl_idname = "jms.gem_track"
    bl_label = "Дорожка камней по изделию"
    bl_description = "Выделите кольцо, браслет или свою сетку: камни из полей выше лягут на поверхность, под ними сразу появятся закрепка и места"
    fix: EnumProperty(name="Закрепка", items=[(i, n, n) for i, n in FIX] + [("NONE", "Только камни", "Без закрепки и мест")], default="PAVE")

    @classmethod
    def poll(cls, context):
        a = context.object
        return context.mode == "OBJECT" and a is not None and a.type == "MESH" and a.select_get() and not sampling.is_gem(a)

    def execute(self, context):
        s, base = context.scene.jms, context.object
        if base.jms.owner is not None and not om.is_product(base):
            base = base.jms.owner
        w, l = s.gem_w, s.gem_w if s.cut in cuts.SAME else s.gem_l
        g = om.group_of(base) if om.is_product(base) and base.jms.generator == "bangle" else None
        if g is not None and not g.stones and self.fix in {i for i, _n in STONE_FIX}:
            old = om.read_values(base, True)
            try:
                with SceneGuard(context):
                    with preview.suspended():
                        om.write_values(base, {"stones": True, "cut": s.cut, "stone_w": w, "stone_l": l, "fix": self.fix})
                    gm.fit(base)
                    om.rebuild(base, raise_errors=True)
                    n = gm.place_gems(context, base, s.stone)
            except ERR as e:
                with preview.suspended():
                    om.write_values(base, old)
                om.rebuild(base)
                return self.fail(e)
            say(self, {"INFO"}, f"Камней на браслете: {n}. Дуга, ряды и виток - в «Конструкторе», группа «Камни»")
            return {"FINISHED"}
        try:
            with SceneGuard(context, keep_selection=False):
                lay, _hold = gm.gem_track(context, base, s.cut, s.stone, w, l, s.gem_h, self.fix)
                select_only(context, [lay])
        except ERR as e:
            return self.fail(e)
        say(self, {"INFO"}, f"Камней на «{base.name}»: {len(om.children_by_role(lay, 'INSTANCE'))}. Дуга, ряды и витки - в «Конструкторе»")
        return {"FINISHED"}


class JMS_OT_distribution_release(Op, bpy.types.Operator):
    bl_idname = "jms.distribution_release"
    bl_label = "Отсоединить копии"
    bl_description = "Сделать копии самостоятельными объектами и удалить управление раскладкой"

    @classmethod
    def poll(cls, context):
        return om.is_product(context.object) and context.object.jms.generator == "distribution"

    def execute(self, context):
        ob = context.object
        context.view_layer.update()
        kids = om.children_by_role(ob, "INSTANCE")
        with preview.suspended():
            for o in bpy.data.objects:
                refs = om.group_of(o).gems if om.is_product(o) and o.jms.generator == "setting_gems" else ()
                if any(r.obj == ob for r in refs):
                    new = [x for r in refs for x in (kids if r.obj == ob else [r.obj]) if x is not None]
                    refs.clear()
                    for x in new:
                        refs.add().obj = x
        for k in kids:
            m = k.matrix_world.copy()
            k.parent = None
            k.matrix_world = m
            k.jms.owner, k.jms.role = None, ""
        om.remove_product(ob)
        select_only(context, kids)
        say(self, {"INFO"}, f"Самостоятельных объектов: {len(kids)}")
        return {"FINISHED"}


class JMS_OT_check_gems(Op, bpy.types.Operator):
    bl_idname = "jms.check_gems"
    bl_label = "Проверить камни"
    bl_description = "Пересечения, зазоры, толщина металла вокруг мест и касание металла. Без выделения проверяются все камни сцены"

    def execute(self, context):
        s = context.scene.jms
        preview.flush()
        context.view_layer.update()
        gems = gm.selected_gems(context) or [o for o in context.scene.objects if sampling.is_gem(o)]
        if not gems:
            return self.fail("В сцене нет камней")
        try:
            metal = checks.gather([o for o in context.scene.objects if om.is_metal(o) and o.visible_get()])
            rep = checks.check_gems(context, gems, metal, s.gem_gap, s.gem_wall).show(context)
        except ERR as e:
            return self.fail(e)
        say(self, {"ERROR"} if rep.errors else {"WARNING"} if rep.warnings else {"INFO"}, rep.summary())
        return {"FINISHED"}


CLASSES = (JMS_OT_gem_add, JMS_OT_gem_resize, JMS_OT_gem_replace, JMS_OT_gem_modernize, JMS_OT_gem_select, JMS_OT_gem_map, JMS_OT_gem_table, JMS_OT_gem_snap,
           JMS_OT_place_gems, JMS_OT_fasten, JMS_OT_fit_setting, JMS_OT_link_gems, JMS_OT_gem_track, JMS_OT_distribute, JMS_OT_distribution_release, JMS_OT_check_gems)
