import bpy

TARGET = (5, 3)
_icons = None


def icon(name):
    global _icons
    if _icons is None:
        try:
            _icons = set(bpy.types.UILayout.bl_rna.functions["label"].parameters["icon"].enum_items.keys())
        except (KeyError, AttributeError):
            _icons = set()
    return name if name in _icons else "NONE"


def has_prop(struct, name):
    try:
        return name in struct.bl_rna.properties
    except AttributeError:
        return False


def enum_ids(struct, name):
    try:
        return [i.identifier for i in struct.bl_rna.properties[name].enum_items]
    except (KeyError, AttributeError):
        return []


def set_if(struct, name, value):
    if not has_prop(struct, name) or struct.bl_rna.properties[name].is_readonly:
        return False
    pr = struct.bl_rna.properties[name]
    if pr.type == "ENUM" and not pr.is_enum_flag:
        ids = [i.identifier for i in pr.enum_items]
        if ids and value not in ids:
            return False
    setattr(struct, name, value)
    return True


def solver(mod, prefer=("EXACT", "MANIFOLD", "FLOAT", "FAST")):
    ids = enum_ids(mod, "solver")
    for s in prefer:
        if s in ids:
            mod.solver = s
            break
    set_if(mod, "use_self", True)
    return mod


def operator_rna(idname):
    mod, _, fn = idname.partition(".")
    if not fn:
        return None
    try:
        return getattr(getattr(bpy.ops, mod), fn).get_rna_type()
    except (AttributeError, KeyError, RuntimeError):
        return None


def addon_version():
    import os
    import tomllib
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "blender_manifest.toml")
    try:
        with open(p, "rb") as f:
            return str(tomllib.load(f)["version"])
    except (OSError, KeyError, ValueError):
        return "?"


def version_text():
    return ".".join(map(str, bpy.app.version))
