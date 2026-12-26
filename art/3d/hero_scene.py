# Filmisches Titelbild (Startseite, App-Store, Social): das Gravelbike aus bike_gravel.py als
# Miniatur-Diorama bei Nacht. Reines Standbild aus Cycles — die App zeigt nur das fertige Bild,
# auf dem Handy kostet das nichts. Ohne Fahrer (Kleidung/Posen ruhen, s. avatar_*.py).
#
# Alles prozedural aus Code, keine Bild-Texturen, keine fremden Modelle. Die zehn Bausteine
# (benannt wie die Fachbegriffe, damit man sie einzeln drehen kann):
#   1 Procedural Noise      Grundfarbe von Erde, Kies, Gras, Holz, Steinen variiert per Noise
#   2 Softbox Key Light     großes Area-Licht (Mond) von vorn-rechts → weiche, echte Schatten
#   3 Bump Mapping          Noise → Bump → Normal auf Boden, Steinen, Holz, Sockel
#   4 Instance Scattering   ~13 500 Grasbüschel + ~5 500 Kiesel per Geometry Nodes gestreut
#   5 Roughness Variation   Rauheit 0,16…0,50 (Lack/Metall) bzw. matt…speckig (Boden, Gummi)
#   6 Water Refraction      Pfütze auf dem Weg, IOR 1,33, Transmission 1
#   7 Practical Lights      Laterne + Lagerfeuer leuchten selbst und beleuchten die Szene
#   8 Volumetric Steam      Bodennebel und Rauchsäule als Principled Volume (Feuer: Blackbody)
#   9 Miniature DoF         geringe Schärfentiefe → wirkt wie ein Modell auf dem Tisch
#  10 Bloom + Colour Grade  Glare/Bloom im Compositor, Schatten teal, Licht bernstein
#
# Headless (PyPI-Paket bpy 5.0.1, Python 3.11), Ausgabe nach <out>/hero_<format>.png:
#   python art/3d/hero_scene.py --out /tmp/hero --formats wide,tall --samples 256
#   --preview  halbe Auflösung, wenige Samples (Komposition prüfen)
# Koordinaten wie bike_gravel.py: Meter, +X Fahrtrichtung, +Z oben, Antriebsseite = -Y.

import argparse
import math
import os
import random
import sys

import bpy  # zuerst: bmesh/mathutils gibt es erst nach bpy (PyPI-Paket)
import bmesh  # noqa: I001
from mathutils import Vector, noise

HERE = os.path.dirname(os.path.abspath(__file__))
R_PLINTH = 1.35      # Radius der Diorama-Scheibe
SOIL = 0.30          # Höhe der angeschnittenen Erdschicht
SEED = 7

# Formate: Breite, Höhe, Kamera (Position, Ziel, Brennweite)
FORMATS = {
    "wide": (2560, 1440, (1.93, -3.81, 2.55), (-0.46, -0.20, 0.66), 50),   # Startseite (16:9)
    "tall": (1290, 2796, (2.67, -3.93, 3.35), (-0.12, 0.02, 0.62), 26),   # App-Store/Story (iPhone 6,9")
    "square": (1600, 1600, (2.48, -3.54, 3.25), (-0.05, 0.05, 0.40), 50),  # Social/Store-Icon-Kachel
}
FOCUS = Vector((0.15, -0.05, 0.45))   # Schärfe auf Tretlager/Antriebsseite


# ------------------------------------------------------------------ Hilfen
def lin(h):
    h = h.lstrip("#")
    f = lambda c: c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return (*(f(int(h[i:i + 2], 16) / 255) for i in (0, 2, 4)), 1.0)


def smooth(e0, e1, v):
    t = max(0.0, min(1.0, (v - e0) / (e1 - e0)))
    return t * t * (3 - 2 * t)


def path_y(x):
    return 0.10 * math.sin(1.25 * x + 0.35)


def path_mask(x, y):
    """1 = Kiesweg, 0 = Wiese — mit ausgefranstem Rand."""
    d = abs(y - path_y(x)) + 0.06 * noise.noise(Vector((x * 3.1, y * 3.1, 0.5)))
    return smooth(0.46, 0.33, d)


def ground_z(x, y):
    p = Vector((x, y, 0.0))
    m = path_mask(x, y)
    hill = 0.05 * noise.noise(p * 0.9) + 0.015 * noise.noise(p * 4.0)
    # Weg flach (Räder stehen auf z=0), Wiese hügelig, zum Rand leicht ansteigend
    rim = 0.06 * smooth(1.2, R_PLINTH, p.length)
    return (1 - m) * (hill + rim + 0.012) + m * 0.004 * noise.noise(p * 6.0)


class Nodes:
    """Kurzschreibweise für Shader-/Geometry-Knotenbäume."""

    def __init__(self, tree):
        self.t = tree
        self.n = tree.nodes
        self.l = tree.links

    def new(self, kind, **props):
        nd = self.n.new(kind)
        for k, v in props.items():
            if k.startswith("in_"):
                key = k[3:].replace("_", " ")
                nd.inputs[key].default_value = v
            else:
                setattr(nd, k, v)
        return nd

    def link(self, a, b):
        self.l.new(a, b)


def mat_new(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    N = Nodes(nt)
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    return m, N, bsdf


def noise_tex(N, scale, detail=6.0, rough=0.55, coord=None, dim="3D"):
    tx = N.new("ShaderNodeTexNoise", noise_dimensions=dim)
    tx.inputs["Scale"].default_value = scale
    tx.inputs["Detail"].default_value = detail
    tx.inputs["Roughness"].default_value = rough
    if coord is not None:
        N.link(coord, tx.inputs["Vector"])
    return tx


def ramp(N, fac, stops):
    r = N.new("ShaderNodeValToRGB")
    els = r.color_ramp.elements
    while len(els) > 1:
        els.remove(els[-1])
    els[0].position, els[0].color = stops[0][0], lin(stops[0][1])
    for pos, col in stops[1:]:
        e = els.new(pos)
        e.color = lin(col)
    N.link(fac, r.inputs["Fac"])
    return r


def map_range(N, val, lo, hi, a=0.0, b=1.0):
    mr = N.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = a, b
    mr.inputs["To Min"].default_value, mr.inputs["To Max"].default_value = lo, hi
    N.link(val, mr.inputs["Value"])
    return mr


def bump(N, bsdf, height, strength, distance=0.01):
    """3 Bump Mapping: Höhe → Normal."""
    b = N.new("ShaderNodeBump")
    b.inputs["Strength"].default_value = strength
    b.inputs["Distance"].default_value = distance
    N.link(height, b.inputs["Height"])
    N.link(b.outputs["Normal"], bsdf.inputs["Normal"])
    return b


def obj(name, mesh, mat=None, coll=None):
    ob = bpy.data.objects.new(name, mesh)
    (coll or bpy.context.scene.collection).objects.link(ob)
    if mat is not None:
        mesh.materials.append(mat)
    return ob


def bm_to_mesh(bm, name, smooth_shade=True):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if smooth_shade:
        me.shade_smooth()
    return me


def rock_mesh(name, r, seed, squash=0.65, subdiv=3, rough=0.35):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=r)
    off = Vector((seed * 13.7, seed * 3.1, seed * 7.3))
    for v in bm.verts:
        d = v.co.normalized()
        k = 1 + rough * noise.noise(d * 1.6 + off) + 0.12 * noise.noise(d * 5.0 + off)
        v.co = d * r * k
        v.co.z *= squash
    return bm_to_mesh(bm, name)


# ------------------------------------------------------------------ Materialien
def mat_ground():
    """Wiese/Erde und Kiesweg in einem Material, getrennt über das Attribut sq_path."""
    m, N, bsdf = mat_new("HERO_Ground")
    tc = N.new("ShaderNodeTexCoord").outputs["Object"]
    path = N.new("ShaderNodeAttribute", attribute_name="sq_path").outputs["Fac"]
    n1 = noise_tex(N, 6.0, coord=tc)                          # 1 Procedural Noise
    n2 = noise_tex(N, 38.0, detail=8, rough=0.7, coord=tc)
    earth = ramp(N, n1.outputs["Fac"], [(0.30, "#1f1710"), (0.55, "#3a2c1d"), (0.75, "#4a3a28")])
    gravel = ramp(N, n2.outputs["Fac"], [(0.25, "#3b342b"), (0.5, "#544b3e"), (0.7, "#6a604f")])
    mix = N.new("ShaderNodeMix", data_type="RGBA")
    N.link(path, mix.inputs["Factor"])
    N.link(earth.outputs["Color"], mix.inputs[6])
    N.link(gravel.outputs["Color"], mix.inputs[7])
    N.link(mix.outputs[2], bsdf.inputs["Base Color"])
    # 5 Roughness Variation: feuchte Flecken glänzen, trockene Erde stumpf
    wet = noise_tex(N, 2.2, detail=3, coord=tc)
    N.link(map_range(N, wet.outputs["Fac"], 0.30, 0.95, 0.35, 0.65).outputs[0], bsdf.inputs["Roughness"])
    h = N.new("ShaderNodeMath", operation="ADD")
    N.link(n2.outputs["Fac"], h.inputs[0])
    N.link(n1.outputs["Fac"], h.inputs[1])
    bump(N, bsdf, h.outputs[0], 0.55, 0.008)                  # 3 Bump Mapping
    return m


def mat_soil():
    m, N, bsdf = mat_new("HERO_Soil")
    tc = N.new("ShaderNodeTexCoord").outputs["Object"]
    sc = N.new("ShaderNodeMapping")
    sc.inputs["Scale"].default_value = (1.0, 1.0, 5.0)        # Schichten quer
    N.link(tc, sc.inputs["Vector"])
    n = noise_tex(N, 7.0, detail=8, rough=0.65, coord=sc.outputs[0])
    col = ramp(N, n.outputs["Fac"], [(0.3, "#140e09"), (0.55, "#2b1f15"), (0.72, "#46372a")])
    N.link(col.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.9
    bump(N, bsdf, n.outputs["Fac"], 0.8, 0.02)
    return m


def mat_wood(name, dark="#2a170c", light="#5c3a20", grain=60.0, rough=(0.38, 0.62), axis="Z"):
    m, N, bsdf = mat_new(name)
    tc = N.new("ShaderNodeTexCoord").outputs["Object"]
    st = N.new("ShaderNodeMapping")
    st.inputs["Scale"].default_value = {"X": (0.06, 1.0, 1.0), "Z": (1.0, 1.0, 0.06)}[axis]   # Maserung längs axis
    N.link(tc, st.inputs["Vector"])
    w = N.new("ShaderNodeTexWave", wave_type="RINGS")
    w.inputs["Scale"].default_value = grain
    w.inputs["Distortion"].default_value = 6.0
    w.inputs["Detail"].default_value = 3.0
    N.link(st.outputs[0], w.inputs["Vector"])
    col = ramp(N, w.outputs["Fac"], [(0.2, dark), (0.8, light)])
    N.link(col.outputs["Color"], bsdf.inputs["Base Color"])
    n = noise_tex(N, 25.0, coord=tc)
    N.link(map_range(N, n.outputs["Fac"], *rough, 0.3, 0.7).outputs[0], bsdf.inputs["Roughness"])
    bump(N, bsdf, w.outputs["Fac"], 0.25, 0.004)
    return m


def mat_rock():
    m, N, bsdf = mat_new("HERO_Rock")
    tc = N.new("ShaderNodeTexCoord").outputs["Object"]
    rnd = N.new("ShaderNodeObjectInfo").outputs["Random"]
    n = noise_tex(N, 9.0, detail=10, rough=0.62, coord=tc)
    tint = ramp(N, rnd, [(0.0, "#8a8478"), (0.5, "#b0a898"), (1.0, "#6f685e")])
    col = ramp(N, n.outputs["Fac"], [(0.35, "#4d4943"), (0.65, "#b8b2a4")])
    mul = N.new("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
    mul.inputs["Factor"].default_value = 1.0
    N.link(tint.outputs["Color"], mul.inputs[6])
    N.link(col.outputs["Color"], mul.inputs[7])
    N.link(mul.outputs[2], bsdf.inputs["Base Color"])
    N.link(map_range(N, n.outputs["Fac"], 0.45, 0.85).outputs[0], bsdf.inputs["Roughness"])
    bump(N, bsdf, n.outputs["Fac"], 0.9, 0.01)
    return m


def mat_grass():
    m, N, bsdf = mat_new("HERO_Grass")
    rnd = N.new("ShaderNodeObjectInfo").outputs["Random"]      # je Büschel eigener Ton
    col = ramp(N, rnd, [(0.0, "#2d3b16"), (0.35, "#4a5a22"), (0.7, "#6b6a2b"), (1.0, "#857a3a")])
    tip = N.new("ShaderNodeTexCoord").outputs["Generated"]
    sep = N.new("ShaderNodeSeparateXYZ")
    N.link(tip, sep.inputs[0])
    light = N.new("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
    N.link(map_range(N, sep.outputs["Z"], 1.0, 0.35).outputs[0], light.inputs["Factor"])  # Halmfuß dunkler
    light.inputs[7].default_value = lin("#2a2416")
    N.link(col.outputs["Color"], light.inputs[6])
    N.link(light.outputs[2], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.55
    bsdf.inputs["Subsurface Weight"].default_value = 0.0
    # Durchscheinen der Halme gegen das Laternenlicht
    tr = N.new("ShaderNodeBsdfTranslucent")
    N.link(light.outputs[2], tr.inputs["Color"])
    mx = N.new("ShaderNodeMixShader")
    mx.inputs[0].default_value = 0.3
    out = next(n for n in N.n if n.type == "OUTPUT_MATERIAL")
    N.link(bsdf.outputs[0], mx.inputs[1])
    N.link(tr.outputs[0], mx.inputs[2])
    N.link(mx.outputs[0], out.inputs["Surface"])
    return m


def mat_water():
    """6 Water Refraction: IOR 1,33, Transmission 1, feine Kräuselung."""
    m, N, bsdf = mat_new("HERO_Water")
    bsdf.inputs["Base Color"].default_value = lin("#c9d6d8")
    bsdf.inputs["Roughness"].default_value = 0.02
    bsdf.inputs["IOR"].default_value = 1.33
    bsdf.inputs["Transmission Weight"].default_value = 1.0
    tc = N.new("ShaderNodeTexCoord").outputs["Object"]
    n = noise_tex(N, 18.0, detail=2, coord=tc)
    bump(N, bsdf, n.outputs["Fac"], 0.08, 0.002)
    return m


def mat_metal(name, color, rough=(0.16, 0.50), scale=14.0):
    """Gusseisen/Metall mit 5 Roughness Variation."""
    m, N, bsdf = mat_new(name)
    tc = N.new("ShaderNodeTexCoord").outputs["Object"]
    n = noise_tex(N, scale, detail=6, coord=tc)
    bsdf.inputs["Base Color"].default_value = lin(color)
    bsdf.inputs["Metallic"].default_value = 1.0
    N.link(map_range(N, n.outputs["Fac"], *rough, 0.3, 0.7).outputs[0], bsdf.inputs["Roughness"])
    bump(N, bsdf, n.outputs["Fac"], 0.15, 0.002)
    return m


def mat_emit(name, color, strength):
    m, N, bsdf = mat_new(name)
    bsdf.inputs["Base Color"].default_value = lin(color)
    bsdf.inputs["Emission Color"].default_value = lin(color)
    bsdf.inputs["Emission Strength"].default_value = strength
    return m


def mat_glass_lamp():
    """Milchglas der Laterne: leuchtet selbst (7 Practical Light) und lässt Licht durch."""
    m, N, bsdf = mat_new("HERO_LampGlass")
    bsdf.inputs["Base Color"].default_value = lin("#ffd7a0")
    bsdf.inputs["Roughness"].default_value = 0.25
    bsdf.inputs["Transmission Weight"].default_value = 0.6
    bsdf.inputs["Emission Color"].default_value = lin("#ffb35c")
    bsdf.inputs["Emission Strength"].default_value = 6.0
    return m


def vol_mist():
    """8 Volumetric Steam: Bodennebel, unten dicht, nach oben ausdünnend, in Schwaden."""
    m = bpy.data.materials.new("HERO_Mist")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    N = Nodes(nt)
    out = N.new("ShaderNodeOutputMaterial")
    vol = N.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = lin("#a9c4cc")
    vol.inputs["Anisotropy"].default_value = 0.45            # Vorwärtsstreuung: Lichthöfe um Lampen
    tc = N.new("ShaderNodeTexCoord").outputs["Object"]
    sep = N.new("ShaderNodeSeparateXYZ")
    N.link(tc, sep.inputs[0])
    fall = map_range(N, sep.outputs["Z"], 1.0, 0.0, 0.0, 0.75)
    pw = N.new("ShaderNodeMath", operation="POWER")
    N.link(fall.outputs[0], pw.inputs[0])
    pw.inputs[1].default_value = 2.2
    st = N.new("ShaderNodeMapping")
    st.inputs["Scale"].default_value = (1.0, 1.0, 2.5)
    N.link(tc, st.inputs["Vector"])
    n = noise_tex(N, 1.6, detail=4, rough=0.5, coord=st.outputs[0])
    puff = map_range(N, n.outputs["Fac"], 0.0, 1.0, 0.38, 0.68)
    d = N.new("ShaderNodeMath", operation="MULTIPLY")
    N.link(pw.outputs[0], d.inputs[0])
    N.link(puff.outputs[0], d.inputs[1])
    d2 = N.new("ShaderNodeMath", operation="MULTIPLY")
    N.link(d.outputs[0], d2.inputs[0])
    d2.inputs[1].default_value = 1.0
    N.link(d2.outputs[0], vol.inputs["Density"])
    N.link(vol.outputs[0], out.inputs["Volume"])
    return m


def vol_smoke():
    """Rauchsäule über dem Feuer: Noise längs gestreckt, zur Mitte dicht, nach oben breiter."""
    m = bpy.data.materials.new("HERO_Smoke")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    N = Nodes(nt)
    out = N.new("ShaderNodeOutputMaterial")
    vol = N.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = lin("#9a948c")
    vol.inputs["Anisotropy"].default_value = 0.3
    tc = N.new("ShaderNodeTexCoord").outputs["Generated"]     # 0..1 im Quader
    sep = N.new("ShaderNodeSeparateXYZ")
    N.link(tc, sep.inputs[0])
    # radialer Abstand zur Achse (x,y um 0.5), Säule wird nach oben breiter
    cx = N.new("ShaderNodeMath", operation="SUBTRACT")
    N.link(sep.outputs["X"], cx.inputs[0])
    cx.inputs[1].default_value = 0.5
    cy = N.new("ShaderNodeMath", operation="SUBTRACT")
    N.link(sep.outputs["Y"], cy.inputs[0])
    cy.inputs[1].default_value = 0.5
    comb = N.new("ShaderNodeCombineXYZ")
    N.link(cx.outputs[0], comb.inputs[0])
    N.link(cy.outputs[0], comb.inputs[1])
    rad = N.new("ShaderNodeVectorMath", operation="LENGTH")
    N.link(comb.outputs[0], rad.inputs[0])
    width = map_range(N, sep.outputs["Z"], 0.10, 0.48)
    q = N.new("ShaderNodeMath", operation="DIVIDE")
    N.link(rad.outputs["Value"], q.inputs[0])
    N.link(width.outputs[0], q.inputs[1])
    core = map_range(N, q.outputs[0], 1.0, 0.0, 0.2, 1.0)
    obc = N.new("ShaderNodeTexCoord").outputs["Object"]
    st = N.new("ShaderNodeMapping")
    st.inputs["Scale"].default_value = (2.2, 2.2, 0.7)
    N.link(obc, st.inputs["Vector"])
    n = noise_tex(N, 3.0, detail=6, rough=0.6, coord=st.outputs[0])
    wisp = map_range(N, n.outputs["Fac"], 0.0, 1.0, 0.42, 0.72)
    top = map_range(N, sep.outputs["Z"], 1.0, 0.0, 0.45, 1.0)
    d = N.new("ShaderNodeMath", operation="MULTIPLY")
    N.link(core.outputs[0], d.inputs[0])
    N.link(wisp.outputs[0], d.inputs[1])
    d2 = N.new("ShaderNodeMath", operation="MULTIPLY")
    N.link(d.outputs[0], d2.inputs[0])
    N.link(top.outputs[0], d2.inputs[1])
    d3 = N.new("ShaderNodeMath", operation="MULTIPLY")
    N.link(d2.outputs[0], d3.inputs[0])
    d3.inputs[1].default_value = 2.6
    N.link(d3.outputs[0], vol.inputs["Density"])
    N.link(vol.outputs[0], out.inputs["Volume"])
    return m


def vol_flame():
    """Flammen als Volumen mit Blackbody-Emission (heiß unten, kühler nach oben)."""
    m = bpy.data.materials.new("HERO_Flame")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    N = Nodes(nt)
    out = N.new("ShaderNodeOutputMaterial")
    vol = N.new("ShaderNodeVolumePrincipled")
    vol.inputs["Density"].default_value = 0.0
    tc = N.new("ShaderNodeTexCoord").outputs["Generated"]
    sep = N.new("ShaderNodeSeparateXYZ")
    N.link(tc, sep.inputs[0])
    cx = N.new("ShaderNodeMath", operation="SUBTRACT")
    N.link(sep.outputs["X"], cx.inputs[0])
    cx.inputs[1].default_value = 0.5
    cy = N.new("ShaderNodeMath", operation="SUBTRACT")
    N.link(sep.outputs["Y"], cy.inputs[0])
    cy.inputs[1].default_value = 0.5
    comb = N.new("ShaderNodeCombineXYZ")
    N.link(cx.outputs[0], comb.inputs[0])
    N.link(cy.outputs[0], comb.inputs[1])
    rad = N.new("ShaderNodeVectorMath", operation="LENGTH")
    N.link(comb.outputs[0], rad.inputs[0])
    width = map_range(N, sep.outputs["Z"], 0.5, 0.02)          # spitz nach oben
    q = N.new("ShaderNodeMath", operation="DIVIDE")
    N.link(rad.outputs["Value"], q.inputs[0])
    N.link(width.outputs[0], q.inputs[1])
    shape = map_range(N, q.outputs[0], 1.0, 0.0, 0.0, 1.0)
    obc = N.new("ShaderNodeTexCoord").outputs["Object"]
    st = N.new("ShaderNodeMapping")
    st.inputs["Scale"].default_value = (9.0, 9.0, 3.0)
    N.link(obc, st.inputs["Vector"])
    n = noise_tex(N, 2.5, detail=5, coord=st.outputs[0])
    lick = map_range(N, n.outputs["Fac"], 0.0, 1.0, 0.35, 0.7)
    e = N.new("ShaderNodeMath", operation="MULTIPLY")
    N.link(shape.outputs[0], e.inputs[0])
    N.link(lick.outputs[0], e.inputs[1])
    e2 = N.new("ShaderNodeMath", operation="MULTIPLY")
    N.link(e.outputs[0], e2.inputs[0])
    e2.inputs[1].default_value = 45.0
    N.link(e2.outputs[0], vol.inputs["Blackbody Intensity"])
    temp = map_range(N, sep.outputs["Z"], 1900.0, 1100.0)
    N.link(temp.outputs[0], vol.inputs["Temperature"])
    N.link(vol.outputs[0], out.inputs["Volume"])
    return m


def roughen_bike(repaint=True):
    """5 Roughness Variation auf dem Rad (nur fürs Titelbild — die App-Modelle bleiben, wie sie
    sind): Lack/Metall bekommen 0,16…0,50 je nach Noise, Gummi wird ungleichmäßig speckig."""
    ranges = {
        "SQ_Paint": (0.16, 0.50), "SQ_Alloy": (0.16, 0.42), "SQ_Metal": (0.22, 0.50),
        "SQ_Black": (0.25, 0.50), "SQ_Accent": (0.16, 0.38), "SQ_Stanchion": (0.12, 0.30),
        "SQ_Carbon": (0.20, 0.45), "SQ_Tire": (0.60, 0.88), "SQ_Rubber": (0.70, 0.95),
        "SQ_Tape": (0.60, 0.90), "SQ_Saddle": (0.40, 0.70), "SQ_Tanwall": (0.65, 0.92),
    }
    for name, (lo, hi) in ranges.items():
        m = bpy.data.materials.get(name)
        if m is None:
            continue
        N = Nodes(m.node_tree)
        bsdf = next(n for n in N.n if n.type == "BSDF_PRINCIPLED")
        tc = N.new("ShaderNodeTexCoord").outputs["Object"]
        n = noise_tex(N, 22.0, detail=5, rough=0.6, coord=tc)
        N.link(map_range(N, n.outputs["Fac"], lo, hi, 0.3, 0.7).outputs[0], bsdf.inputs["Roughness"])
    # Rahmenlack im Titelbild etwas wärmer/heller, damit er gegen die Nacht trägt
    paint = bpy.data.materials.get("SQ_Paint")
    if paint is not None and repaint:
        bsdf = next(n for n in paint.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        bsdf.inputs["Base Color"].default_value = lin("#6f8069")


# ------------------------------------------------------------------ Geometrie
def build_plinth(coll, ground_mat=None, side_mat=None, base_mat=None):
    """Runde Diorama-Scheibe: gewellte Oberfläche, angeschnittene Erde, Holzsockel."""
    rings, segs = 90, 220
    bm = bmesh.new()
    path_layer = bm.verts.layers.float.new("sq_path")
    grass_layer = bm.verts.layers.float.new("sq_grass")
    center = bm.verts.new((0.0, 0.0, ground_z(0.0, 0.0)))
    center[path_layer] = path_mask(0.0, 0.0)
    rows = []
    for i in range(1, rings + 1):
        r = R_PLINTH * (i / rings) ** 0.85
        row = []
        for j in range(segs):
            a = 2 * math.pi * j / segs
            x, y = r * math.cos(a), r * math.sin(a)
            v = bm.verts.new((x, y, ground_z(x, y)))
            pm = path_mask(x, y)
            v[path_layer] = pm
            # Gras: nicht auf dem Weg, nicht direkt am Rand, nicht unter Feuer/Laterne
            g = (1 - pm) * smooth(R_PLINTH - 0.02, R_PLINTH - 0.12, r)
            g *= smooth(0.27, 0.40, (Vector((x, y, 0)) - FIRE).length)
            g *= smooth(0.14, 0.24, (Vector((x, y, 0)) - LAMP).length)
            g *= 0.35 + 0.65 * smooth(-0.35, 0.35, noise.noise(Vector((x * 2.6, y * 2.6, 1.7))))  # Horste
            v[grass_layer] = g
            row.append(v)
        rows.append(row)
    for j in range(segs):
        bm.faces.new((center, rows[0][j], rows[0][(j + 1) % segs]))
    for i in range(rings - 1):
        a, b = rows[i], rows[i + 1]
        for j in range(segs):
            bm.faces.new((a[j], b[j], b[(j + 1) % segs], a[(j + 1) % segs]))
    me = bm_to_mesh(bm, "HERO_Ground")
    for name in ("sq_path", "sq_grass"):   # Attribute auch fürs Shading (Attribute-Knoten)
        pass
    ground = obj("HERO_Ground", me, ground_mat or mat_ground(), coll)

    # Erdschicht (Mantel) und Holzsockel
    def band(name, r_top, r_bot, z_top_fn, z_bot, mat, segs_=segs):
        bm = bmesh.new()
        top, bot = [], []
        for j in range(segs_):
            a = 2 * math.pi * j / segs_
            c, s = math.cos(a), math.sin(a)
            top.append(bm.verts.new((r_top * c, r_top * s, z_top_fn(r_top * c, r_top * s))))
            bot.append(bm.verts.new((r_bot * c, r_bot * s, z_bot)))
        for j in range(segs_):
            k = (j + 1) % segs_
            bm.faces.new((bot[j], bot[k], top[k], top[j]))
        bm.faces.new(bot[::-1])
        return obj(name, bm_to_mesh(bm, name), mat, coll)

    band("HERO_Soil", R_PLINTH, R_PLINTH - 0.015, ground_z, -SOIL, side_mat or mat_soil())
    # Sockel: leicht ausladend mit Fase
    bm = bmesh.new()
    prof = [(R_PLINTH + 0.02, -SOIL), (R_PLINTH + 0.06, -SOIL - 0.03), (R_PLINTH + 0.06, -SOIL - 0.17),
            (R_PLINTH + 0.03, -SOIL - 0.20), (0.0, -SOIL - 0.20)]
    loops = []
    for (r, z) in prof:
        loops.append([bm.verts.new((r * math.cos(2 * math.pi * j / segs), r * math.sin(2 * math.pi * j / segs), z))
                      for j in range(segs)])
    for a, b in zip(loops, loops[1:]):
        for j in range(segs):
            k = (j + 1) % segs
            bm.faces.new((a[j], b[j], b[k], a[k]))
    top = [bm.verts.new((R_PLINTH + 0.02) * Vector((math.cos(2 * math.pi * j / segs), math.sin(2 * math.pi * j / segs), 0))
                        + Vector((0, 0, -SOIL))) for j in range(segs)]
    bm.faces.new(top)
    obj("HERO_Base", bm_to_mesh(bm, "HERO_Base"),
        base_mat or mat_wood("HERO_Walnut", "#1a0d06", "#3d2414", 35.0), coll)
    return ground


def grass_tufts(coll, mat):
    """Drei Büschel-Varianten aus gebogenen Halmen (Dreiecksstreifen)."""
    rng = random.Random(SEED)
    out = []
    for t in range(3):
        bm = bmesh.new()
        blades = 9 + 3 * t
        for b in range(blades):
            a = rng.uniform(0, 2 * math.pi)
            h = rng.uniform(0.045, 0.10) * (1 + 0.25 * t)
            lean = rng.uniform(0.15, 0.55)
            w = rng.uniform(0.0035, 0.006)
            base = Vector((math.cos(a), math.sin(a), 0)) * rng.uniform(0.0, 0.012)
            dirv = Vector((math.cos(a), math.sin(a), 0))
            side = Vector((-math.sin(a), math.cos(a), 0))
            steps = 4
            prev = None
            for s in range(steps + 1):
                u = s / steps
                p = base + dirv * (lean * h * u * u) + Vector((0, 0, h * u))
                ww = w * (1 - u) + 0.0004
                pair = (bm.verts.new(p - side * ww), bm.verts.new(p + side * ww))
                if prev:
                    bm.faces.new((prev[0], prev[1], pair[1], pair[0]))
                prev = pair
        me = bm_to_mesh(bm, f"HERO_Tuft{t}")
        me.materials.append(mat)
        ob = bpy.data.objects.new(f"HERO_Tuft{t}", me)
        coll.objects.link(ob)
        out.append(ob)
    return out


def pebbles(coll, mat):
    out = []
    for i in range(5):
        me = rock_mesh(f"HERO_Pebble{i}", 1.0, 30 + i, squash=0.55, subdiv=2, rough=0.3)
        me.materials.append(mat)
        ob = bpy.data.objects.new(f"HERO_Pebble{i}", me)
        coll.objects.link(ob)
        out.append(ob)
    return out


def scatter(ground, inst_coll, attr, density, scale, seed, name, align=True):
    """4 Instance Scattering per Geometry Nodes: Punkte nach Attribut-Dichte, zufällige
    Drehung/Größe, Instanz zufällig aus der Collection."""
    ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N = Nodes(ng)
    gi = N.new("NodeGroupInput")
    go = N.new("NodeGroupOutput")
    dist = N.new("GeometryNodeDistributePointsOnFaces", distribute_method="RANDOM")
    dist.inputs["Seed"].default_value = seed
    att = N.new("GeometryNodeInputNamedAttribute", data_type="FLOAT")
    att.inputs["Name"].default_value = attr
    dens = N.new("ShaderNodeMath", operation="MULTIPLY")
    N.link(att.outputs["Attribute"], dens.inputs[0])
    dens.inputs[1].default_value = density
    N.link(gi.outputs[0], dist.inputs["Mesh"])
    N.link(dens.outputs[0], dist.inputs["Density"])
    ci = N.new("GeometryNodeCollectionInfo", transform_space="ORIGINAL")
    ci.inputs["Collection"].default_value = inst_coll
    ci.inputs["Separate Children"].default_value = True
    ci.inputs["Reset Children"].default_value = True
    iop = N.new("GeometryNodeInstanceOnPoints")
    iop.inputs["Pick Instance"].default_value = True
    N.link(dist.outputs["Points"], iop.inputs["Points"])
    N.link(ci.outputs[0], iop.inputs["Instance"])
    ridx = N.new("FunctionNodeRandomValue", data_type="INT")
    ridx.inputs[4].default_value, ridx.inputs[5].default_value = 0, 99
    ridx.inputs["Seed"].default_value = seed + 1
    N.link(ridx.outputs[2], iop.inputs["Instance Index"])
    rz = N.new("FunctionNodeRandomValue", data_type="FLOAT_VECTOR")
    rz.inputs[0].default_value = (-0.25 if align else -3.14, -0.25 if align else -3.14, 0.0)
    rz.inputs[1].default_value = (0.25 if align else 3.14, 0.25 if align else 3.14, 6.283)
    rz.inputs["Seed"].default_value = seed + 2
    N.link(rz.outputs[0], iop.inputs["Rotation"])
    rs = N.new("FunctionNodeRandomValue", data_type="FLOAT")
    rs.inputs[2].default_value, rs.inputs[3].default_value = scale
    rs.inputs["Seed"].default_value = seed + 3
    N.link(rs.outputs[1], iop.inputs["Scale"])
    join = N.new("GeometryNodeJoinGeometry")
    N.link(iop.outputs[0], join.inputs[0])
    N.link(gi.outputs[0], join.inputs[0])
    N.link(join.outputs[0], go.inputs[0])
    mod = ground.modifiers.new(name, "NODES")
    mod.node_group = ng
    return mod


def lathe_obj(name, profile, mat, coll, segs=24, loc=(0, 0, 0)):
    bm = bmesh.new()
    loops = []
    for r, z in profile:
        if r <= 1e-6:
            loops.append([bm.verts.new((0, 0, z))])
            continue
        loops.append([bm.verts.new((r * math.cos(2 * math.pi * j / segs), r * math.sin(2 * math.pi * j / segs), z))
                      for j in range(segs)])
    for a, b in zip(loops, loops[1:]):
        if len(a) == 1:
            for j in range(segs):
                bm.faces.new((a[0], b[(j + 1) % segs], b[j]))
        elif len(b) == 1:
            for j in range(segs):
                bm.faces.new((a[j], a[(j + 1) % segs], b[0]))
        else:
            for j in range(segs):
                k = (j + 1) % segs
                bm.faces.new((a[j], a[k], b[k], b[j]))
    ob = obj(name, bm_to_mesh(bm, name), mat, coll)
    ob.location = loc
    return ob


def build_lamp(coll, glass=None, light_color="#ffb060", energy=90.0):
    """Gusseiserne Parklaterne mit Milchglas, innen ein Punktlicht (7 Practical Lights)."""
    iron = mat_metal("HERO_Iron", "#2b2d30", (0.22, 0.55))
    brass = mat_metal("HERO_Brass", "#9c7a3c", (0.16, 0.40))
    glass = glass or mat_glass_lamp()
    x, y = LAMP.x, LAMP.y
    z0 = ground_z(x, y) - 0.01
    lathe_obj("HERO_LampPost", [(0.0, z0), (0.075, z0), (0.075, z0 + 0.05), (0.055, z0 + 0.07), (0.05, z0 + 0.16),
                                (0.028, z0 + 0.22), (0.022, z0 + 0.26), (0.018, z0 + 1.02), (0.03, z0 + 1.04),
                                (0.03, z0 + 1.07), (0.0, z0 + 1.07)], iron, coll, loc=(x, y, 0))
    # Laternenkopf: Sockelplatte, Glaskörper (leicht konisch, 6-eckig), Dach mit Knauf
    zh = z0 + 1.07
    lathe_obj("HERO_LampBase", [(0.0, zh), (0.07, zh), (0.075, zh + 0.025), (0.0, zh + 0.025)], iron, coll, segs=6,
              loc=(x, y, 0))
    lathe_obj("HERO_LampGlass", [(0.0, zh + 0.025), (0.062, zh + 0.025), (0.085, zh + 0.22), (0.0, zh + 0.22)],
              glass, coll, segs=6, loc=(x, y, 0))
    for j in range(6):   # Streben
        a = 2 * math.pi * j / 6
        p1 = Vector((x + 0.064 * math.cos(a), y + 0.064 * math.sin(a), zh + 0.025))
        p2 = Vector((x + 0.088 * math.cos(a), y + 0.088 * math.sin(a), zh + 0.22))
        rod = lathe_obj(f"HERO_LampRod{j}", [(0.0, 0.0), (0.006, 0.0), (0.006, (p2 - p1).length), (0.0, (p2 - p1).length)],
                        iron, coll, segs=6, loc=p1)
        rod.rotation_mode = "QUATERNION"
        rod.rotation_quaternion = (p2 - p1).to_track_quat("Z", "Y")
    lathe_obj("HERO_LampRoof", [(0.0, zh + 0.22), (0.12, zh + 0.22), (0.11, zh + 0.235), (0.05, zh + 0.31),
                                (0.02, zh + 0.33), (0.025, zh + 0.36), (0.0, zh + 0.38)], iron, coll, segs=6,
              loc=(x, y, 0))
    lathe_obj("HERO_LampKnob", [(0.0, zh + 0.37), (0.015, zh + 0.38), (0.0, zh + 0.40)], brass, coll, segs=12,
              loc=(x, y, 0))
    light = bpy.data.lights.new("HERO_LampLight", "POINT")
    light.energy = energy
    light.color = lin(light_color)[:3]
    light.shadow_soft_size = 0.04
    lo = bpy.data.objects.new("HERO_LampLight", light)
    lo.location = (x, y, zh + 0.12)
    lo.visible_camera = False   # sonst überstrahlt die Lichtkugel selbst das Milchglas
    coll.objects.link(lo)


def build_fire(coll, rock_mat):
    """Lagerfeuer: Steinring, gekreuzte Scheite, Glut, Volumen-Flamme + Rauch, Feuerlicht."""
    fx, fy = FIRE.x, FIRE.y
    fz = ground_z(fx, fy)
    for i in range(11):
        a = 2 * math.pi * i / 11 + 0.2
        me = rock_mesh(f"HERO_FireStone{i}", 0.05 + 0.012 * math.sin(i * 2.3), 60 + i, squash=0.7)
        me.materials.append(rock_mat)
        ob = obj(f"HERO_FireStone{i}", me, None, coll)
        ob.location = (fx + 0.19 * math.cos(a), fy + 0.19 * math.sin(a), fz + 0.02)
        ob.rotation_euler = (0, 0, a)
    bark = mat_wood("HERO_Log", "#160c06", "#3b2616", 90.0, (0.6, 0.9))
    char = mat_emit("HERO_Ember", "#ff5a1a", 6.0)
    for i in range(4):
        a = i * math.pi / 2 + 0.4
        ln = 0.30
        log = lathe_obj(f"HERO_Log{i}", [(0.0, -ln / 2), (0.022, -ln / 2), (0.024, ln / 2), (0.0, ln / 2)], bark, coll,
                        segs=10)
        log.location = (fx + 0.06 * math.cos(a), fy + 0.06 * math.sin(a), fz + 0.06)
        log.rotation_euler = (0, math.radians(62), a)
        # 7 Practical Light: Glut auf den Scheiten
        log.data.materials.append(char)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.06)
    for v in bm.verts:
        v.co.z *= 0.35
    em = obj("HERO_Embers", bm_to_mesh(bm, "HERO_Embers"), char, coll)
    em.location = (fx, fy, fz + 0.01)
    # Glut-Material nur auf die Scheiten-Enden: zweiter Slot, Faces mit z > Mitte
    for i in range(4):
        me = bpy.data.objects[f"HERO_Log{i}"].data
        for poly in me.polygons:
            c = sum((me.vertices[k].co for k in poly.vertices), Vector()) / len(poly.vertices)
            poly.material_index = 1 if c.z > 0.08 else 0

    def box_vol(name, size, loc, mat):
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        me = bm_to_mesh(bm, name, smooth_shade=False)
        ob = obj(name, me, mat, coll)
        ob.scale = size
        ob.location = loc
        return ob

    box_vol("HERO_Flame", (0.24, 0.24, 0.36), (fx, fy, fz + 0.20), vol_flame())
    box_vol("HERO_Smoke", (0.7, 0.7, 1.3), (fx + 0.05, fy, fz + 0.30 + 0.65), vol_smoke())
    for name, energy, off in (("HERO_FireLight", 9.0, (0, 0, 0.22)), ("HERO_FireLight2", 5.0, (0.04, -0.03, 0.36))):
        lt = bpy.data.lights.new(name, "POINT")
        lt.energy = energy
        lt.color = lin("#ff7a2a")[:3]
        lt.shadow_soft_size = 0.08
        lo = bpy.data.objects.new(name, lt)
        lo.location = Vector((fx, fy, fz)) + Vector(off)
        coll.objects.link(lo)


def build_sign(coll):
    """Wegweiser ohne Schrift (Quest-Motiv): Pfosten + zwei Pfeilbretter."""
    wood = mat_wood("HERO_SignWood", "#3a2414", "#5e3f26", 25.0)
    board_wood = mat_wood("HERO_SignBoardWood", "#4a3020", "#6a4a2e", 40.0, axis="X")
    x, y = SIGN.x, SIGN.y
    z0 = ground_z(x, y) - 0.02
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    post = obj("HERO_SignPost", bm_to_mesh(bm, "HERO_SignPost", False), wood, coll)
    post.scale = (0.05, 0.05, 1.05)
    post.location = (x, y, z0 + 0.525)
    post.rotation_euler = (0.03, -0.02, 0.3)
    for i, (h, ang, ln) in enumerate(((0.92, 0.55, 0.42), (0.74, -2.4, 0.36))):
        bm = bmesh.new()
        t = 0.018
        pts = [(0, -0.045), (ln - 0.06, -0.045), (ln, 0.0), (ln - 0.06, 0.045), (0, 0.045)]
        top = [bm.verts.new((px, t / 2, pz)) for px, pz in pts]
        bot = [bm.verts.new((px, -t / 2, pz)) for px, pz in pts]
        bm.faces.new(top[::-1])
        bm.faces.new(bot)
        for j in range(len(pts)):
            k = (j + 1) % len(pts)
            bm.faces.new((top[j], top[k], bot[k], bot[j]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        board = obj(f"HERO_SignBoard{i}", bm_to_mesh(bm, f"HERO_SignBoard{i}", False), board_wood, coll)
        board.location = (x + 0.03 * math.cos(ang), y + 0.03 * math.sin(ang), z0 + h)
        board.rotation_euler = (0.0, 0.04 * (i - 0.5), ang)


def build_rocks(coll, mat):
    rng = random.Random(SEED + 5)
    spots = [(-0.97, -0.54, 0.10), (1.04, -0.40, 0.07), (-0.62, 0.92, 0.13), (0.95, -0.62, 0.06), (-1.12, 0.22, 0.06), (0.36, -0.97, 0.05), (0.85, 0.95, 0.05), (1.15, 0.18, 0.04)]
    for i, (x, y, r) in enumerate(spots):
        me = rock_mesh(f"HERO_Rock{i}", r, i + 3, squash=rng.uniform(0.5, 0.8), subdiv=4)
        me.materials.append(mat)
        ob = obj(f"HERO_Rock{i}", me, None, coll)
        ob.location = (x, y, ground_z(x, y) + r * 0.15)
        ob.rotation_euler = (rng.uniform(-0.2, 0.2), rng.uniform(-0.2, 0.2), rng.uniform(0, 6.28))


def build_puddle(coll):
    """Flache Pfütze auf dem Weg vor dem Vorderrad."""
    bm = bmesh.new()
    n = 48
    cx, cy = PUDDLE.x, PUDDLE.y
    vs = []
    for j in range(n):
        a = 2 * math.pi * j / n
        r = 1 + 0.25 * noise.noise(Vector((math.cos(a) * 1.5, math.sin(a) * 1.5, 3.0)))
        vs.append(bm.verts.new((cx + 0.26 * r * math.cos(a), cy + 0.10 * r * math.sin(a), 0.006)))
    bm.faces.new(vs)
    me = bm_to_mesh(bm, "HERO_Puddle", False)
    obj("HERO_Puddle", me, mat_water(), coll)


def build_mist(coll):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=48, radius1=R_PLINTH - 0.02, radius2=R_PLINTH - 0.02,
                          depth=0.75)
    me = bm_to_mesh(bm, "HERO_Mist", False)
    ob = obj("HERO_Mist", me, vol_mist(), coll)
    ob.location = (0, 0, 0.375 - 0.0)
    # Objekt-Koordinaten des Nebels: z von -0.375..0.375 → Material rechnet ab 0 → um Mitte verschoben
    nt = ob.data.materials[0].node_tree
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Location"].default_value = (0, 0, 0.375)
    tc = next(n for n in nt.nodes if n.type == "TEX_COORD")
    for link in list(tc.outputs["Object"].links):
        nt.links.new(mp.outputs[0], link.to_socket)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])


def build_fireflies(coll):
    mat = mat_emit("HERO_Firefly", "#f2ff9a", 22.0)
    rng = random.Random(SEED + 9)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.006)
    me = bm_to_mesh(bm, "HERO_Firefly")
    me.materials.append(mat)
    for i in range(16):
        a = rng.uniform(0, 2 * math.pi)
        r = rng.uniform(0.3, R_PLINTH * 1.05)
        ob = bpy.data.objects.new(f"HERO_Firefly{i}", me)
        ob.location = (r * math.cos(a), r * math.sin(a), rng.uniform(0.15, 1.6))
        ob.visible_shadow = False
        coll.objects.link(ob)


def build_world():
    w = bpy.data.worlds.new("HERO_Night")
    bpy.context.scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    N = Nodes(nt)
    bg = next(n for n in nt.nodes if n.type == "BACKGROUND")
    tc = N.new("ShaderNodeTexCoord").outputs["Generated"]
    sep = N.new("ShaderNodeSeparateXYZ")
    N.link(tc, sep.inputs[0])
    sky = ramp(N, sep.outputs["Z"], [(0.45, "#050a10"), (0.52, "#0c1a24"), (0.7, "#081119"), (1.0, "#03060a")])
    N.link(sky.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 0.7


def build_lights(coll):
    """2 Softbox Key Light: großer, kühler Mond von vorn-rechts oben. Dazu ein schmales,
    blaues Kantenlicht von hinten, das die Rad-Silhouette vom Hintergrund löst."""
    def area(name, energy, size, color, loc, target, shape="RECTANGLE", size_y=None):
        lt = bpy.data.lights.new(name, "AREA")
        lt.energy = energy
        lt.shape = shape
        lt.size = size
        if size_y:
            lt.size_y = size_y
        lt.color = lin(color)[:3]
        ob = bpy.data.objects.new(name, lt)
        ob.location = loc
        ob.rotation_mode = "QUATERNION"
        ob.rotation_quaternion = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y")
        coll.objects.link(ob)
        return ob

    area("HERO_Key", 520.0, 2.2, "#b9cfe6", (2.6, -2.2, 3.4), (0, 0, 0.3), size_y=1.4)
    area("HERO_Rim", 220.0, 0.6, "#4fb6d8", (-2.4, 2.1, 1.6), (0.2, 0, 0.6), size_y=2.0)


def build_camera(fmt):
    w, h, loc, target, lens = FORMATS[fmt]
    scn = bpy.context.scene
    cam = bpy.data.objects.get("HERO_Cam")
    if cam is None:
        cam = bpy.data.objects.new("HERO_Cam", bpy.data.cameras.new("HERO_Cam"))
        scn.collection.objects.link(cam)
    cam.location = loc
    cam.rotation_mode = "QUATERNION"
    cam.rotation_quaternion = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y")
    cam.data.lens = lens
    cam.data.sensor_width = 36
    cam.data.sensor_fit = "HORIZONTAL" if w >= h else "VERTICAL"
    # 9 Miniature Depth of Field: offene Blende auf ~3 m → wirkt wie ein Tischmodell
    cam.data.dof.use_dof = True
    cam.data.dof.focus_distance = (FOCUS - Vector(loc)).length
    cam.data.dof.aperture_fstop = 0.4   # bewusst „unmöglich“ offen: so viel Unschärfe hätte nur ein Modell
    cam.data.dof.aperture_blades = 7
    cam.data.dof.aperture_ratio = 1.0
    scn.camera = cam
    scn.render.resolution_x, scn.render.resolution_y = w, h
    return cam


def build_compositor(offset=(-0.006, 0.002, 0.008), slope=(1.07, 1.0, 0.88), bloom=(1.5, 0.18, 0.08)):
    """10 Bloom + Colour Grade: Glare (Bloom) → Farbbalance (Schatten teal, Lichter bernstein)
    → Vignette."""
    scn = bpy.context.scene
    ng = bpy.data.node_groups.new("HERO_Comp", "CompositorNodeTree")
    ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    scn.compositing_node_group = ng
    N = Nodes(ng)
    rl = N.new("CompositorNodeRLayers")
    gl = N.new("CompositorNodeGlare")
    gl.inputs["Type"].default_value = "Bloom"
    gl.inputs["Quality"].default_value = "High"
    gl.inputs["Threshold"].default_value = bloom[0]
    gl.inputs["Strength"].default_value = bloom[1]
    gl.inputs["Size"].default_value = bloom[2]
    N.link(rl.outputs["Image"], gl.inputs["Image"])
    cb = N.new("CompositorNodeColorBalance")
    # ASC-CDL: Offset schiebt die Schatten leicht nach teal, Slope wärmt die Lichter (bernstein)
    cb.inputs["Type"].default_value = "Offset/Power/Slope (ASC-CDL)"
    cb.inputs[9].default_value = 0.0
    cb.inputs[10].default_value = (*offset, 1.0)   # Offset
    cb.inputs[12].default_value = (1.0, 1.0, 1.02, 1.0)         # Power
    cb.inputs[14].default_value = (*slope, 1.0)   # Slope
    N.link(gl.outputs["Image"], cb.inputs["Image"])
    # Vignette: weiche Ellipse multiplizieren
    em = N.new("CompositorNodeEllipseMask")
    em.inputs["Size"].default_value = (0.95, 0.88)
    bl = N.new("CompositorNodeBlur")
    bl.inputs["Size"].default_value = (300, 300)
    N.link(em.outputs["Mask"], bl.inputs["Image"])
    vig = N.new("ShaderNodeMapRange")
    N.link(bl.outputs["Image"], vig.inputs["Value"])
    vig.inputs["To Min"].default_value = 0.55
    mul = N.new("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
    mul.inputs["Factor"].default_value = 1.0
    N.link(cb.outputs["Image"], mul.inputs[6])
    N.link(vig.outputs[0], mul.inputs[7])
    out = N.new("NodeGroupOutput")
    N.link(mul.outputs[2], out.inputs[0])


# Lage der Requisiten (Szenen-Koordinaten)
LAMP = Vector((0.30, 0.74, 0.0))
FIRE = Vector((-0.58, -0.76, 0.0))
SIGN = Vector((1.00, 0.58, 0.0))
PUDDLE = Vector((-0.15, -0.30, 0.0))


def load_bike(style="real"):
    g = {"__name__": "hero_bike"}
    p = os.path.join(HERE, "bike_gravel.py")
    exec(compile(open(p, encoding="utf-8").read(), p, "exec"), g)
    info = g["build"](style=style, family="gravel", ao=False)
    # Leichte Lenkung + Kurbel nicht genau waagrecht wirkt lebendiger
    steer = bpy.data.objects.get("SQ_Steer")
    if steer is not None:
        steer.rotation_mode = "XYZ"
    crank = bpy.data.objects.get("SQ_Crank")
    if crank is not None:
        crank.rotation_euler.y = math.radians(-35)
        for side in ("L", "R"):
            pd = bpy.data.objects.get(f"SQ_Pedal_{side}")
            if pd is not None:
                pd.rotation_euler.y = math.radians(35)
    root = bpy.data.objects["SQ_Bike"]
    root.location = (0.0, path_y(0.1) - 0.05, 0.0)
    root.rotation_euler = (0.0, 0.0, math.radians(4))
    for ob in bpy.data.objects:   # Rückseiten zeichnen (Cycles), Backface-Culling ist nur für die App
        pass
    return info


# ================================================================== Look „cyber“
# Dieselbe Diorama-Idee als Cyberpunk-Nacht: Neon-Rad (bike_gravel STYLE "neon"), nasser Asphalt mit
# Spiegelungen, Neonröhre um den Sockelrand, Neon-Laterne, Dampf aus einem Gully statt Lagerfeuer,
# Neon-Wegweiser und eine unscharfe Neon-Stadt im Hintergrund (Bokeh). Grade: Schatten blau, Lichter magenta.
MAGENTA, CYAN, VIOLET, AMBER = "#ff2bd6", "#16e8ff", "#8b5cff", "#ffb347"


def mat_asphalt():
    """Nasser Asphalt: fast schwarz, Rauheit 0,04 (Pfützenfilm) … 0,45 (trocken), feine Körnung."""
    m, N, bsdf = mat_new("HERO_Asphalt")
    tc = N.new("ShaderNodeTexCoord").outputs["Object"]
    grain = noise_tex(N, 90.0, detail=4, rough=0.7, coord=tc)
    blot = noise_tex(N, 3.0, detail=4, coord=tc)
    col = ramp(N, grain.outputs["Fac"], [(0.3, "#050608"), (0.55, "#0b0c10"), (0.75, "#14161b")])
    N.link(col.outputs["Color"], bsdf.inputs["Base Color"])
    N.link(map_range(N, blot.outputs["Fac"], 0.06, 0.32, 0.35, 0.65).outputs[0], bsdf.inputs["Roughness"])
    h = N.new("ShaderNodeMath", operation="MULTIPLY")
    N.link(grain.outputs["Fac"], h.inputs[0])
    N.link(map_range(N, blot.outputs["Fac"], 1.0, 0.0, 0.38, 0.62).outputs[0], h.inputs[1])   # nass = glatt
    bump(N, bsdf, h.outputs[0], 0.35, 0.003)
    return m


def neon_tube(name, pts, color, strength, coll, r=0.006, cyclic=False):
    """Neonröhre entlang einer Punktliste (Kurve mit rundem Querschnitt, leuchtet selbst)."""
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = r
    cu.bevel_resolution = 3
    sp = cu.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    for p, q in zip(sp.points, pts):
        p.co = (*q, 1.0)
    sp.use_cyclic_u = cyclic
    ob = bpy.data.objects.new(name, cu)
    cu.materials.append(mat_emit(name + "_M", color, strength))
    coll.objects.link(ob)
    return ob


def build_lane(coll):
    """Gestrichelte Fahrbahnmarkierung längs der Wegmitte."""
    paint = mat_new("HERO_LanePaint")
    paint[2].inputs["Base Color"].default_value = lin("#d8d2c0")
    paint[2].inputs["Roughness"].default_value = 0.35
    bm = bmesh.new()
    x = -R_PLINTH
    while x < R_PLINTH:
        x0, x1 = x, x + 0.16
        quad = []
        for xx, side in ((x0, -1), (x1, -1), (x1, 1), (x0, 1)):
            y = path_y(xx) + side * 0.012
            if math.hypot(xx, y) > R_PLINTH - 0.03:
                break
            quad.append(bm.verts.new((xx, y, 0.0035)))
        if len(quad) == 4:
            bm.faces.new(quad)
        x += 0.30
    obj("HERO_Lane", bm_to_mesh(bm, "HERO_Lane", False), paint[0], coll)


def build_vent(coll):
    """Gully mit Dampfsäule (8 Volumetric Steam), von unten cyan angeleuchtet."""
    fx, fy = FIRE.x, FIRE.y
    fz = ground_z(fx, fy)
    steel = mat_metal("HERO_Grate", "#3a3d44", (0.25, 0.55), 40.0)
    lathe_obj("HERO_VentRim", [(0.0, fz + 0.004), (0.20, fz + 0.004), (0.20, fz + 0.012), (0.0, fz + 0.012)],
              steel, coll, segs=32, loc=(fx, fy, 0))
    for i in range(-4, 5):   # Gitterstäbe
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bar = obj(f"HERO_VentBar{i}", bm_to_mesh(bm, f"HERO_VentBar{i}", False), steel, coll)
        w = 2 * math.sqrt(max(0.0, 0.19 ** 2 - (i * 0.04) ** 2))
        bar.scale = (0.012, w, 0.014)
        bar.location = (fx + i * 0.04, fy, fz + 0.018)
    glow = mat_emit("HERO_VentGlow", CYAN, 3.0)
    lathe_obj("HERO_VentGlow", [(0.0, fz - 0.02), (0.17, fz - 0.02), (0.0, fz - 0.019)], glow, coll, segs=24, loc=(fx, fy, 0))
    smoke = vol_smoke()
    vol = next(n for n in smoke.node_tree.nodes if n.type == "PRINCIPLED_VOLUME")
    vol.inputs["Color"].default_value = lin("#d9e2ff")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    ob = obj("HERO_Steam", bm_to_mesh(bm, "HERO_Steam", False), smoke, coll)
    ob.scale = (0.8, 0.8, 1.6)
    ob.location = (fx + 0.05, fy, fz + 0.80)
    lt = bpy.data.lights.new("HERO_VentLight", "POINT")
    lt.energy, lt.color, lt.shadow_soft_size = 25.0, lin(CYAN)[:3], 0.12
    lo = bpy.data.objects.new("HERO_VentLight", lt)
    lo.location = (fx, fy, fz + 0.12)
    coll.objects.link(lo)


def build_neon_sign(coll):
    """Wegweiser aus Metall, die Pfeile als Neonröhren (magenta/cyan), ohne Schrift."""
    steel = mat_metal("HERO_SignSteel", "#2a2c31", (0.2, 0.5))
    x, y = SIGN.x, SIGN.y
    z0 = ground_z(x, y) - 0.02
    lathe_obj("HERO_SignPost", [(0.0, z0), (0.018, z0), (0.018, z0 + 1.02), (0.0, z0 + 1.03)], steel, coll,
              segs=12, loc=(x, y, 0))
    for i, (h, ang, ln, col) in enumerate(((0.92, 0.55, 0.40, MAGENTA), (0.74, -2.4, 0.34, CYAN))):
        d = Vector((math.cos(ang), math.sin(ang), 0))
        o = Vector((x, y, z0 + h)) + d * 0.03
        up = Vector((0, 0, 0.045))
        pts = [o - up, o + d * (ln - 0.06) - up, o + d * ln, o + d * (ln - 0.06) + up, o + up]
        bm = bmesh.new()   # dunkle Trägerplatte
        vs = [bm.verts.new(p - d.cross(Vector((0, 0, 1))) * 0.004) for p in pts]
        bm.faces.new(vs)
        bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=0.008)
        obj(f"HERO_SignPlate{i}", bm_to_mesh(bm, f"HERO_SignPlate{i}", False), steel, coll)
        off = d.cross(Vector((0, 0, 1))) * -0.012   # Röhre vor der Platte (Kameraseite)
        inset = [o + d * 0.03 - up * 0.6, o + d * (ln - 0.08) - up * 0.6, o + d * (ln - 0.03),
                 o + d * (ln - 0.08) + up * 0.6, o + d * 0.03 + up * 0.6]
        neon_tube(f"HERO_SignNeon{i}", [tuple(p + off) for p in inset], col, 14.0, coll, r=0.004, cyclic=True)


def build_rim_neon(coll):
    """Neonröhre rund um den Sockelrand — die Diorama-Kante leuchtet cyan."""
    n = 160
    pts = [((R_PLINTH + 0.012) * math.cos(2 * math.pi * j / n), (R_PLINTH + 0.012) * math.sin(2 * math.pi * j / n),
            -0.05) for j in range(n)]
    neon_tube("HERO_RimNeon", pts, CYAN, 18.0, coll, r=0.007, cyclic=True)
    pts = [((R_PLINTH + 0.065) * math.cos(2 * math.pi * j / n), (R_PLINTH + 0.065) * math.sin(2 * math.pi * j / n),
            -SOIL - 0.10) for j in range(n)]
    neon_tube("HERO_BaseNeon", pts, MAGENTA, 10.0, coll, r=0.005, cyclic=True)


def build_city(coll, view=(-0.55, 0.83)):
    """Neon-Stadt hinter dem Diorama: dunkle Blöcke mit leuchtenden Fenstern und Schildern. Liegt weit
    außerhalb der Schärfe → wird zu weichem, farbigem Bokeh."""
    rng = random.Random(SEED + 21)
    dark = mat_metal("HERO_Tower", "#0b0c12", (0.3, 0.6))
    win = {c: mat_emit("HERO_Win" + c, c, s) for c, s in ((MAGENTA, 6.0), (CYAN, 6.0), (VIOLET, 5.0),
                                                           (AMBER, 4.5), ("#e8f0ff", 4.0))}
    fwd = Vector((*view, 0)).normalized()
    side = Vector((fwd.y, -fwd.x, 0))
    for b in range(16):
        dist = rng.uniform(7.0, 12.0)
        lat = rng.uniform(-7.5, 7.5)
        w, dpt, h = rng.uniform(1.0, 2.2), rng.uniform(1.0, 2.0), rng.uniform(3.0, 10.0)
        c = fwd * dist + side * lat
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        tw = obj(f"HERO_Tower{b}", bm_to_mesh(bm, f"HERO_Tower{b}", False), dark, coll)
        tw.scale = (w, dpt, h)
        ang = math.atan2(fwd.y, fwd.x)
        tw.rotation_euler = (0, 0, ang)
        base_z = -3.0
        tw.location = (c.x, c.y, base_z + h / 2)
        face = c - fwd * (w / 2 + 0.02)      # Vorderseite (zur Kamera)
        bm = bmesh.new()
        cols = list(win)
        for row in range(int(h / 0.45)):
            for k in range(int(dpt / 0.35)):
                if rng.random() < 0.8:
                    continue
                u = -dpt / 2 + 0.2 + k * 0.35
                zc = base_z + 0.3 + row * 0.45
                p = face + side * u
                q = [p + side * sx + Vector((0, 0, zc + sz)) for sx, sz in ((-0.05, -0.06), (0.05, -0.06), (0.05, 0.06),
                                                                             (-0.05, 0.06))]
                f = bm.faces.new([bm.verts.new(v) for v in q])
                f.material_index = rng.randrange(len(cols))
        me = bm_to_mesh(bm, f"HERO_Windows{b}", False)
        for cc in cols:
            me.materials.append(win[cc])
        obj(f"HERO_Windows{b}", me, None, coll)
        if rng.random() < 0.35:   # großes Schild
            col = rng.choice([MAGENTA, CYAN, VIOLET])
            zc = base_z + h * rng.uniform(0.5, 0.95)
            p = face - fwd * 0.05 + side * rng.uniform(-0.3, 0.3)
            sw, sh = rng.uniform(0.4, 0.9), rng.uniform(0.6, 1.6)
            pts = [p + side * sx + Vector((0, 0, zc + sz)) for sx, sz in ((-sw / 2, -sh / 2), (sw / 2, -sh / 2),
                                                                           (sw / 2, sh / 2), (-sw / 2, sh / 2))]
            neon_tube(f"HERO_Sign{b}", [tuple(v) for v in pts], col, 12.0, coll, r=0.02, cyclic=True)


def build_lights_cyber(coll):
    def area(name, energy, size, color, loc, target, size_y=None):
        lt = bpy.data.lights.new(name, "AREA")
        lt.energy, lt.shape, lt.size = energy, "RECTANGLE", size
        lt.size_y = size_y or size
        lt.color = lin(color)[:3]
        ob = bpy.data.objects.new(name, lt)
        ob.location = loc
        ob.rotation_mode = "QUATERNION"
        ob.rotation_quaternion = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y")
        coll.objects.link(ob)

    area("HERO_Key", 160.0, 2.2, "#8a86ff", (2.6, -2.2, 3.4), (0, 0, 0.3), 1.4)      # kühles Softbox-Licht
    area("HERO_Rim", 350.0, 0.6, CYAN, (-2.4, 2.1, 1.4), (0.2, 0, 0.6), 2.0)         # Kante cyan
    area("HERO_Fill", 260.0, 1.0, MAGENTA, (-2.6, -1.8, 1.0), (0.0, 0, 0.5), 1.5)    # Gegenlicht magenta


def build_scene_cyber():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    info = load_bike(style="neon")
    roughen_bike(repaint=False)
    coll = bpy.data.collections.new("HERO_Diorama")
    bpy.context.scene.collection.children.link(coll)
    build_plinth(coll, mat_asphalt(), mat_metal("HERO_SideSteel", "#16181e", (0.25, 0.5), 30.0),
                 mat_metal("HERO_BaseSteel", "#0e0f13", (0.2, 0.45), 20.0))
    build_lane(coll)
    glass = mat_glass_lamp()
    b = next(n for n in glass.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = lin("#ffc2f2")
    b.inputs["Emission Color"].default_value = lin(MAGENTA)
    b.inputs["Emission Strength"].default_value = 10.0
    build_lamp(coll, glass, MAGENTA, 110.0)
    build_vent(coll)
    build_neon_sign(coll)
    build_rim_neon(coll)
    build_city(coll)
    build_mist(coll)
    mist = bpy.data.materials["HERO_Mist"]
    next(n for n in mist.node_tree.nodes if n.type == "PRINCIPLED_VOLUME").inputs["Color"].default_value = lin("#c9c0ff")
    dens = next(n for n in mist.node_tree.nodes if n.type == "MATH" and n.operation == "MULTIPLY"
                and abs(n.inputs[1].default_value - 1.0) < 1e-6 and not n.inputs[1].is_linked)
    dens.inputs[1].default_value = 0.45   # dünner als im warmen Look: Neon reicht für die Lichthöfe
    build_lights_cyber(coll)
    build_world()
    bg = next(n for n in bpy.data.worlds["HERO_Night"].node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs["Strength"].default_value = 0.5
    build_compositor(offset=(-0.004, -0.002, 0.014), slope=(1.06, 0.93, 1.10), bloom=(1.0, 0.32, 0.12))
    return info


def setup_render(samples, preview):
    scn = bpy.context.scene
    scn.render.engine = "CYCLES"
    c = scn.cycles
    c.device = "CPU"
    c.samples = samples
    c.use_adaptive_sampling = True
    c.adaptive_threshold = 0.015
    c.use_denoising = True
    c.denoiser = "OPENIMAGEDENOISE"
    c.max_bounces = 8
    c.volume_bounces = 1
    c.transmission_bounces = 6
    c.volume_step_rate = 2.0 if preview else 1.0
    c.volume_max_steps = 256
    c.sample_clamp_indirect = 6.0
    c.blur_glossy = 0.5
    scn.render.film_transparent = False
    scn.view_settings.view_transform = "AgX"
    try:
        scn.view_settings.look = "AgX - Medium High Contrast"
    except TypeError:
        pass
    scn.view_settings.exposure = 0.35
    scn.render.image_settings.file_format = "PNG"
    scn.render.image_settings.color_depth = "8"
    scn.render.resolution_percentage = 35 if preview else 100
    scn.render.use_compositing = True


def build_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    info = load_bike()
    roughen_bike()
    coll = bpy.data.collections.new("HERO_Diorama")
    bpy.context.scene.collection.children.link(coll)
    inst = bpy.data.collections.new("HERO_Instances")   # Vorlagen fürs Streuen, selbst unsichtbar
    bpy.context.scene.collection.children.link(inst)
    grass_c = bpy.data.collections.new("HERO_GrassSet")
    peb_c = bpy.data.collections.new("HERO_PebbleSet")
    inst.children.link(grass_c)
    inst.children.link(peb_c)
    rock = mat_rock()
    ground = build_plinth(coll)
    grass_tufts(grass_c, mat_grass())
    pebbles(peb_c, rock)
    inst.hide_render = True
    bpy.context.view_layer.layer_collection.children["HERO_Instances"].exclude = False
    scatter(ground, grass_c, "sq_grass", 7000.0, (0.40, 0.95), SEED, "HERO_ScatterGrass")   # ≈ 13 500 Büschel
    scatter(ground, peb_c, "sq_path", 2600.0, (0.007, 0.022), SEED + 10, "HERO_ScatterPebbles", align=False)
    build_rocks(coll, rock)
    build_lamp(coll)
    build_fire(coll, rock)
    build_sign(coll)
    build_puddle(coll)
    build_mist(coll)
    build_fireflies(coll)
    build_lights(coll)
    build_world()
    build_compositor()
    return info


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(HERE, "..", "..", "build", "hero"))
    ap.add_argument("--formats", default="wide,tall")
    ap.add_argument("--samples", type=int, default=256)
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--blend", help="Szene zusätzlich als .blend speichern")
    ap.add_argument("--look", choices=("cyber", "warm"), default="cyber",
                    help="cyber = Neon-Nacht (Standard), warm = Lagerfeuer/Laterne")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    (build_scene_cyber if a.look == "cyber" else build_scene)()
    setup_render(a.samples, a.preview)
    if a.blend:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(a.blend))
    for fmt in a.formats.split(","):
        build_camera(fmt)
        path = os.path.join(a.out, f"hero_{fmt}.png")
        bpy.context.scene.render.filepath = path
        bpy.ops.render.render(write_still=True)
        print("geschrieben:", path, flush=True)


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:])
