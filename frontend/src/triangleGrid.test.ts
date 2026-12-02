import * as THREE from "three";
import { describe, expect, it } from "vitest";
import { TriangleGrid } from "./triangleGrid";

// Ein Quadrat (zwei Dreiecke) bei z = 0.1, 20 cm groß — über mehrere Gitterzellen verteilt.
const quad = {
  pos: [-0.1, -0.1, 0.1, 0.1, -0.1, 0.1, 0.1, 0.1, 0.1, -0.1, 0.1, 0.1],
  index: [0, 1, 2, 0, 2, 3],
};
const up = new THREE.Vector3(0, 0, 1);

describe("TriangleGrid", () => {
  it("trifft das Dreieck innerhalb der Reichweite und liefert den Abstand", () => {
    const g = new TriangleGrid([quad]);
    expect(g.nearest(new THREE.Vector3(0.05, 0.03, 0.08), up, 0.05)).toBeCloseTo(0.02, 6);
  });

  it("zu kurz, falsche Richtung oder daneben: kein Treffer", () => {
    const g = new TriangleGrid([quad]);
    expect(g.nearest(new THREE.Vector3(0, 0, 0.0), up, 0.05)).toBeNull();
    expect(g.nearest(new THREE.Vector3(0, 0, 0.08), up.clone().negate(), 0.05)).toBeNull();
    expect(g.nearest(new THREE.Vector3(0.3, 0, 0.08), up, 0.05)).toBeNull();
  });

  it("trifft auch die Rückseite (Stoff ist doppelseitig) und nimmt das nächste Dreieck", () => {
    const far = { pos: quad.pos.map((v, i) => (i % 3 === 2 ? 0.13 : v)), index: quad.index };
    const g = new TriangleGrid([far, quad]);
    expect(g.nearest(new THREE.Vector3(0, 0, 0.15), up.clone().negate(), 0.05)).toBeCloseTo(0.02, 6);
  });

  it("stimmt mit three.js' Raycaster überein (Zufallsstrahlen)", () => {
    const g = new TriangleGrid([quad]);
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.Float32BufferAttribute(quad.pos, 3));
    geo.setIndex(quad.index);
    const mesh = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ side: THREE.DoubleSide }));
    const rc = new THREE.Raycaster();
    let seed = 7;
    const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647) * 2 - 1;
    for (let i = 0; i < 200; i++) {
      const o = new THREE.Vector3(rnd() * 0.15, rnd() * 0.15, 0.1 + rnd() * 0.05);
      const d = new THREE.Vector3(rnd(), rnd(), rnd()).normalize();
      rc.set(o, d);
      rc.far = 0.05;
      const ref = rc.intersectObject(mesh)[0]?.distance ?? null;
      const got = g.nearest(o, d, 0.05);
      if (ref === null) expect(got).toBeNull();
      else expect(got).toBeCloseTo(ref, 5);
    }
  });
});
