// Zentrale Asset-/Anker-Definition für den Character Creator 2D (Referenz-Master).
//
// EINE Quelle der Wahrheit für: Asset-Wurzel, Dateiname des Referenz-Renders,
// Leinwandgröße, kanonische Anker und die frozen Default-Config. Jedes spätere
// modulare Asset richtet sich an EXAKT diesen Ankern aus — nie eigene Anker je
// Asset (Step-4-Vorgabe des Designers).

import type { CharacterConfig } from "./types";

// Asset-Wurzel: statisch aus /public ausgeliefert (Vite-Dev wie nginx-Prod unter /).
// Spätere modulare Slice-Assets liegen ebenfalls hier (kein separater Ort).
export const CHARACTER_ASSET_ROOT = "/character";
export const CHARACTER_ASSET_VERSION = "1.0.0";

// Diese Datei betrifft AUSSCHLIESSLICH die (A) FULL-BODY-PRÄSENTATION — den
// sichtbaren Default-Referenz-Render: vollständiger Character + Rennrad (Bike VOR
// dem Character), frontal, freigestellt (transparente PNG). object-fit: contain
// zeigt ihn unverzerrt und vollständig, egal welches Seitenverhältnis er hat.
//
// (B) MODULARE IDENTITÄT (Face-/Hair-Layer, VS-01B-Anker, /character/v2) liegt
// bewusst NICHT hier, sondern ist EINE autoritative Quelle in `characterAssetsV2.ts`
// — kein zweites, konkurrierendes Anker-System im Runtime-Code (Konsolidierung).
export const REFERENCE_ASSET_FILENAME = "reference_character_default.png";
export const REFERENCE_ASSET_URL = `${CHARACTER_ASSET_ROOT}/${REFERENCE_ASSET_FILENAME}`;

// Die frozen Default-Config (Referenz-Master). Stimmt mit backend default_config()
// überein; die Vorschau-Erkennung vergleicht die Live-Config hiermit.
export const DEFAULT_REFERENCE_CONFIG: CharacterConfig = {
  base_face: "BF01",
  skin_tone: "ST05",
  hairstyle: "HS08",
  hair_color: "HC03",
  facial_hair: "FH01",
  eye_shape: "ES01",
  eye_color: "EC02",
  eyebrow_shape: "EB01",
  eyebrow_thickness: "ET02",
  nose_shape: "NS01",
  nose_size: "NZ02",
  mouth_shape: "MS01",
  mouth_width: "MW02",
  lip_height: "LH02",
  lip_projection: "LP02",
  lip_ratio: "LR02",
  chin_shape: "CS01",
};

// Entspricht die Config EXAKT dem frozen Default? Nur dann darf der Referenz-Render
// geladen werden (jede Abweichung → modulare/Platzhalter-Darstellung).
export function isReferenceDefault(config: CharacterConfig): boolean {
  return Object.entries(DEFAULT_REFERENCE_CONFIG).every(([key, value]) => config[key] === value);
}
