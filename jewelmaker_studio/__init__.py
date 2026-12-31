bl_info = {
    "name": "Jewelmaker Studio",
    "author": "Jewelmaker Studio",
    "version": (1, 0, 1),
    "blender": (5, 0, 0),
    "location": "3D Viewport > Sidebar > Jewelmaker",
    "description": "Parametric jewelry, stones and settings, render studio, CNC and casting prep. Interface: English, Russian",
    "category": "Object",
}


def register():
    from . import registration
    registration.register()


def unregister():
    from . import registration
    registration.unregister()
