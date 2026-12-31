import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty

from .core import i18n


def get():
    a = bpy.context.preferences.addons.get(__package__)
    return a.preferences if a is not None else None


def _on_language(self, context):
    from . import registration
    if not bpy.app.timers.is_registered(registration.relocalize):
        bpy.app.timers.register(registration.relocalize, first_interval=.05)


class JMS_AP_preferences(bpy.types.AddonPreferences):
    bl_idname = __package__
    language: EnumProperty(name="Язык / Language", items=i18n.LANGUAGES, default="AUTO", update=_on_language)
    delay: IntProperty(name="Задержка предпросмотра, мс", default=220, min=20, max=3000,
                       description="Пауза после последнего изменения параметра. Лёгкие изделия перестраиваются сразу")
    show_hints: BoolProperty(name="Показывать подсказки в панелях", default=True)

    def draw(self, context):
        c = self.layout.column()
        c.prop(self, "language")
        c.prop(self, "delay")
        c.prop(self, "show_hints")
        c.operator("jms.selftest")


def register():
    i18n.use("ru")
    i18n.localize(JMS_AP_preferences)
    bpy.utils.register_class(JMS_AP_preferences)
    p = get()
    i18n.use(getattr(p, "language", "AUTO") if p is not None else "AUTO")
    if i18n.lang != "ru":
        bpy.utils.unregister_class(JMS_AP_preferences)
        i18n.localize(JMS_AP_preferences)
        bpy.utils.register_class(JMS_AP_preferences)


def unregister():
    bpy.utils.unregister_class(JMS_AP_preferences)
