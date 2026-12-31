import bpy

from . import generators_index
from . import preferences, properties
from .core import i18n, preview
from .gems import overlay
from .ops import details, gems, manufacture, production, products, visual
from .production import materials
from .ui import panels

CLASSES = (*products.CLASSES, *gems.CLASSES, *details.CLASSES, *production.CLASSES, *visual.CLASSES, *manufacture.CLASSES, *panels.CLASSES)


def register():
    done = []
    try:
        preferences.register()
        done.append(preferences.unregister)
        properties.register()
        done.append(properties.unregister)
        for c in CLASSES:
            i18n.localize(c)
            bpy.utils.register_class(c)
            done.append(lambda c=c: bpy.utils.unregister_class(c))
        preview.register()
        done.append(preview.unregister)
    except Exception:
        for f in reversed(done):
            try:
                f()
            except (RuntimeError, ValueError, AttributeError) as e:
                print(f"Jewelmaker: откат регистрации: {e}")
        raise


def unregister():
    overlay.disable()
    preview.unregister()
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
    properties.unregister()
    preferences.unregister()
    materials.reset_cache()


def relocalize():
    unregister()
    register()
    preview.relink()
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            a.tag_redraw()
