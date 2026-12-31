import textwrap

from ..core.compat import icon
from ..core.i18n import tr


class Base:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Jewelmaker"


class Closed(Base):
    bl_options = {"DEFAULT_CLOSED"}


def wrap(layout, context, text, ico="NONE", alert=False):
    w = max(18, int((context.region.width if context.region else 260) / (7.2 * context.preferences.system.ui_scale)) - 5)
    col = layout.column(align=True)
    col.alert = alert
    col.scale_y = .85
    first = True
    for part in tr(str(text)).split("\n"):
        for line in textwrap.wrap(part, w) or [""]:
            col.label(text=line, icon=icon(ico) if first else "BLANK1" if ico != "NONE" and icon("BLANK1") != "NONE" else "NONE")
            first = False
    return col


def section(layout, idname, title, closed=False):
    if hasattr(layout, "panel"):
        head, body = layout.panel(idname, default_closed=closed)
        head.label(text=title)
        return body
    b = layout.box()
    b.label(text=title)
    return b


def hint(layout, context, text):
    from ..preferences import get
    p = get()
    if p is None or p.show_hints:
        wrap(layout, context, text, "INFO")
