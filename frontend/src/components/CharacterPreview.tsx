// CharacterPreviewAdapter — die Render-GRENZE des Creators (§ ChatGPT-Spec).
//
// Der Creator gibt NUR die CharacterConfig rein; WIE gerendert wird, weiß er
// nicht. Das hier ist ein bewusster PLATZHALTER: ein einfaches, geschichtetes
// SVG-Gesicht, das sichtbar auf jeden frozen-Parameter reagiert. Später ersetzt
// ein echter 2D-Renderer (Designer-Ebenen) ODER der 3D-Avatar genau diese
// Komponente — Config und Auswahl-UI bleiben unverändert.

import { useState } from "react";
import { hexOf } from "../character";
import { REFERENCE_ASSET_URL, isReferenceDefault } from "../characterAssets";
import type { CharacterConfig, CharacterRegistry } from "../types";

// Die Ordnungszahl einer ID (z. B. "HS08" → 8) — für Platzhalter-Geometrie.
function n(id: string | undefined): number {
  return id ? Number.parseInt(id.slice(-2), 10) || 1 : 1;
}

export default function CharacterPreview({
  config,
  registry,
}: {
  config: CharacterConfig;
  registry: CharacterRegistry;
}) {
  // Kanonischer Referenz-Render: NUR wenn die Config exakt dem frozen Default
  // entspricht UND das Bild wirklich existiert. Fehlt es (Grafik noch nicht da),
  // fällt onError auf den prozeduralen Platzhalter unten zurück — kein Crash.
  const [referenceMissing, setReferenceMissing] = useState(false);
  if (isReferenceDefault(config) && !referenceMissing) {
    // Ganzkörper-Referenz (Character + Bike davor). Vollständig sichtbar, nie
    // beschnitten: contain erhält das Seitenverhältnis der freigestellten PNG.
    // KEIN Hintergrund vom Preview-Code — transparente Bereiche bleiben transparent.
    return (
      <img
        src={REFERENCE_ASSET_URL}
        alt="Referenz-Charakter"
        style={{
          width: "100%",
          height: "100%",
          maxWidth: "100%",
          maxHeight: "100%",
          objectFit: "contain",
          display: "block",
          background: "transparent",
        }}
        onError={() => setReferenceMissing(true)}
      />
    );
  }

  const skin = hexOf(registry, "skin_tone", config.skin_tone) ?? "#cf9364";
  const hair = hexOf(registry, "hair_color", config.hair_color) ?? "#4a3626";
  const eye = hexOf(registry, "eye_color", config.eye_color) ?? "#6b4a2f";

  const face = n(config.base_face); // BF01–08: Gesichtsbreite
  const chin = n(config.chin_shape); // CS01–04: Kieferbreite
  const hairId = n(config.hairstyle); // HS01–16
  const beardId = n(config.facial_hair); // FH01 = keiner
  const eyeShape = n(config.eye_shape); // ES01–06: Augenhöhe
  const browShape = n(config.eyebrow_shape); // EB01–06: Neigung
  const browThick = n(config.eyebrow_thickness); // ET01–03: Dicke
  const noseShape = n(config.nose_shape); // NS01–06
  const noseSize = n(config.nose_size); // NZ01–03
  const mouthShape = n(config.mouth_shape); // MS01–05
  const mouthWidth = n(config.mouth_width); // MW01–03
  const lipHeight = n(config.lip_height); // LH01–03

  // --- Platzhalter-Geometrie (bewusst simpel, nur „reagiert sichtbar") -------
  const faceRx = 52 + face * 1.1; // BF wirkt auf die Breite
  const faceRy = 66;
  const jawW = 26 + chin * 4; // Kinn/Kiefer
  // Lange Frisuren fallen an den Seiten (HS08 Open Layered Wave, HS11–14, Ties/Bun
  // gebunden). Ein „Glatze" gibt es im frozen Set NICHT.
  const longHair = [8, 11, 12, 13, 14].includes(hairId);
  const hairTop = 30 - (hairId % 4) * 2; // kleine Formvariation oben
  const eyeRy = 3 + eyeShape * 0.7;
  const browY = 74 - browShape * 0.8;
  const browH = browThick * 1.6;
  const noseW = 5 + noseSize * 2 + (noseShape % 3);
  const noseLen = 16 + noseSize * 3;
  const mouthW = 14 + mouthWidth * 4 + mouthShape;
  const mouthH = 4 + lipHeight * 2;
  const hasBeard = beardId > 1;

  return (
    <svg viewBox="0 0 200 220" width="100%" height="100%" role="img" aria-label="Charakter-Vorschau">
      {/* Hals */}
      <rect x="86" y="150" width="28" height="34" rx="10" fill={skin} />
      {/* langes Haar hinter dem Kopf */}
      {longHair && (
        <ellipse cx="100" cy="108" rx={faceRx + 12} ry={faceRy + 14} fill={hair} />
      )}
      {/* Kiefer/Kinn */}
      <path
        d={`M ${100 - jawW} 120 Q 100 ${150 + chin * 3} ${100 + jawW} 120 Z`}
        fill={skin}
      />
      {/* Ohren */}
      <circle cx={100 - faceRx + 4} cy="108" r="9" fill={skin} />
      <circle cx={100 + faceRx - 4} cy="108" r="9" fill={skin} />
      {/* Gesicht */}
      <ellipse cx="100" cy="100" rx={faceRx} ry={faceRy} fill={skin} />
      {/* Bart (abgeleitete Haarfarbe) */}
      {hasBeard && (
        <path
          d={`M ${100 - faceRx + 6} 108
              Q 100 ${150 + beardId * 2} ${100 + faceRx - 6} 108
              Q 100 138 ${100 - faceRx + 6} 108 Z`}
          fill={hair}
          opacity={beardId === 2 ? 0.55 : 0.9}
        />
      )}
      {/* Augenbrauen (abgeleitete Haarfarbe) */}
      <rect x="66" y={browY} width="26" height={browH} rx={browH / 2} fill={hair}
        transform={`rotate(${(browShape - 3) * 3} 79 ${browY})`} />
      <rect x="108" y={browY} width="26" height={browH} rx={browH / 2} fill={hair}
        transform={`rotate(${-(browShape - 3) * 3} 121 ${browY})`} />
      {/* Augen */}
      <ellipse cx="79" cy="88" rx="9" ry={eyeRy} fill="#fff" />
      <ellipse cx="121" cy="88" rx="9" ry={eyeRy} fill="#fff" />
      <circle cx="79" cy="88" r={Math.min(4, eyeRy)} fill={eye} />
      <circle cx="121" cy="88" r={Math.min(4, eyeRy)} fill={eye} />
      {/* Nase */}
      <path
        d={`M 100 92 L ${100 - noseW} ${92 + noseLen} Q 100 ${98 + noseLen} ${100 + noseW} ${92 + noseLen} Z`}
        fill={skin}
        stroke="rgba(0,0,0,0.18)"
        strokeWidth="1"
      />
      {/* Mund */}
      <ellipse cx="100" cy="128" rx={mouthW} ry={mouthH} fill="#b5533f" />
      {/* Haare oben (Kappe) */}
      <path
        d={`M ${100 - faceRx - 2} 96
            Q 100 ${40 - hairTop} ${100 + faceRx + 2} 96
            Q 100 ${70 - hairTop} ${100 - faceRx - 2} 96 Z`}
        fill={hair}
      />
    </svg>
  );
}
