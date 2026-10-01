import { describe, expect, it } from "vitest";
import { isSeated, poseFor } from "./characterRigMotion";

describe("poseFor", () => {
  it("idle: Beine/Arme ruhen, nur ein sanftes Auf-und-Ab", () => {
    const p = poseFor("idle", 1.3);
    expect(p.leftLegDeg).toBe(0);
    expect(p.rightLegDeg).toBe(0);
    expect(p.leftArmDeg).toBe(0);
    expect(p.rightArmDeg).toBe(0);
    expect(Math.abs(p.bob)).toBeLessThanOrEqual(0.01);
    expect(p.lean).toBe(0);
  });

  it("riding: Beine treten gegenläufig (Phasenversatz π)", () => {
    const p = poseFor("riding", 0.37);
    expect(p.leftLegDeg).toBeCloseTo(-p.rightLegDeg, 10);
    expect(p.lean).toBeGreaterThan(0); // nach vorn gelehnt
  });

  it("riding: Arme bleiben am Lenker ruhig", () => {
    const p = poseFor("riding", 0.9);
    expect(p.leftArmDeg).toBe(0);
    expect(p.rightArmDeg).toBe(0);
  });

  it("pushing: Beine UND Arme bewegen sich gegenläufig zueinander (Gehen)", () => {
    const p = poseFor("pushing", 0.6);
    expect(p.leftLegDeg).toBeCloseTo(-p.rightLegDeg, 10);
    expect(p.leftArmDeg).toBeCloseTo(-p.rightArmDeg, 10);
    // Kontralateral: rechtes Bein und linker Arm schwingen gleich (wie beim Gehen).
    expect(Math.sign(p.rightLegDeg)).toBe(Math.sign(p.leftArmDeg));
  });

  it("pushing: nur leicht vorgelehnt, deutlich weniger als beim Fahren", () => {
    const push = poseFor("pushing", 0.25);
    const ride = poseFor("riding", 0.25);
    expect(push.lean).toBeGreaterThan(0);
    expect(push.lean).toBeLessThan(ride.lean);
  });

  it("ist periodisch (eine volle Phase später dieselbe Pose)", () => {
    const a = poseFor("riding", 0.5);
    const b = poseFor("riding", 0.5 + 1 / 1.4); // +1 Pedal-Periode
    expect(a.leftLegDeg).toBeCloseTo(b.leftLegDeg, 6);
  });

  it("isSeated: nur beim Fahren sitzt der Rumpf auf dem Sattel", () => {
    expect(isSeated("riding")).toBe(true);
    expect(isSeated("pushing")).toBe(false);
    expect(isSeated("idle")).toBe(false);
  });
});
