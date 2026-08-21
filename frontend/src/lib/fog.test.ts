import { describe, expect, it } from "vitest";
import { fogFeature } from "./fog";

const COVER: [number, number, number, number] = [-10, -10, 20, 20];

function holesOf(explored: Set<string>) {
  const f = fogFeature(explored, COVER);
  return f.geometry.coordinates.slice(1); // [0] ist der Außenring
}

describe("fogFeature — ein robustes Rechteck-Loch je erkundeter Kachel", () => {
  it("eine Kachel → ein rechteckiges Loch (4 Ecken + Schluss)", () => {
    const holes = holesOf(new Set(["100,100"]));
    expect(holes).toHaveLength(1);
    expect(holes[0]).toHaveLength(5);
  });

  it("N Kacheln → N Löcher (keine Vereinigung, die Bereiche verschlucken kann)", () => {
    const holes = holesOf(new Set(["100,100", "101,100", "100,101", "101,101"]));
    expect(holes).toHaveLength(4);
    for (const h of holes) expect(h).toHaveLength(5);
  });

  it("nur über Eck berührende Kacheln bleiben beide erhalten", () => {
    // Genau der „Pinch"-Fall, an dem die Vereinigung Bereiche verlor.
    const holes = holesOf(new Set(["100,100", "101,101"]));
    expect(holes).toHaveLength(2);
  });

  it("leere Menge → keine Löcher", () => {
    expect(holesOf(new Set())).toHaveLength(0);
  });
});
