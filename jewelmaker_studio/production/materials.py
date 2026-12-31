import json
import os

import bpy

from ..core.i18n import tr

DEFAULT = {
    "AU375": ("Золото 375 красное", 11.2, (.80, .42, .27), 0.0), "AU585Y": ("Золото 585 жёлтое", 13.3, (.92, .66, .30), 0.0),
    "AU585R": ("Золото 585 красное", 13.2, (.88, .52, .36), 0.0), "AU585W": ("Золото 585 белое", 13.7, (.80, .79, .74), 0.0),
    "AU750Y": ("Золото 750 жёлтое", 15.5, (.95, .70, .28), 0.0), "AU750W": ("Золото 750 белое", 15.8, (.83, .82, .77), 0.0),
    "AU916": ("Золото 916", 17.7, (.97, .72, .24), 0.0), "AU999": ("Золото 999", 19.3, (1.0, .74, .20), 0.0),
    "AG925": ("Серебро 925", 10.36, (.89, .89, .87), 0.0), "AG999": ("Серебро 999", 10.5, (.93, .93, .92), 0.0),
    "PT950": ("Платина 950", 20.7, (.78, .79, .80), 0.0), "PD950": ("Палладий 950", 11.8, (.74, .75, .77), 0.0),
    "WAX": ("Модельный воск", .95, (.16, .42, .72), 0.0),
}
_cache = None


def _path():
    from ..core.project import user_dir
    return os.path.join(user_dir(), "materials.json")


def library():
    global _cache
    if _cache is None:
        _cache = {k: {"name": n, "density": d, "color": list(c), "price": p} for k, (n, d, c, p) in DEFAULT.items()}
        try:
            with open(_path(), encoding="utf-8") as f:
                for k, v in json.load(f).items():
                    d = float(v["density"])
                    if d > 0:
                        _cache[k] = {"name": str(v["name"]), "density": d, "color": [float(x) for x in v.get("color", (.8, .8, .8))][:3],
                                     "price": max(0.0, float(v.get("price", 0)))}
        except FileNotFoundError:
            pass
        except (ValueError, KeyError, TypeError, OSError) as e:
            print(f"Jewelmaker: библиотека материалов не прочитана ({e}), использованы стандартные значения")
    return _cache


def save():
    p = _path()
    with open(p + ".tmp", "w", encoding="utf-8") as f:
        json.dump(library(), f, ensure_ascii=False, indent=2)
    os.replace(p + ".tmp", p)


def put(key, name, density, price, color=(.8, .8, .8)):
    if density <= 0:
        raise ValueError("Плотность должна быть больше нуля")
    library()[key] = {"name": name, "density": density, "price": price, "color": list(color)}
    save()


def remove(key):
    if key in DEFAULT:
        n, d, c, p = DEFAULT[key]
        library()[key] = {"name": n, "density": d, "color": list(c), "price": p}
    else:
        library().pop(key, None)
    save()


def reset_cache():
    global _cache
    _cache = None


def get(key):
    lib = library()
    return lib.get(key) or lib["AU585Y"]


def principled(m):
    nt = m.node_tree
    n = next((x for x in nt.nodes if x.type == "BSDF_PRINCIPLED"), None)
    if n is None:
        nt.nodes.clear()
        n, out = nt.nodes.new("ShaderNodeBsdfPrincipled"), nt.nodes.new("ShaderNodeOutputMaterial")
        out.location = (300, 0)
        nt.links.new(n.outputs[0], out.inputs[0])
    return n


def blender_material(name, color, metallic=1.0, rough=.22):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.diffuse_color, m.metallic, m.roughness = (*color, 1.0), metallic, rough
    if m.node_tree is None and bpy.app.version < (5, 0):
        m.use_nodes = True
    if m.node_tree is not None:
        n = principled(m)
        for k, v in (("Base Color", (*color, 1.0)), ("Metallic", metallic), ("Roughness", rough)):
            if k in n.inputs:
                n.inputs[k].default_value = v
    return m


def assign(ob):
    if ob.type != "MESH":
        return
    a = get(ob.jms.metal)
    m = blender_material("JMS " + tr(a["name"]), a["color"])
    for me in (ob.data, ob.jms.source_mesh):
        if me is None:
            continue
        if len(me.materials):
            me.materials[0] = m
        else:
            me.materials.append(m)
