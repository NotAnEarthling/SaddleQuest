// Treibender Nebel für den Fog of War (§10.1) — reine Rechnung, ohne DOM (getestet).
//
// Statt einer flachen dunklen Fläche liegt über dem Nebel eine Schicht aus prozeduralem
// Rauschen (fBm aus kachelbarem Value-Noise): hellere Schwaden, die langsam treiben.
// Die Schwaden hängen an der Welt (ziehen beim Verschieben mit der Karte mit) und
// wechseln beim Zoomen stufenlos die Größe: zwei Oktaven derselben Textur, eine doppelt
// so groß wie die andere, werden je nach Nachkommastelle des Zooms überblendet — an jeder
// ganzen Zoomstufe passt die Ablösung nahtlos aneinander.

/** Kantenlänge der Rauschtextur in Pixeln (kachelbar). */
export const FOG_TEX = 256;

// Gitterabstände der Oktaven (Teiler von FOG_TEX → nahtlos kachelbar)
const OCTAVES = [64, 32, 16, 8] as const;

function hash(ix: number, iy: number, seed: number): number {
  // ganzzahliger Hash → [0, 1)
  let h = (ix * 374761393 + iy * 668265263 + seed * 2147483647) | 0;
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  h ^= h >>> 16;
  return (h >>> 0) / 4294967296;
}

function smooth(t: number): number {
  return t * t * (3 - 2 * t);
}

/** Kachelbares Value-Noise mit Gitterabstand `cell` auf einer Fläche der Größe `size`. */
function valueNoise(x: number, y: number, cell: number, size: number, seed: number): number {
  const n = size / cell; // Gitterpunkte je Achse (Wrap)
  const gx = x / cell;
  const gy = y / cell;
  const x0 = Math.floor(gx);
  const y0 = Math.floor(gy);
  const fx = smooth(gx - x0);
  const fy = smooth(gy - y0);
  const w = (i: number) => ((i % n) + n) % n;
  const a = hash(w(x0), w(y0), seed);
  const b = hash(w(x0 + 1), w(y0), seed);
  const c = hash(w(x0), w(y0 + 1), seed);
  const d = hash(w(x0 + 1), w(y0 + 1), seed);
  return a + (b - a) * fx + (c - a) * fy + (a - b - c + d) * fx * fy;
}

/** fBm-Dichte 0..1 je Pixel (Zeilen von oben), nahtlos kachelbar. */
export function fogDensity(size = FOG_TEX, seed = 7): Float32Array {
  const out = new Float32Array(size * size);
  let amp = 0.5;
  let norm = 0;
  const amps: number[] = [];
  for (let k = 0; k < OCTAVES.length; k++) {
    amps.push(amp);
    norm += amp;
    amp *= 0.5;
  }
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      let v = 0;
      for (let k = 0; k < OCTAVES.length; k++) {
        v += amps[k] * valueNoise(x, y, (OCTAVES[k] * size) / FOG_TEX, size, seed + k);
      }
      out[y * size + x] = v / norm;
    }
  }
  return out;
}

/** Farbe und Deckkraft der Schwaden. Nur die dichteren Stellen werden sichtbar
 *  (Schwelle), damit Lücken zwischen den Schwaden bleiben. */
export const MIST = { r: 120, g: 138, b: 186, alpha: 0.32, lo: 0.45, hi: 0.8 } as const;

/** RGBA-Pixel der Schwaden-Textur (für ImageData). */
export function mistPixels(size = FOG_TEX, seed = 7): Uint8ClampedArray<ArrayBuffer> {
  const d = fogDensity(size, seed);
  const px = new Uint8ClampedArray(size * size * 4);
  for (let i = 0; i < d.length; i++) {
    const t = Math.min(1, Math.max(0, (d[i] - MIST.lo) / (MIST.hi - MIST.lo)));
    px[i * 4] = MIST.r;
    px[i * 4 + 1] = MIST.g;
    px[i * 4 + 2] = MIST.b;
    px[i * 4 + 3] = Math.round(smooth(t) * MIST.alpha * 255);
  }
  return px;
}

export interface MistLayer {
  /** Skalierung der Textur auf dem Schirm (1 = 1 Texturpixel je CSS-Pixel). */
  scale: number;
  /** Verschiebung des Musters in CSS-Pixeln (bereits auf eine Kachel reduziert). */
  tx: number;
  ty: number;
  /** Deckkraft dieser Oktave (beide zusammen = 1). */
  alpha: number;
}

/** Grundgröße: eine Texturkachel bedeckt bei Zoom-Nachkomma 0 so viele CSS-Pixel. */
const BASE_SCALE = 2.5;
/** Treiben in Texturpixeln je Sekunde — in Texturkoordinaten, damit beide Oktaven gleich
 *  treiben und die Ablösung an der Zoomgrenze nahtlos bleibt. */
const DRIFT = { x: 3, y: 1.2 } as const;

/** Web-Mercator 0..1 aus Länge/Breite. */
export function mercator(lon: number, lat: number): [number, number] {
  const x = (lon + 180) / 360;
  const s = Math.sin((Math.max(-85.0511, Math.min(85.0511, lat)) * Math.PI) / 180);
  const y = 0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI);
  return [x, y];
}

function mod(a: number, m: number): number {
  return ((a % m) + m) % m;
}

/**
 * Lage der zwei Schwaden-Oktaven für die aktuelle Kartenansicht (Mitte, Zoom, Schirmgröße
 * in CSS-Pixeln, Zeit in Sekunden). Muster-Ursprung = Welt-Ursprung, auf eine Kachel
 * reduziert (sonst verlöre die GPU bei Zoom 19 die Genauigkeit).
 */
export function mistLayers(center: [number, number], zoom: number, w: number, h: number, t: number): MistLayer[] {
  const [mx, my] = mercator(center[0], center[1]);
  const worldSize = 512 * 2 ** zoom;
  const f = zoom - Math.floor(zoom);
  // Texturkoordinate eines Weltpunkts = Welt-Pixel / scale − Treiben: innerhalb einer
  // Zoomstufe fest an der Welt; an der Grenze löst die kleinere Oktave die größere mit
  // exakt demselben Bild ab (Deckkraft 1 ↔ 0).
  const layer = (scale: number, alpha: number): MistLayer => {
    const period = FOG_TEX * scale;
    const ox = w / 2 - mx * worldSize + DRIFT.x * t * scale;
    const oy = h / 2 - my * worldSize + DRIFT.y * t * scale;
    return { scale, tx: mod(ox, period), ty: mod(oy, period), alpha };
  };
  return [layer(BASE_SCALE * 2 ** f, 1 - f), layer(BASE_SCALE * 2 ** (f - 1), f)];
}
