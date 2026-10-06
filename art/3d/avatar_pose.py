# Posen des 3D-Avatars. Standardpose (Vorgabe Nils, wie frontend/public/character/
# reference_character_default.png): Fahrer steht frontal HINTER dem Rad, das Rad im Profil
# davor (Antriebsseite zur Kamera), rechte Hand auf dem Sattel, linke am Lenker.
#
# Ausführen NACH bike_gravel.py und avatar_*.py:
#   p = r"C:\Users\enils\Desktop\Fahrrad RPG\art\3d\avatar_pose.py"
#   exec(compile(open(p, encoding="utf-8").read(), p, "exec"), {"__name__": "__main__"})
#
# Ergebnis je Figur: Action „SQ_Pose_StandBike_<g>“ (ein Schlüsselbild, landet im glTF als
# Clip) und rig["sq_stand_bike"] = Versatz Rad-Wurzel relativ zum Rig, damit die App beides
# genauso aufstellt. Die Hände werden per IK an die Ankerpunkte des Rads gesetzt
# (SQ_Anchor_Saddle, SQ_Anchor_Grip_L_<lenker>) und danach als FK-Pose festgeschrieben;
# für andere Lenkerformen setzt die App die Hände zur Laufzeit per IK nach.

import json
import math

import bpy
from mathutils import Matrix, Quaternion, Vector

FINGERS = ("index", "middle", "ring", "pinky")
# Krümmung je Fingerglied (Grad): Lenker = Griff um den Bremsgriff, Sattel = locker über die Kante
GRIP = {"bar": (60, 70, 45), "saddle": (4, 14, 10)}   # Sattel: Finger flach, sonst tauchen sie ein

# Rad-Wurzel relativ zum Rig (Figur blickt nach -Y): Rad 30 cm vor dem Fahrer, so verschoben,
# dass Sattel und Lenker links/rechts neben den Hüften liegen.
BIKE_OFFSET = Vector((-0.16, -0.30, 0.0))
# Das Rad (Rahmengröße M) passt zur Figur M; kleinere/größere Fahrer bekommen ein entsprechend
# skaliertes Rad — sonst muss die 1,60-m-Figur den Arm fast waagrecht zum Sattel heben.
# Maßstab nach BEINLÄNGE (Hüft- bis Fußgelenk, Knochenlängen der Ruhelage), nicht nach
# Körperhöhe (06.10.2026): die Sattelhöhe hängt an der Schrittlänge — mit der Höhe kam F beim
# Treten unten nicht ans Pedal (relativ kürzere Beine). Nebenbei posenunabhängig: die alte
# Messung über body.dimensions schrumpfte das Rad, wenn die Figur gerade saß.
BIKE_REF_LEG = 0.8725        # Beinlänge, zu der Maßstab 1 passt (M: 0,862 m → 0,988 wie bisher)


def bike_scale(rig):
    b = rig.data.bones
    leg = b["thigh_l"].length + b["calf_l"].length
    return max(0.85, min(1.1, leg / BIKE_REF_LEG))


def _empty(name, loc):
    ob = bpy.data.objects.get(name) or bpy.data.objects.new(name, None)
    if ob.name not in bpy.context.scene.collection.objects:
        bpy.context.scene.collection.objects.link(ob)
    ob.location = loc
    return ob


def place_bike(rig):
    bpy.context.view_layer.update()   # sonst ist matrix_world nach einem Verschieben noch alt
    root = bpy.data.objects["SQ_Bike"]
    s = bike_scale(rig)
    root.location = rig.matrix_world.translation + BIKE_OFFSET * s
    root.rotation_euler = (0.0, 0.0, 0.0)
    root.scale = (s, s, s)
    bpy.context.view_layer.update()
    return root


def palm_normal(rig, side):
    """Handflächen-Richtung im Raum des Handknochens — am Skelett gemessen: Zeigefinger
    probehalber krümmen; wohin die Fingerspitze wandert, da ist die Handfläche."""
    pb = rig.pose.bones
    hand, idx, tip = pb[f"hand_{side}"], pb[f"index_01_{side}"], pb[f"index_03_{side}"]
    bpy.context.view_layer.update()
    t0 = hand.matrix.inverted() @ tip.tail
    idx.rotation_quaternion = Quaternion((1.0, 0.0, 0.0), math.radians(30))
    bpy.context.view_layer.update()
    t1 = hand.matrix.inverted() @ tip.tail
    idx.rotation_quaternion = (1, 0, 0, 0)
    bpy.context.view_layer.update()
    d = t1 - t0
    d.y = 0.0                       # senkrecht zur Handachse (Bone-Y)
    return d.normalized()           # +30° um X krümmt also zur Handfläche hin


def orient_hand(rig, side, direction, palm):
    """Handknochen so drehen, dass er in `direction` zeigt und die Handfläche nach `palm`
    (beides Armature-Raum); das Handgelenk bleibt, wo die IK es hingesetzt hat."""
    pb = rig.pose.bones[f"hand_{side}"]
    n_local = palm_normal(rig, side)
    y_w = direction.normalized()
    n_w = (palm - y_w * palm.dot(y_w)).normalized()
    y_l = Vector((0.0, 1.0, 0.0))
    m_w = Matrix((y_w.cross(n_w), y_w, n_w)).transposed()
    m_l = Matrix((y_l.cross(n_local), y_l, n_local)).transposed()
    rot = (m_w @ m_l.transposed()).to_4x4()
    pb.matrix = Matrix.Translation(pb.head) @ rot
    bpy.context.view_layer.update()


def curl_fingers(rig, side, grip):
    a1, a2, a3 = (math.radians(a) for a in GRIP[grip])
    pb = rig.pose.bones
    for f in FINGERS:
        for seg, a in zip(("01", "02", "03"), (a1, a2, a3)):
            pb[f"{f}_{seg}_{side}"].rotation_quaternion = Quaternion((1.0, 0.0, 0.0), a)
    for seg, a in (("01", a1 * 0.3), ("02", a2 * 0.5), ("03", a3 * 0.5)):   # Daumen nur leicht
        pb[f"thumb_{seg}_{side}"].rotation_quaternion = Quaternion((1.0, 0.0, 0.0), a)
    bpy.context.view_layer.update()


def stand_with_bike(rig, bar="drop"):
    """IK-Hände an Sattel/Griff, dann als Action mit einem Schlüsselbild festschreiben."""
    # Eine noch zugewiesene Pose-Action würde bei jedem Depsgraph-Update die alten Werte
    # zurückspielen → vorher ab: animation_data_clear(). Die alte Action wird nur umbenannt
    # und verfällt ohne Nutzer beim nächsten Speichern/Laden.
    old = bpy.data.actions.get(f"SQ_Pose_StandBike_{rig.name[-1]}")
    rig.animation_data_clear()
    if old is not None:
        old.name = old.name + "_alt"
        old.use_fake_user = False
    place_bike(rig)
    s = bike_scale(rig)
    # Sattel-Anker = Sitzknochen-Auflage (7,5 cm hinter der Sattelmitte)
    saddle = bpy.data.objects["SQ_Anchor_Saddle"].matrix_world.translation + Vector((0.075 * s, 0.0, 0.0))
    grip = bpy.data.objects[f"SQ_Anchor_Grip_L_{bar}"].matrix_world.translation
    # Ziele fürs HANDGELENK: die Hand liegt danach flach auf (orient_hand), darum sitzt das
    # Gelenk an der dem Fahrer zugewandten Kante und knapp über der Oberfläche.
    wrist = {
        # rechte Hand (Figur-rechts = -X) liegt auf dem Sattel, Finger über die ferne Kante
        "r": saddle + Vector((0.0, 0.07 * s, 0.042)),
        # linke Hand auf dem linken Bremsgriff (dem Fahrer zugewandte Radseite, +Y):
        # Handfläche oben auf dem Griff, Finger umfassen ihn vorn
        # (Handgelenk 6 cm hinter der Griffmitte, knapp über der Oberkante: die Knöchel liegen
        # dann an der Vorderkante; 2 cm höher/8,5 cm weiter hinten schwebte die Faust darüber)
        "l": grip + Vector((-0.06 * s, 0.0, 0.008)),
    }
    targets = {side: _empty(f"SQ_IK_hand_{side}", p) for side, p in wrist.items()}
    poles = {}
    for side, sign in (("r", -1), ("l", 1)):
        elbow = rig.matrix_world @ rig.data.bones[f"lowerarm_{side}"].head_local
        # Ellbogen locker nach hinten, nur leicht nach außen (bei 25 cm stand der linke Arm
        # wie in die Hüfte gestemmt ab)
        poles[side] = _empty(f"SQ_IK_pole_{side}", elbow + Vector((sign * 0.08, 0.4, -0.12)))
    pb = rig.pose.bones
    for b in pb:
        b.rotation_mode = "QUATERNION"
        b.rotation_quaternion = (1, 0, 0, 0)
        b.location = (0, 0, 0)
    cons = []
    for side in ("r", "l"):
        c = pb[f"lowerarm_{side}"].constraints.new("IK")
        c.target, c.pole_target, c.chain_count = targets[side], poles[side], 2
        c.pole_angle = -1.5708
        cons.append((pb[f"lowerarm_{side}"], c))
    bpy.context.view_layer.update()

    # IK-Ergebnis als FK übernehmen (Hierarchie von oben nach unten), dann Constraints weg
    order = [b for b in rig.data.bones if b.parent is None]
    ordered = []
    while order:
        b = order.pop(0)
        ordered.append(b.name)
        order.extend(b.children)
    mats = {n: pb[n].matrix.copy() for n in ordered}
    for bone, c in cons:
        bone.constraints.remove(c)
    for n in ordered:
        pb[n].matrix = mats[n]
        bpy.context.view_layer.update()

    # Hände ausrichten + Finger krümmen (Feedback 02.10.2026: Hand ging durch den Sattel und
    # griff den Lenker nicht — bisher saß nur das Handgelenk richtig).
    inv = rig.matrix_world.inverted().to_3x3()
    # fast waagrecht: mit -0,35 Neigung tauchten die Finger 4 cm unter die Sitzfläche
    orient_hand(rig, "r", inv @ Vector((0.15, -1.0, -0.06)), inv @ Vector((0.0, 0.0, -1.0)))
    orient_hand(rig, "l", inv @ Vector((1.0, 0.0, -0.15)), inv @ Vector((0.0, 0.0, -1.0)))
    curl_fingers(rig, "r", "saddle")
    curl_fingers(rig, "l", "bar")

    action = bpy.data.actions.get(f"SQ_Pose_StandBike_{rig.name[-1]}") or \
        bpy.data.actions.new(f"SQ_Pose_StandBike_{rig.name[-1]}")
    rig.animation_data_create()
    rig.animation_data.action = action
    for b in pb:
        b.keyframe_insert("rotation_quaternion", frame=1)
        b.keyframe_insert("location", frame=1)
    for ob in list(targets.values()) + list(poles.values()):
        bpy.data.objects.remove(ob, do_unlink=True)
    rig["sq_stand_bike"] = json.dumps({"bike_offset": list(BIKE_OFFSET * s), "bike_scale": round(s, 3),
                                       "bar": bar, "action": action.name})
    return {side: round((p - (rig.matrix_world @ pb[f"hand_{side}"].head)).length * 100, 1)
            for side, p in wrist.items()}   # Rest-Abstand Handgelenk ↔ Ziel in cm (0 = erreicht)


if __name__ == "__main__":
    out = {}
    for tag in ("M", "F"):
        out[tag] = stand_with_bike(bpy.data.objects[f"SQ_Rig_{tag}"])
    print(json.dumps(out))
