// Domänen-Vokabular — eine Stelle für alle Seiten (i18n, „alles übersetzen").
//
// Die `key`-Werte sind der Vertrag zum Backend-Enum und dürfen nicht wandern;
// die Beschriftungen kommen aus den Übersetzungsdateien (i18n/locales, unter
// terms.*). Strukturelles (Reihenfolge, Farben, Emoji) bleibt hier als Konstante,
// Text wird über t() aufgelöst.

import type { TFunc } from "./i18n";

// Form-Stufen (§6). Reihenfolge/Enum fest; Namen übersetzt (terms.stufe.*).
export const STUFEN_REIHE = [
  "NEULING",
  "WANDERER",
  "PFADFINDER",
  "VETERAN",
  "GRENZGAENGER",
  "LEGENDE",
] as const;

// Unterstufen (§6) zählen absteigend wie in League/Rocket League: III → II → I.
export const ROEMISCH: Record<number, string> = { 1: "I", 2: "II", 3: "III" };

/** Übersetzte Rang-Namen als Record (wie zuvor STUFEN_NAMEN), aus t(). */
export function stufenNamen(t: TFunc): Record<string, string> {
  return Object.fromEntries(STUFEN_REIHE.map((k) => [k, t(`terms.stufe.${k}`)]));
}

export const QUEST_ICONS: Record<string, string> = {
  onboarding: "🗺️",
  recovery: "🏕️",
  zone2_patrol: "🐎",
  hill_boss: "⚔️",
  sprint_ambush: "⚡",
  exploration: "🧭",
};

// „Wanderer II" aus Stufe + Unterstufe; null, solange nicht eingestuft.
export function formStufeLabel(
  t: TFunc,
  stufe: string | null | undefined,
  division: number | null | undefined,
): string | null {
  if (!stufe) return null;
  const name = t(`terms.stufe.${stufe}`);
  return division ? `${name} ${ROEMISCH[division] ?? ""}`.trim() : name;
}

// Die drei Skill-Trees (§12): key/Emoji fest, Text übersetzt (terms.tree.*).
export const TREE_KEYS = ["climber", "sprinter", "rouleur"] as const;
const TREE_ICON: Record<string, string> = { climber: "🏔️", sprinter: "⚡", rouleur: "🛞" };
const TREE_SHORT_ICON: Record<string, string> = { climber: "🏔", sprinter: "⚡", rouleur: "🛡" };

export interface SkillTreeMeta {
  key: string;
  label: string;
  short: string;
  goal: string;
  icon: string;
}

/** Die drei Trees mit übersetzten Beschriftungen (wie zuvor SKILL_TREES). */
export function skillTrees(t: TFunc): SkillTreeMeta[] {
  return TREE_KEYS.map((key) => ({
    key,
    label: t(`terms.tree.${key}.label`),
    short: `${TREE_SHORT_ICON[key]} ${t(`terms.tree.${key}.short`)}`,
    goal: t(`terms.tree.${key}.goal`),
    icon: TREE_ICON[key],
  }));
}

// POI-Kategorien der Entdecker-Karte (§10.1): key/Emoji fest, Label übersetzt.
export const POI_ICON: Record<string, string> = {
  viewpoint: "🔭",
  peak: "⛰️",
  tower: "🗼",
  castle: "🏰",
  ruins: "🏚️",
  monument: "🗿",
  waterfall: "💧",
  artwork: "🎨",
  attraction: "✨",
  custom: "📍",
};

export function poiCategoryLabel(t: TFunc, category: string): string {
  return category in POI_ICON ? t(`terms.poi.${category}`) : category;
}

export function poiCategoryIcon(category: string): string {
  return POI_ICON[category] ?? "📍";
}

// Achievement-Stufen (§11). Reihenfolge/Farben fest; Namen übersetzt.
export const TIER_SEQUENCE = ["bronze", "silber", "gold", "platin", "diamant"] as const;

export const TIER_COLOR: Record<string, string> = {
  bronze: "#c47b3f",
  silber: "#9aa4ac",
  gold: "#d9a800",
  platin: "#7fa7b8",
  diamant: "#4ec3d8",
};

export function tierLabel(t: TFunc, tier: string): string {
  return t(`terms.tier.${tier}`);
}

// --- Abzeichen (§11): Namen/Beschreibungen/Gruppen/Einheiten übersetzt ----------
// Das Backend liefert je Abzeichen eine stabile `id` (rain, climb, …), die
// deutsche Gruppe und die Einheit. Der Text wird frontend-seitig über diese
// stabilen Schlüssel aufgelöst (Block B: Inhalte übersetzen).

/** Backend-Gruppenname (deutsch) → i18n-Schlüssel. */
const ACHIEVEMENT_GROUP_KEY: Record<string, string> = {
  Wetter: "weather",
  Wind: "wind",
  "Distanz & Höhe": "distance",
  "Erkundung & Zeit": "exploration",
};

/** Backend-Einheit (deutsch) → i18n-Schlüssel; "km" bleibt sprachneutral. */
const ACHIEVEMENT_UNIT_KEY: Record<string, string> = {
  Hm: "hm",
  Fahrten: "rides",
  Felder: "fields",
  POIs: "pois",
};

export function achievementName(t: TFunc, id: string): string {
  const key = `achievements.items.${id}.name`;
  const text = t(key);
  return text === key ? id : text;
}

export function achievementDesc(t: TFunc, id: string): string {
  const key = `achievements.items.${id}.desc`;
  const text = t(key);
  return text === key ? "" : text;
}

export function achievementGroupLabel(t: TFunc, group: string): string {
  const key = ACHIEVEMENT_GROUP_KEY[group];
  return key ? t(`achievements.groups.${key}`) : group;
}

export function achievementUnit(t: TFunc, unit: string): string {
  const key = ACHIEVEMENT_UNIT_KEY[unit];
  return key ? t(`achievements.units.${key}`) : unit;
}
