# Kopf des 3D-Karten-Avatars: Frisuren (+ später Bart, Brauen). Ausführen NACH
# avatar_body.py und avatar_clothes.py (nutzt dessen bind_to_body):
#   p = r"C:\Users\enils\Desktop\Fahrrad RPG\art\3d\avatar_head.py"
#   exec(compile(open(p, encoding="utf-8").read(), p, "exec"), {"__name__": "__main__"})
#
# Frisuren: Basis sind die 10 CC0-Haar-Assets aus dem MakeHuman-Paket, gefittet an eine
# temporäre MPFB-Grundfigur mit DENSELBEN Makros wie der Körper (avatar_body.BASE_MACRO),
# danach wie Kleidung an den Körper gebunden (Morphs + Skelett-Gewichte).
#
# WICHTIG — eigenes Haar-Material statt MPFB-MakeSkin: Das Zeichnen der Haar-Texturen mit
# Alphakanal ließ Blender 5.2 im NVIDIA-OpenGL-Treiber abstürzen (nvoglv64.dll). Darum wird
# das MPFB-Material sofort ersetzt, bevor irgendetwas gezeichnet wird; Vorschau rendert mit
# Cycles/CPU (preview.py). Das eigene Material ist ohnehin nötig: die Textur wird zu einer
# helligkeits-normierten Graustufen-Textur (+ Alpha), die die App mit der Haarfarbe aus der
# festen Palette (HC01–HC10, character.py) multipliziert.

import importlib
import json
import os

import bpy
import numpy as np

MPFB = "bl_ext.blender_org.mpfb."
HS = importlib.import_module(MPFB + "services.humanservice").HumanService
LS = importlib.import_module(MPFB + "services.locationservice").LocationService

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else \
    r"C:\Users\enils\Desktop\Fahrrad RPG\art\3d"
COLLECTION = "SQ_Avatar"
HAIR_ASSETS = ("afro01", "bob01", "bob02", "braid01", "long01", "ponytail01",
               "short01", "short02", "short03", "short04")
HAIR_TEX_SIZE = 512  # reicht für die Karte, hält das glTF klein


def _lib(name):
    g = {"__name__": "lib"}
    p = os.path.join(HERE, name)
    exec(compile(open(p, encoding="utf-8").read(), p, "exec"), g)
    return g


def hair_material(asset, tex_path):
    """Graustufen-Textur (Helligkeit auf Mittelwert 0,75 normiert, Alpha bleibt) × Haarfarbe."""
    src = bpy.data.images.load(tex_path, check_existing=False)
    if max(src.size) > HAIR_TEX_SIZE:
        src.scale(HAIR_TEX_SIZE, HAIR_TEX_SIZE)
    w, h = src.size
    px = np.array(src.pixels[:], np.float32).reshape(h, w, 4)
    bpy.data.images.remove(src)
    lum = px[..., :3] @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    alpha = px[..., 3]
    covered = alpha > 0.5
    mean = float(lum[covered].mean()) if covered.any() else 0.5
    gray = np.clip(lum * (0.75 / max(mean, 1e-3)), 0.0, 1.0)

    name = f"SQ_HairTex_{asset}"
    if bpy.data.images.get(name) is not None:
        bpy.data.images.remove(bpy.data.images[name])
    img = bpy.data.images.new(name, w, h, alpha=True)
    img.pixels.foreach_set(np.stack([gray, gray, gray, alpha], -1).ravel())
    img.update()
    img = _lib("avatar_clothes.py")["image_to_file"](img)   # nicht packen: Cycles-Absturz
    return _hair_node_material(asset, img, use_alpha=True)


def load_hair_assets(gender, base_macro, activate):
    """Alle Haar-Assets an eine temporäre Grundfigur fitten; liefert {asset: Objekt}."""
    basemesh = HS.create_human(macro_detail_dict=dict(base_macro, gender=gender))
    hair_dir = os.path.join(LS.get_user_data(), "hair")
    out = {}
    for asset in HAIR_ASSETS:
        folder = os.path.join(hair_dir, asset)
        ob = HS.add_mhclo_asset(os.path.join(folder, asset + ".mhclo"), basemesh,
                                asset_type="Hair", subdiv_levels=0, set_up_rigging=False)
        ob.data.materials.clear()  # MPFB-Material NIE zeichnen lassen (Treiber-Absturz)
        tex = next(os.path.join(folder, f) for f in sorted(os.listdir(folder)) if f.endswith("_diffuse.png"))
        ob.data.materials.append(hair_material(asset, tex))
        world = ob.matrix_world.copy()
        ob.parent = None
        ob.data.transform(world)          # in Körper-Ruhekoordinaten backen
        ob.matrix_world.identity()
        for mod in list(ob.modifiers):
            ob.modifiers.remove(mod)
        out[asset] = ob
    bpy.data.objects.remove(basemesh, do_unlink=True)
    return out


# ---------------------------------------------------------------- Frisuren HS01–HS16
# Die IDs/Namen sind vom Designer eingefroren (character.py). Zuordnung nach SILHOUETTE —
# das, was auf der Karte zählt: (Grund-Asset, Volumen-Skalierung, Zusatz).
#   "buzz"  = eigene Haarkappe aus der Kopfhaut (kein Asset ist kurz genug)
#   "+nape" = Kappe hinten bis auf Schulterhöhe verlängert (Mullet, extend_nape)
#   "+bun"  = Haarknoten oben am Hinterkopf
#   "+drop" = Volumen nach unten gezogen (lange Locken)
HAIRSTYLES = {
    "HS01": ("buzz", 1.0, None),          # Uniform Buzz
    "HS02": ("afro01", 1.0, None),        # Close Coily Crop
    "HS03": ("short04", 1.0, None),       # Tapered Micro Crop
    "HS04": ("short02", 1.0, None),       # Soft Side Sweep
    "HS05": ("bob02", 1.0, None),         # Compact Blunt Bob
    "HS06": ("afro01", 1.12, None),       # Rounded Curl Crop
    "HS07": ("short03", 1.0, None),       # Structured Fringe Crop
    "HS08": ("short01", 1.0, None),       # Open Layered Wave (Standard)
    "HS09": ("short01", 1.0, "+nape"),    # Modern Mullet
    "HS10": ("afro01", 1.35, None),       # Coily Halo
    "HS11": ("bob01", 1.0, None),         # Center-Part Collar Cut
    "HS12": ("long01", 1.0, None),        # Long Straight Center Fall
    "HS13": ("braid01", 1.0, None),       # Long Side-Part Waves
    "HS14": ("afro01", 1.22, "+drop"),    # Long Coily Layers
    "HS15": ("ponytail01", 1.0, None),    # Low Tie
    "HS16": ("short04", 1.0, "+bun"),     # High Compact Bun
}


def head_landmarks(body):
    """Kopfmaße aus der Haut-Zone „head“ (avatar_body.ZONES) des Körpers in Ruhe."""
    me = body.data
    head_idx = next(i for i, m in enumerate(me.materials) if m and m.name == "SQ_Skin_head")
    vids = {v for p in me.polygons if p.material_index == head_idx for v in p.vertices}
    co = np.array([me.vertices[i].co[:] for i in vids])
    top, bottom = co[:, 2].max(), co[:, 2].min()
    return {"top": float(top), "bottom": float(bottom), "y": float(co[:, 1].mean()),
            "center": np.array([0.0, co[:, 1].mean(), (top + bottom) / 2 + 0.02])}


def strand_texture(name, size=128, fine=False):
    """Undurchsichtige Strähnen-Textur (Graustufen, Mittel ≈ 0,75) für selbst gebaute Teile."""
    rng = np.random.default_rng(7)
    noise = rng.random((size, 8 if fine else 24))
    cols = np.repeat(noise, size // noise.shape[1] + 1, axis=1)[:, :size].T  # Strähnen längs v
    gray = 0.55 + 0.4 * cols + 0.05 * rng.random((size, size))
    existing = bpy.data.images.get(name)
    if existing is not None:                            # gleicher Seed → gleicher Inhalt
        if existing.source == "FILE" and existing.packed_file is None:
            return existing
        return _lib("avatar_clothes.py")["image_to_file"](existing)   # alte gepackte umstellen
    img = bpy.data.images.new(name, size, size, alpha=True)
    img.pixels.foreach_set(np.stack([gray, gray, gray, np.ones_like(gray)], -1).astype(np.float32).ravel())
    img.update()
    return _lib("avatar_clothes.py")["image_to_file"](img)   # nicht packen: Cycles-Absturz


def _hair_node_material(name, image, use_alpha=False):
    """Haar-Material: Graustufen-Textur × Haarfarbe (Knoten „SQ_HairColor“ — dort setzt die
    App HC01–HC10); Alpha nur bei den Asset-Texturen (Strähnenkarten)."""
    mat = bpy.data.materials.get(f"SQ_Hair_{name}") or bpy.data.materials.new(f"SQ_Hair_{name}")
    nt = mat.node_tree
    for n in [n for n in nt.nodes if n.type not in ("BSDF_PRINCIPLED", "OUTPUT_MATERIAL")]:
        nt.nodes.remove(n)
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    sock = {s.identifier: s for s in bsdf.inputs}
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = image
    tint = nt.nodes.new("ShaderNodeRGB")
    tint.name = tint.label = "SQ_HairColor"
    tint.outputs[0].default_value = (0.11, 0.06, 0.035, 1.0)
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
    ins = {s.identifier: s for s in mix.inputs}
    ins["Factor_Float"].default_value = 1.0
    nt.links.new(tex.outputs["Color"], ins["A_Color"])
    nt.links.new(tint.outputs[0], ins["B_Color"])
    nt.links.new(next(s for s in mix.outputs if s.identifier == "Result_Color"), sock["Base Color"])
    if use_alpha:
        nt.links.new(tex.outputs["Alpha"], sock["Alpha"])
    sock["Roughness"].default_value = 0.5
    return mat


def buzz_cap(body, rig, clothes_lib, L):
    """HS01: Haarkappe aus der Kopfhaut — Haaransatz vorn tief, seitlich über den Ohren,
    hinten bis zum Nacken (verläuft je nach Richtung um die Kopfachse)."""
    import math
    from mathutils import Vector
    top, y0 = L["top"], L["y"]
    nape = L["bottom"] + 0.075

    def hairline(az):  # az: 0 = Stirn, 90 = Ohr, 180 = Nacken (Grad)
        pts = ((0, top - 0.072), (60, top - 0.085), (100, top - 0.11), (140, nape + 0.03), (180, nape))
        for (a0, z0), (a1, z1) in zip(pts, pts[1:]):
            if az <= a1:
                return z0 + (z1 - z0) * (az - a0) / (a1 - a0)
        return nape

    bm = clothes_lib["cut_from_body"](body, rig, {"head"}, [], offset=0.0025, rim=0.0)
    out = [v for v in bm.verts
           if v.co.z < hairline(abs(math.degrees(math.atan2(v.co.x, -(v.co.y - y0))))) - 0.0025]
    import bmesh
    bmesh.ops.delete(bm, geom=out, context="VERTS")
    me = bpy.data.meshes.new("buzz")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("buzz", me)
    for group in body.vertex_groups:  # gleiche Reihenfolge → aus dem Körper geerbte Gewichte gelten
        ob.vertex_groups.new(name=group.name)
    return ob


def bun(L, radius=0.042):
    """HS16: Haarknoten oben am Hinterkopf (abgeflachte Kugel)."""
    import bmesh
    from mathutils import Matrix, Vector
    bm = bmesh.new()
    center = Vector((0.0, L["y"] + 0.045, L["top"] - 0.012))
    m = Matrix.Translation(center) @ Matrix.Diagonal((1.0, 1.0, 0.82, 1.0))
    bmesh.ops.create_uvsphere(bm, u_segments=14, v_segments=8, radius=radius, matrix=m, calc_uvs=True)
    me = bpy.data.meshes.new("bun")
    bm.to_mesh(me)
    bm.free()
    return bpy.data.objects.new("bun", me)


def extend_nape(ob, L, body, clothes_lib):
    """Mullet: die Kurzhaar-Kappe hinten bis auf Schulterhöhe verlängern — die Strähnen im
    Nacken werden nach unten gestreckt, zu den Ohren hin immer weniger (Seiten bleiben kurz).
    Feedback 06.10.2026: vorher hing ein angesetztes Stück des langen Assets ~60 cm bis zur
    Taille; gestaucht stand der Schnitt als Kante/Krempe unter der Kappe heraus. Aus der
    Kappe selbst gestreckt gibt es keinen Übergang, der sichtbar werden kann."""
    import math
    import bmesh
    co = np.array([v.co[:] for v in body.data.vertices])
    shoulder = co[(np.abs(co[:, 0]) > 0.10) & (np.abs(co[:, 0]) < 0.16) & (np.abs(co[:, 1]) < 0.06)]
    z_end = float(shoulder[:, 2].max()) - 0.01             # Spitzen auf Schulterhöhe
    z_s = L["bottom"] + 0.11 * (L["top"] - L["bottom"]) / 0.24   # ab hier nach unten gestreckt
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    z_min = min(v.co.z for v in bm.verts if v.co.y > L["y"] + 0.02)
    stretch = (z_s - z_end) / (z_s - z_min)
    for v in bm.verts:
        if v.co.z >= z_s:
            continue
        ang = math.degrees(math.atan2(abs(v.co.x), v.co.y - L["y"]))   # 0° = hinten, 90° = Ohr
        w = float(_soft(np.array(57.5 - ang), 35.0))          # bis ±40° voll, ab ±75° gar nicht
        if w <= 0:
            continue
        d = (z_s - v.co.z) * (1.0 + (stretch - 1.0) * w)
        v.co.z = z_s - d
        v.co.y += 0.012 * w * min(1.0, d / 0.1)               # Spitzen leicht vom Nacken weg
    clothes_lib["push_out"](bm, body, 0.012)                   # nicht in den Hals
    # Über JEDES Oberteil legen (Feedback 06.10.2026: Spitzen verschwanden unter dem
    # Trikotkragen). Den Versatz entlang der Strähnen weich auslaufen lassen, sonst knickt
    # das Haar an der Kragenkante; danach nochmal schieben, falls das Glätten zu wenig ließ.
    from mathutils import Vector
    tops = [o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith("SQ_C_top_")
            and o.name.endswith("_" + body.name.rsplit("_", 1)[1])]
    before = [v.co.copy() for v in bm.verts]
    for top in tops:
        clothes_lib["push_out"](bm, top, 0.005)
    bm.verts.ensure_lookup_table()
    disp = [v.co - before[v.index] for v in bm.verts]
    for _ in range(6):
        disp = [(disp[v.index] + sum((disp[e.other_vert(v).index] for e in v.link_edges), Vector()))
                / (1 + len(v.link_edges)) for v in bm.verts]
    for v in bm.verts:
        v.co = before[v.index] + disp[v.index]
    for top in tops:
        clothes_lib["push_out"](bm, top, 0.005)
    bm.to_mesh(ob.data)
    bm.free()


def cap_texture(name="SQ_HairTex_capbase", size=64):
    """Textur der Haarkappe: fast gleichmäßig und dunkler als die Strähnen (Mittel ≈ 0,53
    statt 0,75) — liest sich als Haaransatz/Tiefe unter den Strähnen. Mit der gestreiften
    Strähnen-Textur sah man in der App vor allem die Kappe („nur die Haarmaske“, 06.10.2026),
    weil three.js die dünnen Strähnen-Ränder per Alpha-Test wegschneidet."""
    existing = bpy.data.images.get(name)
    if existing is not None and existing.source == "FILE":
        return existing
    rng = np.random.default_rng(11)
    gray = 0.5 + 0.06 * rng.random((size, size))
    img = bpy.data.images.new(name, size, size, alpha=True)
    img.pixels.foreach_set(np.stack([gray, gray, gray, np.ones_like(gray)], -1).astype(np.float32).ravel())
    img.update()
    return _lib("avatar_clothes.py")["image_to_file"](img)


def hair_cap(ob, body, rig, clothes_lib):
    """Haarkappe UNTER den Strähnen (Feedback 06.10.2026: Haare „durchsichtig/löchrig“ —
    zwischen den Alpha-Strähnenkarten schien die Kopfhaut durch, beim gestreckten Mullet
    besonders). Die Kopf-/Nackenhaut, über der (entlang der Hautnormalen) Haar liegt, wird
    knapp über der Haut als deckende Fläche mit feiner Strähnen-Textur in Haarfarbe
    angelegt; ein Ring Abstand zum Rand, damit am Haaransatz keine harte Kante vorsteht."""
    import bmesh
    from mathutils.bvhtree import BVHTree
    me = ob.data
    me.calc_loop_triangles()
    hair = BVHTree.FromPolygons([v.co.copy() for v in me.vertices], [t.vertices[:] for t in me.loop_triangles])
    bm = clothes_lib["cut_from_body"](body, rig, {"head", "neck_01"}, [], offset=0.0015, rim=0.0)
    bm.normal_update()
    covered = {v for v in bm.verts if hair.ray_cast(v.co + v.normal * 0.0005, v.normal, 0.15)[0] is not None}
    inner = {v for v in covered if all(e.other_vert(v) in covered for e in v.link_edges)}   # Rand-Ring weg
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if not all(v in inner for v in f.verts)], context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    if not bm.faces:
        bm.free()
        return 0
    for f in bm.faces:   # Flächen trugen noch die Haut-Zonen-Materialnummer des Körpers
        f.material_index = 0
    cap_me = bpy.data.meshes.new("cap")
    bm.to_mesh(cap_me)
    n = len(bm.faces)
    bm.free()
    cap_me.materials.append(_hair_node_material("cap", cap_texture()))
    cap = bpy.data.objects.new("cap", cap_me)
    bpy.context.scene.collection.objects.link(cap)
    _join(ob, cap)
    ob.data.validate()   # nach dem bmesh-Anfügen sonst „Mesh is not valid“ beim glTF-Export
    return n


def _join(base, extra):
    """extra-Mesh (eigene Materialien) an base anhängen, ohne Operatoren."""
    import bmesh
    offset = len(base.data.materials)
    for mat in extra.data.materials:
        base.data.materials.append(mat)
    bm = bmesh.new()
    bm.from_mesh(base.data)
    bm.faces.ensure_lookup_table()
    n0 = len(bm.faces)
    extra.data.transform(extra.matrix_world)
    bm.from_mesh(extra.data)
    bm.faces.ensure_lookup_table()
    for f in bm.faces[n0:]:
        f.material_index += offset
    bm.to_mesh(base.data)
    bm.free()
    bpy.data.objects.remove(extra, do_unlink=True)


# ---------------------------------------------------------------- Bart FH01–FH10
# (Region, Abstand von der Haut in m, Deckkraft, Zusatz). Stoppeln sind halbtransparent,
# echte Bärte haben Volumen. FH01 (Clean Shaven) = kein Objekt.
BEARDS = {
    "FH02": ("full", 0.0018, 0.35, None),     # Light Stubble
    "FH03": ("full", 0.0020, 0.60, None),     # Heavy Stubble / 3-Day Beard
    "FH04": ("full", 0.004, 1.0, None),       # Short Beard
    "FH05": ("full_high", 0.008, 1.0, None),  # Full Beard
    "FH06": ("full_high", 0.010, 1.0, "drop"),  # Long Full Beard
    "FH07": ("mustache", 0.003, 1.0, None),   # Mustache
    "FH08": ("mustache+chin", 0.004, 1.0, None),  # Mustache + Chin Beard
    "FH09": ("goatee", 0.004, 1.0, None),     # Connected Goatee
    "FH10": ("boxed", 0.005, 1.0, None),      # Short Boxed Beard
}


def face_landmarks(body, L):
    """Nasenspitze, Kinn und Mundlinie aus der Kopf-Hautzone (Figur blickt nach -Y)."""
    me = body.data
    head_idx = next(i for i, m in enumerate(me.materials) if m and m.name == "SQ_Skin_head")
    vids = {v for p in me.polygons if p.material_index == head_idx for v in p.vertices}
    co = np.array([me.vertices[i].co[:] for i in vids])
    center = np.abs(co[:, 0]) < 0.012
    nose = co[center][np.argmin(co[center][:, 1])]
    front_low = center & (co[:, 1] < L["y"] - 0.03) & (co[:, 2] < nose[2])
    chin = co[front_low][np.argmin(co[front_low][:, 2])]
    mouth_z = nose[2] - 0.38 * (nose[2] - chin[2])   # Mundlinie ≈ ein Drittel unter der Nase
    return {"nose": nose, "chin": chin, "mouth_z": float(mouth_z)}


def _soft(v, width):
    """Weicher Übergang um v = 0 (Breite `width`): 0 → 1."""
    t = np.clip(0.5 + v / width, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def beard_density(P, L, F, kind):
    """Bartbereich als weiche Dichte 0–1, die an Wangenlinie, Mund, Kinn und Hals ausläuft
    (Feedback 02.10.2026: Stoppeln wirkten als fleckige Flächen mit harten Kanten)."""
    x, y, z = np.abs(P[:, 0]), P[:, 1], P[:, 2]
    nose_z, chin_z, mouth_z = F["nose"][2], F["chin"][2], F["mouth_z"]
    # Seitlich bis zu den Koteletten vor dem Ohr: lag die Grenze nur 1,5 cm vor der Kopfmitte,
    # schnitt sie mitten durch die seitliche Wange (heller Strich in den Stoppeln).
    front = _soft((L["y"] + 0.045) - y, 0.025) * _soft(z - (chin_z - 0.05), 0.02)
    lips = _soft(0.024 - x, 0.008) * _soft(z - (mouth_z - 0.009), 0.005) * _soft((mouth_z + 0.007) - z, 0.005)
    raise_by = {"full_high": 0.012, "boxed": -0.012}.get(kind, 0.0)
    side_top = nose_z + 0.015 + raise_by
    corner = mouth_z + 0.02 + raise_by
    nose_cap = nose_z - 0.012
    # Bartlinie: über der Lippe bis knapp unter die Nase (nur Lippenbreite!), dann zum
    # Mundwinkel hinab und über die Wange zur Koteletten-Höhe hinauf. War der Nasenbereich
    # breiter, blieb zwischen ihm und der Wange ein heller Hautstreifen stehen.
    limit = np.interp(x, [0.0, 0.026, 0.04, 0.065, 1.0], [nose_cap, nose_cap, corner, side_top, side_top])
    edge = 0.006 if kind == "boxed" else 0.014           # Boxed Beard: bewusst scharfe Kante
    full = front * _soft(limit - z, edge) * (1 - lips)
    fr = _soft(L["y"] - y, 0.012)
    mustache = fr * _soft(0.03 - x, 0.006) * _soft(z - (mouth_z + 0.004), 0.004) * _soft((nose_z - 0.012) - z, 0.004)
    chin = fr * _soft(0.022 - x, 0.006) * _soft((mouth_z - 0.009) - z, 0.004) * _soft(z - (chin_z - 0.025), 0.01)
    connect = fr * _soft(x - 0.02, 0.004) * _soft(0.03 - x, 0.004) * \
        _soft(z - (mouth_z - 0.014), 0.004) * _soft((mouth_z + 0.01) - z, 0.004)
    return {"full": full, "full_high": full, "boxed": full, "mustache": mustache,
            "mustache+chin": np.maximum(mustache, chin),
            "goatee": np.maximum.reduce([mustache, chin, connect])}[kind]


def make_beard(fh, body, rig, clothes_lib, L, F, coll):
    import bmesh
    kind, offset, opacity, extra = BEARDS[fh]
    bm = clothes_lib["cut_from_body"](body, rig, {"head", "neck_01"}, [], offset=offset, rim=0.0)
    # fein unterteilen, damit Schnurrbart/Kinnbart nicht aus zwei groben Quads bestehen
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=2, use_grid_fill=True)
    # Die flachen Unterteilungs-Flächen tauchten stellenweise unter die Haut (Stoppeln mit
    # 0,8 mm Abstand → Haut drückte als scharf umrandete Löcher durch) → Kollision.
    # 3 mm: bei 1,5 mm stieß an einer Wangenkante der groben Proxy-Haut noch eine Nachbarfläche
    # durch (Test: Bart allein lückenlos, mit Körper heller Strich).
    clothes_lib["push_out"](bm, body, max(offset, 0.003))
    dens = beard_density(np.array([v.co[:] for v in bm.verts]), L, F, kind)
    layer = bm.verts.layers.float.new("sq_density")
    for v, d in zip(bm.verts, dens):
        v[layer] = float(d)
    bmesh.ops.delete(bm, geom=[v for v, d in zip(bm.verts, dens) if d < 0.03], context="VERTS")
    if extra == "drop":  # langer Vollbart: unterhalb des Munds nach unten/vorn verlängern
        for v in bm.verts:
            if v.co.z < F["mouth_z"]:
                d = F["mouth_z"] - v.co.z
                v.co.z = F["mouth_z"] - d * 1.8
                v.co.y -= d * 0.06   # kaum nach vorn — mehr ergab einen abstehenden Keil
    me = bpy.data.meshes.new(fh)
    bm.to_mesh(me)
    bm.free()
    # Dichte als Vertex-Farbe (glTF COLOR_0) — die App nutzt sie als Deckkraft
    src = me.attributes["sq_density"]
    col = me.color_attributes.new("SQ_Density", "FLOAT_COLOR", "POINT")
    col.data.foreach_set("color", np.repeat([d.value for d in src.data], 4).astype(np.float32))
    me.attributes.remove(me.attributes["sq_density"])
    ob = bpy.data.objects.new(fh, me)
    for group in body.vertex_groups:  # geerbte Gewichte (Kopf/Hals) gelten
        ob.vertex_groups.new(name=group.name)
    coll.objects.link(ob)
    mat = _hair_node_material(f"beard_{fh}", strand_texture("SQ_HairTex_beard", fine=True))
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    attr = nt.nodes.new("ShaderNodeVertexColor")
    attr.layer_name = "SQ_Density"
    alpha = nt.nodes.new("ShaderNodeMath")
    alpha.operation = "MULTIPLY"
    alpha.inputs[1].default_value = opacity          # Stoppeln halbtransparent, Bärte deckend
    nt.links.new(attr.outputs["Color"], alpha.inputs[0])
    nt.links.new(alpha.outputs[0], next(s for s in bsdf.inputs if s.identifier == "Alpha"))
    me.materials.append(mat)
    return ob


def load_eyebrows(gender, base_macro, asset="eyebrow001"):
    """Augenbrauen: ein Asset reicht (auf der Karte sind Brauen-Formen nicht lesbar);
    gleiche Material-Strategie wie die Haare, Farbe folgt der Haarfarbe (character.py)."""
    basemesh = HS.create_human(macro_detail_dict=dict(base_macro, gender=gender))
    folder = os.path.join(LS.get_user_data(), "eyebrows", asset)
    ob = HS.add_mhclo_asset(os.path.join(folder, asset + ".mhclo"), basemesh,
                            asset_type="Eyebrows", subdiv_levels=0, set_up_rigging=False)
    ob.data.materials.clear()
    tex = next(os.path.join(folder, f) for f in sorted(os.listdir(folder)) if f.endswith(".png"))
    ob.data.materials.append(hair_material(asset, tex))
    world = ob.matrix_world.copy()
    ob.parent = None
    ob.data.transform(world)
    ob.matrix_world.identity()
    for mod in list(ob.modifiers):
        ob.modifiers.remove(mod)
    bpy.data.objects.remove(basemesh, do_unlink=True)
    return ob


def make_style(hs, assets, body, rig, clothes_lib, L, coll):
    asset, scale, extra = HAIRSTYLES[hs]
    if asset == "buzz":
        ob = buzz_cap(body, rig, clothes_lib, L)
        ob.data.materials.append(_hair_node_material("buzz", strand_texture("SQ_HairTex_buzz", fine=True)))
    else:
        src = assets[asset]
        ob = bpy.data.objects.new(hs, src.data.copy())
    coll.objects.link(ob)
    me = ob.data
    if scale != 1.0:  # Volumen um die Kopfmitte
        c = L["center"]
        for v in me.vertices:
            v.co = c + (np.array(v.co) - c) * scale
    if extra == "+drop":  # Locken nach unten länger: unterhalb der Kopfmitte strecken
        cz = L["center"][2]
        for v in me.vertices:
            if v.co.z < cz:
                v.co.z = cz - (cz - v.co.z) * 1.9
    if extra == "+nape":
        extend_nape(ob, L, body, clothes_lib)
    if extra == "+bun":
        knot = bun(L)
        coll.objects.link(knot)
        knot.data.materials.append(_hair_node_material("bun", strand_texture("SQ_HairTex_bun")))
        _join(ob, knot)
    if asset != "buzz":   # die Buzz-Kappe IST schon eine deckende Fläche
        hair_cap(ob, body, rig, clothes_lib)
    return ob


def build():
    body_lib = _lib("avatar_body.py")
    clothes_lib = _lib("avatar_clothes.py")
    coll = bpy.data.collections[COLLECTION]
    out = {}
    for tag, (_, gender) in body_lib["FIGURES"].items():
        rig, body = bpy.data.objects[f"SQ_Rig_{tag}"], bpy.data.objects[f"SQ_Body_{tag}"]
        for ob in [o for o in coll.objects
                   if o.name.startswith(("SQ_H_", "SQ_B_", "SQ_Brows_")) and o.name.endswith(f"_{tag}")]:
            bpy.data.objects.remove(ob, do_unlink=True)
        body_lib["_activate"](coll)
        assets = load_hair_assets(gender, body_lib["BASE_MACRO"], body_lib["_activate"])
        L = head_landmarks(body)
        for hs in HAIRSTYLES:
            ob = make_style(hs, assets, body, rig, clothes_lib, L, coll)
            ob.name = ob.data.name = f"SQ_H_{hs}_{tag}"
            clothes_lib["bind_to_body"](ob, body, rig)
            ob.data.calc_loop_triangles()
            out[ob.name] = len(ob.data.loop_triangles)
        for ob in assets.values():  # Roh-Assets nur als Vorlage
            bpy.data.objects.remove(ob, do_unlink=True)
        brows = load_eyebrows(gender, body_lib["BASE_MACRO"])
        brows.name = brows.data.name = f"SQ_Brows_{tag}"
        clothes_lib["bind_to_body"](brows, body, rig)
        F = face_landmarks(body, L)
        for fh in BEARDS:
            ob = make_beard(fh, body, rig, clothes_lib, L, F, coll)
            ob.name = ob.data.name = f"SQ_B_{fh}_{tag}"
            clothes_lib["bind_to_body"](ob, body, rig)
            out[ob.name] = len(ob.data.vertices)
        body_lib["_activate"](bpy.context.scene.collection)
    return out


def rebuild_styles(styles):
    """Nur einzelne Frisuren neu bauen (z. B. ("HS09",)) — Bärte, Brauen und die übrigen
    Frisuren bleiben, wie sie sind."""
    body_lib = _lib("avatar_body.py")
    clothes_lib = _lib("avatar_clothes.py")
    coll = bpy.data.collections[COLLECTION]
    out = {}
    for tag, (_, gender) in body_lib["FIGURES"].items():
        rig, body = bpy.data.objects[f"SQ_Rig_{tag}"], bpy.data.objects[f"SQ_Body_{tag}"]
        body_lib["_activate"](coll)
        assets = load_hair_assets(gender, body_lib["BASE_MACRO"], body_lib["_activate"])
        L = head_landmarks(body)
        for hs in styles:
            old = bpy.data.objects.get(f"SQ_H_{hs}_{tag}")
            hidden = old.hide_get() if old else True
            if old is not None:
                bpy.data.objects.remove(old, do_unlink=True)
            ob = make_style(hs, assets, body, rig, clothes_lib, L, coll)
            ob.name = ob.data.name = f"SQ_H_{hs}_{tag}"
            clothes_lib["bind_to_body"](ob, body, rig)
            ob.hide_set(hidden)
            ob.data.calc_loop_triangles()
            out[ob.name] = len(ob.data.loop_triangles)
        for ob in assets.values():
            bpy.data.objects.remove(ob, do_unlink=True)
        body_lib["_activate"](bpy.context.scene.collection)
    return out


if __name__ == "__main__":
    print(json.dumps(build(), indent=1))
