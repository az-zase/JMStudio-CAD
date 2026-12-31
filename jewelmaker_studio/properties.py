import bpy
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty, FloatProperty, FloatVectorProperty, IntProperty,
                       PointerProperty, StringProperty)

from .core import i18n
from .core import params as pr
from .core import preview
from .core import shading, unite
from .gems import cuts, stones
from .production import cam, cnc_dirs, studio

PREFIX = "g_"


def _on_param(self, context):
    preview.param_changed(self.id_data)


def _on_place(self, context):
    preview.place_changed(self.id_data)


def _on_cut(self, context):
    self.gem_l = cuts.default_length(self.cut, self.gem_w)


def _on_cam_mode(self, context):
    for k, v in cam.PRESETS[self.cam_mode].items():
        setattr(self, k, v)


def _is_curve(self, ob):
    return ob.type == "CURVE"


def _is_solid(self, ob):
    return ob.type in {"MESH", "CURVE", "FONT", "SURFACE", "META"} and ob != self.id_data


class JMS_PG_object_ref(bpy.types.PropertyGroup):
    obj: PointerProperty(type=bpy.types.Object, name="Объект")


def make_property(p):
    kw = {"name": p.label, "description": p.desc or p.label}
    if p.kind == "FLOAT":
        kw.update(default=float(p.default), min=float(p.lo), max=float(p.hi), precision=3 if p.unit == "mm" else 2, step=10, update=_on_param)
        if p.unit == "mm":
            kw["unit"] = "LENGTH"
        elif p.unit == "pct":
            kw["subtype"] = "PERCENTAGE"
            kw["precision"] = 0
            kw["step"] = 100
        elif p.unit == "deg":
            kw["name"] = p.label + ", °"
            kw["precision"] = 1
            kw["step"] = 100
        return FloatProperty(**kw)
    if p.kind == "INT":
        return IntProperty(default=int(p.default), min=int(p.lo), max=int(p.hi), update=_on_param, **kw)
    if p.kind == "BOOL":
        return BoolProperty(default=bool(p.default), update=_on_param, **kw)
    if p.kind == "ENUM":
        return EnumProperty(items=[(i, n, d or n) for i, n, d in p.items], default=p.default, update=_on_param, **kw)
    if p.kind == "STR":
        return StringProperty(default=p.default or "", update=_on_param, **kw)
    if p.kind == "IMAGE":
        return StringProperty(default="", subtype="FILE_PATH", update=_on_param, **kw)
    if p.kind == "CURVE":
        return PointerProperty(type=bpy.types.Object, poll=_is_curve, update=_on_param, **kw)
    if p.kind == "OBJECT":
        return PointerProperty(type=bpy.types.Object, poll=_is_solid, update=_on_param, **kw)
    if p.kind == "COLLECTION":
        return PointerProperty(type=bpy.types.Collection, update=_on_param, **kw)
    if p.kind == "FONT":
        return PointerProperty(type=bpy.types.VectorFont, update=_on_param, **kw)
    if p.kind == "GEMS":
        return CollectionProperty(type=JMS_PG_object_ref, **kw)
    raise ValueError(p.kind)


def make_groups():
    out = {}
    for gid, gen in pr.REGISTRY.items():
        out[gid] = type(f"JMS_PG_gen_{gid}", (bpy.types.PropertyGroup,),
                        {"__annotations__": {p.key: make_property(p) for p in gen.params}, "__module__": __name__})
    return out


GROUPS = make_groups()

_object_props = {
    "generator": StringProperty(name="Генератор"),
    "uid": StringProperty(name="Идентификатор"),
    "schema": IntProperty(name="Версия схемы", default=pr.SCHEMA_VERSION),
    "live": BoolProperty(name="Живой предпросмотр", default=True, description="Перестраивать изделие при изменении параметров", update=_on_param),
    "fuse": BoolProperty(name="Сплавить детали в Final", default=True,
                         description="Соединить пересекающиеся детали в одну ровную поверхность. Выключите для подвижных деталей"),
    "metal": StringProperty(name="Металл", default="AU585Y"),
    "quality": StringProperty(name="Качество"),
    "built_key": StringProperty(name="Построено для параметров"),
    "info": StringProperty(name="Расчётные данные"),
    "warnings": StringProperty(name="Предупреждения"),
    "error": StringProperty(name="Ошибка"),
    "snapshot": StringProperty(name="Зафиксированные параметры"),
    "role": StringProperty(name="Роль"),
    "owner": PointerProperty(type=bpy.types.Object, name="Владелец"),
    "cutter": PointerProperty(type=bpy.types.Object, name="Кастеры"),
    "gems": CollectionProperty(type=JMS_PG_object_ref, name="Камни"),
    "source_mesh": PointerProperty(type=bpy.types.Mesh, name="Сетка до сборки"),
    "part_of": PointerProperty(type=bpy.types.Object, name="Вошла в готовую модель"),
    "surface_info": StringProperty(name="Сведения о готовой сетке"),
    "on_base": PointerProperty(type=bpy.types.Object, name="Стоит на изделии"),
    "on_angle": FloatProperty(name="По окружности, °", default=0, min=-720, max=720, precision=1, step=100, update=_on_place, description="0 - верх изделия, 180 - низ"),
    "on_side": FloatProperty(name="Поперёк", default=0, min=-100, max=100, unit="LENGTH", precision=3, step=10, update=_on_place),
    "on_lift": FloatProperty(name="Над поверхностью", default=0, min=-100, max=100, unit="LENGTH", precision=3, step=10, update=_on_place),
    "on_spin": FloatProperty(name="Поворот на месте, °", default=0, min=-360, max=360, precision=1, step=100, update=_on_place),
    "on_tilt": FloatProperty(name="Наклон, °", default=0, min=-180, max=180, precision=1, step=100, update=_on_place),
    "edits": StringProperty(name="Ручные правки"),
    "parts": BoolProperty(name="Детали по отдельности", default=False),
    "show_seats": BoolProperty(name="Показать выемки", default=False, update=_on_param,
                               description="Показать каждое посадочное место отдельным каркасом: его можно выделить и удалить"),
}
for _gid, _cls in GROUPS.items():
    _object_props[PREFIX + _gid] = PointerProperty(type=_cls)

JMS_PG_object = type("JMS_PG_object", (bpy.types.PropertyGroup,), {"__annotations__": _object_props, "__module__": __name__})


class JMS_PG_report_line(bpy.types.PropertyGroup):
    level: StringProperty()
    text: StringProperty()


class JMS_PG_scene(bpy.types.PropertyGroup):
    live: BoolProperty(name="Живой предпросмотр", default=True, description="Общий выключатель перестроения при изменении параметров")
    cut_preview: BoolProperty(name="Вырезать места в Preview", default=True, description="Показывать булев вырез посадочных мест при просмотре. Отключите, если сцена тормозит")
    cut_limit: IntProperty(name="Предел кастеров в Preview", default=60, min=0, max=5000, description="Если посадочных мест больше, вырез показывается только в Final")
    show_cutters: BoolProperty(name="Показывать кастеры", default=False, update=lambda s, c: preview.show_cutters(c))
    report_title: StringProperty()
    report: CollectionProperty(type=JMS_PG_report_line)
    cut: EnumProperty(name="Огранка", items=[(k, v[0], v[0]) for k, v in cuts.CUTS.items()], default="ROUND", update=_on_cut)
    stone: EnumProperty(name="Камень", items=[(k, v[0], f"Плотность {v[1]:.2f} г/см³, преломление {v[2]:.3f}") for k, v in stones.STONES.items()], default="DIAMOND")
    gem_w: FloatProperty(name="Ширина", default=1.5, min=.3, max=60, unit="LENGTH", precision=3, step=10)
    gem_l: FloatProperty(name="Длина", default=1.5, min=.3, max=60, unit="LENGTH", precision=3, step=10)
    gem_h: FloatProperty(name="Высота, % от пропорции", default=100, min=30, max=250, subtype="PERCENTAGE", precision=0)
    gem_gap: FloatProperty(name="Минимальный зазор", default=.1, min=0, max=5, unit="LENGTH", precision=3, step=1)
    gem_wall: FloatProperty(name="Металл вокруг места", default=.35, min=.05, max=5, unit="LENGTH", precision=3, step=1)
    t_min: FloatProperty(name="Минимальная толщина", default=.8, min=.05, max=20, unit="LENGTH", precision=2, step=10)
    t_max: FloatProperty(name="Массивный участок от", default=4.0, min=.5, max=60, unit="LENGTH", precision=2, step=10)
    t_samples: IntProperty(name="Точек замера", default=4000, min=200, max=60000)
    shrink: FloatProperty(name="Усадка, %", default=1.5, min=0, max=10, precision=2, description="Суммарная линейная усадка: модель увеличивается, чтобы отливка получилась нужного размера")
    tolerance: FloatProperty(name="Допуск", default=.05, min=0, max=2, unit="LENGTH", precision=3, step=1)
    tool_d: FloatProperty(name="Диаметр фрезы", default=.5, min=.05, max=10, unit="LENGTH", precision=2, step=10)
    tool_ball: BoolProperty(name="Сферическая фреза", default=True)
    tool_reach: FloatProperty(name="Вылет инструмента", default=15, min=.5, max=200, unit="LENGTH", precision=1)
    cnc_mode: EnumProperty(name="Ориентация", items=cnc_dirs.MODES, default="TWO")
    cnc_steps: IntProperty(name="Позиций поворота", default=8, min=2, max=72)
    blank: FloatVectorProperty(name="Заготовка", size=3, default=(30, 30, 30), min=1, max=500, unit="LENGTH", precision=1)
    exp_scope: EnumProperty(name="Что", items=(("SELECTED", "Выбранные объекты", "Только выделенные"), ("PRODUCT", "Изделие целиком", "Выделенное вместе с кастами и текстом"),
                                              ("COLLECTION", "Группа (коллекция)", "Все объекты активной коллекции"), ("ALL", "Вся сцена", "Все видимые детали")), default="PRODUCT")
    exp_format: EnumProperty(name="Формат", items=(("STL", "STL", "Двоичный STL"), ("3MF", "3MF", "3MF с единицами измерения"), ("OBJ", "OBJ", "Wavefront OBJ"),
                                                  ("FBX", "FBX", "Через экспортёр Blender"), ("BLEND", "BLEND", "Копия проекта")), default="STL")
    exp_split: BoolProperty(name="Каждый объект в свой файл", default=False)
    exp_modifiers: BoolProperty(name="Применять модификаторы", default=True)
    exp_fuse: BoolProperty(name="Сплавить в одну оболочку", default=False, description="Булево сложение всех деталей перед записью")
    exp_gems: BoolProperty(name="Включать камни", default=False)
    exp_shrink: BoolProperty(name="Компенсировать усадку", default=False, description="Масштабировать модель по заданному коэффициенту усадки")
    exp_units: EnumProperty(name="Единицы", items=(("BU", "1 единица = 1 мм", "Стандарт Jewelmaker"), ("SCENE", "По настройкам сцены", "Пересчёт через Unit Scale")), default="BU")
    exp_place: EnumProperty(name="Положение", items=(("KEEP", "Как в сцене", "Мировые координаты"), ("CENTER", "Центр в нуле", "Центр габаритов в начале координат"),
                                                    ("FLOOR", "На плоскости Z=0", "Низ модели на нуле")), default="KEEP")
    exp_check: BoolProperty(name="Проверить перед экспортом", default=True)
    exp_passport: BoolProperty(name="Технический паспорт рядом", default=True, description="Записать HTML и JSON с размерами, массой, камнями и всеми параметрами, добавить строку в журнал моделей")
    fin_level: EnumProperty(name="Сетка", items=[(k, v[0], f"Ячейка {v[1]:.2f} мм, до {v[2] // 1000} тысяч точек") for k, v in unite.LEVELS.items()], default="NORMAL")
    fin_fillet: FloatProperty(name="Плавный переход", default=.12, min=0, max=.6, unit="LENGTH", precision=2, step=1,
                              description="Ширина скругления там, где крапан, корнер или каст выходит из тела изделия. 0 - острый стык")
    shade: EnumProperty(name="Поверхность", items=(("SMOOTH", "Гладко", "Гладкая поверхность с правильными бликами у вырезов и стыков"), ("FLAT", "Гранями", "Без сглаживания: видна настоящая сетка")),
                        default="SMOOTH", update=shading.on_change)
    shade_angle: FloatProperty(name="Острое ребро от, °", default=40, min=5, max=120, precision=0, step=100, update=shading.on_change,
                               description="Рёбра с большим углом остаются чёткими. Меньше - резче грани, больше - мягче переходы")
    cam_mode: EnumProperty(name="Что режем", items=(("WAX", "Воск под литьё", "Модель больше на усадку и припуск"), ("METAL", "Металл напрямую", "Размер в размер, без усадки")), default="WAX", update=_on_cam_mode)
    cam_shrink_on: BoolProperty(name="Учесть усадку", default=True)
    cam_stock: FloatProperty(name="Припуск на сторону", default=.1, min=0, max=1, unit="LENGTH", precision=3, step=1, description="Запас на опиловку и полировку")
    cam_seats: EnumProperty(name="Места под камни", items=(("MARK", "Метки центров", "Неглубокие конусы под сверло закрепщика"), ("KEEP", "Вырезать полностью", "Как в модели"), ("NONE", "Не вырезать", "Гладкая поверхность")), default="MARK")
    cam_axis: EnumProperty(name="Ось кольца", items=(("Y", "Вдоль Y", "ArtCAM распознаёт такое кольцо сам"), ("X", "Вдоль X", "Обычное положение 4-й оси станка"), ("Z", "Вдоль Z", "Кольцо лежит")), default="Y")
    cam_remesh: BoolProperty(name="Перестроить сетку", default=False, description="Единая ровная сетка без пересечений. Мелкие детали и острые кромки слегка сгладятся")
    cam_voxel: FloatProperty(name="Шаг сетки", default=.05, min=.01, max=1, unit="LENGTH", precision=3, step=1)
    cam_limit: IntProperty(name="Не больше треугольников", default=800000, min=0, max=20000000, description="0 - без ограничения")
    cam_maps: BoolProperty(name="Карты высот TIFF", default=True, description="Развёртка кольца или вид сверху и снизу, 16 бит. Импортируются в ArtCAM как рельеф")
    cam_res: FloatProperty(name="Шаг карты", default=.02, min=.005, max=.5, unit="LENGTH", precision=3, step=1)
    cam_relief: BoolProperty(name="Рельеф плитой STL", default=False, description="Та же карта высот в виде STL")
    st_style: EnumProperty(name="Стиль", items=[(k, v[0], v[0]) for k, v in studio.STYLES.items()], default="GREY")
    st_angle: EnumProperty(name="Ракурс", items=[(k, v[0], v[0]) for k, v in studio.ANGLES.items()], default="THREE")
    st_turn: FloatProperty(name="Поворот камеры, °", default=0, min=-180, max=180, precision=0, step=100)
    st_margin: FloatProperty(name="Поля кадра", default=1.12, min=.5, max=4, precision=2, step=1)
    st_frame: EnumProperty(name="Кадр", items=(("SQUARE", "Квадрат", "1:1"), ("TALL", "Вертикальный", "4:5"), ("WIDE", "Широкий", "16:9")), default="SQUARE")
    st_quality: EnumProperty(name="Качество", items=[(k, v[0], f"Проб {v[1]}, сторона {v[2]} пикселей") for k, v in studio.QUALITY.items()], default="GOOD")
    st_engine: EnumProperty(name="Движок", items=(("CYCLES", "Cycles", "Честное преломление и игра камня"), ("EEVEE", "EEVEE", "Быстро, камни упрощённо")), default="CYCLES")
    st_finish: EnumProperty(name="Отделка металла", items=[(k, v[0], v[0]) for k, v in studio.FINISH.items()], default="POLISH")
    st_light: FloatProperty(name="Яркость света", default=100, min=5, max=500, subtype="PERCENTAGE", precision=0)
    st_floor: BoolProperty(name="Фон с полом", default=True, description="Циклорама с отражением. Без неё изделие висит на ровном фоне")
    st_alpha: BoolProperty(name="Прозрачный фон", default=False, description="PNG без фона. Пол при этом лучше выключить")
    st_spin: BoolProperty(name="Облёт 360°", default=False, description="Анимация на 120 кадров: камера обходит изделие")


CLASSES = [JMS_PG_object_ref, *GROUPS.values(), JMS_PG_object, JMS_PG_report_line, JMS_PG_scene]


def register():
    for c in CLASSES:
        i18n.localize(c)
        bpy.utils.register_class(c)
    bpy.types.Object.jms = PointerProperty(type=JMS_PG_object)
    bpy.types.Scene.jms = PointerProperty(type=JMS_PG_scene)


def unregister():
    del bpy.types.Scene.jms
    del bpy.types.Object.jms
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
