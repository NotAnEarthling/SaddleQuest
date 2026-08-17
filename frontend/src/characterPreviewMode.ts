// Reine Routing-Logik der Character-Vorschau (Milestone: v2-Layer-Compositor).
//
// Drei klar getrennte Zustände; die Entscheidung ist eine PURE FUNCTION (testbar,
// kein DOM). Die Layer-Reihenfolge wird AUSSCHLIESSLICH aus der bestehenden
// v2-Architektur (rasterAssetsForPlan) abgeleitet — keine neue Reihenfolge erfunden.

import { rasterAssetsForPlan } from "./characterAssetsV2";
import type { CharacterRenderPlan } from "./characterRenderer";

export type PreviewMode = "full-body-reference" | "v2-modular-live" | "live-fallback";

export interface PreviewModeInputs {
  /** Entspricht die Config exakt der frozen Default-Config? */
  isDefault: boolean;
  /** Ist der freigestellte Full-Body-Referenz-Render vorhanden/ladbar? */
  fullBodyAvailable: boolean;
  /** Sind ALLE erforderlichen v2-Raster-Layer production-ready? */
  v2Ready: boolean;
}

/**
 * Vorschau-Modus bestimmen (Spec-Routing):
 *   Default + Full-Body vorhanden      → FULL-BODY REFERENCE
 *   sonst, v2-Layer vollständig ready   → V2 MODULAR LIVE
 *   sonst                               → LIVE FALLBACK
 * Full-Body hat bei Default IMMER Vorrang; ohne vollständige v2-Layer NIE v2.
 */
export function decidePreviewMode(inputs: PreviewModeInputs): PreviewMode {
  if (inputs.isDefault && inputs.fullBodyAvailable) return "full-body-reference";
  if (inputs.v2Ready) return "v2-modular-live";
  return "live-fallback";
}

/** Menschlich lesbares Label für die Editor-Anzeige. */
export function previewModeLabel(mode: PreviewMode): string {
  switch (mode) {
    case "full-body-reference":
      return "FULL-BODY REFERENCE";
    case "v2-modular-live":
      return "V2 MODULAR LIVE";
    default:
      return "LIVE FALLBACK";
  }
}

/**
 * Deterministische Compositor-Layer-Reihenfolge (back→front), abgeleitet aus der
 * bestehenden v2-Architektur. Keine willkürliche neue Reihenfolge.
 */
export function compositorLayerKeys(plan: CharacterRenderPlan): string[] {
  return rasterAssetsForPlan(plan).map((asset) => asset.key);
}

/**
 * Ist das für diese Config erforderliche Layer-Set vollständig ready? `readyKeys`
 * sind die validierten (production-ready) Layer-Keys. Leeres Set → nie ready
 * (kein Fake-PASS).
 */
export function isLayerSetComplete(plan: CharacterRenderPlan, readyKeys: Iterable<string>): boolean {
  const ready = new Set(readyKeys);
  const required = rasterAssetsForPlan(plan)
    .filter((asset) => asset.requiredForComposite)
    .map((asset) => asset.key);
  return required.length > 0 && required.every((key) => ready.has(key));
}
