import { describe, expect, it } from "vitest";
import { isSeated, PEDAL_HZ, poseFor, RIG_DIMS } from "./characterRigMotion";

describe("poseFor", () => {
  it("idle: Beine/Arme ruhen, nur ein sanftes Auf-und-Ab", () => {
    const p = poseFor("idle", 1.3);
    expect(p.leftLegDeg).toBe(0);
    expect(p.rightLegDeg).toBe(0);
    expect(p.leftKneeDeg).toBe(0);
    expect(p.rightKneeDeg).toBe(0);
    expect(p.leftArmDeg).toBe(0);
    expect(p.rightArmDeg).toBe(0);
    expect(Math.abs(p.bob)).toBeLessThanOrEqual(0.01);
    expect(p.lean).toBe(0);
  });

  it("riding: rechtes Bein folgt demselben Kurbelkreis wie das linke, nur eine halbe Umdrehung versetzt", () => {
    // NICHT einfach "links = -rechts": bei Phase 0 steht das linke Pedal unten
    // (Bein fast gestreckt), das rechte oben (Knie stark gebeugt) — das sind
    // zwei verschiedene Posen, kein Spiegelbild. Richtig ist: rightLegDeg(t)
    // entspricht genau leftLegDeg(t + halbe Periode).
    const halfPeriod = 1 / PEDAL_HZ / 2;
    for (let t = 0; t < 1; t += 0.05) {
      const now = poseFor("riding", t);
      const later = poseFor("riding", t + halfPeriod);
      expect(now.rightLegDeg).toBeCloseTo(later.leftLegDeg, 5);
      expect(now.rightKneeDeg).toBeCloseTo(later.leftKneeDeg, 5);
    }
  });

  it("riding: Knie bleibt immer leicht gebeugt — ein Bein wird nie komplett durchgestreckt", () => {
    // Mechanisch zwingend: der Kurbelkreis (RIG_DIMS.crankRadius) ist kleiner
    // als die volle Beinlänge, darum darf kneeDeg nie auf 0 fallen.
    for (let t = 0; t < 1; t += 0.03) {
      const p = poseFor("riding", t);
      expect(p.leftKneeDeg).toBeGreaterThan(0);
      expect(p.rightKneeDeg).toBeGreaterThan(0);
      expect(p.leftKneeDeg).toBeLessThanOrEqual(180);
    }
  });

  it("riding: alle Winkel bleiben endlich (keine NaN aus der IK, auch an den Kreis-Extremen)", () => {
    for (let t = 0; t < 2; t += 0.01) {
      const p = poseFor("riding", t);
      for (const v of [p.leftLegDeg, p.rightLegDeg, p.leftKneeDeg, p.rightKneeDeg]) {
        expect(Number.isFinite(v)).toBe(true);
      }
    }
  });

  it("riding: Arme bleiben am Lenker ruhig", () => {
    const p = poseFor("riding", 0.9);
    expect(p.leftArmDeg).toBe(0);
    expect(p.rightArmDeg).toBe(0);
  });

  it("riding: Tretlager liegt innerhalb der maximalen Beinreichweite (Geometrie ist plausibel)", () => {
    const maxFootDist = Math.hypot(RIG_DIMS.bbX, RIG_DIMS.bbY) + RIG_DIMS.crankRadius;
    expect(maxFootDist).toBeLessThanOrEqual(RIG_DIMS.thigh + RIG_DIMS.shin + 0.02);
  });

  it("pushing: Beine UND Arme bewegen sich gegenläufig zueinander (Gehen), Knie bleibt ungenutzt", () => {
    const p = poseFor("pushing", 0.6);
    expect(p.leftLegDeg).toBeCloseTo(-p.rightLegDeg, 10);
    expect(p.leftArmDeg).toBeCloseTo(-p.rightArmDeg, 10);
    expect(p.leftKneeDeg).toBe(0);
    // Kontralateral: rechtes Bein und linker Arm schwingen gleich (wie beim Gehen).
    expect(Math.sign(p.rightLegDeg)).toBe(Math.sign(p.leftArmDeg));
  });

  it("pushing: nur leicht vorgelehnt, deutlich weniger als beim Fahren", () => {
    const push = poseFor("pushing", 0.25);
    const ride = poseFor("riding", 0.25);
    expect(push.lean).toBeGreaterThan(0);
    expect(push.lean).toBeLessThan(ride.lean);
  });

  it("ist periodisch (eine volle Kurbel-/Schritt-Periode später dieselbe Pose)", () => {
    const a = poseFor("riding", 0.5);
    const b = poseFor("riding", 0.5 + 1 / 1.4); // +1 Pedal-Periode
    expect(a.leftLegDeg).toBeCloseTo(b.leftLegDeg, 5);
    expect(a.leftKneeDeg).toBeCloseTo(b.leftKneeDeg, 5);
  });

  it("isSeated: nur beim Fahren sitzt der Rumpf auf dem Sattel", () => {
    expect(isSeated("riding")).toBe(true);
    expect(isSeated("pushing")).toBe(false);
    expect(isSeated("idle")).toBe(false);
  });
});
