import { describe, expect, it } from "vitest";
import { fogTilesFeature, lonLatToTile, type LngLatBox } from "./fog";

// Ein kleiner Ausschnitt bei feiner Zoomstufe (14), in dem eine AREA-Kachel
// ~1,5 km groß ist. Wir markieren gezielt Kacheln als erkundet und prüfen die
// Zahl der Nebel-Quadrate.
function fogCount(explored: Set<string>, box: LngLatBox, mapZoom: number): number {
  return fogTilesFeature(explored, box, mapZoom).geometry.coordinates.length;
}

// Winziger Kasten um eine bekannte z14-Kachel (Berlin 8802/5373) — bei mapZoom 14
// deckt er nur wenige AREA-Kacheln ab.
const berlinTile = lonLatToTile(13.405, 52.52); // [8802, 5373]
const smallBox: LngLatBox = { west: 13.4, south: 52.51, east: 13.42, north: 52.53 };

describe("fogTilesFeature — ein Quadrat je unerkundeter Kachel (keine Löcher)", () => {
  it("erkundete Kachel erzeugt dort KEINEN Nebel", () => {
    const all = fogCount(new Set(), smallBox, 14);
    const withOne = fogCount(new Set([`${berlinTile[0]},${berlinTile[1]}`]), smallBox, 14);
    expect(all).toBeGreaterThan(0);
    expect(withOne).toBe(all - 1);
  });

  it("jedes Nebel-Quadrat ist ein geschlossenes Rechteck (5 Punkte)", () => {
    const polys = fogTilesFeature(new Set(), smallBox, 14).geometry.coordinates;
    for (const poly of polys) expect(poly[0]).toHaveLength(5);
  });

  it("beim Rauszoomen bleibt Nebel sichtbar (gröbere Kacheln, keine leere Fläche)", () => {
    // Sehr großer Ausschnitt (halbe Welt) bei kleinem Zoom: mit fester feiner
    // Zoomstufe kämen Millionen Quadrate — die Vergröberung hält es beschränkt und
    // liefert TROTZDEM Nebel (nicht null).
    const bigBox: LngLatBox = { west: -40, south: 10, east: 40, north: 60 };
    const n = fogCount(new Set(), bigBox, 3);
    expect(n).toBeGreaterThan(0);
    expect(n).toBeLessThanOrEqual(6000);
  });

  it("grobe Kachel gilt als erkundet, sobald eine feine darin erkundet ist", () => {
    // Beim Rauszoomen wird die feine Berlin-Kachel auf eine grobe heruntergerechnet;
    // ist sie erkundet, fehlt an ihrer Stelle der (grobe) Nebel.
    const box: LngLatBox = { west: 12.8, south: 52.2, east: 14.0, north: 52.9 };
    const all = fogCount(new Set(), box, 9);
    const withOne = fogCount(new Set([`${berlinTile[0]},${berlinTile[1]}`]), box, 9);
    expect(withOne).toBe(all - 1);
  });

  it("lonLatToTile trifft die bekannte Berlin-Kachel z14/8802/5373", () => {
    expect(lonLatToTile(13.405, 52.52)).toEqual([8802, 5373]);
  });
});
