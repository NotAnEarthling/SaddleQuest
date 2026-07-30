// Beschriftungen der Domaenen-Begriffe — eine Stelle fuer alle Seiten.
//
// Die `key`-Werte sind der Vertrag zum Backend-Enum und duerfen nicht wandern;
// nur die deutschen Labels daneben sind frei.

// Form-Stufen (§6). Die Leiter steht so in PROJECT.md §6 und im Backend-Enum —
// die Entwuerfe zeigen an einzelnen Stellen andere Namen fuer Stufe 4 und 5;
// massgeblich bleibt PROJECT.md (entschieden am 23.07.2026).
export const STUFEN_NAMEN: Record<string, string> = {
  NEULING: "Neuling",
  WANDERER: "Wanderer",
  PFADFINDER: "Pfadfinder",
  VETERAN: "Veteran",
  GRENZGAENGER: "Grenzgänger",
  LEGENDE: "Legende",
};

// Aufsteigende Reihenfolge der Leiter — fuer die Rang-Anzeige in Progression.
export const STUFEN_REIHE = [
  "NEULING",
  "WANDERER",
  "PFADFINDER",
  "VETERAN",
  "GRENZGAENGER",
  "LEGENDE",
] as const;

// Unterstufen (§6) zaehlen absteigend wie in League/Rocket League: III -> II -> I.
export const ROEMISCH: Record<number, string> = { 1: "I", 2: "II", 3: "III" };

export const QUEST_ICONS: Record<string, string> = {
  onboarding: "🗺️",
  recovery: "🏕️",
  zone2_patrol: "🐎",
  hill_boss: "⚔️",
  sprint_ambush: "⚡",
  exploration: "🧭",
};

// Die drei Skill-Trees (§12). Zwei Beschriftungen, weil dieselben drei Trees an
// zwei Stellen zwei verschiedene Dinge bedeuten:
//   `label` — im Spiegel: was du BIST. Gemessen, allein vom Auto-Skilling vergeben.
//   `goal`  — beim Fokus: was du WERDEN willst. Deklariert, lenkt nur die Quests.
export const SKILL_TREES = [
  { key: "climber", label: "Berg", short: "🏔 Bergfloh", goal: "Am Berg stärker werden", icon: "🏔️" },
  { key: "sprinter", label: "Antritt", short: "⚡ Antritt", goal: "Antritt & Spritzigkeit", icon: "⚡" },
  { key: "rouleur", label: "Ausdauer", short: "🛡 Rouleur", goal: "Ausdauer & Grundlage", icon: "🛞" },
] as const;

// „Wanderer II" aus Stufe + Unterstufe; null, solange nicht eingestuft.
export function formStufeLabel(
  stufe: string | null | undefined,
  division: number | null | undefined,
): string | null {
  if (!stufe) return null;
  const name = STUFEN_NAMEN[stufe] ?? stufe;
  return division ? `${name} ${ROEMISCH[division] ?? ""}`.trim() : name;
}

// POI-Kategorien der Entdecker-Karte (§10.1). Die `key`-Werte sind der Vertrag
// zum Backend (core/pois.poi_category_from_tags); nur die Labels sind frei.
export const POI_CATEGORY: Record<string, { label: string; icon: string }> = {
  viewpoint: { label: "Aussichtspunkt", icon: "🔭" },
  peak: { label: "Gipfel", icon: "⛰️" },
  tower: { label: "Aussichtsturm", icon: "🗼" },
  castle: { label: "Burg & Schloss", icon: "🏰" },
  ruins: { label: "Ruine", icon: "🏚️" },
  monument: { label: "Denkmal", icon: "🗿" },
  waterfall: { label: "Wasserfall", icon: "💧" },
  artwork: { label: "Kunstwerk", icon: "🎨" },
  attraction: { label: "Sehenswürdigkeit", icon: "✨" },
  custom: { label: "Eigener Punkt", icon: "📍" },
};

export function poiCategoryLabel(category: string): string {
  return POI_CATEGORY[category]?.label ?? category;
}

export function poiCategoryIcon(category: string): string {
  return POI_CATEGORY[category]?.icon ?? "📍";
}

// Achievement-Stufen (§11). Reihenfolge Bronze → Diamant; Farben fuer die
// Abzeichen-Seite (funktionieren in hell wie dunkel).
export const TIER_SEQUENCE = ["bronze", "silber", "gold", "platin", "diamant"] as const;

export const TIER_META: Record<string, { label: string; color: string }> = {
  bronze: { label: "Bronze", color: "#c47b3f" },
  silber: { label: "Silber", color: "#9aa4ac" },
  gold: { label: "Gold", color: "#d9a800" },
  platin: { label: "Platin", color: "#7fa7b8" },
  diamant: { label: "Diamant", color: "#4ec3d8" },
};
