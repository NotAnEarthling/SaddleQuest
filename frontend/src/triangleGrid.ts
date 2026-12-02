// Kurze Strahlen gegen viele Dreiecke (avatar3dLoader.hideCoveredSkin): die Dreiecke liegen
// in einem Würfelgitter, ein Strahl prüft nur die Zellen entlang seiner Strecke. Ohne Gitter
// wuchs der Aufbau des Avatars linear mit der Feinheit der Kleidung (hochaufgelöstes Trikot,
// 12× Flächen: 20 → 200 ms, gemessen 02.12.2026).
import * as THREE from "three";

export interface TriangleSource {
  /** x, y, z je Punkt */
  pos: ArrayLike<number>;
  /** je Dreieck drei Punkt-Indizes; null = Punkte sind schon in Dreiecks-Reihenfolge */
  index: ArrayLike<number> | null;
}

export class TriangleGrid {
  private readonly cells = new Map<string, number[]>();
  private readonly tris: Float32Array; // je Dreieck 9 Werte (a, b, c)
  private readonly a = new THREE.Vector3();
  private readonly b = new THREE.Vector3();
  private readonly c = new THREE.Vector3();
  private readonly hit = new THREE.Vector3();
  private readonly ray = new THREE.Ray();

  constructor(
    sources: TriangleSource[],
    private readonly cell = 0.04,
  ) {
    const all: number[] = [];
    for (const { pos, index } of sources) {
      const n = index ? index.length : pos.length / 3;
      for (let i = 0; i < n; i++) {
        const v = index ? index[i] : i;
        all.push(pos[v * 3], pos[v * 3 + 1], pos[v * 3 + 2]);
      }
    }
    this.tris = new Float32Array(all);
    for (let t = 0; t < all.length / 9; t++) {
      const o = t * 9;
      const lo = [0, 1, 2].map((k) => Math.floor(Math.min(all[o + k], all[o + 3 + k], all[o + 6 + k]) / cell));
      const hi = [0, 1, 2].map((k) => Math.floor(Math.max(all[o + k], all[o + 3 + k], all[o + 6 + k]) / cell));
      for (let x = lo[0]; x <= hi[0]; x++)
        for (let y = lo[1]; y <= hi[1]; y++)
          for (let z = lo[2]; z <= hi[2]; z++) {
            const key = `${x},${y},${z}`;
            const list = this.cells.get(key);
            if (list) list.push(t);
            else this.cells.set(key, [t]);
          }
    }
  }

  /** Abstand zum nächsten Dreieck auf origin + dir·s mit 0 ≤ s ≤ far (Vorder- und Rückseite);
   *  null, wenn keins getroffen wird. dir muss normiert sein. */
  nearest(origin: THREE.Vector3, dir: THREE.Vector3, far: number): number | null {
    const { cell } = this;
    const end = (k: number) => origin.getComponent(k) + dir.getComponent(k) * far;
    const lo = [0, 1, 2].map((k) => Math.floor(Math.min(origin.getComponent(k), end(k)) / cell));
    const hi = [0, 1, 2].map((k) => Math.floor(Math.max(origin.getComponent(k), end(k)) / cell));
    this.ray.set(origin, dir);
    const seen = new Set<number>();
    let best: number | null = null;
    for (let x = lo[0]; x <= hi[0]; x++)
      for (let y = lo[1]; y <= hi[1]; y++)
        for (let z = lo[2]; z <= hi[2]; z++) {
          for (const t of this.cells.get(`${x},${y},${z}`) ?? []) {
            if (seen.has(t)) continue;
            seen.add(t);
            this.a.fromArray(this.tris, t * 9);
            this.b.fromArray(this.tris, t * 9 + 3);
            this.c.fromArray(this.tris, t * 9 + 6);
            if (!this.ray.intersectTriangle(this.a, this.b, this.c, false, this.hit)) continue;
            const d = this.hit.distanceTo(origin);
            if (d <= far && (best === null || d < best)) best = d;
          }
        }
    return best;
  }
}
