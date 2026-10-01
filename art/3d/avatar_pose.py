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

import bpy
from mathutils import Vector

# Rad-Wurzel relativ zum Rig (Figur blickt nach -Y): Rad 30 cm vor dem Fahrer, so verschoben,
# dass Sattel und Lenker links/rechts neben den Hüften liegen.
BIKE_OFFSET = Vector((-0.16, -0.30, 0.0))
# Das Rad (Rahmengröße M) passt zu ~1,75 m; kleinere/größere Fahrer bekommen ein entsprechend
# skaliertes Rad — sonst muss die 1,60-m-Figur den Arm fast waagrecht zum Sattel heben.
BIKE_REF_HEIGHT = 1.75


def bike_scale(rig):
    body = bpy.data.objects[f"SQ_Body_{rig.name[-1]}"]
    return max(0.85, min(1.1, body.dimensions.z / BIKE_REF_HEIGHT))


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


def stand_with_bike(rig, bar="drop"):
    """IK-Hände an Sattel/Griff, dann als Action mit einem Schlüsselbild festschreiben."""
    place_bike(rig)
    saddle = bpy.data.objects["SQ_Anchor_Saddle"].matrix_world.translation
    grip = bpy.data.objects[f"SQ_Anchor_Grip_L_{bar}"].matrix_world.translation
    targets = {
        # rechte Hand (Figur-rechts = -X) ruht auf dem Sattel, Handfläche etwas darüber
        "r": _empty("SQ_IK_hand_r", saddle + Vector((0.02, 0.0, 0.035))),
        # linke Hand am linken Griff (die dem Fahrer zugewandte Radseite, +Y)
        "l": _empty("SQ_IK_hand_l", grip + Vector((0.0, 0.0, 0.03))),
    }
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

    action = bpy.data.actions.get(f"SQ_Pose_StandBike_{rig.name[-1]}") or \
        bpy.data.actions.new(f"SQ_Pose_StandBike_{rig.name[-1]}")
    rig.animation_data_create()
    rig.animation_data.action = action
    for b in pb:
        b.keyframe_insert("rotation_quaternion", frame=1)
        b.keyframe_insert("location", frame=1)
    for ob in list(targets.values()) + list(poles.values()):
        bpy.data.objects.remove(ob, do_unlink=True)
    s = bike_scale(rig)
    rig["sq_stand_bike"] = json.dumps({"bike_offset": list(BIKE_OFFSET * s), "bike_scale": round(s, 3),
                                       "bar": bar, "action": action.name})
    reach = {s: round((t - (rig.matrix_world @ pb[f"hand_{s}"].head)).length * 100, 1)
             for s, t in (("r", saddle + Vector((0.02, 0, 0.035))), ("l", grip + Vector((0, 0, 0.03))))}
    return reach   # Rest-Abstand Hand ↔ Ziel in cm (0 = erreicht)


if __name__ == "__main__":
    out = {}
    for tag in ("M", "F"):
        out[tag] = stand_with_bike(bpy.data.objects[f"SQ_Rig_{tag}"])
    print(json.dumps(out))
