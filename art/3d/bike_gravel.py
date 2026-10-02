# Gravel-Rad für den 3D-Karten-Avatar (components/CharacterRig3D.tsx) — reproduzierbar aus
# Code gebaut, damit das Asset reviewbar bleibt und sich mit anderen Maßen jederzeit neu
# erzeugen lässt (statt einer .blend als einziger Quelle).
#
# Ausführen in Blender (Blender-MCP oder Scripting-Tab):
#   p = r"C:\Users\enils\Desktop\Fahrrad RPG\art\3d\bike_gravel.py"
#   exec(compile(open(p, encoding="utf-8").read(), p, "exec"), {"__name__": "__main__"})
# Ein zweiter Lauf ersetzt die Collection SQ_Bike_Gravel komplett (idempotent).
#
# Koordinaten: Meter, +X = Fahrtrichtung, +Z = oben, +Y = links → Antriebsseite (rechts) = -Y.
# Ursprung = Boden unter dem Tretlager. Der glTF-Export dreht auf Y-up, +X bleibt vorn.
#
# Look nach frontend/public/character/reference_character_default.png: mattschwarzer
# Carbon-Rahmen, Hochprofilfelgen, Cyan-Akzente (--color-accent-2 #34d9ff), 2-fach-Kurbel,
# Scheibenbremsen. SQ_Paint ist der Rahmenlack — den färbt die App später je Stall-Rad um.
#
# Bewegliche Teile sind eigene Objekte mit Drehpunkt auf ihrer Achse. Ruhelage: alle
# Rotationen 0, rechte Kurbel waagrecht nach vorn.
#   SQ_Bike (Wurzel) ─ SQ_Frame · SQ_Chain · SQ_Wheel_R (dreht um Y)
#                    ─ SQ_Steer (Gabel + Vorbau, Lenkachse) ─ SQ_Wheel_F (dreht um Y)
#                    ─ SQ_Crank (dreht um Y) ─ SQ_Pedal_L/R (gegenläufig → bleiben waagrecht)
# Ankerpunkte für den Fahrer (Empties → benannte Nodes im glTF):
#   SQ_Anchor_Saddle · SQ_Anchor_Pedal_L/R · SQ_Anchor_BB · SQ_Anchor_Grip_L/R_<lenker>
#
# Baukasten für den Rad-Editor: Für jeden Slot in VARIANTS liegen ALLE Varianten im selben
# glTF, benannt SQ_V_<slot>_<variante>[_<teil>]; die App blendet je Slot genau eine ein
# (show_variants() macht dasselbe in Blender). Varianten hängen am beweglichen Teil, mit dem
# sie sich bewegen (Lenker an SQ_Steer, Bremsscheiben an den Laufrädern). Die Griff-Anker
# gehören zur Lenker-Variante, weil jede Lenkerform die Hände woanders hinsetzt.
# Rein kosmetisch (docs/charakter.md §0): die Wahl ändert nie Physik/Wertung — die hängt am
# Stall-Radtyp (core/constants.py BikeType), nicht am Aussehen.

import json
import math

import bmesh
import bpy
from mathutils import Matrix, Vector

COLLECTION = "SQ_Bike_Gravel"
TAU = 2 * math.pi

# Rahmengeometrie Gravel Größe M (typische Herstellerwerte), alles in Metern/Grad.
G = {
    "wheel_r": 0.350,         # 700×40c: 622-mm-Felge + 2×40 mm Reifen ≈ 702 mm Ø
    "bb_drop": 0.070,
    "chainstay": 0.425,
    "wheelbase": 1.040,
    "stack": 0.580,
    "reach": 0.385,
    "head_angle": 71.0,
    "head_len": 0.150,
    "seat_angle": 73.5,
    "seat_len": 0.520,        # Sitzrohr, Mitte Tretlager → Oberkante
    "saddle_h": 0.710,        # Tretlager → Sattel-Oberkante entlang der Sitzrohrachse
    "crank": 0.1725,
    "spacer": 0.035,
    "stem": 0.090,
    "stem_angle": -6.0,
    "rear_hub_half": 0.071,   # 142 mm Steckachse
    "front_hub_half": 0.050,  # 100 mm
}

VARIANTS = {
    "bar": ("drop", "flat", "riser", "bullhorn"),
    "brake": ("disc", "rim"),
}
VARIANTS["wheel"] = ("deep", "shallow", "classic")   # Hochprofil · Alu-Flachprofil · Kastenfelge
VARIANTS["tire"] = ("slick", "gravel", "knobby")
DEFAULT = {"bar": "drop", "brake": "disc", "wheel": "deep", "tire": "gravel"}

PIVOTS = {}  # Objektname → Welt-Drehpunkt (Ruhelage), für die Eltern-relative Platzierung


# ---------------------------------------------------------------- Materialien

def _lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _hex(h):
    h = h.lstrip("#")
    return tuple(_lin(int(h[i:i + 2], 16) / 255) for i in (0, 2, 4))


def _socket(node, *names):
    # Über Identifier statt Anzeigename — robust gegen eine lokalisierte Blender-Oberfläche.
    return next((s for s in node.inputs if s.identifier in names or s.name in names), None)


def material(name, color, metallic=0.0, roughness=0.5, emission=0.0):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    if not getattr(mat, "use_nodes", True):
        mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    rgb = _hex(color)
    _socket(bsdf, "Base Color").default_value = (*rgb, 1.0)
    _socket(bsdf, "Metallic").default_value = metallic
    _socket(bsdf, "Roughness").default_value = roughness
    em = _socket(bsdf, "Emission Color", "Emission")
    if em is not None:
        em.default_value = (*rgb, 1.0) if emission else (0.0, 0.0, 0.0, 1.0)
    st = _socket(bsdf, "Emission Strength")
    if st is not None:
        st.default_value = emission
    mat.diffuse_color = (*rgb, 1.0)
    return mat


# ---------------------------------------------------------------- Geometrie-Helfer

class Part:
    """Ein Mesh-Objekt im Aufbau: Geometrie in Weltkoordinaten rein, lokal um `pivot` gespeichert."""

    def __init__(self, name, pivot):
        self.name = name
        self.pivot = Vector(pivot)
        self.bm = bmesh.new()
        self.mats = []

    def local(self, p):
        return Vector(p) - self.pivot

    def tag(self, faces, mat):
        if mat not in self.mats:
            self.mats.append(mat)
        idx = self.mats.index(mat)
        for f in faces:
            f.material_index = idx


def Y(p, y):
    return Vector((p[0], y, p[2]))


def _faces(verts):
    return {f for v in verts for f in v.link_faces}


def tube(part, p1, p2, r1, r2=None, mat=None, segs=12, caps=True):
    a, b = part.local(p1), part.local(p2)
    d = b - a
    rot = Vector((0.0, 0.0, 1.0)).rotation_difference(d.normalized()).to_matrix().to_4x4()
    ret = bmesh.ops.create_cone(
        part.bm, cap_ends=caps, cap_tris=False, segments=segs,
        radius1=r1, radius2=r1 if r2 is None else r2, depth=d.length,
        matrix=Matrix.Translation((a + b) / 2) @ rot,
    )
    part.tag(_faces(ret["verts"]), mat)


def box(part, center, size, mat, rot=None):
    m = Matrix.Translation(part.local(center)) @ (rot or Matrix.Identity(4)) @ Matrix.Diagonal((*size, 1.0))
    ret = bmesh.ops.create_cube(part.bm, size=1.0, matrix=m)
    part.tag(_faces(ret["verts"]), mat)


def stripe(part, p1, p2, r, mat, where, width=0.004, t=0.0015):
    """Schmaler Zierstreifen auf einem Rohr (Radius r) entlang p1→p2.

    where = +1/-1: auf der linken/rechten Flanke (±Y) — sichtbar in der Seitenansicht;
    where = "top": auf der Oberseite — sichtbar von schräg oben, also auf der Karte.
    """
    a, b = Vector(p1), Vector(p2)
    d = (b - a).normalized()
    rot = Vector((0.0, 0.0, 1.0)).rotation_difference(d).to_matrix().to_4x4()
    if where == "top":
        off, size = d.cross(Vector((0.0, 1.0, 0.0))).normalized() * (r + t / 2), (t, width, (b - a).length)
    else:
        off, size = Vector((0.0, where * (r + t / 2), 0.0)), (width, t, (b - a).length)
    box(part, (a + b) / 2 + off, size, mat, rot=rot)


# Rotationsflächen drehen um die Rad-/Tretlagerachse (Welt-Y). Profil-Punkte (r, z):
# z > 0 = links (+Y), z < 0 = Antriebsseite. Lokal (x, y, z) → Welt (x, z, -y).
AXIS_Y = Matrix.Rotation(math.radians(-90), 4, "X")


def wheel_point(center, r, angle, z=0.0):
    """Weltpunkt in der Radebene um `center` — dieselbe Abbildung wie lathe()."""
    return Vector(center) + Vector((r * math.cos(angle), z, -r * math.sin(angle)))


def lathe(part, center, profile, mat, segs=40, a0=0.0, a1=TAU, bump=None):
    """bump(i, j) → radialer Zusatz für Segment i / Profilpunkt j (Reifenstollen)."""
    m = Matrix.Translation(part.local(center)) @ AXIS_Y
    full = abs((a1 - a0) - TAU) < 1e-9
    rings = []
    for i in range(segs if full else segs + 1):
        a = a0 + (a1 - a0) * i / segs
        ca, sa = math.cos(a), math.sin(a)
        rings.append([part.bm.verts.new(m @ Vector(((r + (bump(i, j) if bump else 0.0)) * ca,
                                                    (r + (bump(i, j) if bump else 0.0)) * sa, z)))
                      for j, (r, z) in enumerate(profile)])
    faces = []
    n = len(profile)
    for i in range(segs):
        ra, rb = rings[i], rings[(i + 1) % len(rings)]
        for j in range(n):
            k = (j + 1) % n
            faces.append(part.bm.faces.new((ra[j], rb[j], rb[k], ra[k])))
    if not full:
        faces.append(part.bm.faces.new(rings[0]))
        faces.append(part.bm.faces.new(list(reversed(rings[-1]))))
    part.tag(faces, mat)


def circle(big_r, r, n=10):
    return [(big_r + r * math.cos(TAU * i / n), r * math.sin(TAU * i / n)) for i in range(n)]


def ring(r0, r1, z, t):
    return [(r0, z - t / 2), (r1, z - t / 2), (r1, z + t / 2), (r0, z + t / 2)]


def bent_tube(part, coll, points, radius, mat, cyclic=False):
    """Gebogenes Rohr entlang einer Punktfolge (Kurve mit Bevel → Mesh)."""
    cu = bpy.data.curves.new(part.name + "_tmp", "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = radius
    cu.bevel_resolution = 2
    cu.use_fill_caps = not cyclic
    sp = cu.splines.new("POLY")
    sp.points.add(len(points) - 1)
    for pt, p in zip(sp.points, points):
        pt.co = (*part.local(p), 1.0)
    sp.use_cyclic_u = cyclic
    tmp = bpy.data.objects.new(cu.name, cu)
    coll.objects.link(tmp)
    bpy.context.view_layer.update()
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(tmp, do_unlink=True)
    bpy.data.curves.remove(cu)
    part.bm.faces.ensure_lookup_table()
    n0 = len(part.bm.faces)
    part.bm.from_mesh(me)
    bpy.data.meshes.remove(me)
    part.bm.faces.ensure_lookup_table()
    part.tag(part.bm.faces[n0:], mat)


# ---------------------------------------------------------------- Objekte

def place(ob, world, parent):
    """Ruhelage ohne Rotationen: lokale Position = Welt-Drehpunkt minus Eltern-Drehpunkt."""
    ob.parent = parent
    ob.location = Vector(world) - (PIVOTS[parent.name] if parent else Vector())
    PIVOTS[ob.name] = Vector(world)


def finish(part, coll, parent):
    bm = part.bm
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new(part.name)
    bm.to_mesh(me)
    bm.free()
    for poly in me.polygons:
        poly.use_smooth = True
    if hasattr(me, "set_sharp_from_angle"):
        me.set_sharp_from_angle(angle=math.radians(40))
    for mat in part.mats:
        me.materials.append(mat)
    ob = bpy.data.objects.new(part.name, me)
    coll.objects.link(ob)
    place(ob, part.pivot, parent)
    return ob


def anchor(name, coll, world, parent):
    ob = bpy.data.objects.new(name, None)
    ob.empty_display_type = "SPHERE"
    ob.empty_display_size = 0.02
    coll.objects.link(ob)
    place(ob, world, parent)
    return ob


def reset_collection(name):
    old = bpy.data.collections.get(name)
    if old is not None:
        for ob in list(old.all_objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        bpy.data.collections.remove(old)
    for me in [m for m in bpy.data.meshes if m.users == 0 and m.name.startswith("SQ_")]:
        bpy.data.meshes.remove(me)
    coll = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(coll)
    return coll


# ---------------------------------------------------------------- Rad-Teile

def geometry_points():
    R = G["wheel_r"]
    bb = Vector((0.0, 0.0, R - G["bb_drop"]))
    ra = Vector((-math.sqrt(G["chainstay"] ** 2 - G["bb_drop"] ** 2), 0.0, R))
    fa = Vector((ra.x + G["wheelbase"], 0.0, R))
    ht_top = Vector((G["reach"], 0.0, bb.z + G["stack"]))
    ha = math.radians(G["head_angle"])
    steer_down = Vector((math.cos(ha), 0.0, -math.sin(ha)))
    sa = math.radians(G["seat_angle"])
    seat_dir = Vector((-math.cos(sa), 0.0, math.sin(sa)))
    stem_base = ht_top - steer_down * (G["spacer"] + 0.02)
    stem_rad = math.radians(90 - G["head_angle"] + G["stem_angle"])
    return {
        "bb": bb, "ra": ra, "fa": fa, "ht_top": ht_top,
        "ht_bot": ht_top + steer_down * G["head_len"],
        "steer_down": steer_down, "seat_dir": seat_dir, "stem_base": stem_base,
        "bar": stem_base + Vector((math.cos(stem_rad), 0.0, math.sin(stem_rad))) * G["stem"],
        "saddle_top": bb + seat_dir * G["saddle_h"],
    }


def build_saddle(part, top, M):
    stations = [(-0.135, 0.064), (-0.115, 0.071), (-0.085, 0.071), (-0.05, 0.058),
                (-0.01, 0.038), (0.04, 0.024), (0.09, 0.019), (0.13, 0.014)]

    def section(w):
        return [(-w, -0.010), (-0.92 * w, 0.004), (-0.5 * w, 0.010), (0.0, 0.011),
                (0.5 * w, 0.010), (0.92 * w, 0.004), (w, -0.010), (0.5 * w, -0.016), (-0.5 * w, -0.016)]

    zc = top.z - 0.011
    rings = [[part.bm.verts.new(part.local((top.x + x, y, zc + z))) for y, z in section(w)]
             for x, w in stations]
    faces = []
    for a, b in zip(rings, rings[1:]):
        for j in range(len(a)):
            k = (j + 1) % len(a)
            faces.append(part.bm.faces.new((a[j], b[j], b[k], a[k])))
    faces.append(part.bm.faces.new(rings[0]))
    faces.append(part.bm.faces.new(list(reversed(rings[-1]))))
    part.tag(faces, M["black"])
    for s in (-1, 1):
        back = (top.x - 0.07, s * 0.022, top.z - 0.030)
        front = (top.x + 0.07, s * 0.012, top.z - 0.028)
        tube(part, back, front, 0.0035, mat=M["metal"], segs=6)
        tube(part, back, (top.x - 0.095, s * 0.030, top.z - 0.018), 0.0035, mat=M["metal"], segs=6)
        tube(part, front, (top.x + 0.10, s * 0.010, top.z - 0.018), 0.0035, mat=M["metal"], segs=6)
    box(part, (top.x, 0.0, top.z - 0.034), (0.035, 0.05, 0.014), M["black"])


def build_frame(P, M, coll, root):
    f = Part("SQ_Frame", (0.0, 0.0, 0.0))
    bb, ra, sd, sdir = P["bb"], P["ra"], P["steer_down"], P["seat_dir"]
    tube(f, Y(bb, -0.043), Y(bb, 0.043), 0.024, mat=M["paint"], segs=16)      # Tretlagergehäuse
    st_top = bb + sdir * G["seat_len"]
    tube(f, bb, st_top, 0.019, 0.016, mat=M["paint"])                            # Sitzrohr
    tt_a, tt_b = bb + sdir * 0.50, P["ht_top"] + sd * 0.025
    tube(f, tt_a, tt_b, 0.016, 0.018, mat=M["paint"])                            # Oberrohr
    dt_a, dt_b = bb + Vector((0.015, 0.0, 0.010)), P["ht_bot"] - sd * 0.03
    tube(f, dt_a, dt_b, 0.025, 0.021, mat=M["paint"])                            # Unterrohr
    # Cyan-Streifen: Unterrohr-Flanken zum Steuerrohr hin (wie im Referenzbild) und oben
    # aufs Oberrohr — der eine Akzent, den man aus der schrägen Karten-Kamera sicher sieht.
    for s in (-1, 1):
        stripe(f, dt_a.lerp(dt_b, 0.62), dt_a.lerp(dt_b, 0.93), 0.0222, M["neon"], s, width=0.005)
    stripe(f, tt_a.lerp(tt_b, 0.12), tt_a.lerp(tt_b, 0.86), 0.0172, M["neon"], "top")
    tube(f, P["ht_top"] - sd * 0.010, P["ht_bot"] + sd * 0.012, 0.020, 0.025, mat=M["paint"], segs=16)  # Steuerrohr, konisch
    for s in (-1, 1):
        tube(f, bb + Vector((0.03, s * 0.035, 0.0)), Y(ra, s * 0.066), 0.012, 0.009, mat=M["paint"], segs=10)  # Kettenstreben
        tube(f, Y(bb + sdir * 0.42, s * 0.012), Y(ra, s * 0.066), 0.010, 0.008, mat=M["paint"], segs=10)      # tiefe Sitzstreben
        box(f, Y(ra, s * 0.068), (0.035, 0.008, 0.030), M["paint"])                                          # Ausfallenden
    tube(f, st_top - sdir * 0.012, st_top + sdir * 0.008, 0.0185, mat=M["black"])                 # Sattelklemme
    tube(f, st_top - sdir * 0.02, P["saddle_top"] - sdir * 0.035, 0.0136, mat=M["black"])         # Sattelstütze 27,2
    build_saddle(f, P["saddle_top"], M)
    box(f, bb + sdir * 0.17 + Vector((0.02, -0.04, 0.0)), (0.05, 0.012, 0.02), M["black"])        # Umwerfer
    ob = finish(f, coll, root)
    st = P["saddle_top"]
    anchor("SQ_Anchor_Saddle", coll, (st.x - 0.075, 0.0, st.z), ob)   # Sitzknochen-Auflage
    return ob


def build_steer(P, M, coll, root):
    s = Part("SQ_Steer", P["ht_bot"])
    sd, fa = P["steer_down"], P["fa"]
    crown = P["ht_bot"] + sd * 0.018
    tube(s, P["ht_bot"], P["ht_top"] - sd * (G["spacer"] + 0.045), 0.0143, mat=M["black"])   # Gabelschaft
    tube(s, P["ht_top"] - sd * 0.002, P["ht_top"] - sd * G["spacer"], 0.0185, mat=M["black"])  # Spacer
    tube(s, Y(crown, -0.052), Y(crown, 0.052), 0.021, mat=M["paint"], segs=14)                # Gabelkrone
    for side in (-1, 1):
        a, b = Y(crown, side * 0.045), Y(fa, side * 0.053)
        tube(s, a, b, 0.017, 0.011, mat=M["paint"])                                             # Gabelscheide
        stripe(s, a.lerp(b, 0.22), a.lerp(b, 0.72), 0.0145, M["neon"], side)                     # Cyan-Streifen außen
        box(s, Y(fa, side * 0.055), (0.03, 0.008, 0.03), M["paint"])
    tube(s, P["stem_base"] + sd * 0.02, P["stem_base"] - sd * 0.022, 0.019, mat=M["black"])     # Vorbau-Schaftklemme
    tube(s, P["stem_base"], P["bar"], 0.017, 0.016, mat=M["black"], segs=10)                     # Vorbau
    tube(s, Y(P["bar"], -0.025), Y(P["bar"], 0.025), 0.021, mat=M["black"])                      # Lenkerklemme
    return finish(s, coll, root)


# ---------------------------------------------------------------- Lenker-Varianten
# Jede Funktion baut eine Lenkerform um die Klemmung `bar` und liefert die Griffpunkte
# (Weltkoordinaten der Handauflage) für links/rechts.

def mirrored(half):
    """Halbe Lenkerlinie (Mitte → links, +Y) zu einem durchgehenden Zug links → rechts."""
    left = [Vector(p) for p in half]
    right = [Vector((p.x, -p.y, p.z)) for p in left]
    return list(reversed(left)) + right[1:]


def bar_drop(part, coll, bar, M):
    """Gravel-Drop mit Flare: Oberlenker → Schulter → Unterlenker, Schalt-/Bremsgriffe."""
    bx, bz = bar.x, bar.z
    half = [(bx, 0.0, bz), (bx, 0.17, bz)]
    rb = 0.035
    for k in range(1, 7):  # Schulter: Bogen in der Draufsicht nach vorn
        phi = math.pi - (math.pi / 2) * k / 6
        half.append((bx + rb + rb * math.cos(phi), 0.17 + rb * math.sin(phi), bz - 0.008 * k / 6))
    rd, cx, cz = 0.052, bx + rb, bz - 0.008 - 0.052
    for k in range(1, 11):  # Unterlenker-Bogen in der Seitenansicht, leicht ausgestellt
        th = math.pi / 2 - math.pi * k / 10
        half.append((cx + rd * math.cos(th), 0.205 + 0.017 * k / 10, cz + rd * math.sin(th)))
    half.append((bx - 0.045, 0.226, bz - 0.118))
    bent_tube(part, coll, mirrored(half), 0.0125, M["black"])
    pitch = Matrix.Rotation(math.radians(-15), 4, "Y")
    for side in (-1, 1):
        box(part, (bx + 0.060, side * 0.205, bz + 0.012), (0.060, 0.026, 0.030), M["black"], rot=pitch)
        tube(part, (bx + 0.088, side * 0.207, bz + 0.002), (bx + 0.075, side * 0.215, bz - 0.095),
             0.0055, mat=M["black"], segs=6)
    return {s: (bx + 0.060, k * 0.205, bz + 0.030) for s, k in (("L", 1), ("R", -1))}


def bar_straight(part, coll, bar, M, half_w, rise, sweep_deg):
    """Flat-/Riser-Lenker: gerade Mitte, Rise per Smoothstep, Backsweep zu den Enden,
    Gummigriffe außen und Flatbar-Bremshebel davor."""
    bx, bz = bar.x, bar.z

    def pt(y):
        a = abs(y)
        t = min(1.0, max(0.0, (a - 0.06) / 0.12))
        return Vector((bx - max(0.0, a - 0.10) * math.tan(math.radians(sweep_deg)), y,
                       bz + rise * t * t * (3 - 2 * t)))

    half = [pt(half_w * i / 12) for i in range(13)]
    bent_tube(part, coll, mirrored(half), 0.011, M["black"])
    grips = {}
    for side, tag in ((1, "L"), (-1, "R")):
        g0, g1 = pt(side * (half_w - 0.13)), pt(side * (half_w + 0.004))
        tube(part, g0, g1, 0.016, mat=M["rubber"], segs=10)                       # Griff
        ly = side * (half_w - 0.15)
        lc = pt(ly)
        tube(part, lc - Vector((0, 0.009, 0)), lc + Vector((0, 0.009, 0)), 0.017, mat=M["black"], segs=10)  # Hebelschelle
        tube(part, lc + Vector((0.018, 0.0, -0.004)), pt(ly + side * 0.085) + Vector((0.034, 0.0, -0.012)),
             0.0045, mat=M["black"], segs=6)                                     # Bremshebel vor dem Griff
        grips[tag] = (g0 + g1) / 2 + Vector((0.0, 0.0, 0.017))
    return grips


def bar_bullhorn(part, coll, bar, M):
    """Bullhorn (Fixie/Zeitfahr-Look): gerade Mitte, Hörner nach vorn und leicht hoch."""
    bx, bz = bar.x, bar.z
    half = [(bx, 0.0, bz), (bx, 0.15, bz)]
    rb = 0.045
    for k in range(1, 7):
        phi = math.pi - (math.pi / 2) * k / 6
        half.append((bx + rb + rb * math.cos(phi), 0.15 + rb * math.sin(phi), bz))
    for k in range(1, 6):  # Horn: nach vorn, zum Ende hin ansteigend
        t = k / 5
        half.append((bx + rb + 0.13 * t, 0.195 + 0.006 * t, bz + 0.035 * t * t))
    bent_tube(part, coll, mirrored(half), 0.0125, M["black"])
    return {s: (bx + 0.13, k * 0.198, bz + 0.032) for s, k in (("L", 1), ("R", -1))}


def build_bars(P, M, coll, steer):
    builders = {
        "drop": lambda p, b: bar_drop(p, coll, b, M),
        "flat": lambda p, b: bar_straight(p, coll, b, M, half_w=0.34, rise=0.0, sweep_deg=9),
        "riser": lambda p, b: bar_straight(p, coll, b, M, half_w=0.38, rise=0.03, sweep_deg=9),
        "bullhorn": lambda p, b: bar_bullhorn(p, coll, b, M),
    }
    for name in VARIANTS["bar"]:
        part = Part(f"SQ_V_bar_{name}", P["bar"])
        grips = builders[name](part, P["bar"])
        ob = finish(part, coll, steer)
        for tag, p in grips.items():
            anchor(f"SQ_Anchor_Grip_{tag}_{name}", coll, p, ob)


# ---------------------------------------------------------------- Bremsen-Varianten

def rim_caliper(part, axle, toward, M):
    """Seitenzug-Felgenbremse: Körper knapp über dem Reifen auf der Linie Achse → `toward`,
    Arme links/rechts um den Reifen bis zur Felgenflanke, Beläge tangential."""
    d = (Vector(toward) - Vector(axle)).normalized()
    t = Vector((d.z, 0.0, -d.x))  # Tangente in der Radebene
    body = Vector(axle) + d * 0.372
    pad = Vector(axle) + d * 0.293
    box(part, body, (0.030, 0.056, 0.022), M["black"], rot=Vector((0.0, 0.0, 1.0)).rotation_difference(d).to_matrix().to_4x4())
    pad_rot = Vector((0.0, 0.0, 1.0)).rotation_difference(t).to_matrix().to_4x4()
    for s in (-1, 1):
        tube(part, Y(body, s * 0.026), Y(pad + d * 0.006, s * 0.019), 0.0045, mat=M["black"], segs=6)
        box(part, Y(pad, s * 0.0168), (0.008, 0.005, 0.036), M["rubber"], rot=pad_rot)


def build_brakes(P, M, coll, steer, frame, wheel_f, wheel_r):
    fa, ra, sd = P["fa"], P["ra"], P["steer_down"]
    # Scheibe: Sättel links (Flat-Mount), Scheiben drehen mit dem Laufrad.
    for tag, axle, ang, parent, zc in (("F", fa, -115, steer, 0.052), ("R", ra, 15, frame, 0.055)):
        p = wheel_point(axle, 0.08, math.radians(ang), zc)
        cal = Part(f"SQ_V_brake_disc_{tag}", p)
        box(cal, p, (0.045, 0.02, 0.025), M["black"])
        finish(cal, coll, parent)
    for tag, axle, wheel, zd in (("F", fa, wheel_f, 0.045), ("R", ra, wheel_r, 0.052)):
        rotor = Part(f"SQ_V_brake_disc_rotor{tag}", axle)
        lathe(rotor, axle, ring(0.064, 0.080, zd, 0.0018), M["metal"], segs=24)
        for k in range(6):
            a = TAU * k / 6
            tube(rotor, wheel_point(axle, 0.020, a, zd), wheel_point(axle, 0.066, a + 0.25, zd), 0.0035, mat=M["black"], segs=4)
        finish(rotor, coll, wheel)
    # Felge: vorn an der Gabelkrone, hinten an einer Brücke zwischen den Sitzstreben.
    crown = P["ht_bot"] + sd * 0.018
    front = Part("SQ_V_brake_rim_F", crown)
    rim_caliper(front, fa, crown, M)
    finish(front, coll, steer)
    cluster = P["bb"] + P["seat_dir"] * 0.42
    d = (cluster - ra).normalized()
    bridge = ra + d * 0.385
    rear = Part("SQ_V_brake_rim_R", bridge)
    tube(rear, Y(bridge, -0.023), Y(bridge, 0.023), 0.006, mat=M["paint"], segs=8)   # Bremsbrücke
    rim_caliper(rear, ra, cluster, M)
    finish(rear, coll, frame)


def show_variants(**choice):
    """Blendet je Slot genau eine Variante ein — die Vorschau dessen, was die App tut."""
    sel = {**DEFAULT, **choice}
    for ob in bpy.data.objects:
        parts = ob.name.split("_")
        if ob.name.startswith("SQ_V_"):
            slot, variant = parts[2], parts[3]
        elif ob.name.startswith("SQ_Anchor_Grip_"):
            slot, variant = "bar", parts[4]
        else:
            continue
        hidden = sel[slot] != variant
        ob.hide_viewport = hidden
        ob.hide_render = hidden
    return sel


TIRE_W = 0.040  # Reifenbreite (Gravel 40 mm) — folgt später der Rahmen-Familie


def flange_z(rear):
    return -0.022 if rear else -0.032   # hinten Platz für die Kassette


# Felgen: (Profil (r, z), Material, Speichenzahl, Kreuzung in Löchern, Neon-Bogen (r0, r1, z) | None)
RIMS = {
    "deep": ([(0.311, 0.0115), (0.300, 0.0130), (0.284, 0.0125), (0.270, 0.0085), (0.262, 0.0),
              (0.270, -0.0085), (0.284, -0.0125), (0.300, -0.0130), (0.311, -0.0115)],
             "black", 20, 0, (0.283, 0.294, 0.0127)),
    "shallow": ([(0.311, 0.0115), (0.302, 0.0122), (0.292, 0.0105), (0.287, 0.0),
                 (0.292, -0.0105), (0.302, -0.0122), (0.311, -0.0115)],
                "black", 24, 2, (0.297, 0.305, 0.0123)),
    "classic": ([(0.311, 0.011), (0.301, 0.0115), (0.294, 0.009), (0.292, 0.0),
                 (0.294, -0.009), (0.301, -0.0115), (0.311, -0.011)],
                "metal", 32, 3, None),
}
TIRES = {"slick": 0.0, "gravel": 0.0012, "knobby": 0.0035}  # Stollenhöhe in m


def build_wheel_variants(M, coll, wheels):
    """Felge+Speichen und Reifen als Baukasten-Varianten; wheels = {tag: (Laufrad, Achse, hinten?)}."""
    rt = TIRE_W / 2
    tire_center = 0.311 + rt * 0.95
    for tag, (wheel, axle, rear) in wheels.items():
        c = Vector(axle)
        for name, (profile, mat, n_spokes, cross, neon) in RIMS.items():
            part = Part(f"SQ_V_wheel_{name}_{tag}", c)
            lathe(part, c, profile, M[mat], segs=36)
            inner = min(r for r, _ in profile) + 0.001
            step = TAU / n_spokes
            for i in range(n_spokes):
                a = step * i
                z = 0.032 if i % 2 else flange_z(rear)
                lead = 1 if (i // 2) % 2 else -1            # gekreuzt: abwechselnd vor-/nachlaufend
                tube(part, wheel_point(c, 0.029, a, z), wheel_point(c, inner, a + lead * cross * step / 2, 0.0),
                     0.0011, mat=M["metal"], segs=4, caps=False)
            if neon:
                r0, r1, z0 = neon
                for side in (-1, 1):
                    strip = [(r0, side * z0), (r1, side * (z0 + 0.0004)),
                             (r1, side * (z0 + 0.0014)), (r0, side * (z0 + 0.001))]
                    for k in range(3):
                        a0 = math.radians(20 + 120 * k)
                        lathe(part, c, strip, M["neon"], segs=8, a0=a0, a1=a0 + math.radians(50))
            finish(part, coll, wheel)
        for name, amp in TIRES.items():
            part = Part(f"SQ_V_tire_{name}_{tag}", c)
            prof = circle(tire_center, rt, 10)

            def bump(i, j, amp=amp, name=name, prof=prof):
                r, z = prof[j]
                if not amp or r <= tire_center or i % 2:
                    return 0.0
                if name == "gravel":                     # feine Stollen nur an den Schultern
                    return amp if abs(z) > 0.35 * rt else amp * 0.25
                return amp                              # Stollenreifen: grobe Blöcke rundum
            lathe(part, c, prof, M["rubber"], segs=36 if name == "slick" else 72, bump=bump)
            finish(part, coll, wheel)


def build_wheel(name, center, hub_half, M, coll, parent, rear):
    """Laufrad-Grundkörper (Nabe, Flansche, Kassette) — Felge+Speichen und Reifen sind
    Baukasten-Varianten (build_wheel_variants), die als Kinder mitdrehen."""
    w = Part(name, center)
    c = Vector(center)
    tube(w, c + Vector((0, -hub_half, 0)), c + Vector((0, hub_half, 0)), 0.019, mat=M["black"], segs=14)  # Nabe
    for z in (0.032, flange_z(rear)):
        lathe(w, c, ring(0.016, 0.030, z, 0.003), M["black"], segs=16)
    if rear:                                                                          # Kassette (dreht mit dem Hinterrad)
        prof, z = [(0.016, -0.024)], -0.024
        for r in (0.062, 0.054, 0.047, 0.040, 0.034, 0.029, 0.025):
            prof += [(r, z), (r, z - 0.005)]
            z -= 0.005
        prof.append((0.016, z))
        lathe(w, c, prof, M["metal"], segs=24)
    return finish(w, coll, parent)


def build_crank(P, M, coll, root):
    bb, L = P["bb"], G["crank"]
    k = Part("SQ_Crank", bb)
    tube(k, Y(bb, -0.072), Y(bb, 0.072), 0.012, mat=M["metal"])                     # Achse
    lathe(k, bb, ring(0.080, 0.093, -0.052, 0.003), M["black"], segs=36)             # 46er (Teilkreis = Z·12,7 mm/2π)
    lathe(k, bb, ring(0.050, 0.061, -0.045, 0.003), M["metal"], segs=24)             # 30er
    for i in range(4):                                                                # Spider
        a = math.radians(45 + 90 * i)
        tube(k, wheel_point(bb, 0.016, a, -0.05), wheel_point(bb, 0.084, a, -0.05), 0.0065, 0.005, mat=M["black"], segs=6)
    for side, sign in ((-1, 1), (1, -1)):  # rechts (Antrieb, -Y) nach vorn, links nach hinten
        end = bb + Vector((sign * L, 0.0, 0.0))
        tube(k, Y(bb, side * 0.075), Y(end, side * 0.075), 0.016, 0.011, mat=M["black"], segs=8)
        tube(k, Y(end, side * 0.075), Y(end, side * 0.082), 0.006, mat=M["metal"], segs=8)
    ob = finish(k, coll, root)
    for side, sign, tag in ((-1, 1, "R"), (1, -1, "L")):
        center = bb + Vector((sign * L, side * 0.115, 0.0))
        pd = Part(f"SQ_Pedal_{tag}", center)
        box(pd, center, (0.080, 0.066, 0.018), M["black"])
        box(pd, center + Vector((0.0, 0.0, 0.0095)), (0.050, 0.050, 0.002), M["metal"])  # Trittplatte
        pob = finish(pd, coll, ob)
        anchor(f"SQ_Anchor_Pedal_{tag}", coll, center + Vector((0.0, 0.0, 0.012)), pob)
    return ob


def build_chain(P, M, coll, root):
    bb, ra = P["bb"], P["ra"]
    c = Part("SQ_Chain", (0.0, 0.0, 0.0))
    y, rr = -0.051, 0.011
    up = Vector((ra.x + 0.008, y, ra.z - 0.062))   # obere Schaltwerksrolle
    lp = Vector((ra.x + 0.028, y, ra.z - 0.118))   # untere
    pts = []
    for i in range(9):    # Ritzel oben → hinten herum
        th = math.radians(90 + 160 * i / 8)
        pts.append((ra.x + 0.047 * math.cos(th), y, ra.z + 0.047 * math.sin(th)))
    pts.append((up.x + rr, y, up.z))
    for i in range(4):    # untere Rolle hinten → unten
        th = math.radians(180 + 90 * i / 3)
        pts.append((lp.x + rr * math.cos(th), y, lp.z + rr * math.sin(th)))
    for i in range(11):   # Kettenblatt unten → vorn herum → oben
        th = math.radians(-90 + 180 * i / 10)
        pts.append((bb.x + 0.093 * math.cos(th), y, bb.z + 0.093 * math.sin(th)))
    bent_tube(c, coll, pts, 0.0035, M["metal"], cyclic=True)
    for p in (up, lp):
        lathe(c, p, ring(0.003, rr, 0.0, 0.004), M["black"], segs=16)
    d = lp - up
    cage_rot = Vector((0.0, 0.0, 1.0)).rotation_difference(d.normalized()).to_matrix().to_4x4()
    box(c, Y((up + lp) / 2, -0.058), (0.022, 0.004, d.length + 0.03), M["black"], rot=cage_rot)
    tube(c, (ra.x - 0.005, -0.075, ra.z - 0.008), (up.x - 0.004, -0.062, up.z + 0.012), 0.011, 0.009, mat=M["black"], segs=8)
    box(c, (ra.x, -0.072, ra.z - 0.010), (0.02, 0.006, 0.03), M["black"])            # Schaltauge
    return finish(c, coll, root)


def tri_count(ob):
    if ob.type != "MESH":
        return 0
    ob.data.calc_loop_triangles()
    return len(ob.data.loop_triangles)


def build():
    PIVOTS.clear()
    coll = reset_collection(COLLECTION)
    M = {
        "paint": material("SQ_Paint", "#1b1d22", 0.35, 0.38),
        "black": material("SQ_Black", "#0b0c0e", 0.10, 0.55),
        "rubber": material("SQ_Rubber", "#121212", 0.0, 0.90),
        "metal": material("SQ_Metal", "#4a4e57", 0.85, 0.30),
        "neon": material("SQ_Neon", "#34d9ff", 0.0, 0.40, emission=2.5),
    }
    P = geometry_points()
    root = bpy.data.objects.new("SQ_Bike", None)
    root.empty_display_type = "ARROWS"
    root.empty_display_size = 0.3
    coll.objects.link(root)
    place(root, (0.0, 0.0, 0.0), None)
    root["sq_geometry"] = json.dumps(G)
    root["sq_variants"] = json.dumps({"slots": VARIANTS, "default": DEFAULT})
    frame = build_frame(P, M, coll, root)
    steer = build_steer(P, M, coll, root)
    wheel_f = build_wheel("SQ_Wheel_F", P["fa"], G["front_hub_half"], M, coll, steer, rear=False)
    wheel_r = build_wheel("SQ_Wheel_R", P["ra"], G["rear_hub_half"], M, coll, root, rear=True)
    build_wheel_variants(M, coll, {"F": (wheel_f, P["fa"], False), "R": (wheel_r, P["ra"], True)})
    build_bars(P, M, coll, steer)
    build_brakes(P, M, coll, steer, frame, wheel_f, wheel_r)
    build_crank(P, M, coll, root)
    build_chain(P, M, coll, root)
    anchor("SQ_Anchor_BB", coll, P["bb"], root)
    tris = {ob.name: tri_count(ob) for ob in coll.objects if ob.type == "MESH"}
    show_variants()
    # Dreiecke eines Rads mit Standard-Ausstattung (was die App tatsächlich zeichnet)
    shown = sum(n for name, n in tris.items() if not bpy.data.objects[name].hide_render)
    return {"objects": len(coll.objects), "tris": tris, "tris_default_bike": shown}


if __name__ == "__main__":
    print(json.dumps(build(), indent=1))
