import * as THREE from "three";
import { describe, expect, it } from "vitest";
import {
  approachAngle,
  blenderToThree,
  BODY_PRESETS,
  bodyInfluences,
  cadenceRpm,
  clipTimeScale,
  CLOTHING_PALETTE,
  EDITOR_STEPS,
  mapYawRad,
  nextMotion,
  savableSlots,
  tryOnSlots,
  type Motion,
  DEFAULT_OUTFIT,
  designColorsFor,
  DESIGN_COLORS,
  EDITOR_TABS,
  gearTint,
  hiddenZones,
  LENS_LOOK,
  OUTFIT_SLOTS,
  sameHex,
  thumbs,
  loadBodyPreset,
  bikeFile,
  bikeRender,
  lookFrom,
  morphKey,
  parseVariant,
  PREFS_STORAGE_KEY,
  saveBodyPreset,
  variantVisible,
  wornItems,
  uncoveredTriangles,
  COVERING_SLOTS,
  type AvatarItemInfo,
} from "./avatar3d";
import type { CharacterRegistry, CosmeticItem } from "./types";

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

describe("Editor: Assistent + Anprobieren", () => {
  it("der Assistent deckt jede Kategorie genau einmal ab, in 4 Schritten", () => {
    expect(EDITOR_STEPS.map((s) => s.key)).toEqual(["figur", "kopf", "outfit", "zubehoer"]);
    const covered = EDITOR_STEPS.flatMap((s) => s.tabs);
    expect([...covered].sort()).toEqual(EDITOR_TABS.map((t) => t.key).sort());
  });

  const saved = { top: { item_id: "top_jersey", tint: "#1f4fd6" }, shoes: { item_id: "shoes_cycling", tint: null } };
  const ownedSet = new Set(["top_jersey", "top_tshirt", "shoes_cycling"]);
  const owned = (id: string) => ownedSet.has(id);

  it("Freigeschaltetes wird gespeichert, Anprobiertes fällt auf den gespeicherten Stand zurück", () => {
    const slots = {
      top: { item_id: "top_tshirt", tint: "#d43a3a" }, // eigenes Teil: speichern
      shoes: { item_id: "shoes_boa", tint: "#111318" }, // Gold-Teil, nur anprobiert
      helmet: { item_id: null, tint: null }, // „ohne“ ist immer speicherbar
    };
    expect(savableSlots(slots, saved, owned)).toEqual({
      top: { item_id: "top_tshirt", tint: "#d43a3a" },
      shoes: { item_id: "shoes_cycling", tint: null },
      helmet: { item_id: null, tint: null },
    });
    expect(tryOnSlots(slots, owned)).toEqual(["shoes"]);
  });

  it("Anprobe in einem noch nie gespeicherten Slot speichert „ohne“", () => {
    const slots = { glasses: { item_id: "glasses_mirror", tint: null } };
    expect(savableSlots(slots, {}, owned)).toEqual({ glasses: { item_id: null, tint: null } });
  });
});

describe("Bewegung auf der Karte", () => {
  it("Hysterese: Schwellen zum Einsteigen höher als zum Aussteigen", () => {
    expect(nextMotion("idle", 0.5)).toBe("idle");
    expect(nextMotion("idle", 0.8)).toBe("push");
    expect(nextMotion("idle", 3)).toBe("ride");
    expect(nextMotion("push", 0.5)).toBe("push"); // bleibt, obwohl unter pushOn
    expect(nextMotion("push", 2.0)).toBe("push");
    expect(nextMotion("ride", 2.0)).toBe("ride"); // bleibt, obwohl unter rideOn
    expect(nextMotion("ride", 1.0)).toBe("push");
    expect(nextMotion("ride", 0.2)).toBe("idle");
  });

  it("kaputtes Tempo zählt als Stillstand", () => {
    for (const prev of ["idle", "push", "ride"] as Motion[]) {
      expect(nextMotion(prev, Number.NaN)).toBe("idle");
      expect(nextMotion(prev, -3)).toBe("idle");
    }
  });

  it("Trittfrequenz steigt mit dem Tempo und bleibt in 50…100 U/min", () => {
    expect(cadenceRpm(0)).toBe(50);
    expect(cadenceRpm(20 / 3.6)).toBeCloseTo(77, 0);
    expect(cadenceRpm(30 / 3.6)).toBeCloseTo(93, 0);
    expect(cadenceRpm(60 / 3.6)).toBe(100);
  });

  it("Clip-Tempo: Treten nach Trittfrequenz, Gehen nach Tempo (gedeckelt)", () => {
    const ride = { clip: "SQ_Ride_M", frames: 32, fps: 24, rpm: 60 };
    const push = { clip: "SQ_Push_M", frames: 28, fps: 24, speed: 1.0 };
    expect(clipTimeScale("ride", ride, 20 / 3.6)).toBeCloseTo(77 / 60, 1);
    expect(clipTimeScale("push", push, 1.2)).toBeCloseTo(1.2);
    expect(clipTimeScale("push", push, 5)).toBe(1.6);
    expect(clipTimeScale("push", push, 0.1)).toBe(0.5);
    expect(clipTimeScale("idle", undefined, 3)).toBe(1);
  });

  // Gegen die echte Modellmatrix aus AvatarMapLayer.ts gerechnet (Mercator: x Ost, y Süd).
  function mercatorDir(theta: number, modelDir: THREE.Vector3): [number, number] {
    const m = new THREE.Matrix4()
      .makeScale(1, -1, 1)
      .multiply(new THREE.Matrix4().makeRotationAxis(new THREE.Vector3(1, 0, 0), Math.PI / 2))
      .multiply(new THREE.Matrix4().makeRotationAxis(new THREE.Vector3(0, 1, 0), theta));
    const d = modelDir.clone().transformDirection(m);
    return [d.x, -d.y]; // [Ost, Nord]
  }
  const BIKE_FWD = new THREE.Vector3(1, 0, 0); // Blender +X → three +X
  const RIDER_FACE_STAND = new THREE.Vector3(0, 0, 1); // Blender −Y → three +Z

  it("in Bewegung zeigt das Rad in Fahrtrichtung", () => {
    for (const heading of [0, 45, 90, 180, 270]) {
      const [e, n] = mercatorDir(mapYawRad("ride", heading, 123), BIKE_FWD);
      const h = (heading * Math.PI) / 180;
      expect(e).toBeCloseTo(Math.sin(h));
      expect(n).toBeCloseTo(Math.cos(h));
    }
  });

  it("im Stand schaut die Figur zur Kamera, egal wie die Karte gedreht ist", () => {
    for (const bearing of [0, 30, 90, 200]) {
      const [e, n] = mercatorDir(mapYawRad("idle", 77, bearing), RIDER_FACE_STAND);
      const b = (bearing * Math.PI) / 180;
      expect(e).toBeCloseTo(-Math.sin(b)); // entgegen der Blickrichtung der Kamera
      expect(n).toBeCloseTo(-Math.cos(b));
    }
  });

  it("ohne bekannte Fahrtrichtung bleibt auch in Bewegung die Kamera-Ausrichtung", () => {
    expect(mapYawRad("ride", null, 40)).toBeCloseTo(mapYawRad("idle", null, 40));
  });

  it("approachAngle nimmt den kürzeren Weg über ±180°", () => {
    const a = approachAngle((170 * Math.PI) / 180, (-170 * Math.PI) / 180, 0.5);
    expect((a * 180) / Math.PI).toBeCloseTo(180);
    expect(approachAngle(0, 1, 1)).toBeCloseTo(1);
    expect(approachAngle(0, 1, 0)).toBe(0);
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
      {
        key: "facial_hair_color", label: "Bartfarbe", order: 4, default: "FC00", is_color: true,
        options: [
          { id: "FC00", label: "Wie Haarfarbe", order: 1, hex: null },
          { id: "FC09", label: "Grey", order: 10, hex: "#9a9a9a" },
        ],
      },
    ],
  },
  {
    category: "Eyes",
    params: [
      {
        key: "eyebrow_color", label: "Augenbrauen-Farbe", order: 5, default: "BR00", is_color: true,
        options: [
          { id: "BR00", label: "Wie Haarfarbe", order: 1, hex: null },
          { id: "BR01", label: "Soft Black", order: 2, hex: "#1a1a1a" },
        ],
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

  it("Bart- und Brauenfarbe folgen den Haaren, bis man sie selbst wählt", () => {
    const base = { registry: REGISTRY, slots: null, resolvedBase: "male", body: "durchschnitt" as const };
    const follow = lookFrom({ ...base, config: { hair_color: "HC07", facial_hair_color: "FC00", eyebrow_color: "BR00" } });
    expect(follow.beardColor).toBe("#8a3b24");
    expect(follow.browColor).toBe("#8a3b24");
    const own = lookFrom({ ...base, config: { hair_color: "HC07", facial_hair_color: "FC09", eyebrow_color: "BR01" } });
    expect(own.hairColor).toBe("#8a3b24");
    expect(own.beardColor).toBe("#9a9a9a");
    expect(own.browColor).toBe("#1a1a1a");
    // alter Stand ohne die beiden Felder → wie Haare
    expect(lookFrom({ ...base, config: { hair_color: "HC07" } }).beardColor).toBe("#8a3b24");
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

describe("Kleidungsfarben (feste Palette → 3D)", () => {
  const look = lookFrom({
    config: null,
    registry: null,
    slots: {
      top: { item_id: "top_jersey", tint: "#7A3CFF" },
      bottom: { item_id: "bottom_bibs", tint: null },
      helmet: { item_id: "helmet_road", tint: "#d43a3a" },
      shoes: { item_id: "shoes_cycling", tint: "kein-hex" },
    },
    resolvedBase: "male",
    body: "durchschnitt",
  });

  it("Tints werden normalisiert, Unsinn wird ignoriert", () => {
    expect(look.tints.top).toBe("#7a3cff");
    expect(look.tints.bottom).toBeNull();
    expect(look.tints.shoes).toBeNull();
  });

  it("die Palettenfarbe ersetzt nur die HAUPTfarbe des Designs", () => {
    expect(designColorsFor(look, "top_jersey")).toEqual({ ...DESIGN_COLORS.top_jersey, main: "#7a3cff" });
    expect(designColorsFor(look, "bottom_bibs")).toEqual(DESIGN_COLORS.bottom_bibs);
  });

  it("Zubehör (Helm, Schuhe, Brille) bekommt die Farbe als Hauptfarbe", () => {
    expect(gearTint(look, "helmet_road")).toBe("#d43a3a");
    expect(gearTint(look, "shoes_cycling")).toBeNull();
    expect(gearTint(look, "glasses_sport")).toBeNull(); // nicht getragen
  });
});

describe("Glastönung (Slot lens)", () => {
  it("lookFrom übernimmt die gewählte Tönung, ohne Wahl bleibt das Originalglas", () => {
    const base = { config: null, registry: null, resolvedBase: "male", body: "durchschnitt" as const };
    expect(lookFrom({ ...base, slots: { lens: { item_id: "lens_mirror_blue" } } }).lens).toBe("lens_mirror_blue");
    expect(lookFrom({ ...base, slots: { lens: { item_id: null } } }).lens).toBeNull();
    expect(lookFrom({ ...base, slots: null }).lens).toBeNull();
  });

  it("jede Tönung aus cosmetics.py hat ein 3D-Aussehen und ein Kachel-Farbfeld", () => {
    const catalog = ["lens_smoke", "lens_bronze", "lens_clear", "lens_mirror_blue", "lens_mirror_red",
                     "lens_neon_violet", "lens_neon_cyan", "lens_mirror_gold"];
    for (const id of catalog) {
      expect(LENS_LOOK[id], id).toBeDefined();
      expect(LENS_LOOK[id].swatch.length).toBeGreaterThan(0);
    }
    expect(LENS_LOOK.lens_clear.opacity).toBeLessThan(1); // klares Glas ist durchsichtig
  });
});

describe("Editor-Modell", () => {
  it("jede Ausrüstungs-Kategorie hat genau einen Reiter, Schlüssel eindeutig", () => {
    const keys = EDITOR_TABS.map((t) => t.key);
    expect(new Set(keys).size).toBe(keys.length);
    for (const slot of OUTFIT_SLOTS) expect(keys).toContain(slot);
  });

  it("Palette: gültige, eindeutige Hex-Farben", () => {
    const hexes = CLOTHING_PALETTE.map((c) => c.hex);
    expect(new Set(hexes).size).toBe(hexes.length);
    for (const h of hexes) expect(h).toMatch(/^#[0-9a-f]{6}$/);
  });

  it("sameHex vergleicht ohne Rücksicht auf Groß-/Kleinschreibung, null nie gleich", () => {
    expect(sameHex("#ABCDEF", "#abcdef")).toBe(true);
    expect(sameHex(null, "#abcdef")).toBe(false);
  });

  it("Vorschaubild-Pfade passen zu art/3d/thumbs.py", () => {
    expect(thumbs.hair("HS08", "F")).toMatch(/models\/thumbs\/hair\/HS08_F\.webp$/);
    expect(thumbs.beard("FH05")).toMatch(/models\/thumbs\/beard\/FH05\.webp$/);
    expect(thumbs.item("top_neon")).toMatch(/models\/thumbs\/item\/top_neon\.webp$/);
    expect(thumbs.body("kraeftig", "M")).toMatch(/models\/thumbs\/body\/kraeftig_M\.webp$/);
  });
});

describe("verdeckte Haut ausdünnen (Schulter-Clipping, 02.12.2026)", () => {
  it("entfernt nur Dreiecke, deren drei Ecken alle verdeckt sind", () => {
    // 0-1-2 ganz verdeckt, 1-2-3 halb (am Saum) → bleibt, sonst Loch in den Körper
    const index = [0, 1, 2, 1, 2, 3, 3, 4, 5];
    const covered = [true, true, true, false, false, false];
    expect(uncoveredTriangles(index, covered)).toEqual([1, 2, 3, 3, 4, 5]);
  });

  it("lässt alles stehen, wenn nichts verdeckt ist", () => {
    expect(uncoveredTriangles([0, 1, 2], [false, false, false])).toEqual([0, 1, 2]);
  });

  it("nur eng anliegende Teile verdecken Haut — nie Helm, Brille, Haare", () => {
    expect([...COVERING_SLOTS].sort()).toEqual(["bottom", "shoes", "top"]);
  });
});

describe("bikeRender (Rad-Umbau)", () => {
  const item = (id: string, slot: string, extra: Partial<CosmeticItem>): CosmeticItem => ({
    id, slot, name: id, rarity: "common", source: "free", price: 0, unlock_level: 0, owned: true, locked_reason: null, ...extra,
  });
  const items = [
    item("bike_paint_red", "bike_paint", { hex: "#B3262D" }),
    item("bike_accent_cyan", "bike_accent", { hex: "#1aa9d6" }),
    item("bike_decal_accent", "bike_decal", { hex: null }),
    item("bike_tire_slick", "bike_tire", { variant: "slick" }),
  ];

  it("liefert Materialfarben und Varianten", () => {
    const r = bikeRender({ bike_paint: "bike_paint_red", bike_tire: "bike_tire_slick" }, items);
    expect(r).toEqual({ colors: { SQ_Paint: "#b3262d" }, finishes: {}, variants: { tire: "slick" }, edition: "standard" });
  });

  it("Felgen-Grafik „wie Akzent“ nimmt die Akzentfarbe", () => {
    const r = bikeRender({ bike_accent: "bike_accent_cyan", bike_decal: "bike_decal_accent" }, items);
    expect(r?.colors.SQ_Decal).toBe("#1aa9d6");
  });

  it("ignoriert Unbekanntes und Teile aus falschem Fach", () => {
    const r = bikeRender({ bike_paint: "bike_tire_slick", bike_tape: "gibts_nicht" }, items);
    expect(r).toEqual({ colors: {}, finishes: {}, variants: {}, edition: "standard" });
  });

  it("Oberfläche und Neon-Edition", () => {
    const more = [
      ...items,
      item("bike_paint_lime", "bike_paint", { hex: "#a6ff00", finish: "neon" }),
      item("bike_edition_neon", "bike_edition", { variant: "neon" }),
    ];
    expect(bikeRender({ bike_paint: "bike_paint_lime" }, more)?.finishes).toEqual({ SQ_Paint: "neon" });
    // Die Neon-Edition legt Lack und Felgen selbst fest; Akzent/Reifen bleiben wählbar
    const neon = bikeRender({ bike_edition: "bike_edition_neon", bike_paint: "bike_paint_lime", bike_accent: "bike_accent_cyan", bike_decal: "bike_decal_accent" }, more);
    expect(neon?.edition).toBe("neon");
    expect(neon?.colors).toEqual({ SQ_Accent: "#1aa9d6" });
    expect(bikeFile("bike/gravel.glb", "neon")).toBe("bike/gravel_neon.glb");
    expect(bikeFile("bike/gravel.glb", "standard")).toBe("bike/gravel.glb");
  });

  it("ohne Look oder Katalog: Standard-Ausstattung (null)", () => {
    expect(bikeRender(null, items)).toBeNull();
    expect(bikeRender({ bike_paint: "bike_paint_red" }, [])).toBeNull();
  });
});
