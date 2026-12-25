# Export der 3D-Assets für die App (frontend/public/models/) — nach allen anderen
# art/3d-Skripten in der Arbeitsdatei ausführen:
#   p = r"C:\Users\enils\Desktop\Fahrrad RPG\art\3d\export_glb.py"
#   exec(compile(open(p, encoding="utf-8").read(), p, "exec"), {"__name__": "__main__"})
#
# Aufteilung (damit Karte und Handy nur laden, was die Figur gerade trägt):
#   avatar/<g>/base.glb      Skelett + Körper (Morph-Ziele) + Augen + Brauen + Standpose-Clip
#                            + Animations-Clips Idle/Ride/Push (avatar_anim.py; nur Basis neu:
#                            export_bases())
#   avatar/<g>/<teil>.glb    je Frisur (HSxx), Bart (FHxx), Kleidungsstück, Zubehör — mit
#                            demselben Skelett; die App bindet das Mesh ans Skelett der Basis
#   bike/gravel.glb          das ganze Rad mit allen Varianten (SQ_V_<slot>_<variante>)
#   bike/gravel_neon.glb     dasselbe Rad im Neon-Look (bike_gravel.build(style="neon"), dann
#                            export_bike(m, "gravel_neon")) — noch nicht im Manifest/in der App
#   bike/road.glb, mtb.glb   weitere Rahmen-Familien aus demselben Baukasten
#                            (bike_gravel.build(family="road"|"mtb"), dann export_bike(m, "road"|"mtb"))
#                            — gleiche Objekt-, Varianten- und Ankernamen, noch nicht im Manifest/in der App
#   manifest.json            was es gibt + welche Haut-Zonen ein Teil verdeckt
#
# Danach IMMER `cd frontend && npm run pack-models`: packt die neuen GLBs mit meshoptimizer
# (etwa halbe Größe, ohne sichtbaren Verlust; frontend/scripts/pack-models.mjs). Der Test
# frontend/src/models.test.ts schlägt fehl, solange eine ungepackte GLB im Repo liegt.
#
# Materialien werden für den Export vorübergehend vereinfacht (Principled + Bild), weil
# glTF keine Knoten-Bäume kennt; die App färbt nach: Design-Masken (R/G/B-Kanäle),
# Haar-Graustufen × Haarfarbe, Haut-Zonen × Hautton. Die Arbeitsdatei bleibt unverändert.

import json
import os

import bpy

ROOT = r"C:\Users\enils\Desktop\Fahrrad RPG"
OUT = os.path.join(ROOT, "frontend", "public", "models")
FIGURES = ("M", "F")
BASE_PARTS = ("SQ_Body_{g}", "SQ_Eyes_{g}", "SQ_Brows_{g}")


def item_key(name, g):
    """SQ_H_HS08_M → ("hair", "HS08"), SQ_C_top_jersey_M → ("top", "top_jersey") …"""
    stem = name[: -len(g) - 1]
    if stem.startswith("SQ_H_"):
        return "hair", stem[5:]
    if stem.startswith("SQ_B_"):
        return "beard", stem[5:]
    if stem.startswith("SQ_C_"):
        key = stem[5:]
        return key.split("_", 1)[0], key
    if stem.startswith("SQ_G_"):
        key = stem[5:]
        return key.split("_", 1)[0], key
    return None, None


# ---------------------------------------------------------------- Material-Vereinfachung
def _image_of(mat):
    return next((n.image for n in mat.node_tree.nodes if n.type == "TEX_IMAGE" and n.image), None)


def _flat_material(src, kind):
    """Principled-Material mit dem Bild des Originals als Base Color (+ Alpha bei Haaren)."""
    mat = bpy.data.materials.new("SQX_" + src.name)
    mat["sq_kind"] = kind
    for k, v in src.items():
        mat[k] = v
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    img = _image_of(src)
    if img is not None:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = img
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        if kind == "hair":
            nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    bsdf.inputs["Roughness"].default_value = 0.7
    return mat


def simplify_materials(objs):
    """Ersetzt Knoten-Materialien slotweise; liefert die Rücknahme-Liste."""
    undo, made = [], {}
    for ob in objs:
        if ob.type != "MESH":
            continue
        for i, slot in enumerate(ob.material_slots):
            m = slot.material
            if m is None:
                continue
            if "sq_design" in m:
                kind = "design"
            elif m.name.startswith("SQ_Hair_"):
                kind = "hair"
            elif ob.name.startswith("SQ_Eyes_"):
                kind = "eyes"
            else:
                continue
            if m.name not in made:
                made[m.name] = _flat_material(m, kind)
            undo.append((ob, i, m))
            slot.material = made[m.name]
    return undo, list(made.values())


def restore_materials(undo, made):
    for ob, i, m in undo:
        ob.material_slots[i].material = m
    for m in made:
        bpy.data.materials.remove(m)


# ---------------------------------------------------------------- Bart-Dichte als Vertex-Alpha
def beard_colors(objs):
    """SQ_Density (Graustufe) vorübergehend IN PLACE zu RGBA (RGB = 1, A = Dichte) umschreiben.
    three.js nimmt bei 4-komponentigen Vertex-Farben das Alpha automatisch mit — aber nur aus
    COLOR_0; ein zweites Attribut landete als COLOR_1 und wäre unsichtbar geblieben."""
    made = []
    for ob in objs:
        me = ob.data
        if ob.type != "MESH" or "SQ_Density" not in me.color_attributes:
            continue
        attr = me.color_attributes["SQ_Density"]
        old = [tuple(d.color) for d in attr.data]
        for d, c in zip(attr.data, old):
            d.color = (1.0, 1.0, 1.0, c[0])
        made.append((ob, old))
    return made


def drop_beard_colors(made):
    for ob, old in made:
        for d, c in zip(ob.data.color_attributes["SQ_Density"].data, old):
            d.color = c


# ---------------------------------------------------------------- Export
def _gltf(path, animations):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=path, export_format="GLB", use_selection=True,
        export_extras=True, export_yup=True, export_apply=False,
        export_skins=True, export_influence_nb=4, export_def_bones=False, export_leaf_bone=False,
        export_morph=True, export_morph_normal=False, export_morph_animation=False,
        # NLA_TRACKS: je NLA-Spur eine glTF-Animation unter dem Spur-Namen (Standpose + Clips
        # aus avatar_anim.py, siehe _export_base). Nicht ACTIONS: das nimmt JEDE Action mit
        # passenden Knochen — M bekäme auch alle Clips von F. Jeder Clip beginnt bei t = 0,
        # sonst hält three.js beim Schleifen ein Bild lang die erste Pose.
        export_animations=animations, export_animation_mode="NLA_TRACKS", export_anim_slide_to_zero=True,
        export_vertex_color="ACTIVE", export_image_format="AUTO", export_materials="EXPORT",
    )
    return os.path.getsize(path)


def export_objects(objs, path, animations=False):
    """Exportiert genau diese Objekte; Sichtbarkeit/Auswahl werden danach wiederhergestellt."""
    vl = bpy.context.view_layer
    state = {ob.name: (ob.hide_get(), ob.select_get()) for ob in vl.objects}
    # Rad-Varianten sind per hide_viewport aus (bike_gravel.show_variants) — ausgeblendete
    # Objekte gelten nicht als ausgewählt und fielen sonst aus dem Export.
    hidden_vp = [ob for ob in objs if ob.hide_viewport]
    for ob in hidden_vp:
        ob.hide_viewport = False
    for ob in vl.objects:
        ob.select_set(False)
    for ob in objs:
        ob.hide_set(False)
        ob.select_set(True)
    vl.objects.active = objs[0]
    undo, made = simplify_materials(objs)
    beards = beard_colors(objs)
    try:
        return _gltf(path, animations)
    finally:
        drop_beard_colors(beards)
        restore_materials(undo, made)
        for ob in vl.objects:
            hide, sel = state.get(ob.name, (False, False))
            ob.hide_set(hide)
            ob.select_set(sel)
        for ob in hidden_vp:
            ob.hide_viewport = True


CLIP_KINDS = {"SQ_Idle_": "idle", "SQ_Ride_": "ride", "SQ_Push_": "push"}


def clips_of(rig):
    """Animations-Clips der Figur (NLA-Spuren aus avatar_anim.py) für manifest.json:
    Zustand → Clip-Name + Schleifenlänge + Bezugstempo (ride: U/min, push: m/s)."""
    out = {}
    ad = rig.animation_data
    for tr in ad.nla_tracks if ad else []:
        for st in tr.strips:
            a = st.action
            kind = next((k for p, k in CLIP_KINDS.items() if a and a.name.startswith(p)), None)
            if kind is None:
                continue
            clip = {"clip": a.name, "frames": int(a["sq_loop_frames"]), "fps": int(a["sq_fps"])}
            if "sq_rpm" in a:
                clip["rpm"] = float(a["sq_rpm"])
            if "sq_speed" in a:
                clip["speed"] = float(a["sq_speed"])
            out[kind] = clip
    return out


def poses_of(rig):
    """Zusatz-Posen (ein Schlüsselbild) auf den NLA-Spuren, z. B. {"editor": "SQ_Pose_Editor_M"}
    — Editor-Pose ohne Rad (avatar_anim.editor_pose)."""
    ad = rig.animation_data
    return {st.action["sq_pose"]: st.action.name
            for tr in (ad.nla_tracks if ad else []) for st in tr.strips
            if st.action and "sq_pose" in st.action}


def _export_base(g):
    """Basis-GLB: die Standpose kommt für den Export vorübergehend als eigene NLA-Spur
    dazu (NLA_TRACKS exportiert nur Spuren), die aktive Action ruht so lange."""
    rig = bpy.data.objects[f"SQ_Rig_{g}"]
    stand = bpy.data.actions[json.loads(rig["sq_stand_bike"])["action"]]
    ad = rig.animation_data
    ad.action = stand
    bpy.context.scene.frame_set(1)
    ad.action = None
    track = ad.nla_tracks.new()
    track.name = stand.name
    track.strips.new(stand.name, 1, stand)
    track.mute = True
    base = [rig] + [bpy.data.objects[n.format(g=g)] for n in BASE_PARTS]
    try:
        return base, export_objects(base, os.path.join(OUT, "avatar", g, "base.glb"), animations=True)
    finally:
        ad.nla_tracks.remove(track)
        ad.action = stand
        bpy.context.scene.frame_set(1)


def export_bases():
    """Nur Basis-GLBs (Skelett, Körper, Clips) + Manifest-Einträge stand_bike/clips neu —
    für Animations-Änderungen, ohne alle Kleidungs-GLBs neu zu schreiben."""
    path = os.path.join(OUT, "manifest.json")
    with open(path, encoding="utf-8") as f:
        manifest = json.load(f)
    sizes = {}
    for g in FIGURES:
        rig = bpy.data.objects[f"SQ_Rig_{g}"]
        sizes[g] = _export_base(g)[1]
        manifest["figures"][g]["stand_bike"] = json.loads(rig["sq_stand_bike"])
        manifest["figures"][g]["clips"] = clips_of(rig)
        manifest["figures"][g]["poses"] = poses_of(rig)
        # Haut-Zonen gehören zum Körper (base.glb) — welche ein Teil verdeckt, mit auffrischen
        # (z. B. „collar“, 06.10.2026), sonst blendet die App alte Zonen aus
        items = manifest["figures"][g]["items"]
        for ob in rig.children:
            _, key = item_key(ob.name, g)
            if key in items and "sq_hides" in ob:
                items[key]["hides"] = json.loads(ob["sq_hides"])
    with open(path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    return sizes


def export_figure(g, manifest):
    rig = bpy.data.objects[f"SQ_Rig_{g}"]
    base, size = _export_base(g)
    sizes = {"base": size}
    items = {}
    for ob in sorted(rig.children, key=lambda o: o.name):
        if ob in base or ob.type != "MESH":
            continue
        slot, key = item_key(ob.name, g)
        if slot is None:
            continue
        sizes[key] = export_objects([rig, ob], os.path.join(OUT, "avatar", g, key + ".glb"))
        items[key] = {"slot": slot, "hides": json.loads(ob.get("sq_hides", "[]"))}
    manifest["figures"][g] = {
        "base": f"avatar/{g}/base.glb",
        "items": items,
        "stand_bike": json.loads(rig["sq_stand_bike"]),
        "clips": clips_of(rig),
        "poses": poses_of(rig),
    }
    manifest["body"] = json.loads(rig["sq_body"])
    return sizes


def export_bike(manifest, name="gravel"):
    """Das gerade gebaute Rad als bike/<name>.glb. Nur "gravel" (realistisch) steht im Manifest;
    "gravel_neon" (bike_gravel.build(style="neon")) sowie die Familien "road" und "mtb"
    (bike_gravel.build(family=…)) liegen als Alternativen daneben."""
    root = bpy.data.objects["SQ_Bike"]
    loc, scale = root.location.copy(), root.scale.copy()
    root.location, root.scale = (0, 0, 0), (1, 1, 1)
    bpy.context.view_layer.update()
    try:
        size = export_objects([root] + list(root.children_recursive), os.path.join(OUT, "bike", f"{name}.glb"))
    finally:
        root.location, root.scale = loc, scale
    if name == "gravel":
        manifest["bike"] = {"file": "bike/gravel.glb", "variants": json.loads(root["sq_variants"])}
    return size


def export_all():
    manifest = {"version": 1, "figures": {}}
    sizes = {"bike": export_bike(manifest)}
    for g in FIGURES:
        sizes[g] = export_figure(g, manifest)
    with open(os.path.join(OUT, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    return sizes


if __name__ == "__main__":
    print(json.dumps(export_all()))
