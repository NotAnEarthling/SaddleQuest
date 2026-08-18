// v2 Renderer — Luminance-preserving Gradient Map (Spec §2, palettes.method).
//
// Färbt einen grauen Master material-erhaltend ein: Helligkeit (Luminanz) bleibt,
// nur die Pigmentierung folgt der Palette. Alpha und Geometrie sind INVARIANT.
// Rein (operiert auf einem RGBA-Byte-Array) → ohne DOM testbar.

import { hexToLinear, linearToSrgb, type Rgb } from "./characterV2Palettes";

const INK_THRESHOLD = 0.16;
const T_SPAN = 0.76; // (1 - 0.16 - 0.08 Reserve) laut Spec: clamp((Y-0.16)/0.76,0,1)

// Stop-Positionen: 3 Stops → [0, 0.52, 1] (Spec). 4 Stops (Iris) → gleichmäßig.
function stopPositions(n: number): number[] {
  if (n === 3) return [0, 0.52, 1];
  return Array.from({ length: n }, (_, i) => i / (n - 1));
}

/**
 * Wendet die Gradient-Map auf ein RGBA-Byte-Array an (in-place).
 * - alpha === 0 → unberührt.
 * - Luminanz Y <= 0.16 → Original bleibt (Ink/dunkle Linien, Iris-Pupille).
 * - sonst t = clamp((Y-0.16)/0.76,0,1), Interpolation der Stops in linear-sRGB.
 * Alpha wird NIE verändert.
 */
export function colorizeRgba(data: Uint8ClampedArray | number[], stops: string[]): void {
  const lin: Rgb[] = stops.map(hexToLinear);
  const pos = stopPositions(stops.length);
  const n = lin.length;
  for (let i = 0; i < data.length; i += 4) {
    const a = data[i + 3];
    if (a === 0) continue;
    const R = data[i];
    const G = data[i + 1];
    const B = data[i + 2];
    const Y = (0.2126 * R + 0.7152 * G + 0.0722 * B) / 255;
    if (Y <= INK_THRESHOLD) continue;
    let t = (Y - INK_THRESHOLD) / T_SPAN;
    if (t < 0) t = 0;
    else if (t > 1) t = 1;
    // Segment finden
    let k = 0;
    while (k < n - 2 && t > pos[k + 1]) k++;
    const seg = (t - pos[k]) / (pos[k + 1] - pos[k]);
    const c0 = lin[k];
    const c1 = lin[k + 1];
    data[i] = Math.round(linearToSrgb(c0.r + (c1.r - c0.r) * seg) * 255);
    data[i + 1] = Math.round(linearToSrgb(c0.g + (c1.g - c0.g) * seg) * 255);
    data[i + 2] = Math.round(linearToSrgb(c0.b + (c1.b - c0.b) * seg) * 255);
    // data[i+3] (alpha) bleibt unverändert
  }
}
