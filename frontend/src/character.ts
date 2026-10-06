// Charakter-Logik (Creator 2D v1.0) — die Source-of-Truth-Operationen auf einer
// CharacterConfig, gespiegelt zum Backend (character.py). Reine Funktionen: sie
// nehmen die (vom Server geladene) Registry, damit IDs nirgends doppelt leben.
//
// Ungültige/unbekannte IDs kommen NIE in den Zustand: setCharacterOption prüft,
// deserialize fällt sicher auf den Default zurück (nie eine Ersatz-ID erfinden).

import type { CharacterConfig, CharacterParam, CharacterRegistry } from "./types";

// Alle Parameter der Registry flach (Reihenfolge = Kategorie- dann Parameter-Reihenfolge).
export function flatParams(registry: CharacterRegistry): CharacterParam[] {
  return registry.flatMap((c) => c.params);
}

// key -> Menge gültiger IDs.
function validIds(registry: CharacterRegistry): Record<string, Set<string>> {
  const m: Record<string, Set<string>> = {};
  for (const p of flatParams(registry)) m[p.key] = new Set(p.options.map((o) => o.id));
  return m;
}

// key -> Default-ID (aus der Registry).
export function registryDefault(registry: CharacterRegistry): CharacterConfig {
  const cfg: CharacterConfig = {};
  for (const p of flatParams(registry)) cfg[p.key] = p.default;
  return cfg;
}

// Setzt EINEN Parameter und gibt eine NEUE Config zurück (alte unangetastet).
// Unbekannter Key oder ungültige ID → Fehler (nichts geht in den Zustand).
export function setCharacterOption(
  config: CharacterConfig,
  registry: CharacterRegistry,
  key: string,
  value: string,
): CharacterConfig {
  const valid = validIds(registry)[key];
  if (!valid) throw new Error(`Unbekannter Parameter: ${key}`);
  if (!valid.has(value)) throw new Error(`Ungültige ID ${value} für ${key}`);
  return { ...config, [key]: value };
}

// Auf die neutrale Referenz zurücksetzen (die der Server als state.default liefert).
export function resetCharacter(defaults: CharacterConfig): CharacterConfig {
  return { ...defaults };
}

// Eine zufällige, IMMER gültige Config (je Parameter eine echte Option).
export function randomizeCharacter(registry: CharacterRegistry): CharacterConfig {
  const cfg: CharacterConfig = {};
  for (const p of flatParams(registry)) {
    // Bart-/Brauenfarbe meist „wie Haarfarbe“ (Option ohne Hex) — sonst würfelt der Zufall
    // ständig bunte Bärte zu blonden Haaren
    const follow = p.is_color ? p.options.find((o) => !o.hex) : undefined;
    cfg[p.key] = follow && Math.random() < 0.75 ? follow.id : p.options[Math.floor(Math.random() * p.options.length)].id;
  }
  return cfg;
}

// Fehlerliste (leer = gültig): jeder Parameter muss eine bekannte ID tragen.
export function validateCharacterConfig(
  config: CharacterConfig,
  registry: CharacterRegistry,
): string[] {
  const valid = validIds(registry);
  const errors: string[] = [];
  for (const [key, ids] of Object.entries(valid)) {
    if (!ids.has(config[key])) errors.push(`${key}: unbekannte ID ${config[key] ?? "—"}`);
  }
  return errors;
}

// Config → JSON-fähiges {key: id} (ID-basiert, nie Anzeigenamen).
export function serializeCharacterConfig(config: CharacterConfig): CharacterConfig {
  return { ...config };
}

// Rohdaten → gültige Config: Gültiges bleibt, Fehlendes/Müll fällt auf den
// Default zurück (nie erfinden). Unbekannte Keys werden verworfen.
export function deserializeCharacterConfig(
  data: Partial<CharacterConfig> | null | undefined,
  registry: CharacterRegistry,
): CharacterConfig {
  const valid = validIds(registry);
  const defaults = registryDefault(registry);
  const out: CharacterConfig = {};
  for (const [key, ids] of Object.entries(valid)) {
    const raw = data?.[key];
    out[key] = typeof raw === "string" && ids.has(raw) ? raw : defaults[key];
  }
  return out;
}

// Farbe (Hex) einer ID nachschlagen — für den Preview-Adapter.
export function hexOf(registry: CharacterRegistry, key: string, id: string): string | null {
  const p = flatParams(registry).find((q) => q.key === key);
  return p?.options.find((o) => o.id === id)?.hex ?? null;
}
