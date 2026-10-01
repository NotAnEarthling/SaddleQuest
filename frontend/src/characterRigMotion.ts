// Reine Bewegungs-Logik fürs 3D-Charakter-Rig (components/CharacterRig3D.tsx):
// aus Bewegungs-Zustand + verstrichener Zeit werden Gelenkwinkel — kein
// Three.js, keine DOM-Abhängigkeit, darum ohne WebGL per vitest testbar
// (genau das Muster von characterPreviewMode.ts/characterV2Renderer.ts: reine
// Logik getrennt vom Rendering).
//
// Treten (riding) läuft über echte Zweigelenk-IK (Kosinussatz), nicht über eine
// grob geratene Dreh-Sinuskurve: der Fuß folgt dem tatsächlichen Kurbelkreis ums
// Tretlager, Hüft- und Kniewinkel werden daraus berechnet. Das ist kein Nebenbei-
// Downgrade gegenüber einer "echten" Animation — es ist die fachlich richtige
// Lösung: Pedalieren ist eine mechanisch ERZWUNGENE Kreisbewegung, kein freier
// Bewegungsablauf. Mixamo (recherchiert, 01.10.2026) hat deshalb bewusst KEINE
// Tret-Animation im Fundus; die gängige Praxis in echten Spielen ist IK (Fuß an
// Pedal, Pedal treibt Knie/Hüfte) statt Mokap. Schieben/Stehen bleibt eine
// einfache Sinus-Schwingung — dort ist eine Pose "genau genug".
//
// Die Frequenzen sind ein STILISIERTER Eindruck von Treten/Schieben, keine
// echte Kadenz-/Schrittmessung — es gibt (noch) keinen Sensor-Input dafür.

export type RiderState = "idle" | "riding" | "pushing";

export interface RigPose {
  /** Grad, Hüfte als Drehpunkt. Negativ = nach vorn. */
  leftLegDeg: number;
  rightLegDeg: number;
  /** Grad, Kniebeugung (0 = gestreckt, >0 = gebeugt). Bei idle/pushing ungenutzt (0). */
  leftKneeDeg: number;
  rightKneeDeg: number;
  /** Grad, Schulter als Drehpunkt. */
  leftArmDeg: number;
  rightArmDeg: number;
  /** Meter, leichtes Auf/Ab. */
  bob: number;
  /** Grad, Vorlehnen (0 = aufrecht). */
  lean: number;
}

// Geometrie in Metern — CharacterRig3D.tsx baut die Mesh-Längen aus denselben
// Zahlen, damit IK-Lösung und Darstellung zueinander passen (eine Quelle).
export const RIG_DIMS = {
  thigh: 0.15,
  shin: 0.15,
  // Tretlager relativ zur Hüfte: etwas vorn und deutlich darunter.
  bbX: 0.02,
  bbY: -0.22,
  crankRadius: 0.09,
};

export const PEDAL_HZ = 1.4;
const WALK_HZ = 1.0;

/**
 * Zweigelenk-IK in der Sagittalebene (Kosinussatz): aus der Fuß-Zielposition
 * relativ zur Hüfte und den Beinlängen werden Hüft-Rotation (Grad, 0 = Bein
 * hängt gerade nach unten, positiv = nach vorn) und Kniebeugung (Grad, 0 =
 * gestreckt). Liegt das Ziel außer Reichweite, wird es auf die maximale
 * Beinlänge geklemmt statt NaN zu produzieren (acos-Definitionsbereich).
 */
function twoBoneIK(targetX: number, targetY: number, thigh: number, shin: number) {
  const maxReach = thigh + shin - 0.001;
  const minReach = Math.abs(thigh - shin) + 0.001;
  const rawDist = Math.hypot(targetX, targetY);
  const dist = Math.min(maxReach, Math.max(minReach, rawDist));
  const scale = rawDist > 0 ? dist / rawDist : 1;
  const tx = targetX * scale;
  const ty = targetY * scale;

  const cosKnee = (thigh * thigh + shin * shin - dist * dist) / (2 * thigh * shin);
  const kneeRad = Math.acos(Math.min(1, Math.max(-1, cosKnee)));

  const cosHipOffset = (thigh * thigh + dist * dist - shin * shin) / (2 * thigh * dist);
  const hipOffsetRad = Math.acos(Math.min(1, Math.max(-1, cosHipOffset)));
  // 0° = senkrecht nach unten; positiv dreht den Oberschenkel nach vorn (+x).
  const targetAngleRad = Math.atan2(tx, -ty);
  const hipRad = targetAngleRad - hipOffsetRad;

  return {
    hipDeg: (hipRad * 180) / Math.PI,
    kneeDeg: 180 - (kneeRad * 180) / Math.PI,
  };
}

/** Fuß-Zielposition auf dem Kurbelkreis relativ zur Hüfte, zur Phase `phaseRad`. */
function pedalTarget(phaseRad: number) {
  return {
    x: RIG_DIMS.bbX + Math.sin(phaseRad) * RIG_DIMS.crankRadius,
    y: RIG_DIMS.bbY - Math.cos(phaseRad) * RIG_DIMS.crankRadius,
  };
}

function ridePose(t: number): RigPose {
  const phase = t * PEDAL_HZ * Math.PI * 2;
  const left = pedalTarget(phase);
  const right = pedalTarget(phase + Math.PI);
  const leftIK = twoBoneIK(left.x, left.y, RIG_DIMS.thigh, RIG_DIMS.shin);
  const rightIK = twoBoneIK(right.x, right.y, RIG_DIMS.thigh, RIG_DIMS.shin);
  return {
    leftLegDeg: leftIK.hipDeg,
    rightLegDeg: rightIK.hipDeg,
    leftKneeDeg: leftIK.kneeDeg,
    rightKneeDeg: rightIK.kneeDeg,
    leftArmDeg: 0,
    rightArmDeg: 0,
    bob: 0,
    lean: 18,
  };
}

function pushPose(t: number): RigPose {
  const a = t * WALK_HZ * Math.PI * 2;
  return {
    // Gegenläufig zu den Armen — wie beim echten Gehen neben dem Rad.
    leftLegDeg: Math.sin(a) * 22,
    rightLegDeg: Math.sin(a + Math.PI) * 22,
    leftKneeDeg: 0,
    rightKneeDeg: 0,
    leftArmDeg: Math.sin(a + Math.PI) * 10,
    rightArmDeg: Math.sin(a) * 10,
    bob: Math.abs(Math.sin(a)) * 0.02,
    lean: 4,
  };
}

function idlePose(t: number): RigPose {
  return {
    leftLegDeg: 0,
    rightLegDeg: 0,
    leftKneeDeg: 0,
    rightKneeDeg: 0,
    leftArmDeg: 0,
    rightArmDeg: 0,
    bob: Math.sin(t * 0.6) * 0.01,
    lean: 0,
  };
}

/** Pose für den gegebenen Zustand zur Zeit `tSeconds` (ab Rig-Start). */
export function poseFor(state: RiderState, tSeconds: number): RigPose {
  if (state === "riding") return ridePose(tSeconds);
  if (state === "pushing") return pushPose(tSeconds);
  return idlePose(tSeconds);
}

/** Steht der Rumpf auf dem Sattel (riding) oder daneben (idle/pushing)? */
export function isSeated(state: RiderState): boolean {
  return state === "riding";
}
