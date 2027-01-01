import json

import bpy

from ..core import object_manager as om
from ..core import params as pr
from ..core import parts, project, sampling, shading, unite
from ..core.compat import addon_version, has_prop, icon, version_text
from ..gems import cuts, library, overlay
from ..gems import manager as gm
from ..ops import details
from ..production import materials, studio
from ..tools import modifiers as md
from .common import Base, Closed, hint, section, wrap

CAT_ICON = {"RING": "MESH_TORUS", "EARRING": "MOD_MIRROR", "PENDANT": "KEYTYPE_KEYFRAME_VEC", "CHAIN": "LINKED", "FINDING": "MODIFIER", "SETTING": "MESH_CIRCLE",
            "ART": "SCULPTMODE_HLT", "ORNAMENT": "FORCE_VORTEX", "DISTRIBUTION": "PARTICLES"}


def _new_menu(gid):
    def draw(self, context):
        g = pr.REGISTRY[gid]
        for i, (n, _) in enumerate(g.presets):
            o = self.layout.operator("jms.create", text=n)
            o.generator, o.preset = gid, i
        user = project.user_presets(gid)
        if user:
            self.layout.separator()
            for n in user:
                o = self.layout.operator("jms.create", text=n, icon=icon("USER"))
                o.generator, o.user_preset = gid, n
    return type(f"JMS_MT_new_{gid}", (bpy.types.Menu,), {"bl_idname": f"JMS_MT_new_{gid}", "bl_label": "Пресеты", "draw": draw, "__module__": __name__})


NEW_MENUS = {gid: _new_menu(gid) for gid, g in pr.REGISTRY.items() if g.id not in ("setting_gems", "distribution")}


START = ("bangle", "bracelet_tennis")


class JMS_MT_start_ring(bpy.types.Menu):
    bl_idname = "JMS_MT_start_ring"
    bl_label = "Какое изделие"

    def draw(self, context):
        for gid, g in pr.REGISTRY.items():
            if g.category == "RING" and gid in NEW_MENUS:
                self.layout.menu(f"JMS_MT_new_{gid}", text=g.label)
        self.layout.separator()
        for gid in START:
            self.layout.menu(f"JMS_MT_new_{gid}", text=pr.REGISTRY[gid].label)


class JMS_MT_presets(bpy.types.Menu):
    bl_idname = "JMS_MT_presets"
    bl_label = "Пресеты"

    def draw(self, context):
        L = self.layout
        if not om.is_product(context.object):
            return
        g = om.generator_of(context.object)
        for i, (n, _) in enumerate(g.presets):
            L.operator("jms.preset_apply", text=n).preset = i
        user = project.user_presets(g.id)
        if user:
            L.separator()
            for n in user:
                L.operator("jms.preset_apply", text=n, icon=icon("USER")).user_preset = n
            L.separator()
            for n in user:
                o = L.operator("jms.preset_delete", text=f"Удалить «{n}»", icon=icon("TRASH"))
                o.generator, o.user_preset = g.id, n
        L.separator()
        L.operator("jms.preset_save", icon=icon("ADD"))


def create_buttons(layout, *cats):
    for cat in cats:
        col = layout.column(align=True)
        for gid, g in pr.REGISTRY.items():
            if g.category == cat and gid in NEW_MENUS:
                r = col.row(align=True)
                r.operator("jms.create", text=g.label, icon=icon("ADD")).generator = gid
                r.menu(f"JMS_MT_new_{gid}", text="", icon=icon("PRESET"))


class JMS_PT_main(Base, bpy.types.Panel):
    bl_idname = "JMS_PT_main"
    bl_label = "Jewel Maker Studio CAD"
    bl_order = 0

    def draw(self, context):
        L, s = self.layout, context.scene.jms
        u = context.scene.unit_settings
        if u.system != "METRIC" or abs(u.scale_length - .001) > 1e-9:
            b = L.box()
            wrap(b, context, "Сцена не в миллиметрах. Аддон считает 1 единицу за 1 мм.", "ERROR")
            b.operator("jms.setup_scene", icon=icon("SCENE_DATA"))
        r = L.row(align=True)
        r.prop(s, "live", toggle=True, icon=icon("RESTRICT_VIEW_OFF"))
        r.prop(s, "cut_preview", text="Вырезы", toggle=True)
        r = L.row(align=True)
        r.enabled = om.is_product(context.object)
        r.operator("jms.rebuild", text="Preview").final = False
        r.operator("jms.rebuild", text="Final", icon=icon("CHECKMARK")).final = True
        final_settings(L, s)
        c = L.column(align=True)
        r = c.row(align=True)
        r.prop(s, "shade", expand=True)
        r.operator("jms.view", text="Сетка", icon=icon("SHADING_WIRE")).kind = "WIRE"
        r = c.row(align=True)
        for k, n, ic in (("SOLID", "Обычный", "SHADING_SOLID"), ("MATERIAL", "Материалы", "SHADING_TEXTURE"), ("RENDERED", "Рендер", "SHADING_RENDERED")):
            r.operator("jms.view", text=n, icon=icon(ic)).kind = k
        if s.report_title:
            b = L.box()
            r = b.row(align=True)
            r.label(text=s.report_title)
            r.operator("jms.show_report", text="", icon=icon("TEXT"))
            for x in list(s.report)[:9]:
                wrap(b, context, x.text, {"OK": "CHECKMARK", "WARN": "ERROR", "ERROR": "CANCEL"}.get(x.level, "DOT"), x.level == "ERROR")


def final_settings(layout, s):
    r = layout.row(align=True)
    r.prop(s, "fin_level", text="")
    r.prop(s, "fin_fillet", text="Переход")


def united_box(layout, context, ob):
    i = unite.info(ob)
    b = layout.box()
    wrap(b, context, f"Готовая модель: единая сетка, {i.get('points', 0) // 1000} тыс. точек, ячейка {i.get('step', 0):.2f} мм", "CHECKMARK")
    wrap(b, context, "Измените любой параметр или нажмите Preview: детали снова станут отдельными.")
    b.operator("jms.rebuild", text="Вернуться к построению", icon=icon("LOOP_BACK")).final = False


LAYOUT_KEYS = ("layout", "surface", "radius", "r_in", "center", "dist", "mode", "count", "gap", "mid", "a0", "a1", "rows", "cols", "stagger", "side", "turns", "follow", "wind", "strands", "spin")


def layout_box(layout, context, ob, full=False):
    b, grp = layout.box(), om.group_of(ob)
    wrap(b, context, f"Раскладка «{ob.name}», копий: {len(om.children_by_role(ob, 'INSTANCE'))}", "PARTICLES")
    c = b.column(align=True)
    for k in LAYOUT_KEYS:
        p = om.generator_of(ob).param(k)
        if not p.visible(lambda x: getattr(grp, x)):
            continue
        if p.kind == "OBJECT":
            c.label(text=p.label + ":")
            c.prop(grp, k, text="")
        else:
            c.prop(grp, k)
    if ob.jms.error:
        wrap(b, context, ob.jms.error, "ERROR", True)
    if not full:
        b.operator("jms.select_product", text="Все параметры раскладки", icon=icon("RESTRICT_SELECT_OFF")).name = ob.name


def delete_box(layout, context):
    sel = context.selected_objects
    gems, bits = [o for o in sel if sampling.is_gem(o)], [o for o in sel if o.jms.role in parts.ROLES]
    if not gems and not bits:
        return
    b = layout.box()
    c = b.column(align=True)
    if bits:
        wrap(c, context, f"Выделено деталей: {len(bits)}" + (f", камней: {len(gems)}" if gems else ""))
        c.operator("jms.parts_delete", text="Удалить выделенное", icon=icon("TRASH")).what = "ALL" if not gems else "GEM"
        c.operator("jms.parts_like", icon=icon("RESTRICT_SELECT_OFF"))
    else:
        wrap(c, context, f"Удалить у выделенных камней ({len(gems)}):")
        for i, n, _d in details.WHAT:
            c.operator("jms.parts_delete", text=n, icon=icon("TRASH") if i == "ALL" else "NONE").what = i


def parts_box(layout, context, ob):
    b = layout.box()
    on = ob.jms.parts
    b.operator("jms.parts", text="Готово, собрать детали вместе" if on else "Править детали по отдельности", icon=icon("CHECKMARK" if on else "MOD_EXPLODE"), depress=on)
    if on:
        wrap(b, context, "Щёлкните ножку, каст или деталь замка, для многих - рамкой (B). Удалить: кнопка или X. Сдвинуть: G.")
        b.prop(ob.jms, "show_seats", toggle=True, icon=icon("MESH_CYLINDER"))
    if ob.jms.edits:
        b.operator_menu_enum("jms.parts_restore", "what", text="Вернуть убранное", icon=icon("LOOP_BACK"))


def place_box(layout, context, ob):
    j = ob.jms
    b = layout.box()
    wrap(b, context, f"Стоит на «{j.on_base.name}»", "SNAP_ON")
    c = b.column(align=True)
    for k in ("on_angle", "on_side", "on_lift", "on_spin", "on_tilt"):
        c.prop(j, k)
    if not om.is_product(ob) and j.error:
        wrap(b, context, j.error, "ERROR", True)
    b.operator("jms.detach", icon=icon("UNLINKED"))


def guide_target(context):
    ob = context.object
    rings = [o for o in context.view_layer.objects if om.is_product(o) and (om.generator_of(o).category == "RING" or o.jms.generator in START)]
    if ob in rings and ob.select_get():
        return ob, True
    return (rings[-1], False) if rings else (None, False)


class JMS_PT_guide(Base, bpy.types.Panel):
    bl_idname = "JMS_PT_guide"
    bl_label = "С чего начать"
    bl_order = 0

    def draw(self, context):
        L, s = self.layout, context.scene.jms
        u = context.scene.unit_settings
        ready = u.system == "METRIC" and abs(u.scale_length - .001) < 1e-9
        ob, active = guide_target(context)
        gems = ob is not None and (any(r.obj is not None for r in ob.jms.gems) or any(gm.is_layout(o) for o in ob.children))
        final = ob is not None and ob.jms.quality == "FINAL"
        from ..preferences import get
        p = get()
        if p is not None:
            L.prop(p, "language", text="", icon=icon("WORLD"))
        wrap(L, context, "От пустой сцены до картинки и файла для станка. Нажимайте кнопки по порядку.")
        L.operator("jms.clean_scene", icon=icon("TRASH"))

        def step(n, text, done):
            b = L.box()
            wrap(b, context, f"{n}. {text}", "CHECKMARK" if done else "DOT")
            return b
        step(1, "Перевести сцену в миллиметры", ready).operator("jms.setup_scene", text="Настроить")
        b = step(2, "Выбрать кольцо или браслет. Свои пресеты тоже здесь", ob is not None)
        b.menu("JMS_MT_start_ring", text="Выбрать изделие", icon=icon("ADD"))
        if ob is not None and not active:
            b.operator("jms.select_product", text=f"Выделить «{ob.name}»").name = ob.name
        on = ob is not None and active
        own = ob is None or (om.group_of(ob).stones if ob.jms.generator == "bangle" else ob.jms.generator not in gm.PLAIN_RINGS)
        b = step(3, "Расставить камни по местам" if own else "Добавить дорожку камней, если она нужна. Без камней переходите к шагу 4", gems)
        b.enabled = on
        if own:
            b.operator("jms.place_gems", text="Расставить камни")
        else:
            c = b.column(align=True)
            c.prop(s, "cut", text="")
            c.prop(s, "gem_w", text="Размер камня" if s.cut in cuts.SAME else "Ширина камня")
            if s.cut not in cuts.SAME:
                c.prop(s, "gem_l", text="Длина камня")
            b.operator_menu_enum("jms.gem_track", "fix", text="Добавить камни с закрепкой", icon=icon("ADD"))
        b = step(4, "Подобрать размеры. Изделие меняется сразу", False)
        b.enabled = on
        if on:
            g, c = om.group_of(ob), b.column(align=True)
            for k in ("size", "width_top", "thick_top", "inner_w", "inner_h", "length", "section", "width", "thick", "twists", "stones", "stone_d", "stone_w", "stone_l", "by", "number", "arc",
                      "rows", "strands", "joint", "clasp", "clasp_at", "hinge_at"):
                p = om.generator_of(ob).param(k)
                if p is not None and p.visible(lambda x: getattr(g, x)):
                    c.prop(g, k)
            wrap(b, context, "Остальные параметры - ниже, в «Конструкторе».")
        b = step(5, "Собрать готовую модель: тело, крапаны и места под камни станут одной ровной сеткой", final)
        b.enabled = on
        if unite.is_united(ob):
            b.operator("jms.rebuild", text="Вернуться к построению", icon=icon("LOOP_BACK")).final = False
        else:
            final_settings(b, s)
            b.operator("jms.rebuild", text="Собрать Final", icon=icon("CHECKMARK")).final = True
        b = step(6, "Проверить модель и узнать массу", False)
        b.enabled = on
        r = b.row(align=True)
        r.operator("jms.check", text="Проверить").kind = "GEOMETRY"
        r.operator("jms.check", text="Масса").kind = "WEIGHT"
        b = step(7, "Посмотреть в красивом свете", studio.exists())
        b.enabled = on
        b.operator("jms.studio_build", icon=icon("RESTRICT_RENDER_OFF"))
        b = step(8, "Сохранить для печати или для станка", False)
        b.enabled = on
        r = b.row(align=True)
        r.operator("jms.export", text=s.exp_format, icon=icon("EXPORT"))
        r.operator("jms.cam_export", text="Для ArtCAM", icon=icon("EXPORT"))


class JMS_PT_params(Base, bpy.types.Panel):
    bl_idname = "JMS_PT_params"
    bl_label = "Конструктор"
    bl_order = 1

    def draw(self, context):
        L, ob = self.layout, context.object
        lay = gm.layout_of(ob)
        if lay is not None and lay != ob:
            delete_box(L, context)
            layout_box(L, context, lay)
            if lay.jms.edits:
                L.operator_menu_enum("jms.parts_restore", "what", text="Вернуть убранное", icon=icon("LOOP_BACK"))
            return
        if ob is not None and hasattr(ob, "jms") and ob.jms.owner is not None and not om.is_product(ob):
            what = "Камень" if sampling.is_gem(ob) else "Деталь" if ob.jms.role in parts.ROLES else "Служебная деталь"
            wrap(L, context, f"{what} изделия «{ob.jms.owner.name}». Параметры - у самого изделия.", "INFO")
            delete_box(L, context)
            if ob.jms.owner.type == "MESH" and om.is_product(ob.jms.owner):
                parts_box(L, context, ob.jms.owner)
            L.operator("jms.select_product", text=f"Выделить «{ob.jms.owner.name}»", icon=icon("RESTRICT_SELECT_OFF")).name = ob.jms.owner.name
            return
        if not om.is_product(ob):
            if ob is not None and sampling.is_gem(ob):
                delete_box(L, context)
                if ob.jms.on_base is not None:
                    place_box(L, context, ob)
                return
            wrap(L, context, "Создайте изделие в разделах ниже или выделите готовое: здесь появятся его параметры.", "INFO")
            return
        g, j, grp = om.generator_of(ob), ob.jms, om.group_of(ob)
        r = L.row(align=True)
        r.prop(ob, "name", text="", icon=icon(CAT_ICON.get(g.category, "MESH_DATA")))
        r.menu("JMS_MT_presets", text="", icon=icon("PRESET"))
        r.operator("jms.delete", text="", icon=icon("TRASH"))
        L.label(text=g.label + (" · Final" if j.quality == "FINAL" else " · Preview"))
        if unite.is_united(ob):
            united_box(L, context, ob)
        if g.status:
            wrap(L, context, g.status, "INFO")
        if j.error:
            wrap(L.box(), context, j.error, "ERROR", True)
        elif j.built_key and j.built_key != om.params_key(ob):
            wrap(L, context, "Сетка ещё не соответствует параметрам: нажмите Preview или Final.", "TIME")
        if j.on_base is not None:
            place_box(L, context, ob)
        if ob.type == "MESH":
            parts_box(L, context, ob)
        elif j.edits:
            L.operator_menu_enum("jms.parts_restore", "what", text="Вернуть убранное", icon=icon("LOOP_BACK"))
        delete_box(L, context)
        get = lambda k: getattr(grp, k)
        groups = {}
        for p in g.params:
            if p.visible(get):
                groups.setdefault(p.group, []).append(p)
        for i, (name, ps) in enumerate(groups.items()):
            body = section(L, f"JMS_{g.id}_{i}", name, i > 1 and name not in ("Камни", "Сочленения"))
            if body is None:
                continue
            col = body.column(align=True)
            for p in ps:
                if p.kind == "GEMS":
                    col.label(text=f"Связано камней: {len(om.linked_gems([x.obj for x in grp.gems if x.obj is not None]))}")
                    col.operator("jms.link_gems", icon=icon("LINKED"))
                elif p.kind in ("CURVE", "OBJECT", "COLLECTION", "FONT", "IMAGE", "STR"):
                    col.label(text=p.label + ":")
                    col.prop(grp, p.key, text="")
                else:
                    col.prop(grp, p.key)
        if j.info:
            body = section(L, "JMS_info", "Расчётные данные")
            if body is not None:
                try:
                    info = json.loads(j.info)
                except ValueError:
                    info = {}
                for k, v in info.items():
                    wrap(body, context, f"{k}: {v}")
        if j.warnings:
            for w in j.warnings.split("\n"):
                wrap(L, context, w, "ERROR")
        if g.param("prong_d") is not None:
            L.operator("jms.fit_setting", icon=icon("DRIVER_DISTANCE"))
        c = L.column(align=True)
        c.prop(j, "live", text="Перестраивать при изменениях")
        c.prop(j, "fuse")
        r = L.row(align=True)
        r.operator("jms.commit", icon=icon("PINNED"))
        r.operator("jms.revert", icon=icon("LOOP_BACK"))
        c = L.column(align=True)
        c.operator("jms.copy_params", icon=icon("COPYDOWN"))
        c.operator("jms.bake", icon=icon("MESH_DATA"))


class JMS_PT_rings(Closed, bpy.types.Panel):
    bl_idname = "JMS_PT_rings"
    bl_label = "Кольца"
    bl_order = 2

    def draw(self, context):
        create_buttons(self.layout, "RING")


class JMS_PT_earrings(Closed, bpy.types.Panel):
    bl_idname = "JMS_PT_earrings"
    bl_label = "Серьги"
    bl_order = 3

    def draw(self, context):
        create_buttons(self.layout, "EARRING")
        self.layout.operator("jms.mirror_pair", icon=icon("MOD_MIRROR"))


class JMS_PT_pendants(Closed, bpy.types.Panel):
    bl_idname = "JMS_PT_pendants"
    bl_label = "Подвески"
    bl_order = 4

    def draw(self, context):
        create_buttons(self.layout, "PENDANT")
        o = self.layout.operator("jms.create", text="Именная подвеска", icon=icon("FONT_DATA"))
        o.generator, o.preset = "text", 0


class JMS_PT_chains(Closed, bpy.types.Panel):
    bl_idname = "JMS_PT_chains"
    bl_label = "Цепи и браслеты"
    bl_order = 5

    def draw(self, context):
        create_buttons(self.layout, "CHAIN")
        self.layout.label(text="Замки и соединения")
        create_buttons(self.layout, "FINDING")
        self.layout.operator("jms.attach", icon=icon("SNAP_ON"))
        hint(self.layout, context, "Чтобы двигать замок, петлю или подвеску по кругу: выделите изделие и с Shift деталь, нажмите «Поставить на изделие».")


class JMS_PT_gems(Closed, bpy.types.Panel):
    bl_idname = "JMS_PT_gems"
    bl_label = "Камни"
    bl_order = 6

    def draw(self, context):
        L, s = self.layout, context.scene.jms
        c = L.column(align=True)
        c.prop(s, "cut", text="")
        c.prop(s, "stone", text="")
        c = L.column(align=True)
        same = s.cut in cuts.SAME
        c.prop(s, "gem_w", text="Размер" if same else "Ширина")
        if not same:
            c.prop(s, "gem_l")
        c.prop(s, "gem_h")
        L.operator("jms.gem_add", icon=icon("ADD"))
        L.operator("jms.place_gems", icon=icon("SNAP_FACE"))
        L.operator_menu_enum("jms.gem_track", "fix", text="Дорожка камней по изделию", icon=icon("CURVE_PATH"))
        hint(L, context, "Для дорожки выделите кольцо, браслет или свою сетку. Камни лягут на поверхность, на витом браслете - по витку.")
        c = L.column(align=True)
        c.operator("jms.gem_resize")
        c.operator("jms.gem_replace")
        c.operator("jms.gem_snap", icon=icon("SNAP_NORMAL"))
        L.operator_menu_enum("jms.gem_select", "kind", text="Выделить камни")
        body = section(L, "JMS_gemcheck", "Карта и проверка камней")
        if body is not None:
            r = body.row(align=True)
            r.operator("jms.gem_map", text="Карта камней", icon=icon("HIDE_OFF"), depress=overlay.enabled())
            r.operator("jms.gem_table", text="Ведомость", icon=icon("TEXT"))
            c = body.column(align=True)
            c.prop(s, "gem_gap")
            c.prop(s, "gem_wall")
            c.operator("jms.check_gems", icon=icon("VIEWZOOM"))
        old = [o for o in context.selected_objects if sampling.is_gem(o) and not library.is_own(o)]
        if old:
            b = L.box()
            wrap(b, context, "Выделен камень старого образца или из JewelCraft. Обновите его, чтобы он перестраивался и правильно выглядел в рендере.", "INFO")
            b.operator("jms.gem_modernize", icon=icon("FILE_REFRESH"))


class JMS_PT_settings(Closed, bpy.types.Panel):
    bl_idname = "JMS_PT_settings"
    bl_label = "Закрепки"
    bl_order = 7

    def draw(self, context):
        L = self.layout
        hint(L, context, "Выделите камни, последним - кольцо, в котором вырезать места. Если камень уже привязан к кольцу, достаточно камня. Размеры подбираются под камень, потом меняйте их в «Конструкторе».")
        c = L.column(align=True)
        from ..generators.settings import FIX
        c.enabled = bool(gm.selected_gems(context))
        for i, n in FIX:
            c.operator("jms.fasten", text=n).fix = i
        create_buttons(L, "SETTING")
        L.prop(context.scene.jms, "show_cutters")


class JMS_PT_art(Closed, bpy.types.Panel):
    bl_idname = "JMS_PT_art"
    bl_label = "Художественное моделирование"
    bl_order = 8

    def draw(self, context):
        create_buttons(self.layout, "ART")
        hint(self.layout, context, "«Профиль по кривой» следует за вашей кривой Безье или NURBS и её радиусами.")


class JMS_PT_ornament(Closed, bpy.types.Panel):
    bl_idname = "JMS_PT_ornament"
    bl_label = "Орнаменты, филигрань, текст"
    bl_order = 9

    def draw(self, context):
        create_buttons(self.layout, "ORNAMENT")


class JMS_PT_distribution(Closed, bpy.types.Panel):
    bl_idname = "JMS_PT_distribution"
    bl_label = "Распределение и элементы"
    bl_order = 10

    def draw(self, context):
        from ..tools.distribution import LAYOUTS, ORDER
        L = self.layout
        hint(L, context, "Выделите изделие и с Shift один камень, затем нажмите раскладку: камни лягут на поверхность. Без изделия раскладка плоская.")
        lay = gm.layout_of(context.object)
        if lay is not None:
            layout_box(L, context, lay, lay == context.object)
        else:
            names, c = dict(LAYOUTS), L.column(align=True)
            for i in ORDER:
                c.operator("jms.distribute", text=names[i]).layout_kind = i
        L.operator("jms.distribution_release")
        L.label(text="Мои элементы")
        r = L.row(align=True)
        r.menu("JMS_MT_library", icon=icon("ASSET_MANAGER"))
        r.operator("jms.library_save", text="", icon=icon("ADD"))


class JMS_PT_geometry(Closed, bpy.types.Panel):
    bl_idname = "JMS_PT_geometry"
    bl_label = "Геометрия"
    bl_order = 11

    def draw(self, context):
        L, ob = self.layout, context.object
        gr = L.grid_flow(row_major=True, columns=2, align=True)
        for k, (n, *_r) in md.TOOLS.items():
            gr.operator("jms.modifier", text=n).tool = k
        r = L.row(align=True)
        r.operator("jms.hollow")
        r.operator("jms.repair")
        if ob is None or not hasattr(ob, "modifiers"):
            return
        for m in ob.modifiers:
            if not m.name.startswith(md.TAG) or m.name in shading.OWN:
                continue
            b = L.box()
            r = b.row(align=True)
            r.prop(m, "show_viewport", text="")
            r.label(text=m.name[len(md.TAG):])
            r.operator("jms.modifier_apply", text="", icon=icon("CHECKMARK")).name = m.name
            r.operator("jms.modifier_remove", text="", icon=icon("X")).name = m.name
            keys = next((v[3] for v in md.TOOLS.values() if md.TAG + v[0] == m.name.split(".")[0]), ("thickness",))
            c = b.column(align=True)
            for k in keys:
                if has_prop(m, k):
                    c.prop(m, k)


class JMS_PT_production(Closed, bpy.types.Panel):
    bl_idname = "JMS_PT_production"
    bl_label = "Производство"
    bl_order = 12

    def draw(self, context):
        L, s = self.layout, context.scene.jms
        L.operator("jms.check", text="Проверить геометрию", icon=icon("MESH_DATA")).kind = "GEOMETRY"
        body = section(L, "JMS_thick", "Толщина")
        if body is not None:
            c = body.column(align=True)
            for k in ("t_min", "t_max", "t_samples"):
                c.prop(s, k)
            c.operator("jms.check", text="Проверить толщину").kind = "THICKNESS"
        body = section(L, "JMS_cast", "Литьё", True)
        if body is not None:
            c = body.column(align=True)
            c.prop(s, "shrink")
            c.prop(s, "tolerance")
            c.operator("jms.check", text="Проверить под литьё").kind = "CASTING"
        body = section(L, "JMS_cnc", "CNC", True)
        if body is not None:
            c = body.column(align=True)
            c.prop(s, "cnc_mode", text="")
            if s.cnc_mode.startswith("ROT"):
                c.prop(s, "cnc_steps")
            for k in ("tool_d", "tool_reach", "tool_ball"):
                c.prop(s, k)
            c.prop(s, "blank")
            c.operator("jms.check", text="Проверить доступность").kind = "CNC"
            wrap(body, context, "Траектории не рассчитываются: это не CAM.", "INFO")
        L.operator("jms.sprue", icon=icon("ADD"))
        L.operator("jms.clear_maps", icon=icon("X"))


class JMS_PT_materials(Closed, bpy.types.Panel):
    bl_idname = "JMS_PT_materials"
    bl_label = "Материалы и масса"
    bl_order = 12

    def draw(self, context):
        L, ob = self.layout, context.object
        k = ob.jms.metal if ob is not None and hasattr(ob, "jms") else "AU585Y"
        a = materials.get(k)
        L.menu("JMS_MT_metals", text=a["name"])
        c = L.column(align=True)
        c.label(text=f"Плотность {a['density']:.2f} г/см³")
        c.label(text=f"Цена за грамм {a['price']:.2f}" if a["price"] else "Цена не задана")
        r = L.row(align=True)
        r.operator("jms.metal_edit", text="Изменить / новый").key = k
        r.operator("jms.metal_remove", text="", icon=icon("LOOP_BACK")).key = k
        L.operator("jms.check", text="Рассчитать массу", icon=icon("DRIVER_DISTANCE")).kind = "WEIGHT"


class JMS_PT_cam(Closed, bpy.types.Panel):
    bl_idname = "JMS_PT_cam"
    bl_label = "Подготовка для ЧПУ и ArtCAM"
    bl_order = 13

    def draw(self, context):
        L, s = self.layout, context.scene.jms
        hint(L, context, "Отдельная сетка для станка: изделие остаётся параметрическим. Траектории и G-код считает ArtCAM.")
        L.row(align=True).prop(s, "cam_mode", expand=True)
        c = L.column(align=True)
        c.prop(s, "cam_shrink_on")
        if s.cam_shrink_on:
            r = c.row(align=True)
            r.prop(s, "shrink")
            r.operator("jms.shrink_alloy", text="", icon=icon("FILE_REFRESH"))
        c.prop(s, "cam_stock")
        c = L.column(align=True)
        c.label(text="Места под камни")
        c.prop(s, "cam_seats", text="")
        c.label(text="Ось кольца")
        c.prop(s, "cam_axis", text="")
        body = section(L, "JMS_cammesh", "Сетка")
        if body is not None:
            c = body.column(align=True)
            c.prop(s, "cam_remesh")
            if s.cam_remesh:
                c.prop(s, "cam_voxel")
            c.prop(s, "cam_limit")
        body = section(L, "JMS_cammaps", "Карты высот")
        if body is not None:
            c = body.column(align=True)
            c.prop(s, "cam_maps")
            if s.cam_maps:
                c.prop(s, "cam_res")
                c.prop(s, "cam_relief")
        c = L.column(align=True)
        c.label(text="Фреза для проверки")
        for k in ("tool_d", "tool_reach", "tool_ball", "t_min"):
            c.prop(s, k)
        L.operator("jms.cam_prepare", icon=icon("MESH_DATA"))
        if any(o.jms.role == "CAM" for o in context.view_layer.objects):
            L.operator("jms.cam_clear", icon=icon("LOOP_BACK"))
        L.operator("jms.cam_export", icon=icon("EXPORT"))


class JMS_PT_studio(Closed, bpy.types.Panel):
    bl_idname = "JMS_PT_studio"
    bl_label = "Студия и рендер"
    bl_order = 14

    def draw(self, context):
        L, s = self.layout, context.scene.jms
        c = L.column(align=True)
        for k in ("st_style", "st_angle", "st_finish", "st_frame", "st_quality", "st_engine"):
            c.prop(s, k)
        c = L.column(align=True)
        for k in ("st_turn", "st_margin", "st_light"):
            c.prop(s, k)
        c = L.column(align=True)
        for k in ("st_floor", "st_alpha", "st_spin"):
            c.prop(s, k)
        L.operator("jms.studio_build", text="Обновить студию" if studio.exists() else "Настроить студию", icon=icon("RESTRICT_RENDER_OFF"))
        if studio.exists():
            L.operator("jms.studio_view", icon=icon("OUTLINER_OB_CAMERA"))
            r = L.row(align=True)
            r.operator_context = "INVOKE_DEFAULT"
            r.operator("render.render", text="Рендер в файл", icon=icon("RENDER_STILL"))
            if s.st_spin:
                r.operator("render.render", text="Анимация", icon=icon("RENDER_ANIMATION")).animation = True
            hint(L, context, "Картинку из окна рендера сохраните через Image > Save As.")
            L.operator("jms.studio_remove", icon=icon("X"))


class JMS_PT_export(Closed, bpy.types.Panel):
    bl_idname = "JMS_PT_export"
    bl_label = "Экспорт и паспорт"
    bl_order = 15

    def draw(self, context):
        L, s = self.layout, context.scene.jms
        c = L.column(align=True)
        c.prop(s, "exp_format", text="")
        c.prop(s, "exp_scope", text="")
        if s.exp_format != "BLEND":
            c = L.column(align=True)
            for k in ("exp_check", "exp_fuse", "exp_split", "exp_modifiers", "exp_gems", "exp_shrink", "exp_passport"):
                c.prop(s, k)
            c = L.column(align=True)
            c.prop(s, "exp_units", text="")
            c.prop(s, "exp_place", text="")
        L.operator("jms.export", icon=icon("EXPORT"))
        body = section(L, "JMS_passport", "Технический паспорт")
        if body is not None:
            c = body.column(align=True)
            c.operator("jms.passport", icon=icon("TEXT"))
            c.operator("jms.passport_text", icon=icon("FILE_REFRESH"))
            c.operator("wm.path_open", text="Папка с журналом моделей", icon=icon("FILE_FOLDER")).filepath = project.user_dir()


class JMS_PT_prefs(Closed, bpy.types.Panel):
    bl_idname = "JMS_PT_prefs"
    bl_label = "Настройки"
    bl_order = 16

    def draw(self, context):
        from ..preferences import get
        L, s, p = self.layout, context.scene.jms, get()
        if p is not None:
            L.prop(p, "language", icon=icon("WORLD"))
        L.operator("jms.setup_scene", icon=icon("SCENE_DATA"))
        c = L.column(align=True)
        c.prop(s, "cut_limit")
        c.prop(s, "shade_angle")
        if p is not None:
            c.prop(p, "delay")
            c.prop(p, "show_hints")
        c = L.column(align=True)
        c.label(text="Параметры изделий")
        c.operator("jms.params_export", icon=icon("EXPORT"))
        c.operator("jms.params_import", icon=icon("IMPORT"))
        L.operator("jms.selftest", icon=icon("CHECKMARK"))
        wrap(L, context, "Может потребоваться время, дождитесь окончания.", "TIME")
        L.label(text=f"Версия аддона {addon_version()}, Blender {version_text()}")


CLASSES = (*NEW_MENUS.values(), JMS_MT_start_ring, JMS_MT_presets, JMS_PT_main, JMS_PT_guide, JMS_PT_params, JMS_PT_rings, JMS_PT_earrings, JMS_PT_pendants, JMS_PT_chains, JMS_PT_gems,
           JMS_PT_settings, JMS_PT_art, JMS_PT_ornament, JMS_PT_distribution, JMS_PT_geometry, JMS_PT_production, JMS_PT_materials, JMS_PT_cam, JMS_PT_studio, JMS_PT_export, JMS_PT_prefs)
