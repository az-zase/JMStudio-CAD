import bpy
from bpy.props import EnumProperty
from mathutils import Matrix

from ..core.i18n import say
from ..core import object_manager as om
from ..core import parts, preview, sampling
from ..core.scene_guard import select_only
from ..gems import manager as gm
from .products import ERR, Op

WHAT = (("ALL", "Камень целиком", "Камень, его ножки или каст и выемку. Ножки, общие с соседним камнем, остаются"),
        ("GEM", "Только камень", "Ножки и выемка остаются"),
        ("HOLD", "Только ножки и каст", "Камень и выемка остаются. Ножки, общие с соседним камнем, тоже"),
        ("SEAT", "Только выемку", "Посадочное место зарастает металлом"))
BACK = (("ALL", "Вернуть всё", "Все убранные камни, ножки, касты и выемки"), ("G", "Вернуть камни", "Убранные камни и места раскладки"),
        ("H", "Вернуть ножки и касты", "Убранные ножки, касты, звенья и фурнитуру"), ("S", "Вернуть выемки", "Убранные посадочные места"),
        ("MOVE", "Поставить сдвинутое на место", "Отменить ручной сдвиг деталей"))


def owner_of(o):
    if o is None or not hasattr(o, "jms"):
        return None
    if om.is_product(o):
        return o
    return o.jms.owner if om.is_product(o.jms.owner) else None


def holds(gem):
    return [o for o in bpy.data.objects if om.is_product(o) and o.jms.generator == "setting_gems" and gem in om.read_values(o)["gems"]]


def edited(ob):
    return bool(ob is not None and om.is_product(ob) and ob.jms.edits)


class JMS_OT_parts(Op, bpy.types.Operator):
    bl_idname = "jms.parts"
    bl_label = "Править детали по отдельности"
    bl_description = "Показать каждую ножку, каст, звено и деталь замка отдельным объектом: их можно выделять рамкой, удалять и двигать. Повторное нажатие складывает всё обратно"

    @classmethod
    def poll(cls, context):
        o = owner_of(context.object)
        return context.mode == "OBJECT" and o is not None and o.type == "MESH"

    def execute(self, context):
        ob = owner_of(context.object)
        on = not ob.jms.parts
        try:
            parts.show(ob, on)
        except ERR as e:
            ob.jms.parts = False
            return self.fail(e)
        n = len(om.children_by_role(ob, "PART"))
        if on and not n:
            parts.show(ob, False)
            select_only(context, [ob])
            return self.fail("У этого изделия одна деталь: удалять по отдельности нечего")
        select_only(context, [ob])
        say(self, {"INFO"}, f"Отдельных деталей: {n}. Выделяйте щелчком или рамкой" if on else "Детали снова собраны вместе, правки сохранены")
        return {"FINISHED"}


class JMS_OT_parts_delete(Op, bpy.types.Operator):
    bl_idname = "jms.parts_delete"
    bl_label = "Удалить выделенное"
    bl_description = "Удалить выделенные ножки, касты, выемки и камни. Изделие остаётся параметрическим, убранное можно вернуть"
    what: EnumProperty(name="Что удалить у камня", items=WHAT, default="ALL")

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and any(sampling.is_gem(o) or o.jms.role in parts.ROLES for o in context.selected_objects)

    @classmethod
    def description(cls, context, props):
        return dict((i, d) for i, _n, d in WHAT)[props.what]

    def execute(self, context):
        preview.flush()
        sel, n = list(context.selected_objects), 0
        own, stones, free = {}, {}, []
        for o in sel:
            b = o.jms.owner
            if o.jms.role in parts.ROLES and om.is_product(b):
                own.setdefault(b.name, []).append(parts.key_of(o))
            elif sampling.is_gem(o):
                if o.jms.role == "GEM" and om.is_product(b):
                    seen = parts._seen(b).get("G", {}).get("ids", ())
                    i = next((k for k, r in enumerate(b.jms.gems) if r.obj == o), None)
                    if i is not None:
                        stones.setdefault(b.name, []).append(seen[i] if i < len(seen) else i)
                else:
                    free.append(o)
        keep = next((bpy.data.objects.get(k) for k in (*own, *stones)), None)
        try:
            for name, keys in own.items():
                n += parts.remove(bpy.data.objects[name], parts=keys)
            for name, ids in stones.items():
                n += parts.remove(bpy.data.objects[name], ids, self.what)
            if free:
                n += self._free(context, free)
        except ERR as e:
            return self.fail(e)
        preview.flush()
        if keep is not None and not any(parts.alive(o) for o in sel if _ok(o)):
            select_only(context, [keep])
        say(self, {"INFO"}, f"Удалено деталей: {n}. Вернуть: «Вернуть убранное» в «Конструкторе»" if n else "У выделенного нет отдельных деталей: они общие с соседними камнями")
        return {"FINISHED"} if n else {"CANCELLED"}

    def _free(self, context, gems):
        n, back = 0, []
        for h in {h.name: h for g in gems for h in holds(g)}.values():
            all_ = om.read_values(h)["gems"]
            ids = [i for i, g in enumerate(all_) if g in gems]
            if self.what in ("HOLD", "SEAT"):
                n += parts.remove(h, ids, self.what)
        if self.what in ("HOLD", "SEAT"):
            return n
        if self.what == "GEM" and any(holds(g) for g in gems):
            raise ValueError("Ножки и выемка строятся по камню и без него исчезнут. Выберите «Камень целиком» или скройте камень клавишей H")
        lays = {}
        for g in gems:
            d = gm.layout_of(g)
            if d is not None:
                lays.setdefault(d.name, []).append(("I", g.get("jms_index", 0)))
            else:
                back += [h for h in holds(g) if h not in back]
                om.remove_object(g)
                n += 1
        for name, keys in lays.items():
            d = bpy.data.objects[name]
            n += parts.remove(d, parts=keys)
            if len(om.children_by_role(d, "INSTANCE")):
                select_only(context, [d])
        for h in back:
            if om.read_values(h)["gems"]:
                om.rebuild(h, raise_errors=True)
            else:
                om.remove_product(h)
        return n


def _ok(o):
    try:
        return bool(o.name)
    except ReferenceError:
        return False


class JMS_OT_parts_restore(Op, bpy.types.Operator):
    bl_idname = "jms.parts_restore"
    bl_label = "Вернуть убранное"
    bl_description = "Вернуть детали, удалённые вручную"
    what: EnumProperty(name="Что вернуть", items=BACK, default="ALL")

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and edited(owner_of(context.object))

    def execute(self, context):
        ob = owner_of(context.object)
        try:
            n = parts.restore(ob, {"ALL": "GSHBUI", "G": "GI", "H": "HBU", "S": "S", "MOVE": ""}[self.what], self.what == "MOVE")
            if self.what == "ALL":
                n += parts.restore(ob, "", True)
        except ERR as e:
            return self.fail(e)
        preview.flush()
        say(self, {"INFO"}, f"Возвращено деталей: {n}" if n else "Возвращать нечего")
        return {"FINISHED"}


class JMS_OT_parts_like(Op, bpy.types.Operator):
    bl_idname = "jms.parts_like"
    bl_label = "Выделить такие же"
    bl_description = "Выделить все детали изделия с тем же названием: например, все ножки или обе петли"

    @classmethod
    def poll(cls, context):
        o = context.object
        return context.mode == "OBJECT" and o is not None and o.jms.role in parts.ROLES

    def execute(self, context):
        a = context.object
        name = a.name.rsplit(" ", 1)[0]
        same = [o for o in om.children_by_role(a.jms.owner, a.jms.role) if o.name.rsplit(" ", 1)[0] == name and parts.alive(o)]
        select_only(context, same, a)
        say(self, {"INFO"}, f"Выделено деталей: {len(same)}")
        return {"FINISHED"}


class JMS_OT_attach(Op, bpy.types.Operator):
    bl_idname = "jms.attach"
    bl_label = "Поставить на изделие"
    bl_description = "Выделите изделие и с Shift замок, петлю, подвеску или камень: деталь встанет на поверхность, дальше её двигают по окружности"

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and len([o for o in context.selected_objects if o.type == "MESH"]) == 2

    def execute(self, context):
        a, b = sorted((o for o in context.selected_objects if o.type == "MESH"), key=_weight)
        for o in (a, b):
            if o.jms.owner is not None and not om.is_product(o):
                return self.fail("Выделите сами изделия, а не их камни и ножки")
        try:
            om.attach(a, b)
        except ERR as e:
            return self.fail(e)
        select_only(context, [a])
        say(self, {"INFO"}, f"«{a.name}» стоит на «{b.name}». Положение - в «Конструкторе»")
        return {"FINISHED"}


def _weight(o):
    g = om.generator_of(o).category if om.is_product(o) else ""
    base = g == "RING" or om.is_product(o) and o.jms.generator in ("bangle", "bracelet_tennis", "chain")
    return (base, max(o.dimensions))


class JMS_OT_detach(Op, bpy.types.Operator):
    bl_idname = "jms.detach"
    bl_label = "Снять с изделия"
    bl_description = "Деталь остаётся на месте, но больше не привязана к изделию"

    @classmethod
    def poll(cls, context):
        return context.mode == "OBJECT" and context.object is not None and context.object.jms.on_base is not None

    def execute(self, context):
        o = context.object
        m = Matrix(sampling.world(o).tolist())
        with preview.suspended():
            o.jms.on_base = None
        o.parent = None
        o.matrix_world = m
        return {"FINISHED"}


CLASSES = (JMS_OT_parts, JMS_OT_parts_delete, JMS_OT_parts_restore, JMS_OT_parts_like, JMS_OT_attach, JMS_OT_detach)
