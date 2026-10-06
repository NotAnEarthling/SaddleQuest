# Animationen des 3D-Avatars (Fahrplan Schritt 5) — selbst gebaut statt Mixamo (Entscheidung
# Nils, 06.10.2026: die Hände müssen am Rad bleiben, Mixamo-Arme schwingen frei; Treten gibt
# es bei Mixamo ohnehin nicht).
#
# Ausführen NACH avatar_pose.py (die Standpose ist die Basis aller Clips):
#   p = r"C:\Users\enils\Desktop\Fahrrad RPG\art\3d\avatar_anim.py"
#   exec(compile(open(p, encoding="utf-8").read(), p, "exec"), g := {"__name__": "lib"})
#   g["idle"](bpy.data.objects["SQ_Rig_M"]); g["ride"](…); g["push"](…)
#
# Prinzip: Nur wenige Knochen werden „von Hand“ bewegt (Wurzel, Becken, Wirbelsäule, Hals,
# Kopf); Hände und Füße hängen per IK + Rotations-Constraint an Ziel-Empties (Sattel, Lenker,
# Pedale, Boden), die je Bild gesetzt werden. Jedes Bild wird mit aktiven Constraints
# ausgewertet und als reine FK-Schlüsselbilder in eine eigene Action gebacken — three.js
# spielt dann einfache Knochen-Clips ab (kein IK zur Laufzeit).
# Clips sind nahtlose Schleifen: alle Bewegungen laufen mit ganzzahligen Perioden über die Länge.
#
# Ausrichtung: In der Standpose blickt die Figur nach -Y, das Rad steht quer davor und zeigt
# nach +X. Beim Fahren und Schieben dreht der Root-Knochen die Figur in Fahrtrichtung (+X);
# das Rad bleibt, wo es in der Standpose steht (rig["sq_stand_bike"]). Die App richtet also in
# allen Zuständen dieselbe Gruppe aus: Blender-+X = Fahrtrichtung.

import json
import math
import os

import bpy
from mathutils import Matrix, Quaternion, Vector

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else \
    r"C:\Users\enils\Desktop\Fahrrad RPG\art\3d"
FPS = 24
LOCKS = ("hand_l", "hand_r", "foot_l", "foot_r")
IK_OF = {"hand_l": "lowerarm_l", "hand_r": "lowerarm_r", "foot_l": "calf_l", "foot_r": "calf_r"}
FACE = Matrix.Rotation(math.radians(90), 3, "Z")     # Blick -Y (Standpose) → +X (Fahrtrichtung)
FINGERS = ("index", "middle", "ring", "pinky")


def _lib(name):
    g = {"__name__": "lib"}
    p = os.path.join(HERE, name)
    exec(compile(open(p, encoding="utf-8").read(), p, "exec"), g)
    return g


_pose = _lib("avatar_pose.py")      # place_bike, bike_scale, palm_normal, GRIP


def _ordered(rig):
    """Knochennamen von der Wurzel abwärts (Eltern vor Kindern)."""
    out, todo = [], [b for b in rig.data.bones if b.parent is None]
    while todo:
        b = todo.pop(0)
        out.append(b.name)
        todo.extend(b.children)
    return out


def _capture(rig):
    return {pb.name: (pb.location.copy(), pb.rotation_quaternion.copy(), pb.scale.copy()) for pb in rig.pose.bones}


def _apply(rig, base):
    for pb in rig.pose.bones:
        pb.location, pb.rotation_quaternion, pb.scale = base[pb.name]


def _rest_basis(rig):
    one = (Vector(), Quaternion(), Vector((1.0, 1.0, 1.0)))
    return {pb.name: tuple(v.copy() for v in one) for pb in rig.pose.bones}


def _stand_basis(rig):
    """Lokale Pose der Standpose (Bild 1 der Stand-Action) je Knochen."""
    bpy.context.scene.frame_set(1)
    bpy.context.view_layer.update()
    return _capture(rig)


def _empty(name, matrix):
    ob = bpy.data.objects.get(name) or bpy.data.objects.new(name, None)
    if ob.name not in bpy.context.scene.collection.objects:
        bpy.context.scene.collection.objects.link(ob)
    ob.matrix_world = matrix
    return ob


def _add_locks(rig, poles):
    """Hände/Füße an Ziel-Empties hängen (IK auf das Glied davor + gleiche Welt-Rotation des
    Endknochens); Startlage = aktuelle Pose. poles: {lock: Weltpunkt} für Knie/Ellbogen.
    Liefert (Constraints, Empties je Lock, IK je Lock)."""
    added, empties, iks = [], {}, {}
    bpy.context.view_layer.update()
    for name in LOCKS:
        pb = rig.pose.bones[name]
        target = _empty(f"SQ_Lock_{name}", rig.matrix_world @ pb.matrix)
        empties[name] = target
        ik = rig.pose.bones[IK_OF[name]].constraints.new("IK")
        ik.target, ik.chain_count = target, 2      # ohne Pol: IK startet von der Grundpose aus
        if name in poles:
            pole = _empty(f"SQ_Pole_{name}", Matrix.Translation(poles[name]))
            empties[f"pole_{name}"] = pole
            ik.pole_target = pole
        cr = pb.constraints.new("COPY_ROTATION")
        cr.target, cr.target_space, cr.owner_space = target, "WORLD", "WORLD"
        added += [(rig.pose.bones[IK_OF[name]], ik), (pb, cr)]
        iks[name] = ik
    return added, empties, iks


def _bend_score(rig, name, pole_world):
    """Wie gut zeigt Knie/Ellbogen zum Pol? (1 = genau hin)"""
    mid = rig.pose.bones[IK_OF[name]]
    root, end = mid.parent.head, mid.tail
    pole = rig.matrix_world.inverted() @ pole_world
    axis = (end - root).normalized()

    def perp(p):
        w = p - root
        return (w - axis * w.dot(axis)).normalized()
    return perp(mid.head).dot(perp(pole))


def _calibrate_poles(rig, iks, empties):
    """pole_angle hängt an der Knochen-Rolle des Rigs → grob/fein durchprobieren."""
    for name, ik in iks.items():
        if ik.pole_target is None:
            continue
        pole_w = empties[f"pole_{name}"].matrix_world.translation

        def score(deg):
            ik.pole_angle = math.radians(deg)
            bpy.context.view_layer.update()
            return _bend_score(rig, name, pole_w)
        best = max(range(-180, 180, 45), key=score)
        for step in (15, 5):
            best = max((best - step, best, best + step), key=score)
        score(best)


def _basis(pb, mats):
    """Pose-Matrix (Armature-Raum) → lokale Basis, ohne Depsgraph-Umweg:
    pose = parent_pose @ rest_rel @ basis  →  basis = rest_rel⁻¹ @ parent_pose⁻¹ @ pose"""
    bone = pb.bone
    if bone.parent is None:
        return (bone.matrix_local.inverted() @ mats[pb.name]).decompose()
    rest_rel = bone.parent.matrix_local.inverted() @ bone.matrix_local
    return (rest_rel.inverted() @ mats[bone.parent.name].inverted() @ mats[pb.name]).decompose()


def _bake(rig, action_name, frames, animate, base=None, poles=None, meta=None):
    """animate(rig, phase 0…1, empties) setzt die Treiber-Knochen und darf die Ziel-Empties
    (empties[lock]) verschieben/drehen; jedes Bild wird mit Constraints ausgewertet und als
    FK-Schlüsselbild in action_name geschrieben (Bild frames+1 = Bild 1 → nahtlose Schleife).
    base: Grundpose je Knochen (Standard: Standpose)."""
    if base is None:
        base = _stand_basis(rig)
    stand = _detach(rig)
    ad = rig.animation_data
    for pb in rig.pose.bones:
        pb.rotation_mode = "QUATERNION"
    _apply(rig, base)
    added, empties, iks = _add_locks(rig, poles or {})
    order = _ordered(rig)
    rec = []
    try:
        for f in range(frames):
            _apply(rig, base)                      # jedes Bild von der Grundpose aus
            animate(rig, f / frames, empties)
            if f == 0 and poles:
                _calibrate_poles(rig, iks, empties)
            bpy.context.view_layer.update()
            rec.append({n: rig.pose.bones[n].matrix.copy() for n in order})
    finally:
        for owner, c in added:
            owner.constraints.remove(c)
        for e in empties.values():
            bpy.data.objects.remove(e, do_unlink=True)

    old = bpy.data.actions.get(action_name)
    if old is not None:
        old.name = old.name + "_alt"
        old.use_fake_user = False
    action = bpy.data.actions.new(action_name)
    action.use_fake_user = True
    ad.action = action
    for f, mats in enumerate(rec + [rec[0]]):
        for n in order:
            pb = rig.pose.bones[n]
            loc, rot, _ = _basis(pb, mats)
            pb.location, pb.rotation_quaternion = loc, rot
            pb.keyframe_insert("location", frame=f + 1)
            pb.keyframe_insert("rotation_quaternion", frame=f + 1)
    action["sq_loop_frames"] = frames
    action["sq_fps"] = FPS
    for k, v in (meta or {}).items():
        action[k] = v

    # Stand-Action wieder aktiv (andere Skripte/Exporte erwarten sie), Clip als stumme NLA-Spur
    track = ad.nla_tracks.get(action_name) or ad.nla_tracks.new()
    track.name = action_name
    for s in list(track.strips):
        track.strips.remove(s)
    track.strips.new(action_name, 1, action)
    track.mute = True
    ad.action = stand
    return action


def _detach(rig):
    """Aktive Action + Clip-Spuren abklemmen (sonst spielen sie bei jedem Update ihre Werte
    zurück); liefert die bisher aktive Action zum Wiederherstellen."""
    ad = rig.animation_data_create()
    stand = ad.action
    ad.action = None
    for tr in ad.nla_tracks:
        tr.mute = True
    return stand


def _rot(pb, axis, deg):
    """Zusätzliche Drehung um eine LOKALE Achse des Knochens (x = vor/zurück neigen,
    z = seitlich neigen, y = verdrehen)."""
    ax = {"x": Vector((1, 0, 0)), "y": Vector((0, 1, 0)), "z": Vector((0, 0, 1))}[axis]
    pb.rotation_quaternion = pb.rotation_quaternion @ Quaternion(ax, math.radians(deg))


def _rot_base(base, name, axis, deg):
    loc, q, sc = base[name]
    ax = {"x": Vector((1, 0, 0)), "y": Vector((0, 1, 0)), "z": Vector((0, 0, 1))}[axis]
    base[name] = (loc, q @ Quaternion(ax, math.radians(deg)), sc)


def _shift_pelvis(rig, offset):
    """Becken im Armature-Raum verschieben (Meter)."""
    pb = rig.pose.bones["pelvis"]
    pb.location = pb.location + pb.bone.matrix_local.to_3x3().inverted() @ Vector(offset)


def _shift_root(rig, offset):
    """Ganze Figur im Armature-Raum verschieben (Root liegt achsparallel im Ursprung)."""
    pb = rig.pose.bones["Root"]
    pb.location = pb.location + Vector(offset)


# ---------------------------------------------------------------- Hilfen Hände/Füße/Rad

def _hand_rot(rig, side, direction, palm):
    """Welt-unabhängige Zielrotation (Armature-Raum) des Handknochens: zeigt in `direction`,
    Handfläche nach `palm` (wie avatar_pose.orient_hand, nur ohne sie gleich zu setzen)."""
    n_local = _pose["palm_normal"](rig, side)
    y_w = direction.normalized()
    n_w = (palm - y_w * palm.dot(y_w)).normalized()
    y_l = Vector((0.0, 1.0, 0.0))
    m_w = Matrix((y_w.cross(n_w), y_w, n_w)).transposed()
    m_l = Matrix((y_l.cross(n_local), y_l, n_local)).transposed()
    return m_w @ m_l.transposed()


def _curl(base, side, grip):
    a1, a2, a3 = (math.radians(a) for a in _pose["GRIP"][grip])
    for f in FINGERS:
        for seg, a in zip(("01", "02", "03"), (a1, a2, a3)):
            loc, _, sc = base[f"{f}_{seg}_{side}"]
            base[f"{f}_{seg}_{side}"] = (loc, Quaternion((1.0, 0.0, 0.0), a), sc)
    for seg, a in (("01", a1 * 0.3), ("02", a2 * 0.5), ("03", a3 * 0.5)):
        loc, _, sc = base[f"thumb_{seg}_{side}"]
        base[f"thumb_{seg}_{side}"] = (loc, Quaternion((1.0, 0.0, 0.0), a), sc)


def _foot_geo(rig, side):
    """Ruhelage (Armature-Raum, Figur steht flach bei z=0): Fuß-Rotation, Knöchel,
    Sohlpunkt unter dem Ballen, Sohlpunkt unter der Ferse."""
    b = rig.data.bones
    foot, ball = b[f"foot_{side}"], b[f"ball_{side}"]
    ankle = foot.head_local.copy()
    ball_sole = ball.head_local.copy()
    ball_sole.z = 0.0
    back = ankle - ball_sole
    back.z = 0.0
    heel_sole = ankle + back * 0.44                # Fersen-Auflage ~4,4 cm hinter dem Knöchel (M)
    heel_sole.z = 0.0
    return foot.matrix_local.to_3x3(), ankle, ball_sole, heel_sole


def _foot_pose(rig, side, point, pitch, pivot="ball", face=FACE):
    """Knöchel-Position + Fuß-Rotation (Armature-Raum): Sohlpunkt `pivot` (ball/heel) liegt
    auf `point`, Fuß in Blickrichtung `face`, um `pitch` Grad gekippt (+ = Spitze runter)."""
    R0, ankle, ball_sole, heel_sole = _foot_geo(rig, side)
    piv = ball_sole if pivot == "ball" else heel_sole
    Rp = Matrix.Rotation(math.radians(pitch), 3, face @ Vector((1.0, 0.0, 0.0)))
    return point + Rp @ face @ (ankle - piv), Rp @ face @ R0


def _foot_rot(rig, side, pitch, face=FACE):
    R0 = _foot_geo(rig, side)[0]
    return Matrix.Rotation(math.radians(pitch), 3, face @ Vector((1.0, 0.0, 0.0))) @ face @ R0


def _foot_matrix(rig, side, point, pitch, pivot="ball", face=FACE):
    """Welt-Matrix fürs Fuß-Ziel (siehe _foot_pose)."""
    ankle_pos, rot = _foot_pose(rig, side, point, pitch, pivot, face)
    return rig.matrix_world @ (Matrix.Translation(ankle_pos) @ rot.to_4x4())


def _hand_matrix(rig, wrist, rot):
    return rig.matrix_world @ (Matrix.Translation(wrist) @ rot.to_4x4())


def _bike_points(rig, bar):
    """Ankerpunkte des Rads im Armature-Raum + Pedal-Funktion pedal(side, φ)."""
    Wi = rig.matrix_world.inverted()
    ob = bpy.data.objects
    crank = ob["SQ_Crank"]
    assert abs(crank.rotation_euler.y) < 1e-6, "Kurbel muss in Grundstellung stehen"
    Mc = crank.matrix_world.copy()

    def pedal(side, phi):
        S = side.upper()
        local = Matrix.Rotation(phi, 3, "Y") @ ob[f"SQ_Pedal_{S}"].location + ob[f"SQ_Anchor_Pedal_{S}"].location
        return Wi @ (Mc @ local)
    return {
        "saddle": Wi @ ob["SQ_Anchor_Saddle"].matrix_world.translation,
        "grip_l": Wi @ ob[f"SQ_Anchor_Grip_L_{bar}"].matrix_world.translation,
        "grip_r": Wi @ ob[f"SQ_Anchor_Grip_R_{bar}"].matrix_world.translation,
        "bb": Wi @ ob["SQ_Anchor_BB"].matrix_world.translation,
        "pedal": pedal,
    }


def _place_bike(rig):
    """Rad genau wie in der Standpose/App aufstellen (rig["sq_stand_bike"]). Nicht
    avatar_pose.place_bike: dessen Maßstab misst die Körperhöhe der AKTUELLEN Pose — sitzt
    die Figur gerade, schrumpft das Rad auf 0,85."""
    info = json.loads(rig["sq_stand_bike"])
    root = bpy.data.objects["SQ_Bike"]
    s = info["bike_scale"]
    root.location = rig.matrix_world.translation + Vector(info["bike_offset"])
    root.rotation_euler = (0.0, 0.0, 0.0)
    root.scale = (s, s, s)
    bpy.context.view_layer.update()
    return s


def _hip_mid(rig):
    b = rig.data.bones
    return (b["thigh_l"].head_local + b["thigh_r"].head_local) / 2


def _crotch_drop(rig):
    """Abstand Hüftgelenke → Schritt (tiefster Körperpunkt in der Mitte) in der Ruhelage."""
    body = bpy.data.objects[f"SQ_Body_{rig.name[-1]}"]
    M = rig.matrix_world.inverted() @ body.matrix_world
    hip = _hip_mid(rig)
    pts = [M @ v.co for v in body.data.vertices]
    return hip.z - min(p.z for p in pts if abs(p.x) < 0.02 and 0.5 * hip.z < p.z < hip.z)


# ---------------------------------------------------------------- Clips

def idle(rig, seconds=4.0):
    """Stehen hinter dem Rad: ruhiges Atmen, leichte Gewichtsverlagerung, Blick wandert.
    Hände bleiben auf Sattel/Lenker, Füße am Boden."""
    frames = int(seconds * FPS)

    def animate(rig, t, _targets):
        pb = rig.pose.bones
        breath = math.sin(2 * math.pi * t)                # 1 Atemzug je Schleife
        sway = math.sin(2 * math.pi * t + 0.6)           # Gewicht links/rechts
        look = math.sin(2 * math.pi * t * 2 + 1.3)       # Blick wandert zweimal
        _shift_pelvis(rig, (0.010 * sway, 0.0, -0.004 * abs(sway)))
        _rot(pb["pelvis"], "z", 1.6 * sway)
        _rot(pb["spine_01"], "z", -0.9 * sway)
        _rot(pb["spine_02"], "x", 1.1 * breath)
        _rot(pb["spine_03"], "x", 0.9 * breath)
        _rot(pb["neck_01"], "y", 2.0 * look)
        _rot(pb["head"], "y", 3.5 * look)
        _rot(pb["head"], "x", -1.2 * breath)

    return _bake(rig, f"SQ_Idle_{rig.name[-1]}", frames, animate)


# Treten: Fußneigung (Grad, + = Spitze runter) über den Kurbel-Uhrwinkel α (0 = oben,
# 90 = vorn waagrecht): Ferse im Druck nach vorn leicht abgesenkt, im Zug Spitze tiefer
# („Ankling“ — gemessen an Profis grob 5…20°).
def _ankle_pitch(alpha_deg):
    return 12.0 + 9.0 * math.cos(math.radians(alpha_deg - 300.0))


RIDE_FRAMES = 32           # eine Kurbelumdrehung; App spielt mit Trittfrequenz/60 U/min ab
RIDE_KNEE_BOTTOM = 30.0    # Kniebeugung am unteren Totpunkt (Bike-Fitting: 25…35°)


def _torso_lean(base, lean):
    """Vorbeuge (Grad gesamt) auf Becken + Wirbel verteilt, Hals/Kopf gleichen aus."""
    for name, w in (("pelvis", 0.40), ("spine_01", 0.15), ("spine_02", 0.15), ("spine_03", 0.30)):
        _rot_base(base, name, "x", w * lean)
    _rot_base(base, "neck_01", "x", -0.35 * lean)
    _rot_base(base, "head", "x", -0.45 * lean)


def ride(rig, bar="drop"):
    """Sitzen und Treten: Hüfte über dem Sattel, Hände auf den Griffen, Füße auf den Pedalen
    (Ballen über der Pedalachse). Eine Kurbelumdrehung = RIDE_FRAMES Bilder bei 60 U/min."""
    stand = _detach(rig)
    try:
        return _ride(rig, bar)
    finally:
        rig.animation_data.action = stand
        bpy.context.scene.frame_set(1)


def _ride(rig, bar):
    s = _place_bike(rig)
    pts = _bike_points(rig, bar)
    b = rig.data.bones
    thigh, calf = b["thigh_l"].length, b["calf_l"].length

    # Grundpose ab Ruhelage: Handrotationen messen, bevor irgendwas gekrümmt ist
    base = _rest_basis(rig)
    _apply(rig, base)
    bpy.context.view_layer.update()
    fwd = FACE @ Vector((0.0, -1.0, 0.0))                    # = +X
    hand_rot = {side: _hand_rot(rig, side, Vector((1.0, 0.0, -0.15)), Vector((0.0, 0.0, -1.0)))
                for side in ("l", "r")}
    _curl(base, "l", "bar")
    _curl(base, "r", "bar")

    # Sitzhöhe: Schritt auf der Satteloberfläche, 2 cm ins Polster eingesunken (sonst ist das
    # Bein unten fast gestreckt: 19° statt der üblichen 25…35°), Hüfte 5 cm vor dem
    # Sitzknochen-Anker (bei 3 cm hing das Gesäß hinter dem Sattel). Kniebeugung unten wird
    # zurückgemeldet.
    hip = pts["saddle"] + fwd * (0.05 * s)
    hip.z = pts["saddle"].z + _crotch_drop(rig) - 0.02
    root_t = hip - FACE @ _hip_mid(rig)
    base["Root"] = (root_t, FACE.to_quaternion(), Vector((1.0, 1.0, 1.0)))

    # Vorbeuge so wählen, dass die Arme zu ~93 % gestreckt die Griffe erreichen
    wrist = {"l": pts["grip_l"] + Vector((-0.06 * s, 0.0, 0.008)),
             "r": pts["grip_r"] + Vector((-0.06 * s, 0.0, 0.008))}
    arm = b["upperarm_l"].length + b["lowerarm_l"].length

    def reach(lean):
        trial = dict(base)
        _torso_lean(trial, lean)
        _apply(rig, trial)
        bpy.context.view_layer.update()
        return max((rig.pose.bones[f"upperarm_{sd}"].head - wrist[sd]).length for sd in ("l", "r")) / arm
    lean = min(range(10, 80, 2), key=lambda a: abs(reach(a) - 0.93))
    reach_lean = reach(lean)
    _torso_lean(base, lean)

    hip_w = {sd: rig.matrix_world @ (root_t + FACE @ b[f"thigh_{sd}"].head_local) for sd in ("l", "r")}
    side_out = {"l": Vector((0.0, 1.0, 0.0)), "r": Vector((0.0, -1.0, 0.0))}
    W = rig.matrix_world
    poles = {
        "foot_l": hip_w["l"] + fwd * 0.7 + side_out["l"] * 0.04,
        "foot_r": hip_w["r"] + fwd * 0.7 + side_out["r"] * 0.04,
    }
    _apply(rig, base)
    bpy.context.view_layer.update()
    for sd in ("l", "r"):
        sh = rig.pose.bones[f"upperarm_{sd}"].head
        mid = (sh + wrist[sd]) / 2
        poles[f"hand_{sd}"] = W @ (mid + side_out[sd] * 0.30 + Vector((0.0, 0.0, -0.20)))

    def feet(phi):
        out = {}
        for sd, off in (("r", 90.0), ("l", 270.0)):
            alpha = (math.degrees(phi) + off) % 360.0
            out[sd] = _foot_matrix(rig, sd, pts["pedal"](sd, phi), _ankle_pitch(alpha))
        return out

    def animate(rig, t, E):
        phi = 2 * math.pi * t                   # Kurbel dreht vorwärts (+Y-Achse des Rads)
        pb = rig.pose.bones
        rock = math.sin(phi)                    # Becken folgt dem Druckbein
        _rot(pb["pelvis"], "z", 1.4 * rock)
        _rot(pb["spine_03"], "z", -0.9 * rock)
        _rot(pb["head"], "z", -0.5 * rock)
        _rot(pb["spine_02"], "x", 0.6 * math.sin(2 * phi))   # leichtes Wippen je Tritt
        for sd, m in feet(phi).items():
            E[f"foot_{sd}"].matrix_world = m
        for sd in ("l", "r"):
            E[f"hand_{sd}"].matrix_world = _hand_matrix(rig, wrist[sd], hand_rot[sd])

    # Kniebeugung am unteren Totpunkt (rechts: φ = 90°) zur Kontrolle
    ank = rig.matrix_world.inverted() @ feet(math.radians(90))["r"].translation
    d = (ank - (root_t + FACE @ b["thigh_r"].head_local)).length
    cosk = max(-1.0, min(1.0, (d * d - thigh * thigh - calf * calf) / (2 * thigh * calf)))
    knee_bottom = math.degrees(math.acos(cosk))
    _bake(rig, f"SQ_Ride_{rig.name[-1]}", RIDE_FRAMES, animate, base=base, poles=poles,
          meta={"sq_rpm": 60.0, "sq_crank_phase": 0.0})
    return {"lean": lean, "knee_bottom": round(knee_bottom, 1), "reach": round(reach_lean, 3),
            "hip_above_saddle": round(hip.z - pts["saddle"].z, 3)}


# Schieben: links neben dem Rad gehen (Blick +X), linke Hand am linken Bremsgriff, rechte Hand
# auf dem Sattel — dieselben Griffe wie in der Standpose, nur in Gehrichtung gedreht. Gegangen
# wird „auf dem Laufband“: die Figur bleibt am Rad, der Boden läuft unter den Füßen nach hinten;
# die App schiebt die ganze Gruppe mit der echten Geschwindigkeit (Clip-Tempo = v / sq_speed).
PUSH_FRAMES = 28            # ein Doppelschritt (1,17 s bei 24 fps)
PUSH_STANCE = 0.62          # Anteil Standphase je Bein (Gehen: ~60 %)


def _arm_rot(rig, name):
    """Armature-Raum-Rotation eines FK-Knochens aus den Basis-Quaternionen (ohne Depsgraph,
    ohne Constraints — für Wurzel/Becken/Wirbelsäule/Kopf)."""
    pb = rig.pose.bones[name]
    bone = pb.bone
    if bone.parent is None:
        return bone.matrix_local.to_3x3() @ pb.rotation_quaternion.to_matrix()
    rest_rel = bone.parent.matrix_local.to_3x3().inverted() @ bone.matrix_local.to_3x3()
    return _arm_rot(rig, bone.parent.name) @ rest_rel @ pb.rotation_quaternion.to_matrix()


def _rot_arm(rig, name, axis, deg):
    """Drehung um eine Achse im Armature-Raum (z. B. senkrecht), egal wie der Knochen liegt."""
    pb = rig.pose.bones[name]
    local = (_arm_rot(rig, name).inverted() @ Vector(axis)).normalized()
    pb.rotation_quaternion = pb.rotation_quaternion @ Quaternion(local, math.radians(deg))


def _smooth(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3.0 - 2.0 * x)


def _gait(rig, side, u, origin, stride, width):
    """Fuß im Gangzyklus u (0 = Fersenaufsatz) → (Knöchel, Rotation) im Armature-Raum.
    origin: Bodenpunkt unter der Hüftmitte; Blick +X; Boden läuft je Zyklus `stride` zurück.
    Standphase: Fersen-Abrollen (Spitze -12° → flach), flach, Ferse hebt über den Ballen
    (bis +35°); Schwungphase: Fuß schwingt vor, Spitze hebt sich zum nächsten Aufsatz."""
    _, ankle, ball_sole, heel_sole = _foot_geo(rig, side)
    L = (ball_sole - heel_sole).length
    d_ah = (ankle - heel_sole).xy.length                 # Knöchel steht so weit vor der Ferse
    A = 0.31 * stride - d_ah                             # Mitte Standphase: Knöchel unter der Hüfte
    base = origin + Vector((0.0, width if side == "l" else -width, 0.0))
    X = Vector((1.0, 0.0, 0.0))

    def stance(uu):
        heel_x = A - stride * uu
        if uu < 0.1:
            return _foot_pose(rig, side, base + X * heel_x, -12.0 * (1.0 - _smooth(uu / 0.1)), "heel")
        if uu < 0.42:
            return _foot_pose(rig, side, base + X * heel_x, 0.0, "heel")
        w = (uu - 0.42) / (PUSH_STANCE - 0.42)
        return _foot_pose(rig, side, base + X * (heel_x + L), 35.0 * _smooth(w), "ball")

    if u < PUSH_STANCE:
        return stance(u)
    w = (u - PUSH_STANCE) / (1.0 - PUSH_STANCE)
    p0, _ = stance(PUSH_STANCE)
    p1, _ = stance(0.0)
    pitch = 35.0 - 47.0 * (1.0 - (1.0 - w) ** 2.5)      # schnell flach, dann Spitze hoch
    k = _smooth(w)
    pos = p0.lerp(p1, k) + Vector((0.0, 0.0, 0.03 * math.sin(math.pi * w)))
    return pos, _foot_rot(rig, side, pitch)


def push(rig, bar="drop"):
    """Neben dem Rad gehen; liefert die gewählte Aufstellung + Reichweiten."""
    stand = _detach(rig)
    try:
        return _push(rig, bar)
    finally:
        rig.animation_data.action = stand
        bpy.context.scene.frame_set(1)


def _push(rig, bar):
    s = _place_bike(rig)
    pts = _bike_points(rig, bar)
    b = rig.data.bones
    leg = b["thigh_l"].length + b["calf_l"].length
    arm = b["upperarm_l"].length + b["lowerarm_l"].length
    stride = 1.39 * leg                       # Doppelschritt ≈ 1,2 m bei M (gemütliches Schieben)
    width = 0.105 * leg / 0.862               # halbe Spurbreite der Füße

    rest = _rest_basis(rig)
    _apply(rig, rest)
    bpy.context.view_layer.update()
    rot_l = _hand_rot(rig, "l", Vector((1.0, 0.0, -0.15)), Vector((0.0, 0.0, -1.0)))
    wrist_l = pts["grip_l"] + Vector((-0.06 * s, 0.0, 0.008))
    saddle_mid = pts["saddle"] + Vector((0.075 * s, 0.0, 0.045))   # Handgelenk-Höhe über der Sitzfläche
    wrist_r = saddle_mid.copy()           # für die Suche; endgültig nach Reichrichtung (unten)
    hip = _hip_mid(rig)

    def pose_for(x, y_off, psi, drop=0.02, lean=6.0):
        """Grundpose: Figur bei (x, Rad-Ebene + y_off), Oberkörper um psi zum Rad gedreht."""
        _apply(rig, rest)
        t = Vector((x, pts["saddle"].y + y_off, -drop)) - FACE @ Vector((hip.x, hip.y, 0.0))
        pb = rig.pose.bones
        pb["Root"].location = t
        pb["Root"].rotation_quaternion = FACE.to_quaternion()
        for name, w in (("pelvis", 0.3), ("spine_01", 0.2), ("spine_02", 0.2), ("spine_03", 0.3)):
            _rot(pb[name], "x", w * lean)
        for name in ("spine_01", "spine_02", "spine_03"):
            _rot_arm(rig, name, (0.0, 0.0, 1.0), psi / 3.0)
        _rot_arm(rig, "neck_01", (0.0, 0.0, 1.0), -0.45 * psi)     # Blick bleibt grob vorn
        _rot_arm(rig, "head", (0.0, 0.0, 1.0), -0.35 * psi)
        _rot(pb["neck_01"], "x", -0.5 * lean)
        bpy.context.view_layer.update()
        return {sd: (pb[f"upperarm_{sd}"].head - w_).length / arm for sd, w_ in (("l", wrist_l), ("r", wrist_r))}

    # Aufstellung suchen: beide Arme ≤ ~90 % gestreckt (Puffer fürs Wippen beim Gehen), Füße
    # möglichst ≥ 30 cm neben der Radebene (das linke Pedal ragt ~15 cm heraus), Oberkörper so
    # wenig wie nötig zum Rad gedreht/vorgebeugt. F (kürzere Arme) braucht mehr Vorbeuge.
    best = None
    for y_off in (0.27, 0.30, 0.33):
        for psi in (-15, -25, -35, -45, -55):
            for lean in (6.0, 12.0, 18.0):
                for xi in range(-12, 9):
                    x = pts["bb"].x + 0.025 * xi * s
                    r = pose_for(x, y_off * s, psi, lean=lean)
                    worst = max(r.values())
                    cost = (max(0.0, worst - 0.90) * 10 + abs(psi) / 200 + (lean - 6.0) / 150
                            + abs(y_off - 0.30) * (3.0 if y_off < 0.30 else 1.0))
                    if best is None or cost < best[0]:
                        best = (cost, x, y_off * s, psi, lean, r)
    _, x_r, y_off, psi, lean, reach = best
    pose_for(x_r, y_off, psi, lean=lean)
    base = _capture(rig)
    _curl(base, "l", "bar")
    _curl(base, "r", "saddle")

    # rechte Hand zeigt in Reichrichtung (vom Schultergelenk zum Sattel), flach aufgelegt; das
    # Handgelenk sitzt so, dass die Handmitte (~9 cm weiter) auf der Sattelmitte liegt
    sh_r = rig.pose.bones["upperarm_r"].head
    d = saddle_mid - sh_r
    d.z = 0.0
    d.normalize()
    wrist_r = saddle_mid - d * (0.09 * s)
    rot_r = _hand_rot(rig, "r", d + Vector((0.0, 0.0, -0.1)), Vector((0.0, 0.0, -1.0)))
    _apply(rig, base)
    bpy.context.view_layer.update()

    W = rig.matrix_world
    origin = Vector((x_r, pts["saddle"].y + y_off, 0.0))
    fwd = Vector((1.0, 0.0, 0.0))
    poles = {}
    for sd, sign in (("l", 1.0), ("r", -1.0)):
        hip_sd = origin + Vector((0.0, sign * width, 0.9 * leg))
        poles[f"foot_{sd}"] = W @ (hip_sd + fwd * 0.7 + Vector((0.0, sign * 0.05, -0.2)))
    sh_l = rig.pose.bones["upperarm_l"].head
    poles["hand_l"] = W @ ((sh_l + wrist_l) / 2 + Vector((-0.10, 0.30, -0.25)))
    poles["hand_r"] = W @ ((sh_r + wrist_r) / 2 + Vector((-0.15, 0.05, -0.30)))

    def animate(rig, t, E):
        pb = rig.pose.bones
        c = math.cos(2 * math.pi * t)
        side = math.sin(2 * math.pi * (t - 0.06))           # +1 = Gewicht links (Mitte Standphase)
        bob = 0.016 * math.cos(4 * math.pi * (t - 0.31))     # oben in der Standmitte, unten im Doppelstand
        _shift_root(rig, (0.0, 0.014 * side, bob))
        _rot_arm(rig, "pelvis", (0.0, 0.0, 1.0), -4.0 * c)   # Becken dreht mit dem Schwungbein
        _rot_arm(rig, "pelvis", (1.0, 0.0, 0.0), 3.0 * side) # Hüfte der Schwungseite sinkt
        _rot_arm(rig, "spine_01", (0.0, 0.0, 1.0), 2.5 * c)
        _rot_arm(rig, "spine_02", (1.0, 0.0, 0.0), -2.0 * side)
        _rot_arm(rig, "head", (0.0, 0.0, 1.0), 1.0 * c)
        for sd, u in (("l", t), ("r", (t + 0.5) % 1.0)):
            pos, rot = _gait(rig, sd, u, origin, stride, width)
            E[f"foot_{sd}"].matrix_world = W @ (Matrix.Translation(pos) @ rot.to_4x4())
        E["hand_l"].matrix_world = _hand_matrix(rig, wrist_l, rot_l)
        E["hand_r"].matrix_world = _hand_matrix(rig, wrist_r, rot_r)

    speed = stride / (PUSH_FRAMES / FPS)
    _bake(rig, f"SQ_Push_{rig.name[-1]}", PUSH_FRAMES, animate, base=base, poles=poles,
          meta={"sq_speed": round(speed, 3)})
    return {"x": round(x_r - pts["bb"].x, 3), "y_off": round(y_off, 3), "psi": psi, "lean": lean,
            "reach": {k: round(v, 3) for k, v in reach.items()}, "speed_kmh": round(speed * 3.6, 2)}


# Editor-Pose: locker stehen OHNE Rad (Nils, 06.10.2026: im Charakter-Editor ist das Rad
# unnötig — es wird künftig im Stall bearbeitet; die Standpose griff ohne Rad ins Leere).
# Aus der Ruhelage (A-Pose, Arme 40° abgespreizt, breiter Stand): Arme hängen locker neben
# dem Körper, Ellbogen leicht gebeugt, Finger leicht gekrümmt, Füße enger.
EDITOR_ARM_DOWN = 28.0    # Oberarm weiter nach unten (Grad) → ~13° vom Lot
EDITOR_ELBOW = 36.0       # Unterarm zurück: in der Ruhelage zeigt er ~47° nach vorn → ~11°
EDITOR_LEGS_IN = 4.0      # Beine leicht zusammen (Ruhelage steht breitbeinig)


def editor_pose(rig):
    stand = _detach(rig)
    try:
        base = _rest_basis(rig)
        _apply(rig, base)
        for side, sign in (("l", 1.0), ("r", -1.0)):
            _rot_arm(rig, f"upperarm_{side}", (0.0, 1.0, 0.0), sign * EDITOR_ARM_DOWN)
            _rot_arm(rig, f"lowerarm_{side}", (1.0, 0.0, 0.0), EDITOR_ELBOW)
            _rot_arm(rig, f"thigh_{side}", (0.0, 1.0, 0.0), sign * EDITOR_LEGS_IN)
            _rot_arm(rig, f"foot_{side}", (0.0, 1.0, 0.0), -sign * EDITOR_LEGS_IN)   # Sohle wieder flach
        base = _capture(rig)
        for side in ("l", "r"):
            for f in FINGERS:
                for seg, a in zip(("01", "02", "03"), (12.0, 18.0, 12.0)):
                    loc, _, sc = base[f"{f}_{seg}_{side}"]
                    base[f"{f}_{seg}_{side}"] = (loc, Quaternion((1.0, 0.0, 0.0), math.radians(a)), sc)
        _bake(rig, f"SQ_Pose_Editor_{rig.name[-1]}", 1, lambda *_: None, base=base, meta={"sq_pose": "editor"})
    finally:
        rig.animation_data.action = stand
        bpy.context.scene.frame_set(1)


# ---------------------------------------------------------------- Vorschau

PREVIEW_OUTFIT = ("SQ_Body_", "SQ_Eyes_", "SQ_Brows_", "SQ_H_HS08_", "SQ_C_top_jersey_", "SQ_C_bottom_bibs_",
                  "SQ_G_shoes_cycling_", "SQ_G_glasses_sport_")


def _spin(turns_crank, turns_wheel, frames, loops):
    """Kurbel/Pedale/Räder für die Vorschau verschlüsseln — ein Schlüssel je Bild über die
    ganze Vorschau, darum egal, wie Blender dazwischen interpoliert."""
    ob = bpy.data.objects
    spin = [(ob["SQ_Crank"], turns_crank), (ob["SQ_Pedal_L"], -turns_crank), (ob["SQ_Pedal_R"], -turns_crank),
            (ob["SQ_Wheel_R"], turns_wheel), (ob["SQ_Wheel_F"], turns_wheel)]
    for o, turns in spin:
        for f in range(frames * loops + 1):
            o.rotation_euler.y = 2 * math.pi * turns * f / frames
            o.keyframe_insert("rotation_euler", index=1, frame=f + 1)
    return [o for o, _ in spin]


class _Preview:
    """Vorschau-Bühne: nur die Figur (Standard-Outfit) + Rad sichtbar, Clip aktiv, Kurbel/Räder
    drehen mit, Kamera aus (Gier, Neigung, Abstand); räumt beim Verlassen alles zurück."""

    def __init__(self, rig, action_name, yaw, pitch, dist, lens, res, loops, wheel_turns, center=None):
        self.rig, self.act = rig, bpy.data.actions[action_name]
        self.frames = self.act["sq_loop_frames"]
        self.view = (yaw, pitch, dist, lens, center)
        self.res, self.loops, self.wheel_turns = res, loops, wheel_turns

    def __enter__(self):
        scn, rig = bpy.context.scene, self.rig
        g = rig.name[-1]
        keep = {p + g for p in PREVIEW_OUTFIT}
        other = "SQ_Rig_F" if g == "M" else "SQ_Rig_M"
        self.vis = {o.name: o.hide_get() for o in scn.objects}
        for o in scn.objects:
            if o.type != "MESH" or o.parent is None:
                continue
            if o.parent.name == other:
                o.hide_set(True)
            elif o.parent.name == rig.name:
                o.hide_set(o.name not in keep)
        _place_bike(rig)
        prev = _lib("preview.py")
        yaw, pitch, dist, lens, center = self.view
        center = rig.matrix_world.translation + Vector(center or (-0.05, -0.2, 0.9))
        cam = prev["setup"](center)
        y, p = math.radians(yaw), math.radians(pitch)
        d = Vector((math.sin(y) * math.cos(p), -math.cos(y) * math.cos(p), math.sin(p)))
        prev["_aim"](cam, center + d * dist, center)
        cam.data.lens = lens
        ims = scn.render.image_settings
        self.saved = dict(fs=scn.frame_start, fe=scn.frame_end, fps=scn.render.fps, rx=scn.render.resolution_x,
                          ry=scn.render.resolution_y, path=scn.render.filepath, media=ims.media_type,
                          fmt=ims.file_format, light=scn.display.shading.light,
                          ctype=scn.display.shading.color_type)
        self.stand = rig.animation_data.action
        rig.animation_data.action = self.act
        crank = 1.0 if self.act.name.startswith("SQ_Ride") else 0.0
        self.spun = _spin(crank, self.wheel_turns, self.frames, self.loops)
        scn.frame_start, scn.frame_end = 1, self.frames * self.loops
        scn.render.resolution_x, scn.render.resolution_y = self.res
        scn.display.shading.light, scn.display.shading.color_type = "STUDIO", "MATERIAL"
        win = bpy.context.window_manager.windows[0]
        area = next(a for a in win.screen.areas if a.type == "VIEW_3D")
        self.ctx = dict(window=win, area=area, region=next(r for r in area.regions if r.type == "WINDOW"))
        return self

    def opengl(self, **kw):
        with bpy.context.temp_override(**self.ctx):
            bpy.ops.render.opengl(view_context=False, **kw)

    def __exit__(self, *exc):
        scn, saved = bpy.context.scene, self.saved
        self.rig.animation_data.action = self.stand
        for o in self.spun:
            tmp = o.animation_data.action if o.animation_data else None
            o.animation_data_clear()
            o.rotation_euler.y = 0.0
            if tmp is not None and tmp.users == 0:
                bpy.data.actions.remove(tmp)
        scn.frame_start, scn.frame_end, scn.render.fps = saved["fs"], saved["fe"], saved["fps"]
        scn.render.resolution_x, scn.render.resolution_y = saved["rx"], saved["ry"]
        scn.render.filepath = saved["path"]
        ims = scn.render.image_settings
        ims.media_type, ims.file_format = saved["media"], saved["fmt"]
        scn.display.shading.light, scn.display.shading.color_type = saved["light"], saved["ctype"]
        for o in scn.objects:
            if o.name in self.vis:
                o.hide_set(self.vis[o.name])
        scn.frame_set(1)
        return False


def preview_clip(rig, action_name, path, yaw=28, pitch=10, dist=3.2, lens=45, loops=2, res=(600, 800),
                 wheel_turns=3.0, fps=FPS, center=None):
    """Schnelle Workbench-Vorschau (OpenGL) eines Clips als MP4. Kurbel/Räder drehen nur
    vorübergehend mit (Ride: 1 Kurbelumdrehung je Schleife) — der Rad-Export bleibt unberührt.
    fps: Abspieltempo des Videos (Ride bei 40 fps ≈ 75 U/min)."""
    scn = bpy.context.scene
    with _Preview(rig, action_name, yaw, pitch, dist, lens, res, loops, wheel_turns, center) as pv:
        scn.render.fps = fps
        ims = scn.render.image_settings
        ims.media_type = "VIDEO"                    # Blender 5.2: erst Medientyp, dann Format
        ims.file_format = "FFMPEG"
        scn.render.ffmpeg.format, scn.render.ffmpeg.codec = "MPEG4", "H264"
        scn.render.ffmpeg.constant_rate_factor = "MEDIUM"
        if os.path.exists(path):
            os.remove(path)
        scn.render.filepath = path
        pv.opengl(animation=True)
    return path


def preview_sheet(rig, action_name, path, count=4, yaw=28, pitch=10, dist=3.2, lens=45, res=(560, 480),
                  wheel_turns=3.0, center=None):
    """Kontaktbogen: `count` gleichmäßig über eine Schleife verteilte Bilder (2 Spalten)."""
    scn = bpy.context.scene
    paths = []
    with _Preview(rig, action_name, yaw, pitch, dist, lens, res, 1, wheel_turns, center) as pv:
        ims = scn.render.image_settings
        ims.media_type, ims.file_format = "IMAGE", "PNG"
        for i in range(count):
            f = 1 + round(i * pv.frames / count)
            scn.frame_set(f)
            scn.render.filepath = path.replace(".png", f"_f{f:02d}.png")
            pv.opengl(write_still=True)
            paths.append(scn.render.filepath)
    _lib("preview.py")["grid"](paths, path, cols=2)
    for p in paths:
        os.remove(p)
    return path
