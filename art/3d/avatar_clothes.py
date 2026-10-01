# Kleidung des 3D-Karten-Avatars — alles eigene Modelle (Entscheidung 01.10.2026), aber so
# gebaut, dass jedes Teil automatisch auf JEDEN Körpertyp passt:
#
#   1. Schnitt (cut_from_body): eng anliegende Teile (Trikot, Radhose) entstehen aus der
#      Körperoberfläche — Bereich nach Knochen auswählen, an Ebenen durch die Knochenachsen
#      sauber abschneiden (Ärmel, Saum, Hals, Beinlänge), ein paar Millimeter abheben,
#      Säume mit Materialstärke + Stehkragen.
#   2. Anbinden (bind_to_body): jeder Kleidungspunkt merkt sich das nächste Körperdreieck
#      (baryzentrisch) und seinen Abstand entlang der Körpernormalen — daraus entstehen
#      dieselben Morph-Ziele wie am Körper (M<muskel>_W<gewicht>) und dieselben
#      Skelett-Gewichte. Funktioniert auch für frei modellierte, lockere Teile später.
#
# Ausführen NACH avatar_body.py (braucht SQ_Rig_<g>/SQ_Body_<g>):
#   p = r"C:\Users\enils\Desktop\Fahrrad RPG\art\3d\avatar_clothes.py"
#   exec(compile(open(p, encoding="utf-8").read(), p, "exec"), {"__name__": "__main__"})
#
# Benennung: SQ_C_<slot>_<item>_<g> mit <item> aus src/saddlequest/cosmetics.py
# (top_jersey, bottom_bibs, …). Klassisch vs. Techwear ist KEIN eigener Schnitt, sondern
# ein Design (Masken-Textur) auf demselben Schnitt — top_jersey/top_neon/top_champion
# teilen sich das Trikot-Mesh.

import json

import bmesh
import bpy
import numpy as np
from mathutils import Vector, geometry
from mathutils.bvhtree import BVHTree

COLLECTION = "SQ_Avatar"
TORSO = {"pelvis", "spine_01", "spine_02", "spine_03", "clavicle_l", "clavicle_r", "neck_01"}
UPPERARMS = {"upperarm_l", "upperarm_r"}
THIGHS = {"thigh_l", "thigh_r"}


# ---------------------------------------------------------------- Hilfen

def _bone(rig, name):
    b = rig.data.bones[name]
    return Vector(b.head_local), Vector(b.tail_local)


def _vertex_normals(pos, tris):
    fn = np.cross(pos[tris[:, 1]] - pos[tris[:, 0]], pos[tris[:, 2]] - pos[tris[:, 0]])
    vn = np.zeros_like(pos)
    for k in range(3):
        np.add.at(vn, tris[:, k], fn)
    return vn / np.clip(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12, None)


def _cloth_material(name, color):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    sock = {s.identifier: s for s in bsdf.inputs}
    sock["Base Color"].default_value = (*color, 1.0)
    sock["Roughness"].default_value = 0.7
    mat.diffuse_color = (*color, 1.0)
    return mat


# ---------------------------------------------------------------- 1. Schnitt

def cut_from_body(body, rig, keep_bones, cuts, offset, collar=None, rim=0.0025):
    """Neues bmesh aus dem Körperbereich `keep_bones`.

    cuts: [(punkt, normale, knochen|None)] — alles VOR der Ebene (Seite der Normalen)
    fliegt raus; mit `knochen` nur in Flächen, deren Punkte überwiegend an diesen Knochen
    hängen (sonst würde z. B. der Ärmelschnitt auch den Rumpf zerschneiden).
    """
    bm = bmesh.new()
    bm.from_mesh(body.data)
    deform = bm.verts.layers.deform.active
    names = {g.index: g.name for g in body.vertex_groups}

    def dominant(v):
        w = v[deform]
        return names[max(w.keys(), key=lambda k: w[k])] if len(w) else None

    bmesh.ops.delete(bm, geom=[v for v in bm.verts if dominant(v) not in keep_bones], context="VERTS")
    for co, no, bones in cuts:
        if bones:
            faces = [f for f in bm.faces if sum(dominant(v) in bones for v in f.verts) * 2 >= len(f.verts)]
        else:
            faces = list(bm.faces)
        geom = list({e for f in faces for e in f.edges}) + faces + list({v for f in faces for v in f.verts})
        bmesh.ops.bisect_plane(bm, geom=geom, plane_co=co, plane_no=no, clear_outer=True)
    # lose Splitter des Schnitts entfernen
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")

    bm.normal_update()
    for v in bm.verts:
        v.co += v.normal * offset

    if collar:  # Stehkragen: Halsausschnitt nach oben ziehen
        height, z_min, center = collar
        neck = [e for e in bm.edges if e.is_boundary and min(v.co.z for v in e.verts) > z_min]
        ret = bmesh.ops.extrude_edge_only(bm, edges=neck)
        for v in [g for g in ret["geom"] if isinstance(g, bmesh.types.BMVert)]:
            radial = Vector((v.co.x - center.x, v.co.y - center.y, 0.0))
            v.co += Vector((0.0, 0.0, height)) + (radial.normalized() * 0.003 if radial.length else Vector())

    if rim:  # Materialstärke an allen Säumen: Kante nach innen umschlagen
        bm.normal_update()
        boundary = [e for e in bm.edges if e.is_boundary]
        src = {v for e in boundary for v in e.verts}
        normals = {v: v.normal.copy() for v in src}
        ret = bmesh.ops.extrude_edge_only(bm, edges=boundary)
        for v in [g for g in ret["geom"] if isinstance(g, bmesh.types.BMVert)]:
            origin = next((e.other_vert(v) for e in v.link_edges if e.other_vert(v) in src), None)
            if origin is not None:
                v.co = origin.co - normals[origin] * rim
    return bm


# ---------------------------------------------------------------- 2. Anbinden

def bind_to_body(garment, body, rig):
    """Morph-Ziele + Skelett-Gewichte vom Körper auf das Kleidungsstück übertragen."""
    bme = body.data
    bme.calc_loop_triangles()
    tris = np.array([t.vertices[:] for t in bme.loop_triangles])
    base = np.array([v.co[:] for v in bme.vertices])
    vn_base = _vertex_normals(base, tris)
    bvh = BVHTree.FromPolygons([Vector(p) for p in base], tris.tolist())
    one = (Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1)))

    binds = []
    for v in garment.data.vertices:
        loc, _, ti, _ = bvh.find_nearest(v.co)
        a, b, c = (Vector(base[i]) for i in tris[ti])
        bary = np.array(geometry.barycentric_transform(loc, a, b, c, *one))
        n = bary @ vn_base[tris[ti]]
        n /= np.linalg.norm(n)
        off = float(np.dot(np.array(v.co) - np.array(loc), n))
        resid = np.array(v.co) - (np.array(loc) + n * off)  # Querversatz, bleibt in allen Morphs
        binds.append((ti, bary, off, resid))

    def place(pos, vn):
        out = []
        for ti, bary, off, resid in binds:
            idx = tris[ti]
            n = bary @ vn[idx]
            out.append(bary @ pos[idx] + n / np.linalg.norm(n) * off + resid)
        return out

    for v, co in zip(garment.data.vertices, place(base, vn_base)):
        v.co = co
    garment.shape_key_add(name="Basis", from_mix=False)
    for kb in bme.shape_keys.key_blocks[1:]:
        pos = np.array([d.co[:] for d in kb.data])
        gk = garment.shape_key_add(name=kb.name, from_mix=False)
        for d, co in zip(gk.data, place(pos, _vertex_normals(pos, tris))):
            d.co = co

    # Gewichte: baryzentrisch aus den drei Körperpunkten gemischt
    names = {g.index: g.name for g in body.vertex_groups}
    body_w = [{names[g.group]: g.weight for g in v.groups} for v in bme.vertices]
    groups = {}
    for gi, (ti, bary, _, _) in enumerate(binds):
        mix = {}
        for k, vi in enumerate(tris[ti]):
            for name, w in body_w[vi].items():
                mix[name] = mix.get(name, 0.0) + w * float(bary[k])
        for name, w in mix.items():
            if w > 0.001:
                if name not in groups:
                    groups[name] = garment.vertex_groups.new(name=name)
                groups[name].add([gi], w, "REPLACE")
    mod = garment.modifiers.new("Armature", "ARMATURE")
    mod.object = rig
    garment.parent = rig
    garment.matrix_parent_inverse = body.matrix_parent_inverse.copy()
    garment.matrix_basis = body.matrix_basis.copy()
    offs = [b[2] for b in binds]
    return {"min_mm": round(min(offs) * 1000, 1), "max_mm": round(max(offs) * 1000, 1)}


# ---------------------------------------------------------------- Schnitte

def jersey(body, rig):
    """Kurzarm-Radtrikot: Hüfte bis Hals, Ärmel bis Mitte Oberarm, Stehkragen."""
    neck_h, _ = _bone(rig, "neck_01")
    pelvis_h, _ = _bone(rig, "pelvis")
    cuts = []
    for side in ("l", "r"):
        h, t = _bone(rig, f"upperarm_{side}")
        cuts.append((h + (t - h) * 0.48, (t - h).normalized(), {f"upperarm_{side}"}))
    cuts.append((neck_h + Vector((0, 0, 0.012)), Vector((0, 0, 1)), None))   # Halsausschnitt
    # Saum schräg wie beim echten Trikot: vorn kürzer (≈ +3 cm), hinten länger (≈ -3 cm)
    # — ein waagrechter Schnitt ließ vorn eine Zunge bis in den Schritt hängen.
    # (Figur blickt nach -Y, also ist -Y vorn.)
    cuts.append((pelvis_h + Vector((0, 0, 0.012)), Vector((0, -0.25, -1)).normalized(), None))
    return cut_from_body(body, rig, TORSO | UPPERARMS, cuts, offset=0.006,
                         collar=(0.014, neck_h.z - 0.03, neck_h))


def bibs(body, rig):
    """Radhose (Bib-Short): Bauchnabel bis gut eine Handbreit über dem Knie."""
    spine_h, _ = _bone(rig, "spine_01")
    cuts = []
    for side in ("l", "r"):
        h, t = _bone(rig, f"thigh_{side}")
        cuts.append((h + (t - h) * 0.72, (t - h).normalized(), {f"thigh_{side}"}))
    cuts.append((spine_h + Vector((0, 0, 0.03)), Vector((0, 0, 1)), None))
    return cut_from_body(body, rig, {"pelvis", "spine_01", "spine_02"} | THIGHS, cuts, offset=0.003)


GARMENTS = {
    # Schnitt-id → (Schnittfunktion, Vorschau-Farbe)
    "top_jersey": (jersey, (0.05, 0.06, 0.08)),
    "bottom_bibs": (bibs, (0.015, 0.015, 0.02)),
}


# ---------------------------------------------------------------- 3. Designs (Masken)
# Ein Design ist eine Masken-Textur auf einem Schnitt: R = Zweitfarbe, G = Leuchtlinien
# (Akzentfarbe, emissiv), B = Besatz (Kragen/Reißverschluss/Bündchen), sonst Hauptfarbe.
# Die App färbt die Kanäle mit Paletten-Farben (feste Paletten, docs/charakter.md) — ein
# Schnitt trägt so beliebig viele Designs. Muster werden in 3D an den Knochen berechnet
# (nicht in UV-Koordinaten), damit sie auf M/F und jedem Körpertyp gleich sitzen.

def _landmarks(rig):
    L = {n: _bone(rig, n) for n in ("neck_01", "spine_01", "spine_03", "pelvis",
                                    "upperarm_l", "upperarm_r", "thigh_l", "thigh_r")}
    L["spine_y"] = L["spine_03"][0].y
    return L


def _axis_t(P, h, t):
    d = np.array(t - h)
    return (P - np.array(h)) @ d / d.dot(d)


def _azimuth(P, cy):
    """Winkel um die Körperlängsachse: 0° = vorn (-Y), ±90° = Seiten, 180° = hinten."""
    return np.degrees(np.arctan2(P[:, 0], -(P[:, 1] - cy)))


def _seg_dist_xz(P, a, b):
    """Abstand zur Strecke a→b in der Frontalebene (x, z)."""
    p, a, b = P[:, [0, 2]], np.array(a), np.array(b)
    ab = b - a
    t = np.clip((p - a) @ ab / ab.dot(ab), 0, 1)
    return np.linalg.norm(p - (a + t[:, None] * ab), axis=1)


def _sleeve_t(P, L):
    """Position entlang des Oberarms (0 = Schulter, 1 = Ellbogen) — NUR außerhalb der
    Schulterbreite; am Rumpf -1 (die Achsprojektion allein trifft sonst auch die Flanken)."""
    tl = _axis_t(P, *L["upperarm_l"])
    tr = _axis_t(P, *L["upperarm_r"])
    on_arm = np.abs(P[:, 0]) > L["upperarm_l"][0].x - 0.01
    return np.where(on_arm, np.where(P[:, 0] > 0, tl, tr), -1.0)


def _jersey_trim(P, L):
    neck = L["neck_01"][0]
    front = P[:, 1] < L["spine_y"]
    return (P[:, 2] > neck.z - 0.004) | (front & (np.abs(P[:, 0]) < 0.006))  # Kragen + Reißverschluss


def design_jersey_classic(P, L):
    z0 = L["spine_03"][0].z + 0.05
    band = (P[:, 2] > z0) & (P[:, 2] < z0 + 0.08)
    cuff = _sleeve_t(P, L) > 0.38
    return np.stack([band | cuff, np.zeros(len(P), bool), _jersey_trim(P, L)], 1)


def design_jersey_techwear(P, L):
    sh_z = L["upperarm_l"][0].z
    az = np.abs(_azimuth(P, L["spine_y"]))
    sleeve = _sleeve_t(P, L)
    on_torso = sleeve < 0
    side = on_torso & (az > 62) & (az < 118) & (P[:, 2] < sh_z - 0.07)        # Seitenpaneele
    edge = on_torso & (np.abs(az - 62) < 2.2) & (P[:, 2] < sh_z - 0.07)       # Paneel-Naht leuchtet
    tip = (0.0, L["spine_03"][0].z + 0.01)
    chevron = (az < 55) & (np.minimum(                                         # V-Linien Schulter → Brustbein
        _seg_dist_xz(P, (0.13, sh_z - 0.02), tip), _seg_dist_xz(P, (-0.13, sh_z - 0.02), tip)) < 0.0035)
    cuff_line = (sleeve > 0.40) & (sleeve < 0.425)
    return np.stack([side, edge | chevron | cuff_line, _jersey_trim(P, L)], 1)


def design_bibs(P, L):
    hip_z = L["thigh_l"][0].z
    out = np.zeros(len(P))
    t = np.zeros(len(P))
    for side, sign in (("thigh_l", 1), ("thigh_r", -1)):
        h, tail = L[side]
        ts = _axis_t(P, h, tail)
        axis_x = h.x + np.clip(ts, 0, 1) * (tail.x - h.x)
        mine = np.sign(P[:, 0]) == sign
        out = np.where(mine, (P[:, 0] - axis_x) * sign, out)   # nach außen positiv
        t = np.where(mine, ts, t)
    legs = P[:, 2] < hip_z
    stripe = legs & (out > 0.045)
    line = legs & (np.abs(out - 0.045) < 0.0035)
    grip = legs & (t > 0.64)                                   # Beinabschluss (Silikonband)
    waist = P[:, 2] > L["spine_01"][0].z + 0.012
    return np.stack([stripe, line, grip | waist], 1)


DESIGNS = {
    # Design-id (= item-id aus cosmetics.py) → (Schnitt, Musterfunktion, Vorschau-Farben
    # Haupt / Zweit / Besatz / Akzent). Die echten Farben kommen aus den Paletten.
    "top_jersey": ("top_jersey", design_jersey_classic, ("1f4fd6", "f2f2f2", "111318", "34d9ff")),
    "top_neon": ("top_jersey", design_jersey_techwear, ("121419", "2a3040", "0b0c0e", "34d9ff")),
    "bottom_bibs": ("bottom_bibs", design_bibs, ("0d0e11", "1c1f27", "08090b", "34d9ff")),
}


def bake_mask(garment, pattern, L, size=512):
    """Masken-Textur im UV-Raum: je Texel den 3D-Ruhepunkt bestimmen und das Muster dort
    auswerten. Leichte Dilatation (-0,02) gegen Lücken an UV-Inselrändern."""
    me = garment.data
    me.calc_loop_triangles()
    uv = me.uv_layers.active.data
    co = np.array([v.co[:] for v in me.vertices])
    img = np.zeros((size, size, 4), np.float32)
    img[..., 3] = 1.0
    for lt in me.loop_triangles:
        uvs = np.array([uv[i].uv[:] for i in lt.loops]) * size
        (x0, y0), (x1, y1), (x2, y2) = uvs
        det = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(det) < 1e-9:
            continue
        lo = np.clip(np.floor(uvs.min(0)).astype(int), 0, size - 1)
        hi = np.clip(np.ceil(uvs.max(0)).astype(int), 0, size - 1)
        xs, ys = np.meshgrid(np.arange(lo[0], hi[0] + 1), np.arange(lo[1], hi[1] + 1))
        px, py = xs + 0.5, ys + 0.5
        l0 = ((y1 - y2) * (px - x2) + (x2 - x1) * (py - y2)) / det
        l1 = ((y2 - y0) * (px - x2) + (x0 - x2) * (py - y2)) / det
        l2 = 1 - l0 - l1
        inside = (l0 >= -0.02) & (l1 >= -0.02) & (l2 >= -0.02)
        if not inside.any():
            continue
        ps = co[list(lt.vertices)]
        P = l0[inside, None] * ps[0] + l1[inside, None] * ps[1] + l2[inside, None] * ps[2]
        img[ys[inside], xs[inside], :3] = pattern(P, L).astype(np.float32)
    return img


def design_material(design, garment, rig, size=512):
    cut, pattern, colors = DESIGNS[design]
    name = f"SQ_Design_{design}_{garment.name.rsplit('_', 1)[1]}"
    image = bpy.data.images.get(name) or bpy.data.images.new(name, size, size)
    # Farbraum VOR den Pixeln setzen: das Umstellen erzeugt ein generiertes Bild neu (leer).
    image.colorspace_settings.name = "Non-Color"
    image.pixels.foreach_set(bake_mask(garment, pattern, _landmarks(rig), size).ravel())
    image.update()
    image.pack()

    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    nt = mat.node_tree
    for n in [n for n in nt.nodes if n.type not in ("BSDF_PRINCIPLED", "OUTPUT_MATERIAL")]:
        nt.nodes.remove(n)
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    sock = {s.identifier: s for s in bsdf.inputs}
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = image
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(tex.outputs["Color"], sep.inputs[0])

    def rgb(hexcode, label):
        node = nt.nodes.new("ShaderNodeRGB")
        node.label = node.name = label  # die App setzt dieselben Rollen aus der Palette
        h = hexcode
        lin = lambda c: c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
        node.outputs[0].default_value = (*(lin(int(h[i:i + 2], 16) / 255) for i in (0, 2, 4)), 1.0)
        return node.outputs[0]

    def mix(fac, a, b):
        node = nt.nodes.new("ShaderNodeMix")
        node.data_type = "RGBA"
        ins = {s.identifier: s for s in node.inputs}
        nt.links.new(fac, ins["Factor_Float"])
        nt.links.new(a, ins["A_Color"])
        nt.links.new(b, ins["B_Color"])
        return next(s for s in node.outputs if s.identifier == "Result_Color")

    main, second, trim, accent = (rgb(c, l) for c, l in zip(colors, ("SQ_Main", "SQ_Second", "SQ_Trim", "SQ_Accent")))
    base = mix(sep.outputs[2], mix(sep.outputs[0], main, second), trim)
    nt.links.new(base, sock["Base Color"])
    nt.links.new(accent, sock["Emission Color"])
    glow = nt.nodes.new("ShaderNodeMath")
    glow.operation = "MULTIPLY"
    glow.inputs[1].default_value = 3.0
    nt.links.new(sep.outputs[1], glow.inputs[0])
    nt.links.new(glow.outputs[0], sock["Emission Strength"])
    sock["Roughness"].default_value = 0.65
    mat["sq_design"] = json.dumps({"design": design, "cut": cut,
                                   "channels": {"R": "second", "G": "accent", "B": "trim"}})
    return mat


def make_uvs(ob):
    """Eigene, überlappungsfreie UVs: die des MakeHuman-Proxys legen Vorder- und Rückseite
    übereinander (gemessen: das Brust-V erschien auch auf dem Rücken)."""
    # Edit-Modus-Operatoren brauchen ein echtes aktives Objekt (ein temp_override reicht
    # für mesh.select_all nicht — gemessen: poll() schlägt fehl).
    layer = bpy.context.view_layer
    previous = layer.objects.active
    for other in layer.objects:
        other.select_set(False)
    ob.select_set(True)
    layer.objects.active = ob
    try:
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=0.02)
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
        ob.select_set(False)
        layer.objects.active = previous


def apply_design(garment, design, rig):
    garment.data.materials.clear()
    garment.data.materials.append(design_material(design, garment, rig))


def build():
    coll = bpy.data.collections[COLLECTION]
    out = {}
    for tag in ("M", "F"):
        rig, body = bpy.data.objects[f"SQ_Rig_{tag}"], bpy.data.objects[f"SQ_Body_{tag}"]
        for item, (cut, color) in GARMENTS.items():
            slot = item.split("_")[0]
            name = f"SQ_C_{slot}_{item.split('_', 1)[1]}_{tag}"
            old = bpy.data.objects.get(name)
            if old is not None:
                bpy.data.objects.remove(old, do_unlink=True)
            bm = cut(body, rig)
            me = bpy.data.meshes.new(name)
            bm.to_mesh(me)
            bm.free()
            for poly in me.polygons:
                poly.use_smooth = True
            me.materials.append(_cloth_material(f"SQ_Cloth_{slot}", color))
            ob = bpy.data.objects.new(name, me)
            coll.objects.link(ob)
            make_uvs(ob)
            stats = bind_to_body(ob, body, rig)
            # Körpertyp-Vorschau mitziehen (gleiche Einflüsse wie am Körper)
            for kb in ob.data.shape_keys.key_blocks[1:]:
                kb.value = body.data.shape_keys.key_blocks[kb.name].value
            apply_design(ob, item, rig)  # Standard-Design = gleichnamiges Katalog-Item
            out[name] = {"verts": len(me.vertices), "offset": stats}
    return out


if __name__ == "__main__":
    print(json.dumps(build(), indent=1))
