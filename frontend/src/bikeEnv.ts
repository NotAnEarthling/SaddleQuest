// Studio-Umgebung für die Spiegelungen am Rad (Lack unter Klarlack, Alu, Carbon) — ohne sie
// spiegeln Metallflächen nur die drei Richtungslichter und wirken schwarz bzw. lila.
// Rein prozedural (kein Bild-Download, kein Renderer nötig): ein kleines Equirect-Bild, das
// three.js beim ersten Zeichnen selbst zu einer PMREM-Umgebung vorfiltert. Nur die Materialien
// des Rads bekommen es (avatar3dLoader.ts) — Figur und Kleidung bleiben unverändert.

export const ENV_W = 128;
export const ENV_H = 64;

type RGB = [number, number, number];

// Linear-HDR (1 = Weiß): die Softboxen sind deutlich heller als der Himmel — so entstehen
// die klaren Glanzkanten auf Lack und Alu wie im Fotostudio.
const ZENITH: RGB = [0.55, 0.6, 0.72];
const HORIZON: RGB = [0.16, 0.17, 0.21];
const GROUND: RGB = [0.025, 0.027, 0.034];
const KEY: RGB = [4.0, 3.85, 3.6]; // warmes Hauptlicht (wie directionalLight #fff2e6 in Avatar3D)
const RIM: RGB = [0.8, 1.9, 2.4]; // kühles Kantenlicht (App-Akzent #34d9ff)
const FILL: RGB = [1.35, 1.35, 1.4]; // große Aufheller links/rechts — das Rad wird meist von der Seite gesehen

function mix(a: RGB, b: RGB, t: number): RGB {
  return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
}

/** Weiche Lichtfläche: 1 in der Mitte (Azimut az, Höhe el, Radian), weich auslaufend. */
function softbox(lon: number, lat: number, az: number, el: number, wAz: number, wEl: number): number {
  let d = lon - az;
  d = Math.atan2(Math.sin(d), Math.cos(d));
  const x = Math.abs(d) / wAz;
  const y = Math.abs(lat - el) / wEl;
  const r = Math.max(x, y); // eckig wie eine Softbox
  return r >= 1 ? 0 : 1 - r * r * r;
}

/**
 * RGBA-Pixel (linear, Float, Zeile 0 = unten wie bei THREE.DataTexture) eines Equirect-Studios:
 * Himmel-Verlauf, dunkler Boden, große Softbox oben, Aufheller seitlich, schmales Kantenlicht hinten.
 * Längengrad wie three.js equirect: u = atan2(z, x) / 2π + 0.5.
 */
export function studioEnvPixels(w = ENV_W, h = ENV_H): Float32Array {
  const out = new Float32Array(w * h * 4);
  for (let row = 0; row < h; row++) {
    const lat = ((row + 0.5) / h - 0.5) * Math.PI; // −π/2 unten … +π/2 oben
    for (let col = 0; col < w; col++) {
      const lon = ((col + 0.5) / w - 0.5) * 2 * Math.PI;
      let c: RGB =
        lat >= 0 ? mix(HORIZON, ZENITH, Math.pow(lat / (Math.PI / 2), 0.6)) : mix(HORIZON, GROUND, Math.min(1, -lat / 0.35));
      // Hauptlicht aus Richtung (1.2, 2.2, 1.6) → Azimut atan2(1.6, 1.2), Höhe ~48°
      const key = softbox(lon, lat, Math.atan2(1.6, 1.2), 0.75, 0.75, 0.42);
      if (key > 0) c = mix(c, KEY, key);
      // Aufheller auf beiden Seiten des Rads (±Z in three.js = links/rechts vom Rad)
      for (const az of [Math.PI / 2, -Math.PI / 2]) {
        const f = softbox(lon, lat, az, 0.18, 0.95, 0.38);
        if (f > 0) c = mix(c, FILL, f * 0.9);
      }
      const rim = softbox(lon, lat, Math.atan2(-1.2, -1.8), 0.35, 0.35, 0.2);
      if (rim > 0) c = mix(c, RIM, rim * 0.8);
      const i = (row * w + col) * 4;
      out[i] = c[0];
      out[i + 1] = c[1];
      out[i + 2] = c[2];
      out[i + 3] = 1;
    }
  }
  return out;
}
