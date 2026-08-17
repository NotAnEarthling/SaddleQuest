import { describe, expect, it } from "vitest";
import { DEFAULT_REFERENCE_CONFIG } from "./characterAssets";
import {
  compositorLayerKeys,
  decidePreviewMode,
  isLayerSetComplete,
} from "./characterPreviewMode";
import { buildCharacterRenderPlan } from "./characterRenderer";

const plan = buildCharacterRenderPlan(DEFAULT_REFERENCE_CONFIG);

// Die kanonische back→front-Reihenfolge für die Default-Config (aus der v2-Architektur).
const EXPECTED_ORDER = [
  "bust.default",
  "hair.HS08.back",
  "head.BF01.CS01",
  "hair.HS08.shadow",
  "eyes.ES01.sclera",
  "eyes.ES01.iris",
  "eyes.ES01.ink",
  "hair.HS08.front",
];

describe("decidePreviewMode", () => {
  it("gibt Full-Body Vorrang bei Default + vorhandener Referenz (auch wenn v2 ready)", () => {
    expect(
      decidePreviewMode({ isDefault: true, fullBodyAvailable: true, v2Ready: true }),
    ).toBe("full-body-reference");
    expect(
      decidePreviewMode({ isDefault: true, fullBodyAvailable: true, v2Ready: false }),
    ).toBe("full-body-reference");
  });

  it("nutzt v2, wenn Default aber Full-Body fehlt und v2 vollständig ready ist", () => {
    expect(
      decidePreviewMode({ isDefault: true, fullBodyAvailable: false, v2Ready: true }),
    ).toBe("v2-modular-live");
  });

  it("nutzt v2 bei Nicht-Default nur mit vollständigen Layern (Full-Body zählt nicht)", () => {
    expect(
      decidePreviewMode({ isDefault: false, fullBodyAvailable: true, v2Ready: true }),
    ).toBe("v2-modular-live");
  });

  it("fällt auf prozedural zurück, wenn erforderliche v2-Layer fehlen", () => {
    expect(
      decidePreviewMode({ isDefault: false, fullBodyAvailable: false, v2Ready: false }),
    ).toBe("live-fallback");
    expect(
      decidePreviewMode({ isDefault: true, fullBodyAvailable: false, v2Ready: false }),
    ).toBe("live-fallback");
    // kein v2 bei fehlendem Layer
    expect(
      decidePreviewMode({ isDefault: false, fullBodyAvailable: true, v2Ready: false }),
    ).toBe("live-fallback");
  });
});

describe("compositorLayerKeys", () => {
  it("liefert die deterministische kanonische Reihenfolge", () => {
    expect(compositorLayerKeys(plan)).toEqual(EXPECTED_ORDER);
  });

  it("ist deterministisch (zwei Aufrufe gleich)", () => {
    expect(compositorLayerKeys(plan)).toEqual(compositorLayerKeys(plan));
  });
});

describe("isLayerSetComplete", () => {
  it("true nur bei vollständigem Layer-Set", () => {
    expect(isLayerSetComplete(plan, EXPECTED_ORDER)).toBe(true);
  });

  it("false bei fehlendem Layer", () => {
    const missingOne = EXPECTED_ORDER.slice(0, -1); // hair.HS08.front fehlt
    expect(isLayerSetComplete(plan, missingOne)).toBe(false);
  });

  it("false bei leerem Ready-Set (kein Fake-PASS)", () => {
    expect(isLayerSetComplete(plan, [])).toBe(false);
  });
});
