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

def drape_column(bm, center, z_ref, band, stiffness, exclude):
    """Lockerer Fall am Rumpf: unterhalb von z_ref hängt der Stoff (fast) gerade herab, statt
    sich an Taille/Bauch zu schmiegen — je Richtung um die Längsachse mindestens so weit
    außen wie an der breitesten Stelle im Band [z_ref, z_ref + band]."""
    import math
    bins = 32
    cx, cy = center

    def polar(v):
        dx, dy = v.co.x - cx, v.co.y - cy
        return math.hypot(dx, dy), int((math.atan2(dx, -dy) + math.pi) / (2 * math.pi) * bins) % bins

    ref = [0.0] * bins
    for v in bm.verts:
        if not exclude(v) and z_ref <= v.co.z <= z_ref + band:
            r, b = polar(v)
            ref[b] = max(ref[b], r)
    ref = [max(ref[(b + k) % bins] for k in (-1, 0, 1)) for b in range(bins)]  # Lücken glätten
    for v in bm.verts:
        if exclude(v) or v.co.z >= z_ref:
            continue
        r, b = polar(v)
        if 0 < r < ref[b]:
            s = (r + (ref[b] - r) * stiffness) / r
            v.co.x, v.co.y = cx + (v.co.x - cx) * s, cy + (v.co.y - cy) * s


def push_out(bm, body, min_off):
    """Kollision: jeden Stoffpunkt auf mindestens `min_off` vor die Körperoberfläche schieben.
    Nötig nach dem Glätten — Laplace-Glätten schrumpft dünne Röhren (Beine, Ärmel) bei der
    groben Proxy-Topologie um mehr als den Stoffabstand (gemessen: Haut drückte durch)."""
    me = body.data
    me.calc_loop_triangles()
    bvh = BVHTree.FromPolygons([v.co.copy() for v in me.vertices],
                               [t.vertices[:] for t in me.loop_triangles])
    for v in bm.verts:
        loc, nrm, _, _ = bvh.find_nearest(v.co)
        if loc is not None:
            d = (v.co - loc).dot(nrm)
            if d < min_off:
                v.co += nrm * (min_off - d)


def flare_limb(bm, head, tail, t_from, amount, select, straight_from=None, side=0):
    """Ärmel/Hosenbein zur Öffnung hin weiter (amount in m am Ende), optional ab
    `straight_from` gerade fallend (Radius nicht kleiner als dort). Mit side=±1 bleibt die
    Innenseite (zur Körpermitte) unverändert — sonst wächst der Stoff in Rumpf/anderes Bein."""
    axis = tail - head
    length2 = axis.dot(axis)
    verts = [v for v in bm.verts if select(v)]
    data = []
    for v in verts:
        t = (v.co - head).dot(axis) / length2
        foot = head + axis * t
        data.append((v, t, foot, v.co - foot))
    floor = 0.0
    if straight_from is not None:
        rs = sorted(d[3].length for d in data if abs(d[1] - straight_from) < 0.06)
        floor = rs[int(len(rs) * 0.8)] if rs else 0.0
    for v, t, foot, radial in data:
        r = radial.length
        if r == 0 or (side and radial.x * side < -0.3 * r):
            continue
        target = r
        if straight_from is not None and t > straight_from:
            target = max(target, floor)
        if t > t_from:
            target += amount * min(1.0, (t - t_from) / max(1e-6, 1.0 - t_from))
        v.co = foot + radial * (target / r)


def cut_from_body(body, rig, keep_bones, cuts, offset, collar=None, rim=0.0025, shape=None, smooth=0):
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
    if shape:  # lockerer Fall (drape_column / flare_limb)
        shape(bm)
    for _ in range(smooth):  # Körperdetails aus lockerem Stoff glätten, Säume bleiben
        inner = [v for v in bm.verts if not v.is_boundary]
        bmesh.ops.smooth_vert(bm, verts=inner, factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    if shape or smooth:
        push_out(bm, body, offset * 0.6)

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

def _dominant(vertex, names):
    return names[max(vertex.groups, key=lambda g: g.weight).group] if len(vertex.groups) else None


def bind_to_body(garment, body, rig):
    """Morph-Ziele (und, falls nicht geerbt, Skelett-Gewichte) vom Körper übertragen.

    Aus dem Körper geschnittene Teile ERBEN ihre Gewichte (gleiche Gruppen-Reihenfolge) —
    die bleiben. Das Bezugsdreieck wird nur auf demselben Körperteil (+ Nachbarknochen)
    gesucht: bei lockerem Stoff liegt das nächste Dreieck sonst gern am falschen Teil
    (Innenseite linkes Hosenbein → rechtes Bein) und der Stoff risse beim Gehen.
    """
    bme = body.data
    bme.calc_loop_triangles()
    tris = np.array([t.vertices[:] for t in bme.loop_triangles])
    base = np.array([v.co[:] for v in bme.vertices])
    vn_base = _vertex_normals(base, tris)
    points = [Vector(p) for p in base]
    one = (Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1)))
    body_names = {g.index: g.name for g in body.vertex_groups}
    body_dom = [_dominant(v, body_names) for v in bme.vertices]
    tri_bone = [max(set(body_dom[i] for i in t), key=[body_dom[i] for i in t].count) for t in tris]
    inherited = len(garment.vertex_groups) > 0
    garment_names = {g.index: g.name for g in garment.vertex_groups}

    def family(bone):
        b = rig.data.bones.get(bone) if bone else None
        if b is None:
            return None
        return frozenset([b.name] + ([b.parent.name] if b.parent else []) + [c.name for c in b.children])

    trees = {}

    def tree(fam):
        if fam not in trees:
            idx = [i for i, b in enumerate(tri_bone) if fam is None or b in fam]
            trees[fam] = (BVHTree.FromPolygons(points, tris[idx].tolist()), idx) if idx else None
        return trees[fam] or tree(None)

    binds = []
    for v in garment.data.vertices:
        fam = family(_dominant(v, garment_names)) if inherited else None
        bvh, idx = tree(fam)
        loc, _, local_ti, _ = bvh.find_nearest(v.co)
        ti = idx[local_ti]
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
        gk.value = 0.0  # Shape-Keys starten mit 1,0 (gemessen) → explizit aus
        for d, co in zip(gk.data, place(pos, _vertex_normals(pos, tris))):
            d.co = co

    # Gewichte: geerbte behalten; sonst baryzentrisch aus den drei Körperpunkten gemischt
    names = body_names
    body_w = [{names[g.group]: g.weight for g in v.groups} for v in bme.vertices]
    groups = {}
    for gi, (ti, bary, _, _) in enumerate([] if inherited else binds):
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

# Hosen-Bund unter den Oberteilen (Feedback 06.10.2026: die Radhose stach beim Fahren durchs
# Trikot — gemessen 3 mm Abstand, am umgeschlagenen Trikotsaum nur 0,4 mm; das reicht bei der
# groben Topologie nicht, Shorts/Hose (12–13 mm) lagen sogar ganz außen). Jetzt endet jeder
# Bund knapp über dem Trikotsaum (dem höchsten aller Oberteil-Säume, also immer verdeckt) und
# liegt im verdeckten Bereich eng an der Haut.
JERSEY_HEM = (0.012, Vector((0, -0.25, -1)).normalized())  # über dem Becken-Gelenk; vorn kürzer
WAIST_OVER_HEM = 0.025   # Bund so weit über dem Trikotsaum
TUCK_OFF = 0.0015        # Abstand Bund ↔ Haut, wo ein Oberteil darüber liegt


def _jersey_hem(rig):
    pelvis_h, _ = _bone(rig, "pelvis")
    dz, n = JERSEY_HEM
    return pelvis_h + Vector((0, 0, dz)), n


def _waist_cut(rig):
    """Schnitt-Ebene für jeden Hosen-Bund: parallel zum Trikotsaum, WAIST_OVER_HEM darüber."""
    c, n = _jersey_hem(rig)
    return (c - n * WAIST_OVER_HEM, -n, None)


def tuck_under_tops(bm, body, rig, offset):
    """Oberhalb des Trikotsaums den Stoff um (offset − TUCK_OFF) an die Haut ziehen; der
    Übergang läuft über ±1 cm um den Saum weich aus (Säume/Umschlag behalten ihre Stärke)."""
    c, n = _jersey_hem(rig)
    me = body.data
    me.calc_loop_triangles()
    bvh = BVHTree.FromPolygons([v.co.copy() for v in me.vertices], [t.vertices[:] for t in me.loop_triangles])
    for v in bm.verts:
        t = min(1.0, max(0.0, ((v.co - c).dot(-n) + 0.01) / 0.02))
        w = t * t * (3 - 2 * t)
        if w <= 0:
            continue
        loc, nrm, _, _ = bvh.find_nearest(v.co)
        if loc is not None:
            v.co -= nrm * (offset - TUCK_OFF) * w
    return bm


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
    cuts.append((*_jersey_hem(rig), None))
    return cut_from_body(body, rig, TORSO | UPPERARMS, cuts, offset=0.006,
                         collar=(0.014, neck_h.z - 0.03, neck_h))


def bibs(body, rig):
    """Radhose (Bib-Short): Bund unter dem Trikot bis gut eine Handbreit über dem Knie."""
    cuts = []
    for side in ("l", "r"):
        h, t = _bone(rig, f"thigh_{side}")
        cuts.append((h + (t - h) * 0.72, (t - h).normalized(), {f"thigh_{side}"}))
    cuts.append(_waist_cut(rig))
    bm = cut_from_body(body, rig, {"pelvis", "spine_01", "spine_02"} | THIGHS, cuts, offset=0.003)
    return tuck_under_tops(bm, body, rig, 0.003)


TEE_SLEEVE = 0.42      # T-Shirt-Ärmel bis knapp vor die Oberarmmitte
TEE_HEM = 0.035        # T-Shirt-Saum so weit unter dem Becken-Gelenk (Mitte)
SHIRT_SLEEVE = 0.40
SHIRT_HEM = 0.02
HEM_TILT = Vector((0, -0.2, -1)).normalized()  # vorn etwas kürzer — sonst hängt vorn ein Lappen in den Schritt


def _hem_plane(pelvis_h, drop):
    return pelvis_h - Vector((0, 0, drop)), HEM_TILT


def _tee(body, rig, offset, stiffness, sleeve_t, flare, smooth, hem_drop):
    """Rundhals-Shirt: gerader Saum, Ärmel weiten sich, Rumpf fällt ab der Brust gerade."""
    neck_h, _ = _bone(rig, "neck_01")
    pelvis_h, _ = _bone(rig, "pelvis")
    chest_h, _ = _bone(rig, "spine_03")
    arms = {s: _bone(rig, f"upperarm_{s}") for s in ("l", "r")}
    shoulder_x = arms["l"][0].x - 0.01
    cuts = []
    for s, (h, t) in arms.items():
        cuts.append((h + (t - h) * sleeve_t, (t - h).normalized(), {f"upperarm_{s}"}))
    cuts.append((neck_h - Vector((0, 0, 0.012)), Vector((0, -0.45, 1)).normalized(), None))  # Rundhals, vorn tiefer
    cuts.append((*_hem_plane(pelvis_h, hem_drop), None))                                   # Saum

    def shape(bm):
        drape_column(bm, (0.0, chest_h.y), chest_h.z + 0.06, 0.06, stiffness,
                     lambda v: abs(v.co.x) > shoulder_x)
        for s, sign in (("l", 1), ("r", -1)):
            h, t = arms[s]
            flare_limb(bm, h, t, sleeve_t * 0.4, flare, lambda v, sign=sign: v.co.x * sign > shoulder_x,
                       side=sign)
    return cut_from_body(body, rig, TORSO | UPPERARMS, cuts, offset=offset, shape=shape, smooth=smooth)


def tshirt(body, rig):
    return _tee(body, rig, offset=0.012, stiffness=0.85, sleeve_t=TEE_SLEEVE, flare=0.018, smooth=2,
                hem_drop=TEE_HEM)


def sportshirt(body, rig):
    """Sportshirt: anliegender als das T-Shirt, kaum Fall."""
    return _tee(body, rig, offset=0.007, stiffness=0.35, sleeve_t=SHIRT_SLEEVE, flare=0.006, smooth=1,
                hem_drop=SHIRT_HEM)


def _legwear(body, rig, offset, leg_t, calves, flare=0.0, straight=False, smooth=0):
    """Hosen: Bund unter dem Oberteil (_waist_cut), Beinende bei `leg_t` entlang Ober- bzw.
    Unterschenkel. flare weitet die Beinöffnung, straight lässt das Bein ab dem Knie gerade
    fallen."""
    hip_z = _bone(rig, "thigh_l")[0].z
    # Lange Hosen: Fuß-Flächen mitnehmen und mitschneiden — vorne innen am Knöchel hängen die
    # Flächen schon überwiegend am Fuß-Knochen; ohne sie fehlte dort ein Stück Hosenbein
    # (Feedback 06.10.2026: „unten vorne kaputt“), jetzt bestimmt allein die Schnittebene den Saum.
    feet = {"foot_l", "foot_r"} if calves else set()
    keep = {"pelvis", "spine_01", "spine_02"} | THIGHS | ({"calf_l", "calf_r"} if calves else set()) | feet
    legs = {s: f"{'calf' if calves else 'thigh'}_{s}" for s in ("l", "r")}
    cuts = []
    for s, bone in legs.items():
        h, t = _bone(rig, bone)
        cuts.append((h + (t - h) * leg_t, (t - h).normalized(), {bone} | ({f"foot_{s}"} if calves else set())))
    cuts.append(_waist_cut(rig))

    def shape(bm):
        for s, sign in (("l", 1), ("r", -1)):
            h, t = _bone(rig, legs[s])
            flare_limb(bm, h, t, leg_t * 0.5, flare,
                       lambda v, sign=sign: v.co.x * sign > 0.015 and v.co.z < hip_z,
                       straight_from=0.0 if straight else None, side=sign)
    bm = cut_from_body(body, rig, keep, cuts, offset=offset,
                       shape=shape if (flare or straight) else None, smooth=smooth)
    return tuck_under_tops(bm, body, rig, offset)


def shorts(body, rig):
    return _legwear(body, rig, offset=0.013, leg_t=0.85, calves=False, flare=0.02, smooth=2)


def pants(body, rig):
    return _legwear(body, rig, offset=0.012, leg_t=0.9, calves=True, straight=True, smooth=2)


def sport_tights(body, rig):
    """Sporthose als lange, eng anliegende Tights (wie die Radhose, nur bis zum Knöchel)."""
    return _legwear(body, rig, offset=0.003, leg_t=0.88, calves=True)


# Körperzonen (avatar_body.ZONES), die ein Schnitt KOMPLETT bedeckt → die App blendet diese
# Haut-Primitives aus, solange das Teil getragen wird (kein Durchstoßen, auch auf dem Rad).
HIDES = {
    "top_jersey": ("chest", "collar", "belly", "upperarm_hi"),   # Stehkragen deckt auch den Ausschnitt
    "top_tshirt": ("chest", "belly", "upperarm_hi"),
    "top_shirt": ("chest", "belly", "upperarm_hi"),
    "bottom_bibs": ("pelvis", "thigh_hi"),
    "bottom_shorts": ("pelvis", "thigh_hi"),
    "bottom_pants": ("pelvis", "thigh_hi", "thigh_lo", "calf_hi"),
    "bottom_sport": ("pelvis", "thigh_hi", "thigh_lo", "calf_hi"),
}

GARMENTS = {
    # Schnitt-id (= Katalog-Item mit diesem Schnitt) → (Schnittfunktion, Vorschau-Farbe)
    "top_jersey": (jersey, (0.05, 0.06, 0.08)),
    "top_tshirt": (tshirt, (0.2, 0.2, 0.22)),
    "top_shirt": (sportshirt, (0.05, 0.06, 0.08)),
    "bottom_bibs": (bibs, (0.015, 0.015, 0.02)),
    "bottom_shorts": (shorts, (0.1, 0.12, 0.16)),
    "bottom_pants": (pants, (0.05, 0.06, 0.1)),
    "bottom_sport": (sport_tights, (0.015, 0.015, 0.02)),
}


# ---------------------------------------------------------------- 3. Designs (Masken)
# Ein Design ist eine Masken-Textur auf einem Schnitt: R = Zweitfarbe, G = Leuchtlinien
# (Akzentfarbe, emissiv), B = Besatz (Kragen/Reißverschluss/Bündchen), sonst Hauptfarbe.
# Die App färbt die Kanäle mit Paletten-Farben (feste Paletten, docs/charakter.md) — ein
# Schnitt trägt so beliebig viele Designs. Muster werden in 3D an den Knochen berechnet
# (nicht in UV-Koordinaten), damit sie auf M/F und jedem Körpertyp gleich sitzen.

def _landmarks(rig):
    L = {n: _bone(rig, n) for n in ("neck_01", "spine_01", "spine_03", "pelvis",
                                    "upperarm_l", "upperarm_r", "thigh_l", "thigh_r", "calf_l", "calf_r")}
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


def _leg_outward(P, L, calves=False):
    """Seitlicher Abstand von der Beinachse (nach außen positiv) und Position entlang des
    Oberschenkels (0 = Hüfte, 1 = Knie, >1 = Unterschenkel)."""
    out = np.zeros(len(P))
    t = np.zeros(len(P))
    for s, sign in (("l", 1), ("r", -1)):
        h, tail = L[f"thigh_{s}"]
        ts = _axis_t(P, h, tail)
        axis_x = h.x + np.clip(ts, 0, 1) * (tail.x - h.x)
        if calves:
            ch, ct = L[f"calf_{s}"]
            tc = _axis_t(P, ch, ct)
            axis_x = np.where(ts > 1, ch.x + np.clip(tc, 0, 1) * (ct.x - ch.x), axis_x)
            ts = np.where(ts > 1, 1 + tc, ts)
        mine = np.sign(P[:, 0]) == sign
        out = np.where(mine, (P[:, 0] - axis_x) * sign, out)
        t = np.where(mine, ts, t)
    return out, t


def _leg_frame(P, L):
    """Lage um das Bein: Winkel (Grad) von der Außenseite aus, Abstand zur Beinachse und
    Position entlang des Beins (0 = Hüfte, 1 = Knie, 2 = Knöchel). Die Achse ist der
    durchgehende Linienzug Hüfte → Knie → Knöchel — ein Seitenstreifen als Winkel läuft so
    ohne Sprung über das Knie (Feedback 06.10.2026: als seitlicher x-Abstand gerechnet sprang
    er am Knie, wo die Achse vom Ober- auf den Unterschenkel wechselt)."""
    theta = np.zeros(len(P))
    radius = np.ones(len(P))
    s = np.zeros(len(P))
    for side, sign in (("l", 1.0), ("r", -1.0)):
        (h, k), (_, a) = L[f"thigh_{side}"], L[f"calf_{side}"]
        mine = np.sign(P[:, 0]) == sign
        best = np.full(len(P), np.inf)
        for i, (p0, p1) in enumerate(((h, k), (k, a))):
            p0, p1 = np.array(p0), np.array(p1)
            d = p1 - p0
            u = np.clip((P - p0) @ d / d.dot(d), 0.0, 1.0)
            A = p0 + u[:, None] * d
            r = P - A
            dist = np.linalg.norm(r, axis=1)
            use = mine & (dist < best)
            best = np.where(use, dist, best)
            dn = d / np.linalg.norm(d)
            r_perp = r - (r @ dn)[:, None] * dn
            out = np.array([sign, 0.0, 0.0]) - dn * (sign * dn[0])
            out /= np.linalg.norm(out)
            fwd = np.cross(dn, out)
            ang = np.degrees(np.arctan2(r_perp @ fwd, r_perp @ out))
            theta = np.where(use, ang, theta)
            radius = np.where(use, np.maximum(np.linalg.norm(r_perp, axis=1), 1e-3), radius)
            s = np.where(use, i + u, s)
    return theta, radius, s


def _side_stripe(P, L, half_deg, line_m=0.0035):
    """Seitenpaneel (|Winkel| < half_deg) + Leuchtlinie gleicher Breite an beiden Kanten."""
    theta, radius, s = _leg_frame(P, L)
    a = np.abs(theta)
    line_deg = np.degrees(line_m / radius)
    return a < half_deg, np.abs(a - half_deg) < line_deg, s


def design_bibs(P, L):
    legs = P[:, 2] < L["thigh_l"][0].z
    stripe, line, s = _side_stripe(P, L, 34.0)
    grip = legs & (s > 0.64)                                   # Beinabschluss (Silikonband)
    waist = P[:, 2] > L["spine_01"][0].z + 0.012
    return np.stack([legs & stripe, legs & line, grip | waist], 1)


def design_sport(P, L):
    """Tights: Seitenpaneel + Leuchtlinie über die ganze Beinlänge, Bund und Knöchelbündchen."""
    legs = P[:, 2] < L["thigh_l"][0].z
    stripe, line, s = _side_stripe(P, L, 30.0)
    cuff = legs & (s > 1.80)
    waist = P[:, 2] > L["spine_01"][0].z + 0.01
    return np.stack([legs & stripe, legs & line, cuff | waist], 1)


def design_champion(P, L):
    """Champion-Trikot (verdient): zwei schmale Brustringe + doppelte Ärmelstreifen, Kragen.
    Bewusst KEINE Regenbogenstreifen (geschütztes Weltmeister-Symbol)."""
    z0 = L["spine_03"][0].z + 0.06
    z = P[:, 2]
    rings = ((z > z0) & (z < z0 + 0.022)) | ((z > z0 + 0.036) & (z < z0 + 0.058))
    s = _sleeve_t(P, L)
    cuffs = ((s > 0.30) & (s < 0.34)) | ((s > 0.38) & (s < 0.42))
    return np.stack([rings | cuffs, np.zeros(len(P), bool), _jersey_trim(P, L)], 1)


def _neckband(P, L, width=0.012):
    neck = L["neck_01"][0]
    cut_z = neck.z - 0.012 + 0.45 * (P[:, 1] - neck.y)        # dieselbe Ebene wie der Rundhals-Schnitt
    return P[:, 2] > cut_z - width


def design_tshirt(P, L):
    c, n = _hem_plane(L["pelvis"][0], TEE_HEM)
    hem = (P - np.array(c)) @ np.array(n) > -0.018           # 1,8 cm Saumband an der Schnittebene
    cuff = _sleeve_t(P, L) > TEE_SLEEVE - 0.035
    return np.stack([np.zeros(len(P), bool), np.zeros(len(P), bool), _neckband(P, L) | hem | cuff], 1)


def design_sportshirt(P, L):
    """Raglan-Look: Ärmel + Schulterpartie in Zweitfarbe, Leuchtnaht an der Raglan-Kante."""
    neck = L["neck_01"][0]
    ax = np.abs(P[:, 0])
    raglan_z = neck.z - 0.02 - (ax - 0.05) * 1.7               # Linie Halsansatz → Achsel
    raglan = (_sleeve_t(P, L) >= 0) | ((ax > 0.05) & (P[:, 2] > raglan_z))
    seam = (ax > 0.05) & (np.abs(P[:, 2] - raglan_z) < 0.004) & (_sleeve_t(P, L) < 0)
    return np.stack([raglan, seam, _neckband(P, L, 0.01)], 1)


def design_waistband(P, L, depth=0.03):
    """Schlichte Hose: nur ein Bund in Besatzfarbe."""
    waist = P[:, 2] > L["spine_01"][0].z - depth + 0.005
    return np.stack([np.zeros(len(P), bool), np.zeros(len(P), bool), waist], 1)


DESIGNS = {
    # Design-id (= item-id aus cosmetics.py) → (Schnitt, Musterfunktion, Vorschau-Farben
    # Haupt / Zweit / Besatz / Akzent). Die echten Farben kommen aus den Paletten.
    "top_jersey": ("top_jersey", design_jersey_classic, ("1f4fd6", "f2f2f2", "111318", "34d9ff")),
    "top_neon": ("top_jersey", design_jersey_techwear, ("121419", "2a3040", "0b0c0e", "34d9ff")),
    "top_champion": ("top_jersey", design_champion, ("f4f4f6", "d4a72c", "1a1c22", "f0c23b")),
    "top_tshirt": ("top_tshirt", design_tshirt, ("2b2f3a", "2b2f3a", "1a1d24", "34d9ff")),
    "top_shirt": ("top_shirt", design_sportshirt, ("15171d", "2f6bff", "0b0c0e", "34d9ff")),
    "bottom_bibs": ("bottom_bibs", design_bibs, ("0d0e11", "1c1f27", "08090b", "34d9ff")),
    "bottom_shorts": ("bottom_shorts", design_waistband, ("3a4256", "3a4256", "1a1d24", "34d9ff")),
    "bottom_pants": ("bottom_pants", design_waistband, ("1d2433", "1d2433", "101219", "34d9ff")),
    "bottom_sport": ("bottom_sport", design_sport, ("0d0e11", "1c1f27", "08090b", "34d9ff")),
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


TEX_DIR = r"C:\Users\enils\Desktop\Fahrrad RPG\art\3d\work\tex"   # gitignored, entsteht aus den Skripten


def image_to_file(img, colorspace=None):
    """Erzeugtes Bild als PNG-Datei (TEX_DIR) speichern und als Datei-Bild einbinden, statt es
    in die .blend zu packen: die Arbeitsdatei bleibt klein, der Export bekommt echte Dateien.

    Anlass war ein Cycles-Absturz in ccl::ImageManager::device_load_builtin (02.10.2026). Die
    eigentliche Ursache war aber NICHT das Packen, sondern ein volles Windows-Commit-Limit
    (Speicherleck im Dienst AppXSvc) — dann scheitert jede größere Allokation."""
    import os
    os.makedirs(TEX_DIR, exist_ok=True)
    name = img.name
    path = os.path.join(TEX_DIR, name + ".png")
    # Über eine frische Kopie speichern: save() auf einem GEPACKTEN Bild schreibt ins Paket
    # statt auf die Platte. pixels liefert bei 8-Bit-Bildern die Rohwerte → Kopie verlustfrei.
    w, h = img.size
    px = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(px)
    tmp = bpy.data.images.new(name + "_save", w, h, alpha=True)
    tmp.pixels.foreach_set(px)
    tmp.filepath_raw = path
    tmp.file_format = "PNG"
    tmp.save()
    bpy.data.images.remove(tmp)
    new = bpy.data.images.load(path, check_existing=False)
    new.colorspace_settings.name = colorspace or img.colorspace_settings.name
    img.user_remap(new)
    bpy.data.images.remove(img)
    new.name = name
    return new


def design_material(design, garment, rig, size=512):
    cut, pattern, colors = DESIGNS[design]
    name = f"SQ_Design_{design}_{garment.name.rsplit('_', 1)[1]}"
    old = bpy.data.images.get(name)
    if old is not None:
        bpy.data.images.remove(old)
    image = bpy.data.images.new(name, size, size)
    # Farbraum VOR den Pixeln setzen: das Umstellen erzeugt ein generiertes Bild neu (leer).
    image.colorspace_settings.name = "Non-Color"
    image.pixels.foreach_set(bake_mask(garment, pattern, _landmarks(rig), size).ravel())
    image.update()
    image = image_to_file(image, "Non-Color")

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


def dress(rig, *items):
    """Vorschau dessen, was die App tut: nur die genannten Teile zeigen (Kleidung SQ_C_*,
    Zubehör SQ_G_*) und die Haut-Zonen ausblenden, die sie laut ob["sq_hides"] bedecken
    (Alpha 0 auf SQ_Skin_<zone>)."""
    hidden = set()
    for ob in rig.children:
        if ob.name.startswith(("SQ_C_", "SQ_G_")):
            item = ob.name[5:].rsplit("_", 1)[0]
            ob.hide_render = ob.hide_viewport = item not in items
            if item in items and "sq_hides" in ob:
                hidden.update(json.loads(ob["sq_hides"]))
    for mat in bpy.data.materials:
        if mat.name.startswith("SQ_Skin_"):
            bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
            next(s for s in bsdf.inputs if s.identifier == "Alpha").default_value = (
                0.0 if mat.name[8:] in hidden else 1.0)
    return sorted(hidden)


def apply_design(garment, design, rig):
    garment.data.materials.clear()
    garment.data.materials.append(design_material(design, garment, rig))


def build(items=None):
    """Alle Schnitte (oder nur `items`, z. B. ("bottom_bibs",)) für M und F neu bauen."""
    coll = bpy.data.collections[COLLECTION]
    out = {}
    for tag in ("M", "F"):
        rig, body = bpy.data.objects[f"SQ_Rig_{tag}"], bpy.data.objects[f"SQ_Body_{tag}"]
        for item, (cut, color) in GARMENTS.items():
            if items is not None and item not in items:
                continue
            slot = item.split("_")[0]
            name = f"SQ_C_{slot}_{item.split('_', 1)[1]}_{tag}"
            old = bpy.data.objects.get(name)
            hidden = old.hide_get() if old is not None else False
            if old is not None:
                old_me = old.data
                bpy.data.objects.remove(old, do_unlink=True)
                if old_me.users == 0:
                    bpy.data.meshes.remove(old_me)
            bm = cut(body, rig)
            me = bpy.data.meshes.new(name)
            bm.to_mesh(me)
            bm.free()
            for poly in me.polygons:
                poly.use_smooth = True
            me.materials.append(_cloth_material(f"SQ_Cloth_{slot}", color))
            ob = bpy.data.objects.new(name, me)
            coll.objects.link(ob)
            for group in body.vertex_groups:  # gleiche Reihenfolge → geerbte Gewichte gelten
                ob.vertex_groups.new(name=group.name)
            make_uvs(ob)
            stats = bind_to_body(ob, body, rig)
            # Körpertyp-Vorschau mitziehen (gleiche Einflüsse wie am Körper)
            for kb in ob.data.shape_keys.key_blocks[1:]:
                kb.value = body.data.shape_keys.key_blocks[kb.name].value
            apply_design(ob, item, rig)  # Standard-Design = gleichnamiges Katalog-Item
            ob["sq_hides"] = json.dumps(HIDES[item])
            ob.hide_set(hidden)
            out[name] = {"verts": len(me.vertices), "offset": stats}
    return out


if __name__ == "__main__":
    print(json.dumps(build(), indent=1))
