import { describe, expect, it } from "vitest";
import { ENV_H, ENV_W, studioEnvPixels } from "./bikeEnv";

describe("studioEnvPixels (Rad-Spiegelungen)", () => {
  const px = studioEnvPixels();
  const at = (col: number, row: number) => {
    const i = (row * ENV_W + col) * 4;
    return [px[i], px[i + 1], px[i + 2], px[i + 3]];
  };
  const lum = (c: number[]) => 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];

  it("hat genau ein RGBA-Float je Pixel, alles endlich und nicht negativ", () => {
    expect(px.length).toBe(ENV_W * ENV_H * 4);
    expect(px.every((v) => Number.isFinite(v) && v >= 0)).toBe(true);
    expect(at(0, 0)[3]).toBe(1);
  });

  it("Himmel heller als Boden (Zeile 0 = unten)", () => {
    expect(lum(at(5, ENV_H - 1))).toBeGreaterThan(lum(at(5, 0)) * 5);
  });

  it("Hauptlicht-Softbox ist HDR (heller als Weiß) und liegt in Richtung des Hauptlichts", () => {
    // Azimut atan2(1.6, 1.2) ≈ 53°, Höhe 0.75 rad
    const col = Math.floor(((Math.atan2(1.6, 1.2) / (2 * Math.PI)) + 0.5) * ENV_W);
    const row = Math.floor((0.75 / Math.PI + 0.5) * ENV_H);
    expect(lum(at(col, row))).toBeGreaterThan(2);
  });
});
