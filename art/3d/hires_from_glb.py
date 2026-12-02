# Headless-Fassung von clothes_hires.py: arbeitet direkt auf den exportierten GLBs, braucht
# also weder die Arbeitsdatei noch MPFB. Gedacht für die Cloud (Blender als Python-Modul):
#
#   uv venv --python 3.11 bl && uv pip install --python bl/bin/python "bpy==4.5.*"
#   bl/bin/python -I art/3d/hires_from_glb.py M top_jersey [ziel.glb]
#
# (-I ist nötig: ohne Isolationsmodus bricht bpy beim Import mit einem glog-Fehler ab.)
# Ohne Ziel wird frontend/public/models/avatar/<g>/<item>.glb überschrieben.

import importlib.util
import json
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
MODELS = os.path.join(HERE, "..", "..", "frontend", "public", "models")


def _load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main(g, item, out=None, override="{}"):
    clothes = _load("avatar_clothes")
    hires = _load("clothes_hires")
    export = _load("export_glb")
    src = os.path.join(MODELS, "avatar", g, item + ".glb")
    out = out or src

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=os.path.join(MODELS, "avatar", g, "base.glb"))
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=src)
    garment = bpy.data.objects[f"SQ_C_{item}_{g}"]
    if garment.get("sq_hires"):
        raise SystemExit(f"{src} ist schon die feine Fassung — ein zweiter Lauf würde nochmals "
                         "unterteilen. Erst die grobe Fassung neu exportieren (export_glb.py).")
    body = bpy.data.objects[f"SQ_Body_{g}"]
    rig = bpy.data.objects[f"SQ_Rig_{g}"]
    stats = hires.make_hires(garment, body, rig, item, clothes, **json.loads(override))
    for ob in set(bpy.data.objects) - before - {garment}:
        bpy.data.objects.remove(ob)  # zweites Skelett aus dem Teil-GLB

    vl = bpy.context.view_layer
    for ob in bpy.data.objects:
        ob.select_set(ob in (garment, rig))
    vl.objects.active = garment
    stats["bytes"] = export._gltf(os.path.abspath(out), False)
    return stats


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    print(json.dumps(main(*args)))
