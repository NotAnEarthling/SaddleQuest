import { describe, expect, it } from "vitest";
import {
  blenderToThree,
  BODY_PRESETS,
  bodyInfluences,
  DEFAULT_OUTFIT,
  designColorsFor,
  DESIGN_COLORS,
  hiddenZones,
  loadBodyPreset,
  lookFrom,
  morphKey,
  parseVariant,
  PREFS_STORAGE_KEY,
  saveBodyPreset,
  variantVisible,
  wornItems,
  type AvatarItemInfo,
} from "./avatar3d";
import type { CharacterRegistry } from "./types";

describe("bodyInfluences (muss avatar_body.body_influences entsprechen)", () => {
  it("Mittelpunkt = Grundform: kein Morph aktiv", () => {
    expect(bodyInfluences(0.5, 0.5)).toEqual({});
  });

  it("Rasterecke: genau ein Ziel mit voller Stärke", () => {
    expect(bodyInfluences(1, 1)).toEqual({ M100_W100: 1 });
    expect(bodyInfluences(0, 0)).toEqual({ M000_W000: 1 });
  });

  it("athletisch (0,8|0,3): bilinear zwischen den vier Nachbarn, Rest bleibt Grundform", () => {
    const infl = bodyInfluences(...BODY_PRESETS.athletisch);
    expect(Object.keys(infl).sort()).toEqual(["M050_W000", "M100_W000", "M100_W050"]);
    expect(infl.M050_W000).toBeCloseTo(0.16);
    expect(infl.M100_W000).toBeCloseTo(0.24);
    expect(infl.M100_W050).toBeCloseTo(0.36);
    // 0,24 entfällt auf den Mittelpunkt (0,5|0,5) = die Grundform selbst
    const sum = Object.values(infl).reduce((a, b) => a + b, 0);
    expect(sum).toBeCloseTo(0.76);
  });

  it("Werte außerhalb 0…1 werden geklemmt statt Unsinn zu liefern", () => {
    expect(bodyInfluences(1.4, -0.2)).toEqual({ M100_W000: 1 });
  });

  it("morphKey formatiert wie die Shape-Key-Namen aus Blender", () => {
    expect(morphKey(0.5, 1)).toBe("M050_W100");
    expect(morphKey(0, 0.5)).toBe("M000_W050");
  });
});

describe("Rad-Varianten", () => {
  it("parseVariant liest Slot und Variante, auch mit Teil-Suffix", () => {
    expect(parseVariant("SQ_V_brake_disc_rotorF")).toEqual({ slot: "brake", variant: "disc" });
    expect(parseVariant("SQ_V_wheel_deep_F")).toEqual({ slot: "wheel", variant: "deep" });
    expect(parseVariant("SQ_Frame")).toBeNull();
  });

  it("nur die gewählte Variante je Slot ist sichtbar, Rahmen immer", () => {
    const choice = { bar: "drop", brake: "disc", wheel: "deep", tire: "gravel" };
    expect(variantVisible("SQ_V_bar_drop", choice)).toBe(true);
    expect(variantVisible("SQ_V_bar_flat", choice)).toBe(false);
    expect(variantVisible("SQ_V_tire_slick_R", choice)).toBe(false);
    expect(variantVisible("SQ_Frame", choice)).toBe(true);
  });
});

describe("Koordinaten", () => {
  it("Blender Z-oben → three.js Y-oben (vorn = -Y wird +Z)", () => {
    expect(blenderToThree([1, -2, 3])).toEqual([1, 3, 2]);
  });
});

const ITEMS: Record<string, AvatarItemInfo> = {
  HS08: { slot: "hair", hides: [] },
  FH05: { slot: "beard", hides: [] },
  top_jersey: { slot: "top", hides: ["chest", "belly", "upperarm_hi"] },
  bottom_bibs: { slot: "bottom", hides: ["pelvis", "thigh_hi"] },
  shoes_cycling: { slot: "shoes", hides: ["foot"] },
  helmet_road: { slot: "helmet", hides: [] },
};

const REGISTRY: CharacterRegistry = [
  {
    category: "Character",
    params: [
      {
        key: "skin_tone", label: "Hautton", order: 2, default: "ST05", is_color: true,
        options: [{ id: "ST02", label: "Hell", order: 2, hex: "#f7d1b0" }],
      },
    ],
  },
  {
    category: "Hair",
    params: [
      {
        key: "hair_color", label: "Haarfarbe", order: 2, default: "HC03", is_color: true,
        options: [{ id: "HC07", label: "Auburn", order: 7, hex: "#8a3b24" }],
      },
    ],
  },
];

describe("lookFrom", () => {
  it("Identität aus dem Charakter-Editor, Figur + Outfit aus der Umkleide", () => {
    const look = lookFrom({
      config: { hairstyle: "HS12", facial_hair: "FH05", hair_color: "HC07", skin_tone: "ST02" },
      registry: REGISTRY,
      slots: { figure_base: { item_id: "female" }, helmet: { item_id: "helmet_road" }, top: { item_id: "top_shirt" } },
      resolvedBase: "male",
      body: "kraeftig",
    });
    expect(look.figure).toBe("F");
    expect(look.body).toBe("kraeftig");
    expect(look.hairstyle).toBe("HS12");
    expect(look.facialHair).toBe("FH05");
    expect(look.hairColor).toBe("#8a3b24");
    expect(look.skinTone).toBe("#f7d1b0");
    expect(look.outfit.helmet).toBe("helmet_road");
    expect(look.outfit.top).toBe("top_shirt");
    expect(look.outfit.bottom).toBe(DEFAULT_OUTFIT.bottom);
  });

  it("FH01 (glatt rasiert) heißt: kein Bart; ohne Daten greifen die Defaults", () => {
    const look = lookFrom({ config: { facial_hair: "FH01" }, registry: null, slots: null, resolvedBase: null, body: "durchschnitt" });
    expect(look.facialHair).toBeNull();
    expect(look.figure).toBe("M");
    expect(look.hairstyle).toBe("HS08");
    expect(look.hairColor).toMatch(/^#[0-9a-f]{6}$/);
  });

  it("explizit ausgezogener Helm (item_id null) bleibt aus", () => {
    const look = lookFrom({ config: null, registry: null, slots: { helmet: { item_id: null } }, resolvedBase: "male", body: "schlank" });
    expect(look.outfit.helmet).toBeNull();
  });
});

describe("wornItems / hiddenZones / designColorsFor", () => {
  const look = lookFrom({
    config: { hairstyle: "HS08", facial_hair: "FH05" },
    registry: null,
    slots: { top: { item_id: "top_neon" }, helmet: { item_id: "helmet_road" }, glasses: { item_id: "glasses_mirror" } },
    resolvedBase: "male",
    body: "durchschnitt",
  });

  it("nur Teile, die es als Modell gibt; Neon nutzt den Trikot-Schnitt", () => {
    expect(wornItems(look, ITEMS)).toEqual(["HS08", "FH05", "top_jersey", "bottom_bibs", "shoes_cycling", "helmet_road"]);
  });

  it("verdeckte Haut-Zonen werden aus allen getragenen Teilen gesammelt", () => {
    const zones = hiddenZones(ITEMS, wornItems(look, ITEMS));
    expect([...zones].sort()).toEqual(["belly", "chest", "foot", "pelvis", "thigh_hi", "upperarm_hi"]);
  });

  it("Farben folgen dem getragenen Katalog-Teil, nicht dem Schnitt", () => {
    expect(designColorsFor(look, "top_jersey")).toEqual(DESIGN_COLORS.top_neon);
    expect(designColorsFor(look, "bottom_bibs")).toEqual(DESIGN_COLORS.bottom_bibs);
  });
});

describe("Körperbau lokal speichern", () => {
  function memory() {
    const data = new Map<string, string>();
    return {
      getItem: (k: string) => data.get(k) ?? null,
      setItem: (k: string, v: string) => void data.set(k, v),
      data,
    };
  }

  it("Rundreise speichern → laden", () => {
    const s = memory();
    saveBodyPreset("muskuloes", s);
    expect(loadBodyPreset(s)).toBe("muskuloes");
  });

  it("kaputter oder fremder Inhalt → Durchschnitt statt Absturz", () => {
    const s = memory();
    s.data.set(PREFS_STORAGE_KEY, "{kaputt");
    expect(loadBodyPreset(s)).toBe("durchschnitt");
    s.data.set(PREFS_STORAGE_KEY, JSON.stringify({ body: "riesig" }));
    expect(loadBodyPreset(s)).toBe("durchschnitt");
    expect(loadBodyPreset(null)).toBe("durchschnitt");
  });

  it("gesperrter Speicher wirft nicht", () => {
    const throwing = {
      getItem: () => {
        throw new Error("blocked");
      },
      setItem: () => {
        throw new Error("blocked");
      },
    };
    expect(loadBodyPreset(throwing)).toBe("durchschnitt");
    expect(() => saveBodyPreset("schlank", throwing)).not.toThrow();
  });
});
