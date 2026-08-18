import { describe, expect, it } from "vitest";
import { colorizeRgba } from "./characterV2Colorize";
import { hairStops, irisStops, mixHex, skinStops } from "./characterV2Palettes";
import {
  V2_DRAW_ORDER,
  browGeometry,
  mouthGeometry,
  noseGeometry,
} from "./characterV2Surfaces";
import type { CharacterConfig } from "./types";
import { DEFAULT_REFERENCE_CONFIG } from "./characterAssets";

const cfg = (over: Record<string, string> = {}): CharacterConfig => ({
  ...DEFAULT_REFERENCE_CONFIG,
  ...over,
});

// --- Colorization ------------------------------------------------------------

describe("colorizeRgba", () => {
  // 3 Pixel: transparent, dunkel (Ink), mittel-grau.
  const make = () => new Uint8ClampedArray([10, 10, 10, 0, 20, 20, 20, 255, 160, 160, 160, 128]);

  it("ändert Alpha NIE", () => {
    const d = make();
    const before = [d[3], d[7], d[11]];
    colorizeRgba(d, skinStops("ST05"));
    expect([d[3], d[7], d[11]]).toEqual(before);
  });

  it("lässt transparente und Ink-Pixel (Y<=0.16) unverändert, färbt nur Mitteltöne", () => {
    const d = make();
    colorizeRgba(d, skinStops("ST05"));
    expect([d[0], d[1], d[2]]).toEqual([10, 10, 10]); // transparent unberührt
    expect([d[4], d[5], d[6]]).toEqual([20, 20, 20]); // Ink (Y≈0.078) unberührt
    expect([d[8], d[9], d[10]]).not.toEqual([160, 160, 160]); // Mittelton eingefärbt
  });

  it("ist deterministisch (ST06 zweimal identisch)", () => {
    const a = make();
    const b = make();
    colorizeRgba(a, skinStops("ST06"));
    colorizeRgba(b, skinStops("ST06"));
    expect(Array.from(a)).toEqual(Array.from(b));
  });

  it("verändert die Bounds/Positionen nicht (Alpha-Kanal bleibt bitgleich)", () => {
    const d = make();
    const alphaBefore = [d[3], d[7], d[11]];
    colorizeRgba(d, hairStops("HC03"));
    expect([d[3], d[7], d[11]]).toEqual(alphaBefore);
  });
});

// --- Paletten ----------------------------------------------------------------

describe("Palette-Defaults", () => {
  it("ST05/HC03/EC02 liefern die frozen Stops", () => {
    expect(skinStops("ST05")).toEqual(["#9C5A43", "#C98261", "#E9AA84"]);
    expect(hairStops("HC03")).toEqual(["#352016", "#68402B", "#A16A47"]);
    expect(irisStops("EC02")).toEqual(["#382219", "#714632", "#A46D4C", "#D7B18D"]);
  });
  it("mixHex ist deterministisch und liefert gültiges Hex", () => {
    expect(mixHex("#000000", "#ffffff", 0)).toBe("#000000");
    expect(mixHex("#000000", "#ffffff", 1)).toBe("#ffffff");
    expect(mixHex("#352016", "#68402b", 0.35)).toMatch(/^#[0-9a-f]{6}$/);
  });
});

// --- Brauen ------------------------------------------------------------------

describe("browGeometry", () => {
  it("Mittellinie ist anker-stabil: ET ändert nur die Dicke, nicht die Kurve", () => {
    const a = browGeometry(cfg({ eyebrow_thickness: "ET01" }));
    const b = browGeometry(cfg({ eyebrow_thickness: "ET03" }));
    expect(a.right).toEqual(b.right);
    expect(a.left).toEqual(b.left);
    expect(a.thickness).not.toEqual(b.thickness);
  });
  it("verankert an browCenterR/L (Default EB01)", () => {
    const g = browGeometry(cfg());
    expect(g.right.P0).toEqual([448 - 52, 360 + 8]);
    expect(g.left.P0).toEqual([576 + 52, 360 + 8]);
  });
});

// --- Nase --------------------------------------------------------------------

describe("noseGeometry", () => {
  it("Bridge und Tip bleiben über NZ fix", () => {
    const a = noseGeometry(cfg({ nose_size: "NZ01" }));
    const b = noseGeometry(cfg({ nose_size: "NZ03" }));
    expect(a.bridge).toEqual([512, 458]);
    expect(a.bridge).toEqual(b.bridge);
    expect(a.tip).toEqual(b.tip);
    expect(a.tipEllipse.cx).toBe(512);
    expect(b.tipEllipse.cx).toBe(512);
  });
  it("NZ skaliert nur lokale Geometrie (Tip-Radius)", () => {
    const a = noseGeometry(cfg({ nose_size: "NZ01" }));
    const b = noseGeometry(cfg({ nose_size: "NZ03" }));
    expect(b.tipEllipse.rx).toBeGreaterThan(a.tipEllipse.rx);
  });
});

// --- Mund --------------------------------------------------------------------

describe("mouthGeometry", () => {
  it("MW ändert die Breite, nicht die Lippenhöhe", () => {
    const a = mouthGeometry(cfg({ mouth_width: "MW01" }));
    const b = mouthGeometry(cfg({ mouth_width: "MW03" }));
    expect(a.halfWidth).not.toEqual(b.halfWidth);
    expect(a.totalLipHeight).toEqual(b.totalLipHeight);
  });
  it("LH ändert die Höhe, nicht die Breite", () => {
    const a = mouthGeometry(cfg({ lip_height: "LH01" }));
    const b = mouthGeometry(cfg({ lip_height: "LH03" }));
    expect(a.halfWidth).toEqual(b.halfWidth);
    expect(a.totalLipHeight).not.toEqual(b.totalLipHeight);
  });
  it("LR hält die Gesamt-Lippenhöhe konstant (nur Aufteilung ändert sich)", () => {
    const a = mouthGeometry(cfg({ lip_ratio: "LR01" }));
    const b = mouthGeometry(cfg({ lip_ratio: "LR03" }));
    expect(a.upperHeight + a.lowerHeight).toBeCloseTo(a.totalLipHeight, 6);
    expect(b.upperHeight + b.lowerHeight).toBeCloseTo(b.totalLipHeight, 6);
    expect(a.totalLipHeight).toEqual(b.totalLipHeight);
    expect(a.upperHeight).not.toEqual(b.upperHeight);
  });
  it("LP ändert nur die Projektions-Alphas, nicht Breite/Endpunkte/Höhe", () => {
    const a = mouthGeometry(cfg({ lip_projection: "LP01" }));
    const b = mouthGeometry(cfg({ lip_projection: "LP03" }));
    expect(a.halfWidth).toEqual(b.halfWidth);
    expect(a.totalLipHeight).toEqual(b.totalLipHeight);
    expect(a.upperLip).toEqual(b.upperLip);
    expect(a.alpha.under).not.toEqual(b.alpha.under);
    expect(b.alpha.under).toBeLessThanOrEqual(0.38); // gedeckelt
  });
});

// --- Z-Order -----------------------------------------------------------------

describe("V2_DRAW_ORDER", () => {
  it("entspricht exakt der kanonischen Reihenfolge (ohne FUTURE)", () => {
    expect(V2_DRAW_ORDER).toEqual([
      "bust.default",
      "hair.back",
      "head",
      "hair.shadow",
      "eyes.sclera",
      "eyes.iris",
      "eyes.ink",
      "eyebrows",
      "nose",
      "mouth",
      "hair.front",
    ]);
  });
});
