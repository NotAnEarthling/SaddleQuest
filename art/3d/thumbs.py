# Vorschaubilder (Kacheln) für den mobilen Charakter-Editor → frontend/public/models/thumbs/
# In der Arbeitsdatei NACH allen avatar_*-Skripten ausführen (je Kategorie, weil ein Lauf
# über alles länger dauert als ein MCP-Aufruf):
#   p = r"C:\Users\enils\Desktop\Fahrrad RPG\art\3d\thumbs.py"
#   exec(compile(open(p, encoding="utf-8").read(), p, "exec"), g := {"__name__": "lib"})
#   g["render_category"]("hair")      # hair | beard | item | body
#
# Freigestellt (transparenter Hintergrund), WebP, quadratisch. Die Kamera passt sich der
# Hülle des Motivs an; Köpfe (Frisur, Bart, Helm, Brille) werden mit Kopf gezeigt, Kleidung
# und Schuhe allein, der Körperbau als ganze Figur. Dateien:
#   thumbs/hair/HSxx_<g>.webp   thumbs/beard/FHxx.webp   thumbs/item/<katalog-id>.webp
#   thumbs/body/<preset>_<g>.webp

import json
import math
import os

import bpy
from mathutils import Vector

ROOT = r"C:\Users\enils\Desktop\Fahrrad RPG"
HERE = os.path.join(ROOT, "art", "3d")
OUT = os.path.join(ROOT, "frontend", "public", "models", "thumbs")
SIZE = 192
HALF_FOV = math.radians(19.8)          # 50-mm-Objektiv auf 36-mm-Sensor
FIGURES = ("M", "F")
HEAD_BASE = ("SQ_Body_{g}", "SQ_Eyes_{g}", "SQ_Brows_{g}")
# Neon/Champion sind Trikot-Designs ohne eigenes Mesh → Trikot in deren Farben rendern
# (Haupt/Zweit/Besatz/Akzent wie avatar_clothes.DESIGNS)
JERSEY_VARIANTS = {"top_neon": ("121419", "2a3040", "0b0c0e", "34d9ff"),
                   "top_champion": ("f4f4f6", "d4a72c", "1a1c22", "f0c23b")}


def _lib(name):
    g = {"__name__": "lib"}
    p = os.path.join(HERE, name)
    exec(compile(open(p, encoding="utf-8").read(), p, "exec"), g)
    return g


def _lin(h):
    f = lambda c: c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return tuple(f(int(h[i:i + 2], 16) / 255) for i in (0, 2, 4))


def _bounds(objs):
    dg = bpy.context.evaluated_depsgraph_get()
    lo, hi = Vector((1e9,) * 3), Vector((-1e9,) * 3)
    for ob in objs:
        oe = ob.evaluated_get(dg)
        me = oe.to_mesh()
        mw = ob.matrix_world
        for v in me.vertices:
            p = mw @ v.co
            lo = Vector(map(min, lo, p))
            hi = Vector(map(max, hi, p))
        oe.to_mesh_clear()
    return (lo + hi) / 2, (hi - lo).length / 2


class Shot:
    """Sichtbarkeit + Render-Einstellungen für eine Serie; stellt danach alles zurück."""

    def __enter__(self):
        scn = bpy.context.scene
        s = scn.render.image_settings
        self.saved = (scn.render.film_transparent, s.file_format, s.color_mode, s.quality,
                      {o.name: o.hide_render for o in scn.objects})
        scn.render.film_transparent = True
        s.file_format, s.color_mode, s.quality = "WEBP", "RGBA", 82
        self.preview = _lib("preview.py")
        return self

    def __exit__(self, *exc):
        scn = bpy.context.scene
        s = scn.render.image_settings
        ft, fmt, cm, q, hide = self.saved
        scn.render.film_transparent = ft
        s.file_format, s.color_mode, s.quality = fmt, cm, q
        for o in scn.objects:
            if o.name in hide:
                o.hide_render = hide[o.name]

    def take(self, visible, frame_on, path, view=(25, 6), pad=1.12, samples=24, lift=0.0):
        """frame_on: Objektnamen (Hülle) ODER fester Ausschnitt (center, radius).
        lift: Bildmitte um lift × Radius nach oben (Motiv rutscht nach unten)."""
        names = set(visible)
        for o in bpy.context.scene.objects:
            if o.type in {"MESH", "CURVE"}:
                o.hide_render = o.name not in names
        if isinstance(frame_on, tuple):
            center, radius = frame_on
        else:
            center, radius = _bounds([bpy.data.objects[n] for n in frame_on])
        center = center + Vector((0.0, 0.0, lift * radius))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.preview["render"](view, path, res=(SIZE, SIZE), target=tuple(center),
                               dist=radius * pad / math.sin(HALF_FOV), lens=50, samples=samples)
        return path


def _base(g):
    return [n.format(g=g) for n in HEAD_BASE]


def _head(g, radius):
    """Fester Kopfausschnitt (Mitte am Kopfknochen) — nach der Hülle des Teils gerahmt,
    zoomte die Kamera bei langen Haaren bis auf die Arme heraus und bei kleinen Bärten zu nah
    heran; so sind alle Kacheln einer Kategorie gleich groß."""
    rig = bpy.data.objects[f"SQ_Rig_{g}"]
    bpy.context.view_layer.update()
    hb = rig.pose.bones["head"]
    center = rig.matrix_world @ ((hb.head + hb.tail) / 2)
    return center + Vector((0.0, 0.0, 0.01)), radius


def render_hair(shot):
    out = []
    for g in FIGURES:
        styles = sorted(o.name.split("_")[2] for o in bpy.data.objects
                        if o.name.startswith("SQ_H_HS") and o.name.endswith(f"_{g}"))
        for hs in styles:
            hair = f"SQ_H_{hs}_{g}"
            out.append(shot.take(_base(g) + [hair], _head(g, 0.155), os.path.join(OUT, "hair", f"{hs}_{g}.webp"),
                                 view=(28, 8), pad=1.0, lift=-0.08))
    return out


def render_beard(shot):
    out = []
    beards = sorted(o.name.split("_")[2] for o in bpy.data.objects
                    if o.name.startswith("SQ_B_FH") and o.name.endswith("_M"))
    for fh in beards:
        beard = f"SQ_B_{fh}_M"
        out.append(shot.take(_base("M") + ["SQ_H_HS01_M", beard], _head("M", 0.14),
                             os.path.join(OUT, "beard", f"{fh}.webp"), view=(22, 2), pad=1.0, lift=-0.35))
    return out


def _set_jersey_colors(colors):
    mat = bpy.data.materials["SQ_Design_top_jersey_M"]
    nodes = {n.name: n for n in mat.node_tree.nodes if n.type == "RGB"}
    old = {k: tuple(n.outputs[0].default_value) for k, n in nodes.items()}
    for key, hexcode in zip(("SQ_Main", "SQ_Second", "SQ_Trim", "SQ_Accent"), colors):
        nodes[key].outputs[0].default_value = (*_lin(hexcode), 1.0)
    return old


def render_item(shot):
    out = []
    items = sorted(o.name[5:-2] for o in bpy.data.objects
                   if o.name.startswith(("SQ_C_", "SQ_G_")) and o.name.endswith("_M"))
    for item in items:
        ob = f"SQ_{'C' if item.startswith(('top', 'bottom')) else 'G'}_{item}_M"
        path = os.path.join(OUT, "item", f"{item}.webp")
        if item.startswith(("helmet", "glasses")):
            out.append(shot.take(_base("M") + ["SQ_H_HS03_M", ob],
                                 _head("M", 0.17 if item.startswith("helmet") else 0.14), path,
                                 view=(28, 8), pad=1.0, lift=-0.05 if item.startswith("helmet") else -0.28))
        elif item.startswith("shoes"):
            # allein wirken Schuhe wie schwebende Kapseln → mit Unterschenkeln, von der Seite
            out.append(shot.take(["SQ_Body_M", "SQ_C_bottom_bibs_M", ob], [ob], path, view=(70, 10),
                                 pad=1.2, lift=0.55))
        else:
            out.append(shot.take([ob], [ob], path, view=(18, 4), pad=1.08))
    jersey = "SQ_C_top_jersey_M"
    mat = bpy.data.materials["SQ_Design_top_jersey_M"]
    for item, colors in JERSEY_VARIANTS.items():
        old = _set_jersey_colors(colors)
        try:
            out.append(shot.take([jersey], [jersey], os.path.join(OUT, "item", f"{item}.webp"),
                                 view=(18, 4), pad=1.08))
        finally:
            for n in mat.node_tree.nodes:
                if n.name in old:
                    n.outputs[0].default_value = old[n.name]
    return out


def render_body(shot):
    body_lib = _lib("avatar_body.py")
    out = []
    for g in FIGURES:
        dressed = _base(g) + [f"SQ_H_HS08_{g}", f"SQ_C_top_jersey_{g}", f"SQ_C_bottom_bibs_{g}",
                              f"SQ_G_shoes_cycling_{g}"]
        obs = [bpy.data.objects[n] for n in dressed]
        for preset, (m, w) in body_lib["PRESETS"].items():
            infl = body_lib["body_influences"](m, w)
            for ob in obs:
                if ob.data.shape_keys:
                    for kb in ob.data.shape_keys.key_blocks[1:]:
                        kb.value = infl.get(kb.name, 0.0)
            try:
                out.append(shot.take(dressed, [f"SQ_Body_{g}"], os.path.join(OUT, "body", f"{preset}_{g}.webp"),
                                     view=(15, 4), pad=1.02, samples=20))
            finally:
                for ob in obs:
                    if ob.data.shape_keys:
                        for kb in ob.data.shape_keys.key_blocks[1:]:
                            kb.value = 0.0
    return out


def render_category(name):
    with Shot() as shot:
        files = {"hair": render_hair, "beard": render_beard, "item": render_item, "body": render_body}[name](shot)
    return {"count": len(files), "kb": round(sum(os.path.getsize(f) for f in files) / 1024)}


if __name__ == "__main__":
    print(json.dumps({c: render_category(c) for c in ("hair", "beard", "item", "body")}))
