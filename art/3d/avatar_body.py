# Körper des 3D-Karten-Avatars — mit MakeHuman/MPFB als Generator gebaut (Basis-Assets
# CC0; das MPFB-Add-on selbst ist GPL, landet aber nicht in der App, nur die erzeugten
# Meshes). Voraussetzung in Blender: Extension „MPFB“ + Asset-Paket
# makehuman_system_assets_cc0.zip (über MPFB „Load pack“ eingespielt).
#
# Ausführen in Blender (Blender-MCP oder Scripting-Tab):
#   p = r"C:\Users\enils\Desktop\Fahrrad RPG\art\3d\avatar_body.py"
#   exec(compile(open(p, encoding="utf-8").read(), p, "exec"), {"__name__": "__main__"})
# Baut die Collection SQ_Avatar neu (idempotent).
#
# Ergebnis je Grundfigur (M/F): SQ_Rig_<g> (MPFB-Skelett „game_engine“, 53 Knochen) mit
# SQ_Body_<g> (Low-Poly-Proxy male1591/female1605, ~1600 Punkte) und SQ_Eyes_<g>.
#
# Körpertypen (docs/charakter.md, Entscheidung 01.10.2026: Presets + Feinregler):
# MakeHuman rechnet Muskeln und Gewicht BILINEAR auf einem 3×3-Raster (min/mittel/max je
# Achse). Darum liegen die 8 Rasterpunkte um die Mitte als Morph-Ziele am Körper
# (Shape-Key „M<muskel>_W<gewicht>“, z. B. M100_W000) — die App setzt die Einflüsse mit
# derselben bilinearen Formel wie body_influences() und bildet damit jeden Reglerwert
# exakt nach. Presets sind nur benannte Reglerstellungen (PRESETS).
# Größe ist KEIN Morph (würde Gelenke gegen das Skelett verschieben), sondern eine
# gleichmäßige Skalierung des ganzen Avatars in der App.
# Geschlecht ist ebenfalls kein Regler, sondern die Grundfigur (figure_base, §3).

import importlib
import json
import os

import bpy

MPFB = "bl_ext.blender_org.mpfb."
HS = importlib.import_module(MPFB + "services.humanservice").HumanService
TS = importlib.import_module(MPFB + "services.targetservice").TargetService
LS = importlib.import_module(MPFB + "services.locationservice").LocationService
HOP = importlib.import_module(MPFB + "entities.objectproperties").HumanObjectProperties

COLLECTION = "SQ_Avatar"
GRID = (0.0, 0.5, 1.0)

# Grundform: Mitte 20 (MakeHuman-Alter 0,5 = 25 J.), leicht idealisierte Proportionen
# (Design-Brief §3), Herkunft neutral gemischt — Hautton kommt später aus der Palette.
BASE_MACRO = {
    "age": 0.5, "muscle": 0.5, "weight": 0.5, "proportions": 0.8, "height": 0.5,
    "cupsize": 0.5, "firmness": 0.5,
    "race": {"asian": 0.33, "caucasian": 0.34, "african": 0.33},
}
FIGURES = {"M": ("male1591", 1.0), "F": ("female1605", 0.0)}

# (Muskeln, Gewicht) je 0–1. Bewusst neutrale Namen — keine Radsport-Rollen wie
# „Kletterer“, die mit den VERDIENTEN Skill-Trees verwechselt würden (§1: gewählte und
# verdiente Kanäle getrennt halten).
# Gemessen (01.10.2026): „Gewicht“ wirkt bei MakeHuman erst mit WENIG Muskeln deutlich
# füllig (M000_W100 ≈ 13,5 cm Verschiebung), mit mittleren Muskeln kaum (M050_W100 ≈
# 2,7 cm), mit vielen bullig — darum liegen die Presets in den Ecken des Rasters.
PRESETS = {
    "schlank": (0.40, 0.10),
    "athletisch": (0.80, 0.30),
    "durchschnitt": (0.50, 0.50),
    "muskuloes": (1.00, 0.65),
    "kraeftig": (0.20, 0.95),
}


def key_name(m, w):
    return f"M{round(m * 100):03d}_W{round(w * 100):03d}"


def _axis(v):
    """Rasterposition auf einer Achse → [(Rasterwert, Gewicht)] für die zwei Nachbarn."""
    if v <= 0.5:
        t = v / 0.5
        return [(0.0, 1 - t), (0.5, t)]
    t = (v - 0.5) / 0.5
    return [(0.5, 1 - t), (1.0, t)]


def body_influences(muscle, weight):
    """Shape-Key-Einflüsse für (Muskeln, Gewicht) — dieselbe Formel muss die App nutzen."""
    out = {}
    for m, wm in _axis(muscle):
        for w, ww in _axis(weight):
            if (m, w) != (0.5, 0.5) and wm * ww > 0:
                out[key_name(m, w)] = out.get(key_name(m, w), 0.0) + wm * ww
    return out


def set_body_type(body, muscle, weight):
    infl = body_influences(muscle, weight)
    for kb in body.data.shape_keys.key_blocks[1:]:
        kb.value = infl.get(kb.name, 0.0)


def _asset(*parts):
    return os.path.join(LS.get_user_data(), *parts)


def _activate(coll):
    def find(lc):
        if lc.collection == coll:
            return lc
        for child in lc.children:
            hit = find(child)
            if hit:
                return hit
        return None
    bpy.context.view_layer.active_layer_collection = find(bpy.context.view_layer.layer_collection)


def reset_collection(name):
    old = bpy.data.collections.get(name)
    if old is not None:
        for ob in list(old.all_objects):
            bpy.data.objects.remove(ob, do_unlink=True)
        bpy.data.collections.remove(old)
    for block in (bpy.data.meshes, bpy.data.armatures):
        for data in [d for d in block if d.users == 0]:
            block.remove(data)
    coll = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(coll)
    _activate(coll)
    return coll


def skin_material(name="SQ_Skin"):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    sock = {s.identifier: s for s in bsdf.inputs}
    sock["Base Color"].default_value = (0.56, 0.36, 0.26, 1.0)  # Platzhalter, App färbt per Palette
    sock["Roughness"].default_value = 0.5
    mat.diffuse_color = (0.56, 0.36, 0.26, 1.0)
    return mat


# Körperzonen: jede Zone ist ein eigenes Haut-Material (SQ_Skin_<zone>) → im glTF eine
# eigene Primitive, die die App ausblendet, wenn Kleidung sie komplett bedeckt
# (avatar_clothes.HIDES). Robust gegen Durchstoßen, auch in extremen Posen auf dem Rad.
# Zonengrenzen liegen bewusst VOR den Kleidungs-Enden (Ärmel ab 0,40, Radhose 0,72 …),
# damit nie sichtbare Haut mit ausgeblendet wird.
ZONES = ("head", "neck", "chest", "belly", "pelvis", "upperarm_hi", "upperarm_lo", "forearm",
         "hand", "thigh_hi", "thigh_lo", "calf_hi", "calf_lo", "ankle", "foot", "collar")
# „collar“ = Brust-Flächen am Rundhals-Ausschnitt (T-Shirt/Sportshirt schneiden vorn tiefer als
# das Trikot mit Stehkragen): nur das Trikot blendet sie aus — beim Rundhals blieb sonst vorn am
# Ausschnitt ein Loch in den Körper (06.10.2026). Ebene wie avatar_clothes._tee (Halsansatz
# − 1,2 cm, vorn tiefer), 2 cm Sicherheitsabstand darunter.
COLLAR_PLANE = (-0.012, (0.0, -0.45, 1.0), 0.02)
_ZONE_SPLITS = {"upperarm": 0.38, "thigh": 0.66, "calf": 0.8}
# Fuß-Flächen oberhalb dieser Höhe sind „ankle“ und bleiben mit Schuhen sichtbar: blendete
# der Schuh den ganzen Fuß bis über den Knöchel aus, klaffte zwischen Schuhkragen (≈ 7–8 cm)
# und Bein Luft (Feedback 02.10.2026). Die Schuhkragen liegen bewusst darüber.
ANKLE_Z = 0.065


def _zone(bone, t):
    if bone is None:
        return "chest"
    base = bone.rsplit("_", 1)[0] if bone.endswith(("_l", "_r")) else bone
    if base in _ZONE_SPLITS:
        return f"{base}_{'hi' if t < _ZONE_SPLITS[base] else 'lo'}"
    return {"head": "head", "neck_01": "neck", "spine_03": "chest", "clavicle": "chest",
            "spine_01": "belly", "spine_02": "belly", "pelvis": "pelvis", "lowerarm": "forearm",
            "foot": "foot", "ball": "foot"}.get(base, "hand")  # alles Übrige hängt an Hand/Fingern


def cut_ankles(body, z=ANKLE_Z):
    """Waagrechte Kante um die Knöchel schneiden (Morphs, Gewichte, UVs werden mit
    interpoliert): die Grenze zwischen Fuß-Zone und Bein verlief beim groben Proxy zackig
    zwischen 4 und 9 cm — darüber sah man in das offene Bein (dunkle Dreiecke am Schuh)."""
    import bmesh
    keys = body.data.shape_keys.key_blocks
    values = {kb.name: kb.value for kb in keys}
    bm = bmesh.new()
    bm.from_mesh(body.data)
    faces = [f for f in bm.faces if min(v.co.z for v in f.verts) < z + 0.05]
    geom = faces + list({e for f in faces for e in f.edges}) + list({v for f in faces for v in f.verts})
    bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(0.0, 0.0, z), plane_no=(0.0, 0.0, 1.0))
    bm.to_mesh(body.data)
    bm.free()
    # bm.to_mesh setzt alle Shape-Key-Werte auf 1,0 → alle Körpertypen gleichzeitig aktiv
    # (gemessen: Figur mit Bauch, Buckel, ohne Hals). Werte zurückschreiben.
    for kb in body.data.shape_keys.key_blocks:
        kb.value = values.get(kb.name, 0.0)


def assign_zones(body, rig):
    names = {g.index: g.name for g in body.vertex_groups}
    me = body.data
    dom = [names[max(v.groups, key=lambda g: g.weight).group] if len(v.groups) else None
           for v in me.vertices]
    me.materials.clear()
    for z in ZONES:
        me.materials.append(skin_material(f"SQ_Skin_{z}"))
    counts = dict.fromkeys(ZONES, 0)
    from mathutils import Vector
    dz, normal, margin = COLLAR_PLANE
    neck_c = rig.data.bones["neck_01"].head_local + Vector((0.0, 0.0, dz))
    neck_n = Vector(normal).normalized()
    for poly in me.polygons:
        bones = [dom[i] for i in poly.vertices]
        bone = max(set(bones), key=bones.count)
        t = 0.0
        if bone and bone in rig.data.bones:
            b = rig.data.bones[bone]
            axis = b.tail_local - b.head_local
            # Weiteste Ecke statt Flächenmitte (Feedback 06.10.2026: Löcher unter Ärmeln und
            # am Hosenbein): beim groben Proxy reichte eine Fläche mit Mitte knapp vor der
            # Zonengrenze oft über das Ärmel-/Beinende hinaus — ausgeblendet sah man durch
            # den Körper. Jetzt liegt eine „hi“-Fläche mit ALLEN Ecken vor der Grenze.
            t = max((me.vertices[i].co - b.head_local).dot(axis) / axis.dot(axis) for i in poly.vertices)
        zone = _zone(bone, t)
        if zone == "chest" and any((me.vertices[i].co - neck_c).dot(neck_n) > -margin for i in poly.vertices):
            zone = "collar"
        if poly.center.z < ANKLE_Z and zone in ("foot", "calf_lo", "calf_hi"):
            zone = "foot"                       # unterhalb der sauberen Knöchelkante (cut_ankles)
        elif zone == "foot":
            zone = "ankle"
        poly.material_index = ZONES.index(zone)
        counts[zone] += 1
    return counts


def build_figure(tag, proxy_name, gender):
    basemesh = HS.create_human(macro_detail_dict=dict(BASE_MACRO, gender=gender))
    rig = HS.add_builtin_rig(basemesh, "game_engine")
    body = HS.add_mhclo_asset(_asset("proxymeshes", proxy_name, proxy_name + ".proxy"), basemesh,
                              asset_type="Proxymeshes", subdiv_levels=0)
    eyes = HS.add_mhclo_asset(_asset("eyes", "low-poly", "low-poly.mhclo"), basemesh,
                              asset_type="Eyes", subdiv_levels=0)

    # 3×3-Raster abtasten: Makros setzen → MPFB passt Proxy und Skelett an → Punkte merken.
    samples = {}
    for m in GRID:
        for w in GRID:
            HOP.set_value("muscle", m, entity_reference=basemesh)
            HOP.set_value("weight", w, entity_reference=basemesh)
            TS.reapply_macro_details(basemesh)
            HS.refit(basemesh)
            samples[(m, w)] = [v.co.copy() for v in body.data.vertices]
    HOP.set_value("muscle", 0.5, entity_reference=basemesh)
    HOP.set_value("weight", 0.5, entity_reference=basemesh)
    TS.reapply_macro_details(basemesh)
    HS.refit(basemesh)  # Skelett + Proxy wieder in der Mitte = Grundform der Morphs

    body.shape_key_add(name="Basis", from_mix=False)
    for (m, w), coords in samples.items():
        if (m, w) == (0.5, 0.5):
            continue
        kb = body.shape_key_add(name=key_name(m, w), from_mix=False)
        kb.value = 0.0  # neue Shape-Keys starten mit 1,0 → sonst wirken alle Körpertypen zugleich
        for i, co in enumerate(coords):
            kb.data[i].co = co

    bpy.data.objects.remove(basemesh, do_unlink=True)  # nur Generator, nicht Teil des Assets
    rig.name, body.name, eyes.name = f"SQ_Rig_{tag}", f"SQ_Body_{tag}", f"SQ_Eyes_{tag}"
    cut_ankles(body)
    assign_zones(body, rig)
    rig["sq_body"] = json.dumps({
        "morph_grid": {"muscle": GRID, "weight": GRID, "base": [0.5, 0.5]},
        "key_format": "M<muskel*100>_W<gewicht*100>",
        "presets": PRESETS,
    })
    return rig, body, eyes


def build():
    coll = reset_collection(COLLECTION)
    out = {}
    for i, (tag, (proxy_name, gender)) in enumerate(FIGURES.items()):
        rig, body, eyes = build_figure(tag, proxy_name, gender)
        rig.location = (0.0, -0.8 - 0.8 * i, 0.0)  # nur fürs Nebeneinander in Blender
        out[tag] = {"verts": len(body.data.vertices), "keys": len(body.data.shape_keys.key_blocks) - 1,
                    "bones": len(rig.data.bones), "height_m": round(body.dimensions.z, 3)}
    _activate(bpy.context.scene.collection)
    return out


if __name__ == "__main__":
    print(json.dumps(build(), indent=1))
