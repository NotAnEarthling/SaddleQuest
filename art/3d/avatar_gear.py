# Zubehör des 3D-Karten-Avatars: Helme, Brillen, Schuhe (Item-IDs aus src/saddlequest/
# cosmetics.py). Ausführen NACH avatar_body.py, avatar_clothes.py, avatar_head.py:
#   p = r"C:\Users\enils\Desktop\Fahrrad RPG\art\3d\avatar_gear.py"
#   exec(compile(open(p, encoding="utf-8").read(), p, "exec"), {"__name__": "__main__"})
#
# Benennung SQ_G_<item>_<g> (z. B. SQ_G_helmet_aero_M). Helme/Brillen hängen starr am
# Kopfknochen, Schuhe an Fuß-/Ballenknochen. Materialien tragen eine Rolle
# (mat["sq_role"]: main / second / accent / sole / lens / frame / strap), die die App mit
# Paletten-Farben belegt. „Aero-Helm Gold“ / „Verspiegelt“ teilen sich das Mesh und
# unterscheiden sich nur im Material.
#
# v2 (Feedback 02.10.2026: Helme „komisch“, Brillen nicht zu finden, Schuhe offen/klobig):
# - Helm-Schale als Raster vom GLATTEN Helmrand bis zum Scheitel (statt grob
#   abgeschnittener Kugel mit Sägezahn-Rand), sitzt eine Fingerbreite über den Brauen.
# - Brille: um das Gesicht gewölbt, zu den Schläfen schmaler, Nasenausschnitt,
#   Halbrahmen oben, farbig schimmerndes Glas (auf der dunklen Karte erkennbar).
# - Schuhe: echte geschlossene Schuhform entlang der Fußknochen (Querschnitte Ferse →
#   Spitze), statt abgehobener Low-Poly-Fußhaut.

import json
import math
import os

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else \
    r"C:\Users\enils\Desktop\Fahrrad RPG\art\3d"
COLLECTION = "SQ_Avatar"


def _lib(name):
    g = {"__name__": "lib"}
    p = os.path.join(HERE, name)
    exec(compile(open(p, encoding="utf-8").read(), p, "exec"), g)
    return g


def _lin(h):
    h = h.lstrip("#")
    f = lambda c: c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return tuple(f(int(h[i:i + 2], 16) / 255) for i in (0, 2, 4))


def material(name, role, color, metallic=0.0, roughness=0.5, emission=0.0, alpha=1.0):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    s = {i.identifier: i for i in bsdf.inputs}
    rgb = _lin(color)
    s["Base Color"].default_value = (*rgb, 1.0)
    s["Metallic"].default_value = metallic
    s["Roughness"].default_value = roughness
    s["Emission Color"].default_value = (*rgb, 1.0) if emission else (0.0, 0.0, 0.0, 1.0)
    s["Emission Strength"].default_value = emission
    s["Alpha"].default_value = alpha
    mat.diffuse_color = (*rgb, 1.0)
    mat["sq_role"] = role
    return mat


def _smooth(x, x0, x1):
    t = min(1.0, max(0.0, (x - x0) / (x1 - x0)))
    return t * t * (3 - 2 * t)


def _interp(x, pts):
    for (a0, y0), (a1, y1) in zip(pts, pts[1:]):
        if x <= a1:
            return y0 + (y1 - y0) * (x - a0) / (a1 - a0)
    return pts[-1][1]


def _faces(verts):
    return {f for v in verts for f in v.link_faces}


def tube(bm, p1, p2, r, segs=6):
    a, b = Vector(p1), Vector(p2)
    d = b - a
    rot = Vector((0, 0, 1)).rotation_difference(d.normalized()).to_matrix().to_4x4()
    ret = bmesh.ops.create_cone(bm, cap_ends=True, segments=segs, radius1=r, radius2=r,
                                depth=d.length, matrix=Matrix.Translation((a + b) / 2) @ rot)
    return _faces(ret["verts"])


def solidify(ob, thickness, rim_material=0):
    """Solidify-Modifikator auswerten und als Mesh übernehmen (ohne Operatoren)."""
    mod = ob.modifiers.new("solid", "SOLIDIFY")
    mod.thickness = thickness
    mod.offset = -1.0           # nach innen
    mod.use_rim = True
    mod.material_offset_rim = rim_material
    bpy.context.view_layer.update()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    old = ob.data
    ob.modifiers.remove(mod)
    ob.data = me
    bpy.data.meshes.remove(old)


def rigid_to(ob, rig, weights):
    """Gewichte {Knochen: [(vertex_index, gewicht), …]} oder ein Knochenname (alles 1,0)."""
    if isinstance(weights, str):
        weights = {weights: [(i, 1.0) for i in range(len(ob.data.vertices))]}
    for bone, pairs in weights.items():
        vg = ob.vertex_groups.new(name=bone)
        for i, w in pairs:
            if w > 0.001:
                vg.add([i], w, "REPLACE")
    mod = ob.modifiers.new("Armature", "ARMATURE")
    mod.object = rig
    ob.parent = rig
    ob.matrix_parent_inverse.identity()
    ob.matrix_basis.identity()


# ---------------------------------------------------------------- Kopfmaße

def head_frame(body, eyes, head_lib):
    L = head_lib["head_landmarks"](body)
    F = head_lib["face_landmarks"](body, L)
    me = body.data
    idx = next(i for i, m in enumerate(me.materials) if m and m.name == "SQ_Skin_head")
    vids = {v for p in me.polygons if p.material_index == idx for v in p.vertices}
    co = np.array([me.vertices[i].co[:] for i in vids])
    upper = co[co[:, 2] > F["nose"][2]]                 # Schädel oberhalb der Nase
    ec = np.array([v.co[:] for v in eyes.data.vertices])
    return {
        "L": L, "F": F,
        "half_w": float(np.abs(upper[:, 0]).max()),
        "y_front": float(upper[:, 1].min()), "y_back": float(upper[:, 1].max()),
        "top": L["top"],
        "eye_y": float(ec[:, 1].min()), "eye_z": float(ec[:, 2].mean()),
    }


# ---------------------------------------------------------------- Helme

def helmet(kind, H, body, clothes_lib):
    """Schale als Raster: Azimut (0° Stirn → 180° Hinterkopf) × Zeilen vom glatten Helmrand
    bis zum Scheitel, auf einem an den Kopf angepassten Ellipsoid."""
    yc = (H["y_front"] + H["y_back"]) / 2
    rx = H["half_w"] + 0.027
    ry = (H["y_back"] - H["y_front"]) / 2 + 0.03
    zc = H["eye_z"] - 0.005
    rz = H["top"] - zc + 0.036
    brow = H["eye_z"] + 0.03
    nose_z = H["F"]["nose"][2]
    rim = ((0, brow + 0.024), (45, brow + 0.016), (95, H["eye_z"] + 0.012),
           (140, nose_z + 0.004), (180, nose_z - 0.006))   # eine Fingerbreite über den Brauen

    nu, nv = 48, 12
    bm = bmesh.new()
    rows = []
    for j in range(nv):
        row = []
        for i in range(nu):
            az = 360.0 * i / nu
            a = math.radians(az)
            z_rim = _interp(az if az <= 180 else 360 - az, rim)
            el_rim = math.asin(max(-0.98, min(0.98, (z_rim - zc) / rz)))
            el = el_rim + (math.pi / 2 - el_rim) * j / nv
            row.append(bm.verts.new((rx * math.cos(el) * math.sin(a),
                                     yc - ry * math.cos(el) * math.cos(a),
                                     zc + rz * math.sin(el))))
        rows.append(row)
    crown = bm.verts.new((0.0, yc, zc + rz))
    # Lüftungsschlitze entlang der Rasterspalten: die laufen wie bei echten Helmen fächerförmig
    # von vorn zum Scheitel — quer zum Raster ausgeschnitten wurden sie treppig.
    vent_cols = {round(a / 7.5) for a in (22.5, 45, 135, 157.5)}
    vent_cols |= {nu - c for c in vent_cols}
    vent_faces, band_faces = [], []
    for j in range(nv - 1):
        for i in range(nu):
            k = (i + 1) % nu
            f = bm.faces.new((rows[j][i], rows[j][k], rows[j + 1][k], rows[j + 1][i]))
            if kind in ("road", "pro") and i in vent_cols and 3 <= j <= 9:
                vent_faces.append(f)
            elif kind == "pro" and j == 2 and 5 <= i <= nu - 5:
                band_faces.append(f)               # Pro: Leuchtband als saubere Rasterzeile
    for i in range(nu):
        bm.faces.new((rows[-1][i], rows[-1][(i + 1) % nu], crown))

    if kind == "aero":  # Heckspitze: nach hinten strecken, schmaler und tiefer werden
        for v in bm.verts:
            if v.co.y > yc:
                t = (v.co.y - yc) / ry
                v.co.y = yc + (v.co.y - yc) * 1.55
                v.co.x *= 1.0 - 0.5 * t ** 1.6
                v.co.z -= 0.03 * t ** 2
    clothes_lib["push_out"](bm, body, 0.017)             # Innenschale ≥ 5 mm über dem Kopf

    vents, band = set(vent_faces), set(band_faces)
    for f in bm.faces:
        c = f.calc_center_median()
        f.material_index = 1 if f in band or (abs(c.x) < 0.0075 and (c.z - zc) / rz > 0.3) else 0
    bmesh.ops.delete(bm, geom=list(vents), context="FACES")

    # Kinnriemen (V-förmig: vor und hinter dem Ohr → unters Kinn)
    chin = H["F"]["chin"]
    side_z = _interp(95, rim)
    straps = set()
    for s in (-1, 1):
        under = (s * 0.018, chin[1] + 0.012, chin[2] - 0.006)
        for dy in (-0.02, 0.028):
            straps |= tube(bm, (s * (rx - 0.014), yc + dy, side_z + 0.004), under, 0.0022)
    for f in straps:
        f.material_index = 2
    me = bpy.data.meshes.new(f"helmet_{kind}")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    return me


# ---------------------------------------------------------------- Brillen

def glasses(kind, H):
    """Sportbrille: Glas um das Gesicht gewölbt, zu den Schläfen schmaler, mit Nasen-
    ausschnitt; Halbrahmen oben, Bügel bis zu den Ohren."""
    yc = (H["y_front"] + H["y_back"]) / 2
    r0 = yc - H["eye_y"] + 0.017
    sport = kind == "sport"
    span = math.radians(64 if sport else 78)
    h0 = 0.031 if sport else 0.048
    notch_h = 0.017 if sport else 0.010   # tiefer Nasenausschnitt → liest sich als zwei Gläser
    zc = H["eye_z"] + (0.004 if sport else 0.007)
    na, nh = 28, 6
    bm = bmesh.new()
    rows = []
    for j in range(nh + 1):
        row = []
        for i in range(na + 1):
            a = -span + 2 * span * i / na
            u = a / span
            top = zc + h0 / 2 - 0.002 * u * u
            bottom = top - h0 * (1 - 0.38 * u * u) + notch_h * math.exp(-(u / 0.17) ** 2)
            z = bottom + (top - bottom) * j / nh
            vb = (j / nh) * 2 - 1
            rr = r0 - 0.008 * u * u                      # umgreift das Gesicht
            bow = 0.003 * (1 - vb * vb)                  # vertikale Wölbung
            row.append(bm.verts.new((rr * math.sin(a), yc - (rr + bow) * math.cos(a), z)))
        rows.append(row)
    for j in range(nh):
        for i in range(na):
            bm.faces.new((rows[j][i], rows[j][i + 1], rows[j + 1][i + 1], rows[j + 1][i])).material_index = 0
    frame = set()
    top_edge = [v.co.copy() + Vector((0, 0, 0.0012)) for v in rows[-1]]
    for p, q in zip(top_edge, top_edge[1:]):             # Halbrahmen oben
        frame |= tube(bm, p, q, 0.0024 if sport else 0.0014, segs=5)
    for s, end in ((1, top_edge[-1]), (-1, top_edge[0])):  # Bügel zum Ohr
        ear = Vector((s * (H["half_w"] + 0.005), yc + 0.03, H["eye_z"] - 0.002))
        frame |= tube(bm, end, ear, 0.0019, segs=5)
    for f in frame:
        f.material_index = 1
    me = bpy.data.meshes.new(f"glasses_{kind}")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    return me


# ---------------------------------------------------------------- Schuhe

SHOES = {
    # Sohlendicke, Kragenhöhe, Breitenfaktor, Zehenhöhe, Rundheit des Querschnitts
    # Kragen > avatar_body.ANKLE_Z (0,065): der sichtbare Knöchel muss im Schuh verschwinden
    "shoes_sneaker": {"sole": 0.024, "collar": 0.088, "width": 1.0, "toe_h": 0.05, "round": 2.6},
    "shoes_cycling": {"sole": 0.011, "collar": 0.082, "width": 0.93, "toe_h": 0.042, "round": 3.4},
    "shoes_boa": {"sole": 0.011, "collar": 0.084, "width": 0.95, "toe_h": 0.043, "round": 3.4},
}
_WIDTH = ((0.0, 0.056), (0.15, 0.072), (0.6, 0.1), (0.85, 0.09), (1.0, 0.05))   # Sohlenumriss (m)


def shoe(item, rig):
    """Beide Schuhe als geschlossene Schuhform: Querschnitte (Superellipse) von der Ferse
    bis zur Spitze entlang Fuß-/Ballenknochen, oben eine Öffnung für den Knöchel.
    Liefert (Mesh, Gewichte {Knochen: [(index, gewicht)]})."""
    spec = SHOES[item]
    bm = bmesh.new()
    s_of = {}
    side_of = {}
    for side, sign in (("l", 1), ("r", -1)):
        fb, bb = rig.data.bones[f"foot_{side}"], rig.data.bones[f"ball_{side}"]
        ankle, toe = Vector(fb.head_local), Vector(bb.tail_local)
        d = Vector((toe.x - ankle.x, toe.y - ankle.y, 0.0)).normalized()
        lateral = Vector((-d.y, d.x, 0.0)) * sign
        if lateral.x * sign < 0:
            lateral = -lateral                           # nach außen zeigend
        heel = Vector((ankle.x, ankle.y, 0.0)) - d * 0.075
        tip = Vector((toe.x, toe.y, 0.0)) + d * 0.022
        # Spann (s ≈ 0,4–0,55) bewusst hoch: dort liegt die Vorderseite des Knöchels, die
        # Körperkante (ANKLE_Z) muss überall unter dem Schuhrand verschwinden.
        top_curve = ((0.0, spec["collar"] * 0.85), (0.2, spec["collar"]), (0.4, spec["collar"] * 0.95),
                     (0.55, 0.074), (0.8, spec["toe_h"] + 0.006), (1.0, spec["toe_h"] * 0.6))
        n_sec, n_ring = 18, 16
        rings = []
        for k in range(n_sec + 1):
            s = k / n_sec
            center = heel.lerp(tip, s)
            half = _interp(s, _WIDTH) * spec["width"] / 2
            top = _interp(s, top_curve)
            ring = []
            for m in range(n_ring):
                t = 2 * math.pi * m / n_ring
                c, sn = math.cos(t), math.sin(t)
                ex = 2.0 / spec["round"]
                x = half * math.copysign(abs(c) ** ex, c)
                z = top / 2 + top / 2 * math.copysign(abs(sn) ** ex, sn)
                v = bm.verts.new(center + lateral * x + Vector((0, 0, z)))
                s_of[v], side_of[v] = s, side
                ring.append(v)
            rings.append(ring)
        for k in range(n_sec):
            for m in range(n_ring):
                q = (m + 1) % n_ring
                bm.faces.new((rings[k][m], rings[k][q], rings[k + 1][q], rings[k + 1][m]))
        for ring, s in ((rings[0], 0.0), (rings[-1], 1.0)):   # Ferse und Spitze zu
            cv = bm.verts.new(sum((v.co for v in ring), Vector()) / len(ring))
            s_of[cv], side_of[cv] = s, side
            for m in range(n_ring):
                bm.faces.new((ring[m], ring[(m + 1) % n_ring], cv))
        if item == "shoes_boa":                              # Drehrad außen oben
            s = 0.45
            p = heel.lerp(tip, s) + lateral * (_interp(s, _WIDTH) * spec["width"] / 2 * 0.75) + \
                Vector((0, 0, _interp(s, top_curve) * 0.82))
            for f in tube(bm, p, p + lateral * 0.008, 0.011, segs=10):
                f.material_index = 3
                for v in f.verts:
                    s_of[v], side_of[v] = s, side
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.normal_update()
    opening = []
    for f in bm.faces:
        if f.material_index == 3:
            continue
        c = f.calc_center_median()
        s = sum(s_of[v] for v in f.verts) / len(f.verts)
        if 0.08 < s < 0.34 and f.normal.z > 0.55:
            opening.append(f)                                # Einstieg für den Knöchel
        elif c.z < spec["sole"]:
            f.material_index = 2                             # Sohle
        elif f.normal.z > 0.35 and 0.38 < s < 0.78:
            f.material_index = 1                             # Schnürung / Riemen
        else:
            f.material_index = 0
    bmesh.ops.delete(bm, geom=opening, context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.verts.index_update()
    weights = {}
    for v in bm.verts:   # Ferse/Mittelfuß am Fußknochen, Spitze am Ballen (Zehen knicken mit)
        w_ball = _smooth(s_of[v], 0.62, 0.8)
        side = side_of[v]
        weights.setdefault(f"foot_{side}", []).append((v.index, 1 - w_ball))
        weights.setdefault(f"ball_{side}", []).append((v.index, w_ball))
    me = bpy.data.meshes.new(item)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    return me, weights


# ---------------------------------------------------------------- Aufbau

def gear_materials():
    m = material
    neon = m("SQ_Gear_neon", "accent", "#34d9ff", 0.0, 0.4, emission=3.0)
    strap = m("SQ_Gear_strap", "strap", "#15171c", 0.0, 0.8)
    frame = m("SQ_Gear_frame", "frame", "#0b0c0e", 0.2, 0.35)
    carbon_sole = m("SQ_Gear_sole_carbon", "sole", "#0b0c0e", 0.5, 0.3)
    return {
        "helmet_road": [m("SQ_Gear_helmet_main", "main", "#e9ecf2", 0.1, 0.35), neon, strap],
        "helmet_aero": [m("SQ_Gear_helmet_aero", "main", "#1b1e26", 0.3, 0.25), neon, strap],
        "helmet_aero_gold": [m("SQ_Gear_gold", "main", "#d4a72c", 1.0, 0.18),
                             m("SQ_Gear_neon_gold", "accent", "#f0c23b", 0.0, 0.4, emission=3.0), strap],
        "helmet_pro": [m("SQ_Gear_carbon", "main", "#101217", 0.4, 0.3), neon, strap],
        # Gläser schimmern farbig (leicht emissiv), sonst verschwinden sie auf der dunklen Karte
        "glasses_sport": [m("SQ_Gear_lens_sport", "lens", "#5a3cff", 0.6, 0.08, emission=0.35), frame],
        "glasses_shield": [m("SQ_Gear_lens_shield", "lens", "#1fb6d8", 0.6, 0.06, emission=0.35), frame],
        "glasses_mirror": [m("SQ_Gear_mirror", "lens", "#d9b24a", 1.0, 0.05, emission=0.15), frame],
        "shoes_sneaker": [m("SQ_Gear_shoe_main", "main", "#e6e8ee", 0.0, 0.6),
                          m("SQ_Gear_shoe_second", "second", "#2f6bff", 0.0, 0.6),
                          m("SQ_Gear_sole_white", "sole", "#f4f4f4", 0.0, 0.7)],
        "shoes_cycling": [m("SQ_Gear_shoe_carbon", "main", "#1a1d24", 0.2, 0.35),
                          m("SQ_Gear_shoe_strap", "second", "#3a4256", 0.0, 0.5), carbon_sole],
        "shoes_boa": [m("SQ_Gear_shoe_carbon", "main", "#1a1d24", 0.2, 0.35),
                      m("SQ_Gear_shoe_strap", "second", "#3a4256", 0.0, 0.5), carbon_sole, neon],
    }


HIDES = {"shoes_sneaker": ("foot",), "shoes_cycling": ("foot",), "shoes_boa": ("foot",)}


def build():
    body_lib, clothes_lib, head_lib = _lib("avatar_body.py"), _lib("avatar_clothes.py"), _lib("avatar_head.py")
    coll = bpy.data.collections[COLLECTION]
    mats = gear_materials()
    out = {}
    for tag in body_lib["FIGURES"]:
        rig, body = bpy.data.objects[f"SQ_Rig_{tag}"], bpy.data.objects[f"SQ_Body_{tag}"]
        for ob in [o for o in coll.objects if o.name.startswith("SQ_G_") and o.name.endswith(f"_{tag}")]:
            bpy.data.objects.remove(ob, do_unlink=True)
        H = head_frame(body, bpy.data.objects[f"SQ_Eyes_{tag}"], head_lib)
        meshes, weights = {}, {}
        for kind in ("road", "aero", "pro"):
            meshes[f"helmet_{kind}"] = helmet(kind, H, body, clothes_lib)
        meshes["helmet_aero_gold"] = meshes["helmet_aero"].copy()
        for kind in ("sport", "shield"):
            meshes[f"glasses_{kind}"] = glasses(kind, H)
        meshes["glasses_mirror"] = meshes["glasses_sport"].copy()
        for item in SHOES:
            meshes[item], weights[item] = shoe(item, rig)
        for item, me in meshes.items():
            # Platz für Platz zuweisen — materials.clear() würde alle Flächen auf Index 0 setzen
            for i, mat in enumerate(mats[item]):
                if i < len(me.materials):
                    me.materials[i] = mat
                else:
                    me.materials.append(mat)
            ob = bpy.data.objects.new(f"SQ_G_{item}_{tag}", me)
            me.name = ob.name
            coll.objects.link(ob)
            if item.startswith("helmet"):
                solidify(ob, 0.012, rim_material=2)   # Schnittkante dunkel wie Polster/Riemen
                rigid_to(ob, rig, "head")
            elif item.startswith("glasses"):
                solidify(ob, 0.0018)
                rigid_to(ob, rig, "head")
            else:
                rigid_to(ob, rig, weights[item])
                ob["sq_hides"] = json.dumps(HIDES[item])
            ob.data.calc_loop_triangles()
            out[ob.name] = len(ob.data.loop_triangles)
    return out


if __name__ == "__main__":
    print(json.dumps(build(), indent=1))
