import json
import os
import re

import bpy

from . import object_manager as om
from . import params as pr
from . import preview

ROOT = __package__.rpartition(".")[0]


def user_dir(*parts):
    try:
        base = bpy.utils.extension_path_user(ROOT, path="", create=True)
    except (ValueError, AttributeError):
        base = bpy.utils.user_resource("CONFIG", path="jewelmaker_studio", create=True)
    d = os.path.join(base, *parts)
    os.makedirs(d, exist_ok=True)
    return d


def safe_name(name):
    n = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
    if not n:
        raise ValueError("Введите название пресета")
    return n[:80]


def user_presets(gen_id):
    d = user_dir("presets", gen_id)
    return sorted(f[:-5] for f in os.listdir(d) if f.endswith(".json"))


def save_preset(ob, name):
    p = os.path.join(user_dir("presets", ob.jms.generator), safe_name(name) + ".json")
    write_json(p, [describe(ob)])
    return p


def load_preset(gen_id, name):
    return read_json(os.path.join(user_dir("presets", gen_id), safe_name(name) + ".json"))["items"][0]["params"]


def delete_preset(gen_id, name):
    p = os.path.join(user_dir("presets", gen_id), safe_name(name) + ".json")
    if os.path.isfile(p):
        os.remove(p)


def describe(ob):
    m = [[round(x, 9) for x in r] for r in ob.matrix_world]
    return {"generator": ob.jms.generator, "name": ob.name, "params": om.read_values(ob, True), "metal": ob.jms.metal, "fuse": ob.jms.fuse, "matrix": m}


def write_json(path, items):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(pr.dumps(items))
    os.replace(tmp, path)


def read_json(path):
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    if isinstance(doc, dict) and "parameters" in doc and "format" not in doc:
        doc = doc["parameters"]
    return pr.migrate(doc)


def apply_values(ob, values, final=False):
    old = om.read_values(ob, True)
    try:
        with preview.suspended():
            om.write_values(ob, values)
        om.rebuild(ob, final, raise_errors=True)
    except Exception:
        with preview.suspended():
            om.write_values(ob, old)
            ob.jms.error = ""
        raise
