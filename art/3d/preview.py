# Vorschau-Renders für die 3D-Assets (Rad, Avatar) — eigene Kamera + Licht in der
# Collection SQ_Preview, die NICHT mit exportiert wird. Nötig, weil der Viewport-Screenshot
# des Blender-MCP veraltet ist, solange Blender im Hintergrund nicht neu zeichnet.
#
# In Blender laden:
#   p = r"C:\Users\enils\Desktop\Fahrrad RPG\art\3d\preview.py"
#   exec(compile(open(p, encoding="utf-8").read(), p, "exec"), g := {"__name__": "preview"})
#   g["render"]("q3", r"C:\...\bild.png", target=(0.1, 0, 0.55), dist=3.0)

import math

import bpy
from mathutils import Vector

# Kamerarichtungen als (Gier, Neigung) in Grad: 0° Gier = Blick von der Antriebsseite (-Y).
VIEWS = {
    "q3": (25, 12),      # vorn-rechts, leicht von oben
    "side": (0, 4),      # Antriebsseite
    "left": (180, 4),
    "front": (90, 8),
    "rear3": (140, 15),
    "map": (35, 55),     # ungefähr die schräge Karten-Kamera
    "top": (0, 80),
}


def _lin(h):
    h = h.lstrip("#")
    f = lambda c: c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return tuple(f(int(h[i:i + 2], 16) / 255) for i in (0, 2, 4))


def _obj(coll, name, data):
    ob = bpy.data.objects.get(name)
    if ob is None:
        ob = bpy.data.objects.new(name, data())
        coll.objects.link(ob)
    return ob


def _aim(ob, loc, target):
    ob.location = loc
    ob.rotation_mode = "QUATERNION"
    ob.rotation_quaternion = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y")


def setup(target=(0.1, 0.0, 0.55)):
    scn = bpy.context.scene
    coll = bpy.data.collections.get("SQ_Preview")
    if coll is None:
        coll = bpy.data.collections.new("SQ_Preview")
        scn.collection.children.link(coll)
    cam = _obj(coll, "SQ_PreviewCam", lambda: bpy.data.cameras.new("SQ_PreviewCam"))
    t = Vector(target)
    for name, energy, size, color, offset in (
        ("SQ_Key", 120, 1.5, "fff2e6", (1.2, -1.6, 2.2)),
        ("SQ_Rim", 80, 1.0, "34d9ff", (-1.8, 1.2, 1.4)),     # --color-accent-2
        ("SQ_Fill", 40, 2.0, "b16bff", (-0.5, -2.5, 0.4)),   # --color-accent
    ):
        light = _obj(coll, name, lambda: bpy.data.lights.new(name, "AREA"))
        light.data.energy, light.data.size, light.data.color = energy, size, _lin(color)
        _aim(light, t + Vector(offset), t)
    scn.camera = cam
    world = scn.world or bpy.data.worlds.new("World")
    scn.world = world
    bg = next((n for n in world.node_tree.nodes if n.type == "BACKGROUND"), None)
    if bg is not None:
        bg.inputs[0].default_value = (*_lin("0c0c12"), 1.0)
    # Cycles auf der CPU: EEVEE stürzte im NVIDIA-OpenGL-Treiber ab (nvoglv64.dll, Access
    # Violation), sobald Haar-Texturen mit Alphakanal gezeichnet wurden — Cycles/CPU umgeht
    # den Grafiktreiber komplett.
    scn.render.engine = "CYCLES"
    scn.cycles.device = "CPU"
    # Rauschfilter AUS (spart Speicher), dafür mehr Samples — bei den kleinen Vorschaubildern
    # kaum langsamer. Stürzt Blender beim Rendern ab oder meldet „Out of memory“, zuerst das
    # Windows-Commit-Limit prüfen (02.10.2026: Speicherleck im Dienst AppXSvc, 9,6 GB, ließ
    # Cycles in Embree/TBB/Image-Laden scheitern — die Szene selbst war unschuldig).
    scn.cycles.use_denoising = False
    transforms = [i.identifier for i in scn.view_settings.bl_rna.properties["view_transform"].enum_items]
    if "Standard" in transforms:
        scn.view_settings.view_transform = "Standard"  # nah an three.js, Neon brennt nicht weiß aus
    return cam


def render(view, path, res=(1000, 620), target=(0.1, 0.0, 0.55), dist=3.0, lens=50, samples=16):
    cam = setup(target)
    cam.data.lens = lens
    yaw, pitch = (math.radians(a) for a in (VIEWS[view] if isinstance(view, str) else view))
    d = Vector((math.sin(yaw) * math.cos(pitch), -math.cos(yaw) * math.cos(pitch), math.sin(pitch)))
    _aim(cam, Vector(target) + d * dist, target)
    scn = bpy.context.scene
    scn.cycles.samples = max(samples, 48)   # ohne Rauschfilter etwas mehr Samples
    scn.render.resolution_x, scn.render.resolution_y = res
    scn.render.resolution_percentage = 100
    scn.render.filepath = path
    bpy.ops.render.render(write_still=True)
    return path


def grid(paths, out, cols=2):
    """Mehrere gleich große Renders zu einem Kontaktbogen zusammensetzen."""
    import numpy as np

    tiles = []
    for p in paths:
        im = bpy.data.images.load(p, check_existing=False)
        w, h = im.size
        tiles.append(np.array(im.pixels[:], dtype=np.float32).reshape(h, w, 4))
        bpy.data.images.remove(im)
    rows = [np.concatenate(tiles[i:i + cols], axis=1) for i in range(0, len(tiles), cols)]
    sheet = np.concatenate(rows[::-1], axis=0)  # Blender-Pixel beginnen unten links
    h, w = sheet.shape[:2]
    img = bpy.data.images.new("sq_grid", w, h, alpha=True)
    img.pixels[:] = sheet.ravel()
    img.filepath_raw, img.file_format = out, "PNG"
    img.save()
    bpy.data.images.remove(img)
    return out
