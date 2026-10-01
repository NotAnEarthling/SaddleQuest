// Reine Bewegungs-Logik fürs 3D-Charakter-Rig (components/CharacterRig3D.tsx):
// aus Bewegungs-Zustand + verstrichener Zeit werden Gelenkwinkel — kein
// Three.js, keine DOM-Abhängigkeit, darum ohne WebGL per vitest testbar
// (genau das Muster von characterPreviewMode.ts/characterV2Renderer.ts: reine
// Logik getrennt vom Rendering).
//
// Die Frequenzen sind ein STILISIERTER Eindruck von Treten/Schieben, keine
// echte Kadenz-/Schrittmessung — es gibt (noch) keinen Sensor-Input dafür.

export type RiderState = "idle" | "riding" | "pushing";

export interface RigPose {
  /** Grad, Hüfte als Drehpunkt. Negativ = nach vorn. */
  leftLegDeg: number;
  rightLegDeg: number;
  /** Grad, Schulter als Drehpunkt. */
  leftArmDeg: number;
  rightArmDeg: number;
  /** Meter, leichtes Auf/Ab. */
  bob: number;
  /** Grad, Vorlehnen (0 = aufrecht). */
  lean: number;
}

const PEDAL_HZ = 1.4;
const WALK_HZ = 1.0;

function ridePose(t: number): RigPose {
  const a = t * PEDAL_HZ * Math.PI * 2;
  return {
    leftLegDeg: Math.sin(a) * 40,
    rightLegDeg: Math.sin(a + Math.PI) * 40,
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
