import { describe, expect, it } from "vitest";
import { fogFeature } from "./fog";

// Der abzudeckende Bereich ist für diese Tests egal (nur der Außenring); wir
// prüfen die ausgestanzten Löcher = die vereinten erkundeten Flächen.
const COVER: [number, number, number, number] = [-10, -10, 20, 20];

function holesOf(explored: Set<string>) {
  const f = fogFeature(explored, COVER);
  return f.geometry.coordinates.slice(1); // [0] ist der Außenring
}

describe("fogFeature — Kachel-Vereinigung (keine Nähte zwischen erkundeten Feldern)", () => {
  it("eine Kachel → ein rechteckiges Loch", () => {
    const holes = holesOf(new Set(["100,100"]));
    expect(holes).toHaveLength(1);
    // 4 Ecken + Schluss-Duplikat.
    expect(holes[0]).toHaveLength(5);
  });

  it("zwei waagerecht benachbarte Kacheln → EIN Loch, keine innere Kante", () => {
    const holes = holesOf(new Set(["100,100", "101,100"]));
    expect(holes).toHaveLength(1);
    // Verschmolzen zu einem Rechteck (2×1) → wieder nur 4 Ecken, keine Naht.
    expect(holes[0]).toHaveLength(5);
  });

  it("2×2-Block → EIN Loch mit nur 4 Ecken", () => {
    const holes = holesOf(new Set(["100,100", "101,100", "100,101", "101,101"]));
    expect(holes).toHaveLength(1);
    expect(holes[0]).toHaveLength(5);
  });

  it("zwei getrennte Kacheln → zwei Löcher", () => {
    const holes = holesOf(new Set(["100,100", "200,200"]));
    expect(holes).toHaveLength(2);
  });

  it("L-Form bleibt EIN zusammenhängendes Loch", () => {
    // Drei Kacheln in L-Anordnung — ein Rand-Ring, aber mit Knick (6 Ecken).
    const holes = holesOf(new Set(["100,100", "101,100", "100,101"]));
    expect(holes).toHaveLength(1);
    // Sechs Ecken + Schluss-Duplikat.
    expect(holes[0]).toHaveLength(7);
  });

  it("leere Menge → keine Löcher", () => {
    expect(holesOf(new Set())).toHaveLength(0);
  });
});
