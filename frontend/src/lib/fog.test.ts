import { describe, expect, it } from "vitest";
import { fogTilesFeature, lonLatToTile, type TileRange } from "./fog";

// Ein kleiner Kachelbereich, in dem wir gezielt einzelne Kacheln als erkundet
// markieren und prüfen, dass GENAU die übrigen vernebelt werden.
function fogCount(explored: Set<string>, range: TileRange): number {
  return fogTilesFeature(explored, range).geometry.coordinates.length;
}

describe("fogTilesFeature — ein Quadrat je unerkundeter Kachel (keine Löcher)", () => {
  const range: TileRange = { xMin: 100, yMin: 100, xMax: 102, yMax: 102 }; // 3×3 = 9

  it("nichts erkundet → jede Kachel vernebelt", () => {
    expect(fogCount(new Set(), range)).toBe(9);
  });

  it("eine erkundete Kachel → ein Quadrat weniger", () => {
    expect(fogCount(new Set(["101,101"]), range)).toBe(8);
  });

  it("erkundete Kacheln erzeugen KEINEN Nebel (kein 'verschlucktes Loch')", () => {
    // Ein voll erkundeter 3×3-Block → gar kein Nebel. Das ist genau der Fall, der
    // mit der Loch-Stanz-Methode Fragmente hinterließ.
    const explored = new Set<string>();
    for (let x = 100; x <= 102; x++) for (let y = 100; y <= 102; y++) explored.add(`${x},${y}`);
    expect(fogCount(explored, range)).toBe(0);
  });

  it("jedes Nebel-Quadrat ist ein geschlossenes Rechteck (5 Punkte)", () => {
    const polys = fogTilesFeature(new Set(), range).geometry.coordinates;
    for (const poly of polys) expect(poly[0]).toHaveLength(5);
  });

  it("bei zu großem Bereich wird kein Nebel gebaut (Performance-Deckel)", () => {
    const huge: TileRange = { xMin: 0, yMin: 0, xMax: 300, yMax: 300 }; // 90601 > Deckel
    expect(fogCount(new Set(), huge)).toBe(0);
  });

  it("lonLatToTile trifft die bekannte Berlin-Kachel z14/8802/5373", () => {
    expect(lonLatToTile(13.405, 52.52)).toEqual([8802, 5373]);
  });
});
