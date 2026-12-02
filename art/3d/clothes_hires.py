# Hochaufgelöste Kleidung mit echten Stoff-Falten (Wunsch 02.12.2026: „realistischere
# Klamotten, maximale Qualität“). Baut aus einem fertigen Kleidungsstück (avatar_clothes.py)
# eine feinere Variante:
#
#   1. Unterteilen (Catmull-Clark): Gewichte und UVs werden mitinterpoliert, die Design-Maske
#      passt weiter.
#   2. Falten simulieren: Blender-Stoffsimulation gegen den Körper (Bind-Pose). Der Stoff wird
#      leicht „zu groß“ gemacht (grow) und von Hals/Schultern gehalten — er staucht sich dann
#      dort, wo echter Stoff Falten wirft (Achseln, Taille, Ärmelsaum).
#   3. Neu anbinden: bind_to_body aus avatar_clothes.py überträgt die Körperbau-Morphs
#      (M<muskel>_W<gewicht>) auf die neue Geometrie; Skelett-Gewichte bleiben aus Schritt 1.
#
# Läuft in der Arbeitsdatei NACH avatar_clothes.py (ersetzt das Objekt SQ_C_<…>_<g> durch die
# feine Fassung), oder headless direkt auf den exportierten GLBs (art/3d/hires_from_glb.py).

import heapq
import json

import bmesh
import bpy
import numpy as np

PRESETS = {
    # levels: Unterteilungsstufen (×4 Flächen je Stufe); grow: Stoffzugabe (Anteil);
    # pin_bones: Knochen, an denen der Stoff hängt; frames: Simulationsschritte
    # Werte aus Vergleichsbildern (02.12.2026): weniger Biegesteifigkeit knittert wie Papier,
    # mehr Zugabe wirft unruhige Beulen; Glätten (smooth) nimmt das Facetten-Rauschen der Haut.
    "top_jersey": dict(levels=2, grow=0.05, pin_bones=("neck_01", "clavicle_l", "clavicle_r"),
                       pin_above=0.05, frames=40, mass=0.15, tension=15.0, bending=1.0, smooth=6),
    "top_tshirt": dict(levels=2, grow=0.06, pin_bones=("neck_01", "clavicle_l", "clavicle_r"),
                       pin_above=0.06, frames=50, mass=0.2, tension=6.0, bending=0.08),
}


def _strip_shape_keys(ob):
    if ob.data.shape_keys:
        ob.shape_key_clear()


def _bake_shape(ob, body_for_collision):
    """Wendet Unterteilung + Stoff an (alles im Objektmodus, ohne Shape-Keys)."""
    vl = bpy.context.view_layer
    for o in vl.objects:
        o.select_set(False)
    ob.select_set(True)
    vl.objects.active = ob
    for mod in list(ob.modifiers):
        if mod.type in {"SUBSURF", "CLOTH", "SMOOTH"}:
            bpy.ops.object.modifier_apply(modifier=mod.name)


def _pin_group(ob, rig, bones, above, hem_band):
    """Punkte nahe Hals/Schulterdach festhalten (Gewicht nach Höhe abfallend)."""
    names = {g.index: g.name for g in ob.vertex_groups}
    zs = np.array([v.co.z for v in ob.data.vertices])
    top = zs.max()
    pin = ob.vertex_groups.new(name="SQ_Pin")
    for v in ob.data.vertices:
        w_bone = sum(g.weight for g in v.groups if names.get(g.group) in bones)
        w_h = max(0.0, 1.0 - (top - v.co.z) / above)
        w = max(min(1.0, w_bone * 1.5) * w_h, w_h ** 2)
        if w > 0.01:
            pin.add([v.index], min(1.0, w), "REPLACE")
    # Säume (Bund, Ärmelenden) halten wie ein Silikon-Gripper: Gewicht fällt über `hem_band`
    # Meter (entlang der Kanten gemessen) ab. Ohne das kräuselten sich die Ärmelenden und der
    # hochrutschende Saum gab den Hosenbund frei.
    me = ob.data
    adj = [[] for _ in me.vertices]
    count = {}
    for e in me.edges:
        a, b = e.vertices
        w = (me.vertices[a].co - me.vertices[b].co).length
        adj[a].append((b, w))
        adj[b].append((a, w))
    for poly in me.polygons:
        for ek in poly.edge_keys:
            count[ek] = count.get(ek, 0) + 1
    dist = [float("inf")] * len(me.vertices)
    heap = []
    for (a, b), c in count.items():
        if c == 1:
            for v in (a, b):
                if dist[v]:
                    dist[v] = 0.0
                    heap.append((0.0, v))
    heapq.heapify(heap)
    while heap:
        d, v = heapq.heappop(heap)
        if d > dist[v] or d > hem_band:
            continue
        for u, w in adj[v]:
            if d + w < dist[u]:
                dist[u] = d + w
                heapq.heappush(heap, (d + w, u))
    for v in me.vertices:
        if v.co.z > top - above:  # Kragen hat schon sein Gewicht
            continue
        w = 1.0 - dist[v.index] / hem_band
        if w > 0.01:
            pin.add([v.index], min(1.0, w), "REPLACE")
    return pin


def _pad_islands(img, cov, steps=12):
    """UV-Inseln nach außen fortsetzen: ohne Rand mischen Mipmaps an den Nähten die leere
    Fläche (= Hauptfarbe) ein — sichtbar als feine Linien quer durch helle Streifen."""
    rgb = img[..., :3] * cov[..., None]
    w = cov.copy()
    filled = cov > 0.999
    rgb[filled] /= w[filled, None]
    w = filled.astype(np.float32)
    rgb = rgb * w[..., None]
    for _ in range(steps):
        acc = np.zeros_like(rgb)
        n = np.zeros_like(w)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (-1, -1), (1, -1), (-1, 1)):
            acc += np.roll(np.roll(rgb, dy, 0), dx, 1)
            n += np.roll(np.roll(w, dy, 0), dx, 1)
        grow = (w == 0) & (n > 0)
        rgb[grow] = acc[grow] / n[grow, None]
        w[grow] = 1.0
    out = img.copy()
    out[..., :3] = np.where(w[..., None] > 0, rgb, img[..., :3])
    return out


def rebake_mask(garment, rig, clothes_module, size, oversample=2):
    """Design-Maske neu und schärfer backen (512 px zeigte Treppenkanten am Reißverschluss
    und an den Streifen). Auf der unterteilten Ruheform VOR den Falten — das Muster ist an
    den Knochen definiert und soll mit dem Stoff mitfalten, nicht gerade in der Luft stehen.
    Überabtastung + Box-Filter = weiche statt gezackte Kanten (die App mischt stufenlos)."""
    mat = garment.active_material
    info = json.loads(mat["sq_design"])
    _, pattern, _ = clothes_module.DESIGNS[info["design"]]
    big = size * oversample
    img = clothes_module.bake_mask(garment, pattern, clothes_module._landmarks(rig), big)
    img = img.reshape(size, oversample, size, oversample, 4).mean(axis=(1, 3))
    cov = clothes_module.bake_mask(garment, lambda P, L: np.ones((len(P), 3), bool), None, big)[..., 0]
    cov = cov.reshape(size, oversample, size, oversample).mean(axis=(1, 3))
    img = _pad_islands(img, cov)
    tex = next(n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE")
    old = tex.image
    new = bpy.data.images.new(old.name + "_hd", size, size, alpha=True)
    new.colorspace_settings.name = "Non-Color"
    new.pixels.foreach_set(img.astype(np.float32).ravel())
    new.pack()
    tex.image = new
    new.name = old.name.replace("_hd", "")
    return new


DEFAULTS = dict(mask=2048, smooth=0, hem_band=0.025, min_off=0.004, outer=0.0015, dist=0.0015, gravity=1.0)


def make_hires(garment, body, rig, item, clothes_module, **override):
    """Ersetzt garment (Objekt) durch die feine Fassung; liefert eine kurze Statistik."""
    p = {**DEFAULTS, **PRESETS[item], **override}
    scene = bpy.context.scene
    n_before = len(garment.data.polygons)

    # Rest-Pose für Körper und Stoff: Armature-Modifier aus, Shape-Keys des Stoffs weg
    arm_mods = [(o, m, m.show_viewport) for o in (garment, body) for m in o.modifiers if m.type == "ARMATURE"]
    for _, m, _ in arm_mods:
        m.show_viewport = False
    _strip_shape_keys(garment)
    # Aus einem GLB importierte Meshes sind an jeder UV-Naht aufgetrennt (glTF kennt nur
    # Punkte mit genau einem UV) — für Unterteilung und Stoff wieder zusammennähen, sonst
    # klaffen die Nähte und die Stücke treiben in der Simulation auseinander.
    bm = bmesh.new()
    bm.from_mesh(garment.data)
    n_split = len(bm.verts)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    welded = n_split - len(bm.verts)
    bm.to_mesh(garment.data)
    bm.free()

    # 1. Unterteilen
    sub = garment.modifiers.new("SQ_Sub", "SUBSURF")
    sub.levels = sub.render_levels = p["levels"]
    sub.uv_smooth = "PRESERVE_BOUNDARIES"
    for m in list(garment.modifiers):
        if m.type == "ARMATURE":
            garment.modifiers.remove(m)
    _bake_shape(garment, body)
    # Catmull-Clark schrumpft gewölbte Flächen (Ärmel, Schultern) um mehr als den Stoffabstand
    # zur groben Proxy-Haut — der Stoff läge sonst in der Kollisionsschale und würde von der
    # Simulation weggeschleudert (gemessen: bis 15 cm).
    bm = bmesh.new()
    bm.from_mesh(garment.data)
    clothes_module.push_out(bm, body, p["min_off"])
    bm.to_mesh(garment.data)
    bm.free()
    rest = np.array([v.co[:] for v in garment.data.vertices])
    if p["mask"]:
        rebake_mask(garment, rig, clothes_module, p["mask"])

    # 2. Falten
    pin = _pin_group(garment, rig, set(p["pin_bones"]), p["pin_above"], p["hem_band"])
    col = body.modifiers.new("SQ_Col", "COLLISION")
    body.collision.thickness_outer = p["outer"]
    body.collision.thickness_inner = 0.005
    body.collision.cloth_friction = 8.0
    cl = garment.modifiers.new("SQ_Cloth", "CLOTH")
    s = cl.settings
    s.quality = 8
    s.mass = p["mass"]
    s.tension_stiffness = s.compression_stiffness = s.shear_stiffness = p["tension"]
    s.bending_stiffness = p["bending"]
    s.shrink_min = -p["grow"]  # negativ = Stoff wächst → staucht sich am Körper
    s.vertex_group_mass = pin.name
    del pin  # Referenz wird nach modifier_apply ungültig
    s.use_pressure = False
    s.effector_weights.gravity = p["gravity"]
    s.air_damping = p.get("air", 1.0)
    s.quality = p.get("quality", 8)
    cl.collision_settings.collision_quality = p.get("cq", 2)
    cl.collision_settings.distance_min = p["dist"]
    # Eigenkollision aus: die umgeschlagenen Säume (Materialstärke) liegen schon in der
    # Ausgangsform enger als jeder Mindestabstand und sprengten die Simulation.
    cl.collision_settings.use_self_collision = False
    cl.point_cache.frame_start = 1
    cl.point_cache.frame_end = p["frames"]
    for f in range(1, p["frames"] + 1):
        scene.frame_set(f)
    _bake_shape(garment, body)
    # Gehaltene Bereiche (Kragen, Säume) exakt in die Ausgangsform zurückblenden: der Stoff
    # zieht sie sonst trotz Pin ein paar Millimeter mit, und die umgeschlagenen Säume kräuseln.
    gi = garment.vertex_groups["SQ_Pin"].index
    pin_w = np.array([max([x.weight for x in v.groups if x.group == gi] or [0.0]) for v in garment.data.vertices])
    # Hochfrequentes Knittern glätten: es kommt von den Facetten der groben Proxy-Haut, nicht
    # vom Stoff. Große Falten (mehrere cm) überstehen das, danach wieder vor die Haut schieben.
    if p["smooth"]:
        sm = garment.modifiers.new("SQ_Smooth", "SMOOTH")
        sm.factor, sm.iterations = 0.5, p["smooth"]
        _bake_shape(garment, body)
        bm = bmesh.new()
        bm.from_mesh(garment.data)
        clothes_module.push_out(bm, body, p["min_off"])
        bm.to_mesh(garment.data)
        bm.free()
    co = np.array([v.co[:] for v in garment.data.vertices])
    co += (rest - co) * pin_w[:, None] ** 0.5
    garment.data.vertices.foreach_set("co", co.ravel())
    garment.data.update()
    moved = np.linalg.norm(np.array([v.co[:] for v in garment.data.vertices]) - rest, axis=1)
    scene.frame_set(1)
    body.modifiers.remove(col)
    garment.vertex_groups.remove(garment.vertex_groups["SQ_Pin"])

    # 3. Neu anbinden (Morphs vom Körper; Gewichte aus der Unterteilung bleiben)
    for _o, m, vis in arm_mods:
        m.show_viewport = vis
    for m in list(garment.modifiers):
        garment.modifiers.remove(m)
    garment.parent = None
    stats = clothes_module.bind_to_body(garment, body, rig)
    return {"faces_before": n_before, "welded": welded, "faces_after": len(garment.data.polygons),
            "moved_mm_p50": round(float(np.median(moved)) * 1000, 1),
            "moved_mm_p99": round(float(np.percentile(moved, 99)) * 1000, 1), **stats}
