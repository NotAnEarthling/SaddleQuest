import { describe, expect, it } from "vitest";
import { FOG_TEX, fogDensity, mercator, mistLayers, mistPixels } from "./fogNoise";

describe("fogDensity", () => {
  const size = 64;
  const d = fogDensity(size);
  it("liegt in 0..1 und ist nicht flach", () => {
    let lo = 1;
    let hi = 0;
    for (const v of d) {
      lo = Math.min(lo, v);
      hi = Math.max(hi, v);
    }
    expect(lo).toBeGreaterThanOrEqual(0);
    expect(hi).toBeLessThanOrEqual(1);
    expect(hi - lo).toBeGreaterThan(0.3);
  });
  it("ist nahtlos kachelbar (Ränder gehen weich ineinander über)", () => {
    // Nachbarn über die Kante sind so ähnlich wie Nachbarn mitten im Bild
    const at = (x: number, y: number) => d[((y + size) % size) * size + ((x + size) % size)];
    let edge = 0;
    let inner = 0;
    for (let y = 0; y < size; y++) {
      edge += Math.abs(at(size - 1, y) - at(0, y));
      inner += Math.abs(at(31, y) - at(32, y));
    }
    expect(edge).toBeLessThan(inner * 2 + 0.5);
  });
  it("ist deterministisch", () => {
    expect(fogDensity(16)).toEqual(fogDensity(16));
  });
});

describe("mistPixels", () => {
  it("liefert RGBA mit Lücken und Schwaden", () => {
    const px = mistPixels(64);
    expect(px.length).toBe(64 * 64 * 4);
    const alphas = Array.from({ length: 64 * 64 }, (_, i) => px[i * 4 + 3]);
    expect(Math.min(...alphas)).toBe(0);
    expect(Math.max(...alphas)).toBeGreaterThan(60);
  });
});

describe("mistLayers", () => {
  const c: [number, number] = [13.06, 52.4];
  it("Deckkraft der beiden Oktaven ergibt zusammen 1", () => {
    for (const z of [3, 12.25, 14.5, 18.99]) {
      const [a, b] = mistLayers(c, z, 400, 800, 10);
      expect(a.alpha + b.alpha).toBeCloseTo(1, 9);
    }
  });
  it("Ablösung an ganzer Zoomstufe ist nahtlos", () => {
    const below = mistLayers(c, 14 - 1e-9, 400, 800, 42);
    const at = mistLayers(c, 14, 400, 800, 42);
    // Ende der Stufe 13: kleinere Oktave sichtbar … Anfang Stufe 14: größere, gleiche Lage
    const vis = (ls: typeof at) => ls.reduce((p, q) => (q.alpha > p.alpha ? q : p));
    const a = vis(below);
    const b = vis(at);
    expect(a.scale).toBeCloseTo(b.scale, 6);
    const per = FOG_TEX * b.scale;
    const dx = Math.abs(a.tx - b.tx) % per;
    const dy = Math.abs(a.ty - b.ty) % per;
    expect(Math.min(dx, per - dx)).toBeLessThan(1e-3);
    expect(Math.min(dy, per - dy)).toBeLessThan(1e-3);
  });
  it("zieht beim Verschieben mit der Karte mit", () => {
    const z = 15.3;
    const ws = 512 * 2 ** z;
    const [mx] = mercator(c[0], c[1]);
    const lon2 = ((mx + 10 / ws) * 360) - 180; // 10 Welt-Pixel nach Osten
    const a = mistLayers(c, z, 400, 800, 0)[0];
    const b = mistLayers([lon2, c[1]], z, 400, 800, 0)[0];
    const per = FOG_TEX * a.scale;
    expect(((a.tx - b.tx - 10) % per + per) % per).toBeCloseTo(0, 3);
  });
  it("Verschiebung bleibt innerhalb einer Kachel (GPU-Genauigkeit bei Zoom 19)", () => {
    for (const l of mistLayers(c, 19, 400, 800, 1e5)) {
      expect(l.tx).toBeGreaterThanOrEqual(0);
      expect(l.tx).toBeLessThan(FOG_TEX * l.scale);
    }
  });
});
