# Zubehör des 3D-Karten-Avatars: Helme, Brillen, Schuhe (Item-IDs aus src/saddlequest/
# cosmetics.py). Ausführen NACH avatar_body.py, avatar_clothes.py, avatar_head.py:
#   p = r"C:\Users\enils\Desktop\Fahrrad RPG\art\3d\avatar_gear.py"
#   exec(compile(open(p, encoding="utf-8").read(), p, "exec"), {"__name__": "__main__"})
#
# Benennung SQ_G_<item>_<g> (z. B. SQ_G_helmet_aero_M). Helme/Brillen hängen starr am
# Kopfknochen; Schuhe entstehen wie Kleidung aus der Körperoberfläche (Fuß) und folgen
# allen Körpertyp-Morphs. Materialien tragen eine Rolle (mat["sq_role"]: main / second /
# accent / sole / lens / frame / strap), die die App mit Paletten-Farben belegt.
# Varianten wie „Aero-Helm Gold“ oder „Verspiegelt“ teilen sich das Mesh und unterscheiden
# sich nur im Material.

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


def _faces(verts):
    return {f for v in verts for f in v.link_faces}


def tube(bm, p1, p2, r, segs=6):
    a, b = Vector(p1), Vector(p2)
    d = b - a
    rot = Vector((0, 0, 1)).rotation_difference(d.normalized()).to_matrix().to_4x4()
    ret = bmesh.ops.create_cone(bm, cap_ends=True, segments=segs, radius1=r, radius2=r,
                                depth=d.length, matrix=Matrix.Translation((a + b) / 2) @ rot)
    return _faces(ret["verts"])


def solidify(ob, thickness):
    """Solidify-Modifikator auswerten und als Mesh übernehmen (ohne Operatoren)."""
    mod = ob.modifiers.new("solid", "SOLIDIFY")
    mod.thickness = thickness
    mod.offset = -1.0           # nach innen
    mod.use_rim = True
    mod.material_offset_rim = 0
    bpy.context.view_layer.update()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    old = ob.data
    ob.modifiers.remove(mod)
    ob.data = me
    bpy.data.meshes.remove(old)


def rigid_to(ob, rig, bone):
    """Starr an einen Knochen (Gewicht 1) — Helm und Brille bewegen sich mit dem Kopf."""
    vg = ob.vertex_groups.new(name=bone)
    vg.add(range(len(ob.data.vertices)), 1.0, "REPLACE")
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
    left, right = ec[ec[:, 0] > 0], ec[ec[:, 0] < 0]
    return {
        "L": L, "F": F,
        "half_w": float(np.abs(upper[:, 0]).max()),
        "y_front": float(upper[:, 1].min()), "y_back": float(upper[:, 1].max()),
        "top": L["top"],
        "eye_x": float((left[:, 0].mean() - right[:, 0].mean()) / 2),
        "eye_y": float(ec[:, 1].min()), "eye_z": float(ec[:, 2].mean()),
    }


# ---------------------------------------------------------------- Helme

def _helmet_line(az, H):
    """Helmrand je Richtung um die Kopfachse (0° Stirn, 90° Ohr, 180° Hinterkopf)."""
    nose_z = H["F"]["nose"][2]
    pts = ((0, nose_z + 0.050), (60, nose_z + 0.045), (100, nose_z + 0.032), (180, nose_z + 0.002))
    for (a0, z0), (a1, z1) in zip(pts, pts[1:]):
        if az <= a1:
            return z0 + (z1 - z0) * (az - a0) / (a1 - a0)
    return pts[-1][1]


def helmet(kind, H, body, clothes_lib, mats):
    yc = (H["y_front"] + H["y_back"]) / 2
    rx, ry = H["half_w"] + 0.024, (H["y_back"] - H["y_front"]) / 2 + 0.026
    zc = H["F"]["nose"][2] + 0.03
    rz = H["top"] - zc + 0.032
    bm = bmesh.new()
    m = Matrix.Translation((0.0, yc, zc)) @ Matrix.Rotation(math.radians(90), 4, "X") @ Matrix.Diagonal((rx, rz, ry, 1.0))
    bmesh.ops.create_uvsphere(bm, u_segments=28, v_segments=18, radius=1.0, matrix=m)
    if kind == "aero":  # Heckspitze: nach hinten strecken, schmaler und tiefer werden
        for v in bm.verts:
            if v.co.y > yc:
                t = (v.co.y - yc) / ry
                v.co.y = yc + (v.co.y - yc) * 1.6
                v.co.x *= 1.0 - 0.5 * t ** 1.6
                v.co.z -= 0.035 * t ** 2
    drop = [v for v in bm.verts
            if v.co.z < _helmet_line(abs(math.degrees(math.atan2(v.co.x, -(v.co.y - yc)))), H)]
    bmesh.ops.delete(bm, geom=drop, context="VERTS")
    clothes_lib["push_out"](bm, body, 0.016)             # Innenschale 4 mm über Kopf/Haaransatz

    # Materialien je Fläche: Mittelstreifen leuchtet, Lüftungsschlitze (road/pro) fliegen raus
    for f in bm.faces:
        f.material_index = 0
    vents = []
    for f in bm.faces:
        c = f.calc_center_median()
        # Winkel in KUGEL-Koordinaten (durch die Radien geteilt): nur dort liegen die
        # Flächenmitten exakt im 12,9°-Raster (±6,4°/19,3°/45°/70,7° …) — am gestauchten
        # Ellipsoid gemessen verschoben sie sich und Streifen/Schlitze trafen nichts.
        phi = math.degrees(math.atan2(c.x / rx, (c.z - zc) / rz))   # 0° = Scheitel
        t = (c.y - yc) / ry
        if abs(phi) < 7.0 and c.z > zc:
            f.material_index = 1                           # Neon-Mittelstreifen
        elif kind in ("road", "pro") and -0.6 < t < 0.55 and any(abs(abs(phi) - a) < 4 for a in (19.3, 45.0, 70.7)):
            vents.append(f)
        elif kind == "pro" and abs(abs(phi) - 82) < 4 and -0.5 < t < 0.6:
            f.material_index = 1                           # Pro: leuchtende Seitenlinien
    bmesh.ops.delete(bm, geom=vents, context="FACES")

    # Kinnriemen (V-förmig: vor und hinter dem Ohr → unters Kinn)
    chin = H["F"]["chin"]
    strap_faces = set()
    for s in (-1, 1):
        under = (s * 0.018, chin[1] + 0.012, chin[2] - 0.006)
        side_z = _helmet_line(95, H) + 0.004
        for dy in (-0.022, 0.03):
            strap_faces |= tube(bm, (s * (rx - 0.012), yc + dy, side_z), under, 0.0022)
    for f in strap_faces:
        f.material_index = 2
    me = bpy.data.meshes.new(f"helmet_{kind}")
    bm.to_mesh(me)
    bm.free()
    for mat in mats:
        me.materials.append(mat)
    for p in me.polygons:
        p.use_smooth = True
    return me


# ---------------------------------------------------------------- Brillen

def glasses(kind, H):
    """Gebogenes Glasband vor den Augen + Bügel bis zu den Ohren."""
    yc = (H["y_front"] + H["y_back"]) / 2
    r = yc - H["eye_y"] + 0.016                          # Abstand Kopfachse → Glas
    span = math.radians(72 if kind == "sport" else 82)
    height = 0.040 if kind == "sport" else 0.056
    zc = H["eye_z"] + (0.003 if kind == "sport" else 0.008)
    bm = bmesh.new()
    na, nh = 22, 4
    rows = []
    for j in range(nh + 1):
        z = zc - height / 2 + height * j / nh
        row = []
        for i in range(na + 1):
            a = -span + 2 * span * i / na
            rr = r - 0.004 * (abs(a) / span) ** 2       # leicht nach hinten gewölbt
            bow = 0.004 * (1 - ((j / nh) * 2 - 1) ** 2)  # vertikale Wölbung
            row.append(bm.verts.new((rr * math.sin(a), yc - (rr + bow) * math.cos(a), z)))
        rows.append(row)
    lens = [bm.faces.new((rows[j][i], rows[j][i + 1], rows[j + 1][i + 1], rows[j + 1][i]))
            for j in range(nh) for i in range(na)]
    for f in lens:
        f.material_index = 0
    frame = set()
    top = [v.co.copy() for v in rows[-1]]
    for p, q in zip(top, top[1:]):                       # Oberrand
        frame |= tube(bm, p, q, 0.0022 if kind == "sport" else 0.0014, segs=5)
    for s, end in ((1, top[-1]), (-1, top[0])):          # Bügel
        ear = Vector((s * (H["half_w"] + 0.004), yc + 0.035, H["eye_z"] - 0.004))
        frame |= tube(bm, end, ear, 0.0018, segs=5)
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
    # item: (Schaft-Höhe als Anteil am Unterschenkel, Abstand, Sohlendicke)
    "shoes_sneaker": (0.955, 0.008, 0.022),
    "shoes_cycling": (0.965, 0.005, 0.012),
    "shoes_boa": (0.96, 0.005, 0.012),
}


def shoe(item, body, rig, clothes_lib):
    ankle_t, offset, sole = SHOES[item]
    cuts = []
    for s in ("l", "r"):
        b = rig.data.bones[f"calf_{s}"]
        h, t = Vector(b.head_local), Vector(b.tail_local)
        cuts.append((h + (t - h) * ankle_t, -(t - h).normalized(), {f"calf_{s}"}))
    keep = {"foot_l", "foot_r", "ball_l", "ball_r", "calf_l", "calf_r"}
    bm = clothes_lib["cut_from_body"](body, rig, keep, cuts, offset=offset, rim=0.002)
    # Sohle: unterste Zone nach unten verdicken, Unterseite flach
    for v in bm.verts:
        if v.co.z < 0.02:
            v.co.z = max(v.co.z - sole * (1 - v.co.z / 0.02), -sole)
            if v.co.z < -sole * 0.7:
                v.co.z = -sole
    bm.normal_update()
    for f in bm.faces:
        c = f.calc_center_median()
        if c.z < 0.012 - sole * 0.5:
            f.material_index = 2                          # Sohle
        elif f.normal.z > 0.55 and c.z > 0.035:
            f.material_index = 1                          # Schnürung/Riemen oben
        else:
            f.material_index = 0
    extra = set()
    if item == "shoes_boa":                               # Drehrad seitlich oben
        for s, sign in (("l", 1), ("r", -1)):
            fb = rig.data.bones[f"foot_{s}"]
            p = Vector(fb.head_local).lerp(Vector(fb.tail_local), 0.45) + Vector((sign * 0.035, 0.0, 0.03))
            extra |= tube(bm, p, p + Vector((sign * 0.008, 0, 0)), 0.011, segs=10)
    for f in extra:
        f.material_index = 3
    me = bpy.data.meshes.new(item)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    return me


# ---------------------------------------------------------------- Aufbau

def gear_materials():
    m = material
    return {
        "helmet_road": [m("SQ_Gear_helmet_main", "main", "#e9ecf2", 0.1, 0.35),
                        m("SQ_Gear_neon", "accent", "#34d9ff", 0.0, 0.4, emission=3.0),
                        m("SQ_Gear_strap", "strap", "#15171c", 0.0, 0.8)],
        "helmet_aero": [m("SQ_Gear_helmet_aero", "main", "#1b1e26", 0.3, 0.25),
                        m("SQ_Gear_neon", "accent", "#34d9ff", 0.0, 0.4, emission=3.0),
                        m("SQ_Gear_strap", "strap", "#15171c", 0.0, 0.8)],
        "helmet_aero_gold": [m("SQ_Gear_gold", "main", "#d4a72c", 1.0, 0.18),
                             m("SQ_Gear_neon_gold", "accent", "#f0c23b", 0.0, 0.4, emission=3.0),
                             m("SQ_Gear_strap", "strap", "#15171c", 0.0, 0.8)],
        "helmet_pro": [m("SQ_Gear_carbon", "main", "#101217", 0.4, 0.3),
                       m("SQ_Gear_neon", "accent", "#34d9ff", 0.0, 0.4, emission=3.0),
                       m("SQ_Gear_strap", "strap", "#15171c", 0.0, 0.8)],
        "glasses_sport": [m("SQ_Gear_lens", "lens", "#11161f", 0.3, 0.05, alpha=0.85),
                          m("SQ_Gear_frame", "frame", "#0b0c0e", 0.1, 0.4)],
        "glasses_shield": [m("SQ_Gear_lens_shield", "lens", "#1a2b3a", 0.4, 0.04, alpha=0.8),
                           m("SQ_Gear_frame", "frame", "#0b0c0e", 0.1, 0.4)],
        "glasses_mirror": [m("SQ_Gear_mirror", "lens", "#c9b25c", 1.0, 0.05),
                           m("SQ_Gear_frame", "frame", "#0b0c0e", 0.1, 0.4)],
        "shoes_sneaker": [m("SQ_Gear_shoe_main", "main", "#e6e8ee", 0.0, 0.6),
                          m("SQ_Gear_shoe_second", "second", "#2f6bff", 0.0, 0.6),
                          m("SQ_Gear_sole_white", "sole", "#f4f4f4", 0.0, 0.7)],
        "shoes_cycling": [m("SQ_Gear_shoe_carbon", "main", "#15171d", 0.2, 0.35),
                          m("SQ_Gear_shoe_strap", "second", "#2a3040", 0.0, 0.5),
                          m("SQ_Gear_sole_carbon", "sole", "#0b0c0e", 0.5, 0.3)],
        "shoes_boa": [m("SQ_Gear_shoe_carbon", "main", "#15171d", 0.2, 0.35),
                      m("SQ_Gear_shoe_strap", "second", "#2a3040", 0.0, 0.5),
                      m("SQ_Gear_sole_carbon", "sole", "#0b0c0e", 0.5, 0.3),
                      m("SQ_Gear_neon", "accent", "#34d9ff", 0.0, 0.4, emission=3.0)],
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
        meshes = {}
        for kind in ("road", "aero", "pro"):
            meshes[f"helmet_{kind}"] = helmet(kind, H, body, clothes_lib, mats[f"helmet_{kind}"])
        meshes["helmet_aero_gold"] = meshes["helmet_aero"].copy()
        for kind in ("sport", "shield"):
            meshes[f"glasses_{kind}"] = glasses(kind, H)
        meshes["glasses_mirror"] = meshes["glasses_sport"].copy()
        for item in SHOES:
            meshes[item] = shoe(item, body, rig, clothes_lib)
        for item, me in meshes.items():
            # Platz für Platz ersetzen — materials.clear() setzt alle Flächen auf Index 0
            # zurück (gemessen: Streifen, Riemen, Sohlen, Gläser hatten alle Material 0).
            for i, mat in enumerate(mats[item]):
                if i < len(me.materials):
                    me.materials[i] = mat
                else:
                    me.materials.append(mat)
            ob = bpy.data.objects.new(f"SQ_G_{item}_{tag}", me)
            me.name = ob.name
            coll.objects.link(ob)
            if item.startswith("helmet"):
                solidify(ob, 0.012)
                rigid_to(ob, rig, "head")
            elif item.startswith("glasses"):
                solidify(ob, 0.002)
                rigid_to(ob, rig, "head")
            else:
                for group in body.vertex_groups:   # geerbte Fuß-Gewichte gelten
                    ob.vertex_groups.new(name=group.name)
                clothes_lib["bind_to_body"](ob, body, rig)
                ob["sq_hides"] = json.dumps(HIDES[item])
            ob.data.calc_loop_triangles()
            out[ob.name] = len(ob.data.loop_triangles)
    return out


if __name__ == "__main__":
    print(json.dumps(build(), indent=1))
