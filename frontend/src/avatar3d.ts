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
import type { CharacterConfig, CharacterRegistry, CosmeticItem, SlotValue } from "./types";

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
  /** Animations-Clips in base.glb (art/3d/avatar_anim.py); fehlt in älteren Exporten. */
  clips?: Partial<Record<Motion, ClipInfo>>;
  /** Zusatz-Posen in base.glb — editor: locker stehen OHNE Rad (Charakter-Editor). */
  poses?: { editor?: string };
}

// ---------------------------------------------------------------- Bewegung (Karte)
/** Zustand der Figur auf der Karte — wählt den Clip aus base.glb. */
export type Motion = "idle" | "push" | "ride";

export interface ClipInfo {
  clip: string;
  frames: number;
  fps: number;
  /** ride: Trittfrequenz, mit der der Clip gebacken ist (eine Kurbelumdrehung je Schleife). */
  rpm?: number;
  /** push: Gehtempo (m/s), zu dem die Schrittlänge des Clips passt. */
  speed?: number;
}

// Schwellen in m/s mit Hysterese, damit die Figur an der Grenze nicht hin- und herspringt:
// Schieben ab ~2,5 km/h, Fahren ab ~8 km/h; zurück erst deutlich darunter.
export const MOTION_THRESHOLDS = { pushOn: 0.7, pushOff: 0.4, rideOn: 2.2, rideOff: 1.7 } as const;

/** Nächster Bewegungszustand aus dem GPS-Tempo (m/s). */
export function nextMotion(prev: Motion, speed: number): Motion {
  const t = MOTION_THRESHOLDS;
  const v = Number.isFinite(speed) && speed > 0 ? speed : 0;
  if (prev === "ride") return v >= t.rideOff ? "ride" : v >= t.pushOff ? "push" : "idle";
  if (prev === "push") return v >= t.rideOn ? "ride" : v >= t.pushOff ? "push" : "idle";
  return v >= t.rideOn ? "ride" : v >= t.pushOn ? "push" : "idle";
}

/** Trittfrequenz (U/min) zum Tempo: langsam/bergauf leichte Gänge, schnell ~95. */
export function cadenceRpm(speed: number): number {
  const kmh = Math.max(0, speed) * 3.6;
  return Math.min(100, Math.max(50, 45 + 1.6 * kmh));
}

/** Abspieltempo eines Clips (1 = wie gebacken) — Treten nach Trittfrequenz, Gehen nach Tempo. */
export function clipTimeScale(motion: Motion, clip: ClipInfo | undefined, speed: number): number {
  if (!clip) return 1;
  if (motion === "ride") return cadenceRpm(speed) / (clip.rpm ?? 60);
  if (motion === "push") return Math.min(1.6, Math.max(0.5, Math.max(0, speed) / (clip.speed ?? 1)));
  return 1;
}

/**
 * Drehung des Modells (rad, um seine Hochachse) auf der Karte (AvatarMapLayer.ts).
 * In Bewegung zeigt das Rad in Fahrtrichtung: Blender-+X = Fahrtrichtung (avatar_anim.py),
 * Kurs 0° = Nord → 90°. Im Stand schaut die Figur zur Kamera (Blickrichtung = Karten-Bearing).
 * Herleitung: Modellmatrix = T·S(m,−m,h)·Rx(90°)·Ry(θ) → Rad-Vorn = Ost·cosθ + Nord·sinθ,
 * Figur-Vorn = Ost·sinθ + Süd·cosθ.
 */
export function mapYawRad(motion: Motion, headingDeg: number | null, bearingDeg: number): number {
  const deg = motion !== "idle" && headingDeg != null ? 90 - headingDeg : -bearingDeg;
  return (deg * Math.PI) / 180;
}

/** Winkel `cur` um den Anteil k (0…1) auf dem kürzeren Weg Richtung `target` bewegen. */
export function approachAngle(cur: number, target: number, k: number): number {
  const tau = 2 * Math.PI;
  const d = ((((target - cur + Math.PI) % tau) + tau) % tau) - Math.PI;
  return cur + d * Math.min(1, Math.max(0, k));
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
  /** Bart- und Brauenfarbe — eigene Regler seit 06.10.2026, Default „wie Haarfarbe“. */
  beardColor: string;
  browColor: string;
  skinTone: string;
  /** Katalog-ID je Slot (cosmetics.py) oder null. */
  outfit: Record<OutfitSlot, string | null>;
  /** Gewählte Palettenfarbe je Slot (#rrggbb) oder null = Originalfarbe des Designs. */
  tints: Record<OutfitSlot, string | null>;
  /** Glastönung (Katalog-ID aus Slot „lens“) oder null = Originalglas des Brillenmodells. */
  lens: string | null;
  /** Rad-Umbau des Standard-Rads (bikeRender) oder null = Standard-Ausstattung des Modells. */
  bike: BikeRender | null;
}

// ---------------------------------------------------------------- Rad-Umbau
/** Was der Lader am Rad ändert: Materialfarben (Name im GLB → #rrggbb), Oberflächen,
 *  sichtbare Varianten und die Ausgabe (Standard- oder Neon-Modell). */
export interface BikeRender {
  colors: Record<string, string>;
  /** Material → "chrome" | "pearl" | "neon" (BIKE_FINISH). */
  finishes: Record<string, string>;
  variants: Record<string, string>;
  edition: "standard" | "neon";
}

/** Oberfläche → Material-Werte (three.js MeshStandard/Physical). Metall ≥ 0,5 bekommt in
 *  lib/gfx3d volle Umgebungsspiegelung — Chrom soll genau das. */
export const BIKE_FINISH: Record<string, { metalness?: number; roughness?: number; clearcoat?: number; emissive?: number }> = {
  chrome: { metalness: 1, roughness: 0.12, clearcoat: 1 },
  pearl: { metalness: 0.35, roughness: 0.22, clearcoat: 1 },
  neon: { emissive: 0.6 },
};

/** Datei der Ausgabe: bike/gravel.glb → bike/gravel_neon.glb. */
export function bikeFile(base: string, edition: BikeRender["edition"] | undefined): string {
  return edition === "neon" ? base.replace(/\.glb$/, "_neon.glb") : base;
}

/** Umbau-Fach (cosmetics.BIKE_SLOTS) → Material im Rad-Modell (art/3d/bike_gravel.py materials()). */
const BIKE_MATERIAL: Record<string, string> = {
  bike_paint: "SQ_Paint",
  bike_accent: "SQ_Accent",
  bike_tape: "SQ_Tape",
  bike_saddle: "SQ_Saddle",
  bike_decal: "SQ_Decal",
  bike_tirewall: "SQ_Tanwall",
  bike_hood: "SQ_Hood",
};
/** Fächer, die die Neon-Edition selbst festlegt (dunkler Lack, Leucht-Felgen, schwarze Flanke). */
const NEON_FIXED = new Set(["bike_paint", "bike_decal", "bike_tirewall"]);
/** Umbau-Fach → Varianten-Slot im Modell (SQ_V_<slot>_<variante>). */
const BIKE_VARIANT_SLOT: Record<string, string> = { bike_wheel: "wheel", bike_tire: "tire", bike_brake: "brake" };

/** Rad-Look {fach: item_id} + Katalog → BikeRender. Unbekanntes bleibt Modell-Standard. */
export function bikeRender(look: Record<string, string> | null | undefined, items: readonly CosmeticItem[]): BikeRender | null {
  if (!look || items.length === 0) return null;
  const byId = new Map(items.map((i) => [i.id, i]));
  const ok = (slot: string) => {
    const item = byId.get(look[slot]);
    return item && item.slot === slot ? item : undefined;
  };
  const edition = ok("bike_edition")?.variant === "neon" ? "neon" : "standard";
  const colors: Record<string, string> = {};
  const finishes: Record<string, string> = {};
  const variants: Record<string, string> = {};
  for (const slot of Object.keys(look)) {
    const item = ok(slot);
    if (!item || (edition === "neon" && NEON_FIXED.has(slot))) continue;
    const mat = BIKE_MATERIAL[slot];
    if (mat && item.hex) colors[mat] = item.hex.toLowerCase();
    if (mat && item.finish) finishes[mat] = item.finish;
    const vslot = BIKE_VARIANT_SLOT[slot];
    if (vslot && item.variant) variants[vslot] = item.variant;
  }
  // Felgen-Grafik „wie Akzent“ trägt keine eigene Farbe → nimmt die (gewählte) Akzentfarbe
  const decal = edition === "standard" ? ok("bike_decal") : undefined;
  if (decal && decal.hex == null) {
    const accent = colors.SQ_Accent ?? ok("bike_accent")?.hex?.toLowerCase();
    if (accent) colors.SQ_Decal = accent;
  }
  return { colors, finishes, variants, edition };
}

/** Wie eine Glastönung in 3D aussieht + Farbfeld für die Editor-Kachel (cosmetics.py lens_*). */
export interface LensLook {
  color: string;
  metalness: number;
  roughness: number;
  emissive: string;
  emissiveIntensity: number;
  /** < 1: durchsichtiges Glas */
  opacity?: number;
  swatch: string;
}

const mirror = (c: string) => `linear-gradient(135deg, ${c} 0%, #ffffff 42%, ${c} 58%, ${c} 100%)`;
const neon = (c: string) => `radial-gradient(circle at 40% 35%, #ffffff 0%, ${c} 35%, ${c} 100%)`;

export const LENS_LOOK: Record<string, LensLook> = {
  lens_smoke: { color: "#2f333c", metalness: 0.6, roughness: 0.08, emissive: "#1a1d24", emissiveIntensity: 0.2, swatch: "linear-gradient(135deg, #4a505c, #1c1f26)" },
  lens_bronze: { color: "#6e4128", metalness: 0.7, roughness: 0.06, emissive: "#3a1f10", emissiveIntensity: 0.3, swatch: "linear-gradient(135deg, #a8643a, #4a2716)" },
  lens_clear: { color: "#d8e6f0", metalness: 0.0, roughness: 0.05, emissive: "#000000", emissiveIntensity: 0, opacity: 0.35, swatch: "linear-gradient(135deg, #f2f7fb, #b9c9d6)" },
  lens_mirror_blue: { color: "#2a6cff", metalness: 0.85, roughness: 0.05, emissive: "#1f4fd6", emissiveIntensity: 0.35, swatch: mirror("#2a6cff") },
  lens_mirror_red: { color: "#d43a3a", metalness: 0.85, roughness: 0.05, emissive: "#a01f1f", emissiveIntensity: 0.35, swatch: mirror("#d43a3a") },
  lens_neon_violet: { color: "#7a3cff", metalness: 0.4, roughness: 0.1, emissive: "#7a3cff", emissiveIntensity: 0.9, swatch: neon("#7a3cff") },
  lens_neon_cyan: { color: "#34d9ff", metalness: 0.4, roughness: 0.1, emissive: "#34d9ff", emissiveIntensity: 0.9, swatch: neon("#34d9ff") },
  lens_mirror_gold: { color: "#d4a72c", metalness: 0.95, roughness: 0.05, emissive: "#8a6512", emissiveIntensity: 0.35, swatch: mirror("#d4a72c") },
};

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
  bike?: BikeRender | null;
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
  const hairColor = (registry && config && hexOf(registry, "hair_color", config.hair_color)) || FALLBACK_HAIR_HEX;
  // „wie Haarfarbe“ (FC00/BR00) hat kein eigenes Hex → fällt auf die Haarfarbe zurück
  const own = (key: string) => (registry && config?.[key] ? hexOf(registry, key, config[key]) : null);
  return {
    figure: base === "female" ? "F" : "M",
    body: input.body,
    hairstyle: config?.hairstyle ?? "HS08",
    facialHair: facial === "FH01" ? null : facial,
    hairColor,
    beardColor: own("facial_hair_color") ?? hairColor,
    browColor: own("eyebrow_color") ?? hairColor,
    skinTone: (registry && config && hexOf(registry, "skin_tone", config.skin_tone)) || FALLBACK_SKIN_HEX,
    outfit,
    tints,
    lens: slots?.lens?.item_id ?? null,
    bike: input.bike ?? null,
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
 * die HAUPTFARBE aus der gewählten Palettenfarbe, falls eine gesetzt ist.
 */
export function designColorsFor(look: AvatarLook, meshKey: string): DesignColors | null {
  const slot = slotWearing(look, meshKey);
  const id = slot ? look.outfit[slot] : null;
  const base = (id && DESIGN_COLORS[id]) || DESIGN_COLORS[meshKey] || null;
  const tint = slot ? look.tints[slot] : null;
  return base && tint ? { ...base, main: tint } : base;
}

/** Hauptfarbe für Zubehör (Helm-Schale, Schuh, Brillenrahmen) — oder null = Modellfarbe. */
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

/** Slots, deren Teile eng am Körper liegen und darunterliegende Haut-Dreiecke verdecken dürfen
 *  (Helm/Brille/Haare nicht: unter dem Helm bliebe sonst ein Loch in den Kopf). */
export const COVERING_SLOTS: ReadonlySet<string> = new Set(["top", "bottom", "shoes"]);

/**
 * Index-Puffer ohne die Haut-Dreiecke, deren drei Ecken ALLE unter Kleidung liegen.
 * Ergänzt die groben Haut-Zonen (hiddenZones): Am Trapez/Schulterdach hängen die Flächen am
 * Hals-Knochen (Zone „neck“, bleibt sichtbar) und stachen durchs Oberteil (Feedback
 * 02.12.2026: „Klamotten löchrig, vor allem an den Schultern“). Nur ganz verdeckte Dreiecke
 * fallen weg — am Ausschnitt/Ärmelende bleibt die Haut geschlossen, kein Loch in den Körper.
 */
export function uncoveredTriangles(index: ArrayLike<number>, covered: ArrayLike<boolean>): number[] {
  const out: number[] = [];
  for (let i = 0; i + 2 < index.length; i += 3) {
    const a = index[i], b = index[i + 1], c = index[i + 2];
    if (covered[a] && covered[b] && covered[c]) continue;
    out.push(a, b, c);
  }
  return out;
}

// ---------------------------------------------------------------- mobiler Charakter-Editor
// Ein Editor statt Character Creator + Umkleide (Entscheidung Nils, 05.10.2026). Gezeigt wird
// nur, was man an der 3D-Figur auch SIEHT; die übrigen Identitäts-IDs (Gesichtsform, Nase …)
// bleiben im Datenmodell (character.py, frozen) und werden unverändert mitgespeichert.

/** Identitäts-Parameter, die der Editor zeigt (Rest: ausgeblendet, siehe oben). */
export const EDITOR_IDENTITY_KEYS = ["skin_tone", "hairstyle", "hair_color", "facial_hair"] as const;

/** Feste Palette für Kleidung, Helm, Schuhe, Brillenrahmen (statt freiem Farbwähler). */
export const CLOTHING_PALETTE: { id: string; label: string; hex: string }[] = [
  { id: "weiss", label: "Weiß", hex: "#f2f2f2" },
  { id: "graphit", label: "Graphit", hex: "#2b2f3a" },
  { id: "schwarz", label: "Schwarz", hex: "#111318" },
  { id: "blau", label: "Blau", hex: "#1f4fd6" },
  { id: "cyan", label: "Neon-Cyan", hex: "#34d9ff" },
  { id: "violett", label: "Violett", hex: "#7a3cff" },
  { id: "pink", label: "Pink", hex: "#e0457b" },
  { id: "rot", label: "Rot", hex: "#d43a3a" },
  { id: "orange", label: "Orange", hex: "#ff6b1a" },
  { id: "gelb", label: "Gelb", hex: "#f2b705" },
  { id: "lime", label: "Neon-Grün", hex: "#b6f03c" },
  { id: "gruen", label: "Grün", hex: "#2e9e5b" },
];

/** Worauf die Kamera springt, wenn eine Kategorie offen ist. */
/** "bike…" = Rad-Umbau in der Werkstatt: ganzes Rad samt Figur bzw. Cockpit, Vorderrad, Bremse. */
export type EditorFocus = "full" | "head" | "torso" | "legs" | "feet" | "bike" | "bike_cockpit" | "bike_wheel" | "bike_brake";

export interface EditorTab {
  key: "body" | "hair" | "beard" | OutfitSlot;
  label: string;
  focus: EditorFocus;
}

export const EDITOR_TABS: EditorTab[] = [
  { key: "body", label: "Körper", focus: "full" },
  { key: "hair", label: "Haare", focus: "head" },
  { key: "beard", label: "Bart", focus: "head" },
  { key: "top", label: "Oberteil", focus: "torso" },
  { key: "bottom", label: "Hose", focus: "legs" },
  { key: "shoes", label: "Schuhe", focus: "feet" },
  { key: "helmet", label: "Helm", focus: "head" },
  { key: "glasses", label: "Brille", focus: "head" },
];

/** Slots, die „ohne“ getragen werden dürfen (wie cosmetics.NULLABLE_SLOTS). */
export const NULLABLE_OUTFIT: ReadonlySet<OutfitSlot> = new Set(["helmet", "glasses"]);

/** Assistent fürs erste Gestalten nach der Registrierung (Entscheidung Nils, 06.10.2026):
 *  vier Schritte, je Schritt die Kategorien (Reiter) und der Kamera-Fokus zu Beginn. */
export interface EditorStep {
  key: "figur" | "kopf" | "outfit" | "zubehoer";
  label: string;
  tabs: EditorTab["key"][];
  focus: EditorFocus;
}

export const EDITOR_STEPS: EditorStep[] = [
  { key: "figur", label: "Figur", tabs: ["body"], focus: "full" },
  { key: "kopf", label: "Kopf", tabs: ["hair", "beard"], focus: "head" },
  { key: "outfit", label: "Outfit", tabs: ["top", "bottom", "shoes"], focus: "full" },
  { key: "zubehoer", label: "Zubehör", tabs: ["helmet", "glasses"], focus: "head" },
];

/**
 * Was gespeichert werden darf: Anprobieren ist frei, gespeichert wird nur Freigeschaltetes
 * (Entscheidung Nils, 06.10.2026). Ein anprobiertes, nicht freigeschaltetes Teil fällt im
 * Speicherstand auf den zuletzt gespeicherten Wert seines Slots zurück (samt dessen Farbe).
 */
export function savableSlots(
  slots: Record<string, SlotValue>,
  saved: Record<string, SlotValue>,
  owned: (itemId: string) => boolean,
): Record<string, SlotValue> {
  const out: Record<string, SlotValue> = {};
  for (const slot of Object.keys(slots)) {
    const v = slots[slot];
    out[slot] = v.item_id !== null && !owned(v.item_id) ? (saved[slot] ?? { item_id: null, tint: null }) : v;
  }
  return out;
}

/** Slots, in denen gerade ein (noch) nicht freigeschaltetes Teil anprobiert wird. */
export function tryOnSlots(slots: Record<string, SlotValue>, owned: (itemId: string) => boolean): string[] {
  return Object.keys(slots).filter((s) => slots[s].item_id !== null && !owned(slots[s].item_id as string));
}

// Vorschaubilder aus art/3d/thumbs.py (frontend/public/models/thumbs/)
const THUMBS = `${import.meta.env?.BASE_URL ?? "/"}models/thumbs/`;
export const thumbs = {
  hair: (hs: string, figure: Figure) => `${THUMBS}hair/${hs}_${figure}.webp`,
  beard: (fh: string) => `${THUMBS}beard/${fh}.webp`,
  item: (id: string) => `${THUMBS}item/${id}.webp`,
  body: (preset: BodyPreset, figure: Figure) => `${THUMBS}body/${preset}_${figure}.webp`,
};

/** Ist eine Palettenfarbe die aktuell getragene? (Groß-/Kleinschreibung egal) */
export function sameHex(a: string | null | undefined, b: string | null | undefined): boolean {
  return !!a && !!b && a.toLowerCase() === b.toLowerCase();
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
