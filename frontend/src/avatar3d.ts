// Reine Logik des 3D-Avatars (components/Avatar3D.tsx): welche Teile, welche Farben,
// welche Morph-Gewichte — ohne three.js und DOM, darum per vitest testbar (Muster wie
// characterRigMotion.ts). Die Assets kommen aus frontend/public/models/ und werden von
// art/3d/export_glb.py aus der Blender-Arbeitsdatei erzeugt (manifest.json beschreibt sie).
//
// Woher die Wahl kommt:
// - Identität (Frisur, Haarfarbe, Bart, Hautton) = Charakter-Editor (character.py, frozen IDs)
// - Figur + Outfit = gespeicherte Ausstattung der Umkleide (/me/appearance, cosmetics.py)
// - Körperbau = vorerst NUR lokal pro Gerät (noch kein Feld im Konto) — siehe PREFS_STORAGE_KEY

import { hexOf } from "./character";
import type { CharacterConfig, CharacterRegistry, SlotValue } from "./types";

export type Figure = "M" | "F";

// Körperbau-Presets als (Muskeln, Gewicht) — dieselben Werte wie art/3d/avatar_body.py PRESETS.
export const BODY_PRESETS = {
  schlank: [0.4, 0.1],
  athletisch: [0.8, 0.3],
  durchschnitt: [0.5, 0.5],
  muskuloes: [1.0, 0.65],
  kraeftig: [0.2, 0.95],
} as const satisfies Record<string, readonly [number, number]>;
export type BodyPreset = keyof typeof BODY_PRESETS;

export const BODY_PRESET_LABEL: Record<BodyPreset, string> = {
  schlank: "Schlank",
  athletisch: "Athletisch",
  durchschnitt: "Durchschnitt",
  muskuloes: "Muskulös",
  kraeftig: "Kräftig",
};

/** Name des Morph-Ziels am Rasterpunkt — wie avatar_body.key_name (M050_W100 …). */
export function morphKey(muscle: number, weight: number): string {
  const pad = (v: number) => String(Math.round(v * 100)).padStart(3, "0");
  return `M${pad(muscle)}_W${pad(weight)}`;
}

function axis(v: number): [number, number][] {
  const c = Math.min(1, Math.max(0, v));
  if (c <= 0.5) {
    const t = c / 0.5;
    return [[0, 1 - t], [0.5, t]];
  }
  const t = (c - 0.5) / 0.5;
  return [[0.5, 1 - t], [1, t]];
}

/**
 * Morph-Gewichte für (Muskeln, Gewicht) im 3×3-Raster — bilinear zwischen den vier
 * Nachbarn. Der Mittelpunkt (0,5|0,5) ist die Grundform selbst und hat kein Ziel.
 * MUSS dieselbe Formel sein wie avatar_body.body_influences (sonst passt die Kleidung,
 * die dieselben Ziele trägt, nicht mehr auf den Körper).
 */
export function bodyInfluences(muscle: number, weight: number): Record<string, number> {
  const out: Record<string, number> = {};
  for (const [m, wm] of axis(muscle)) {
    for (const [w, ww] of axis(weight)) {
      if ((m === 0.5 && w === 0.5) || wm * ww <= 0) continue;
      const key = morphKey(m, w);
      out[key] = (out[key] ?? 0) + wm * ww;
    }
  }
  return out;
}

// ---------------------------------------------------------------- Manifest (export_glb.py)
export interface AvatarItemInfo {
  slot: string;
  /** Haut-Zonen, die das Teil verdeckt (Körper-Materialien SQ_Skin_<zone> werden ausgeblendet). */
  hides: string[];
}

export interface AvatarFigureInfo {
  base: string;
  items: Record<string, AvatarItemInfo>;
  /** Rad-Platzierung der Standpose, Blender-Koordinaten (Z oben) relativ zum Rig. */
  stand_bike: { bike_offset: [number, number, number]; bike_scale: number; bar: string; action: string };
}

export interface AvatarManifest {
  version: number;
  figures: Record<Figure, AvatarFigureInfo>;
  bike: { file: string; variants: { slots: Record<string, string[]>; default: Record<string, string> } };
}

/** Blender (X rechts, Y hinten→vorn, Z oben) → glTF/three.js (Y oben, Z zum Betrachter). */
export function blenderToThree([x, y, z]: readonly [number, number, number]): [number, number, number] {
  return [x, z, -y];
}

// ---------------------------------------------------------------- Rad-Varianten
/** "SQ_V_brake_disc_rotorF" → { slot: "brake", variant: "disc" }; sonst null. */
export function parseVariant(nodeName: string): { slot: string; variant: string } | null {
  const parts = nodeName.split("_");
  if (parts.length < 4 || parts[0] !== "SQ" || parts[1] !== "V") return null;
  return { slot: parts[2], variant: parts[3] };
}

/** Ist dieser Knoten bei der Wahl sichtbar? Nicht-Varianten (Rahmen …) immer. */
export function variantVisible(nodeName: string, choice: Record<string, string>): boolean {
  const v = parseVariant(nodeName);
  return v === null || choice[v.slot] === undefined || choice[v.slot] === v.variant;
}

// ---------------------------------------------------------------- Kleidungs-Designs
export interface DesignColors {
  main: string;
  second: string;
  trim: string;
  accent: string;
}

// Vorschau-Farben je Design — dieselben wie art/3d/avatar_clothes.py DESIGNS (Haupt/Zweit/
// Besatz/Akzent). Die Masken-Kanäle: R = Zweitfarbe, B = Besatz, G = Akzent (leuchtet).
// Die echten Farben kommen später aus den festen Paletten (Fahrplan Schritt 4).
export const DESIGN_COLORS: Record<string, DesignColors> = {
  top_jersey: { main: "#1f4fd6", second: "#f2f2f2", trim: "#111318", accent: "#34d9ff" },
  top_neon: { main: "#121419", second: "#2a3040", trim: "#0b0c0e", accent: "#34d9ff" },
  top_champion: { main: "#f4f4f6", second: "#d4a72c", trim: "#1a1c22", accent: "#f0c23b" },
  top_tshirt: { main: "#2b2f3a", second: "#2b2f3a", trim: "#1a1d24", accent: "#34d9ff" },
  top_shirt: { main: "#15171d", second: "#2f6bff", trim: "#0b0c0e", accent: "#34d9ff" },
  bottom_bibs: { main: "#0d0e11", second: "#1c1f27", trim: "#08090b", accent: "#34d9ff" },
  bottom_shorts: { main: "#3a4256", second: "#3a4256", trim: "#1a1d24", accent: "#34d9ff" },
  bottom_pants: { main: "#1d2433", second: "#1d2433", trim: "#101219", accent: "#34d9ff" },
  bottom_sport: { main: "#0d0e11", second: "#1c1f27", trim: "#08090b", accent: "#34d9ff" },
};

// Katalog-Teile ohne eigenes 3D-Modell → Schnitt, den sie tragen (Neon/Champion sind
// Trikot-Designs; ihre eigenen Muster-Masken folgen mit den Paletten).
const ITEM_MESH: Record<string, string> = { top_neon: "top_jersey", top_champion: "top_jersey" };

// ---------------------------------------------------------------- Look
export const OUTFIT_SLOTS = ["top", "bottom", "shoes", "helmet", "glasses"] as const;
export type OutfitSlot = (typeof OUTFIT_SLOTS)[number];

export interface AvatarLook {
  figure: Figure;
  body: BodyPreset;
  hairstyle: string;
  /** FHxx oder null (FH01 = glatt rasiert). */
  facialHair: string | null;
  hairColor: string;
  skinTone: string;
  /** Katalog-ID je Slot (cosmetics.py) oder null. */
  outfit: Record<OutfitSlot, string | null>;
  /** Farbe aus der Umkleide je Slot (#rrggbb) oder null = Farbe des Designs. */
  tints: Record<OutfitSlot, string | null>;
}

// Stand der Umkleide ohne gespeicherte Wahl (wie Umkleide.tsx DEFAULT_ITEM — außer Helm/
// Brille: die sind hier aus, damit man das Gesicht sieht).
export const DEFAULT_OUTFIT: Record<OutfitSlot, string | null> = {
  top: "top_jersey",
  bottom: "bottom_bibs",
  shoes: "shoes_cycling",
  helmet: null,
  glasses: null,
};

const FALLBACK_HAIR_HEX = "#5c4433"; // HC03 Medium Brown (Default)
const FALLBACK_SKIN_HEX = "#cf9364"; // ST05 Mittel (Default)

export function lookFrom(input: {
  config: CharacterConfig | null;
  registry: CharacterRegistry | null;
  slots: Record<string, SlotValue> | null;
  resolvedBase: string | null;
  body: BodyPreset;
}): AvatarLook {
  const { config, registry, slots } = input;
  const base = slots?.figure_base?.item_id ?? input.resolvedBase ?? "male";
  const outfit = { ...DEFAULT_OUTFIT };
  const tints: Record<OutfitSlot, string | null> = { top: null, bottom: null, shoes: null, helmet: null, glasses: null };
  for (const slot of OUTFIT_SLOTS) {
    const v = slots?.[slot];
    if (v !== undefined) outfit[slot] = v.item_id ?? null;
    if (v?.tint && /^#[0-9a-fA-F]{6}$/.test(v.tint)) tints[slot] = v.tint.toLowerCase();
  }
  const facial = config?.facial_hair ?? "FH01";
  return {
    figure: base === "female" ? "F" : "M",
    body: input.body,
    hairstyle: config?.hairstyle ?? "HS08",
    facialHair: facial === "FH01" ? null : facial,
    hairColor: (registry && config && hexOf(registry, "hair_color", config.hair_color)) || FALLBACK_HAIR_HEX,
    skinTone: (registry && config && hexOf(registry, "skin_tone", config.skin_tone)) || FALLBACK_SKIN_HEX,
    outfit,
    tints,
  };
}

/** Teil-Schlüssel (Dateinamen im Manifest), die die Figur trägt — nur vorhandene. */
export function wornItems(look: AvatarLook, items: Record<string, AvatarItemInfo>): string[] {
  const wanted = [look.hairstyle, look.facialHair, ...OUTFIT_SLOTS.map((s) => look.outfit[s])];
  const out: string[] = [];
  for (const id of wanted) {
    if (!id) continue;
    const key = ITEM_MESH[id] ?? id;
    if (items[key] && !out.includes(key)) out.push(key);
  }
  return out;
}

/** Slot, in dem ein getragenes Teil (Mesh-Schlüssel) steckt — oder null. */
function slotWearing(look: AvatarLook, meshKey: string): OutfitSlot | null {
  return OUTFIT_SLOTS.find((s) => {
    const id = look.outfit[s];
    return id !== null && (ITEM_MESH[id] ?? id) === meshKey;
  }) ?? null;
}

/**
 * Design-Farben eines getragenen Teils: Muster/Zweitfarbe/Akzent vom Design (Katalog-ID),
 * die HAUPTFARBE aus dem Farbwähler der Umkleide, falls dort eine gesetzt ist.
 */
export function designColorsFor(look: AvatarLook, meshKey: string): DesignColors | null {
  const slot = slotWearing(look, meshKey);
  const id = slot ? look.outfit[slot] : null;
  const base = (id && DESIGN_COLORS[id]) || DESIGN_COLORS[meshKey] || null;
  const tint = slot ? look.tints[slot] : null;
  return base && tint ? { ...base, main: tint } : base;
}

/** Hauptfarbe für Zubehör (Helm, Schuhe …) aus der Umkleide — oder null = Modellfarbe. */
export function gearTint(look: AvatarLook, meshKey: string): string | null {
  const slot = slotWearing(look, meshKey);
  return slot ? look.tints[slot] : null;
}

/** Von getragenen Teilen verdeckte Haut-Zonen. */
export function hiddenZones(items: Record<string, AvatarItemInfo>, worn: string[]): Set<string> {
  const out = new Set<string>();
  for (const key of worn) for (const zone of items[key]?.hides ?? []) out.add(zone);
  return out;
}

// ---------------------------------------------------------------- lokale 3D-Wahl (Körperbau)
export const PREFS_STORAGE_KEY = "sq.avatar3d.v1";

export function loadBodyPreset(storage: Pick<Storage, "getItem"> | null = safeStorage()): BodyPreset {
  try {
    const raw = storage?.getItem(PREFS_STORAGE_KEY);
    const body = raw ? (JSON.parse(raw) as { body?: string }).body : undefined;
    return body && body in BODY_PRESETS ? (body as BodyPreset) : "durchschnitt";
  } catch {
    return "durchschnitt";
  }
}

export function saveBodyPreset(body: BodyPreset, storage: Pick<Storage, "setItem"> | null = safeStorage()): void {
  try {
    storage?.setItem(PREFS_STORAGE_KEY, JSON.stringify({ body }));
  } catch {
    /* privates Fenster / gesperrter Speicher — dann eben nur für diese Sitzung */
  }
}

function safeStorage(): Storage | null {
  try {
    return typeof localStorage === "undefined" ? null : localStorage;
  } catch {
    return null;
  }
}
