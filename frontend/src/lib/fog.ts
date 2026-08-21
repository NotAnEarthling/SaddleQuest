// Fog of War für MapLibre (§10.1): unerkundete Felder werden vernebelt, erkundete
// zeigen die Karte klar. Vektor-nativ (fill-Layer), kippt mit der 3D-Kamera flach
// auf dem Boden mit.
//
// Erkundete Felder kommen vom Server (listAreas) als (x,y)-Slippy-Kacheln bei
// AREA_ZOOM (=14, muss zum Backend passen).
//
// ENTSCHEIDEND — warum EIN Quadrat pro UNERKUNDETER Kachel statt „ein Deckel mit
// Löchern": Früher war der Nebel ein großes Polygon, aus dem jede ERKUNDETE Kachel
// als Loch gestanzt wurde. Bei hunderten benachbarten Löchern, die sich Kanten
// teilen, verschluckt der Tessellierer (earcut) gelegentlich einzelne Löcher — die
// blieben dann als Nebel-Fragment mitten in einer voll erkundeten Fläche stehen.
// Umgekehrt gedacht gibt es das Problem nicht: Wir zeichnen NUR die unerkundeten
// Kacheln, jede als eigenes, unabhängiges Quadrat. Erkundete Kacheln bekommen gar
// kein Quadrat — es kann also nichts „verschluckt" werden. Benachbarte Nebel-
// Quadrate kacheln die Fläche sauber, ohne Löcher, ohne earcut-Brücken.

const AREA_ZOOM = 14;

function tileLon(x: number, z: number): number {
  return (x / 2 ** z) * 360 - 180;
}
function tileLat(y: number, z: number): number {
  const n = Math.PI - (2 * Math.PI * y) / 2 ** z;
  return (180 / Math.PI) * Math.atan(0.5 * (Math.exp(n) - Math.exp(-n)));
}

/** (x,y)-Slippy-Kachel einer Koordinate bei AREA_ZOOM — passend zum Backend. */
export function lonLatToTile(lon: number, lat: number): [number, number] {
  const n = 2 ** AREA_ZOOM;
  const x = Math.floor(((lon + 180) / 360) * n);
  const latR = (lat * Math.PI) / 180;
  const y = Math.floor(((1 - Math.asinh(Math.tan(latR)) / Math.PI) / 2) * n);
  const clamp = (v: number) => Math.max(0, Math.min(n - 1, v));
  return [clamp(x), clamp(y)];
}

/** Obergrenze an Nebel-Quadraten: Beim starken Rauszoomen umfasst der sichtbare
 * Bereich zu viele AREA-Kacheln, um sie einzeln zu vernebeln. Dann lieber gar
 * kein Nebel (der Spieler ist eh weit draußen) als das Gerät lahmlegen. */
const MAX_FOG_TILES = 12000;

export interface TileRange {
  xMin: number;
  yMin: number;
  xMax: number;
  yMax: number;
}

/**
 * Nebel als ein Quadrat je UNERKUNDETER Kachel im sichtbaren Kachelbereich.
 * @param explored Menge "x,y" (erkundete Slippy-Kacheln bei AREA_ZOOM)
 * @param range sichtbarer Kachelbereich (inkl. Rand-Puffer), aus den Kartengrenzen
 */
export function fogTilesFeature(
  explored: Set<string>,
  range: TileRange,
): GeoJSON.Feature<GeoJSON.MultiPolygon> {
  const width = range.xMax - range.xMin + 1;
  const height = range.yMax - range.yMin + 1;
  const polys: number[][][][] = [];
  if (width > 0 && height > 0 && width * height <= MAX_FOG_TILES) {
    for (let x = range.xMin; x <= range.xMax; x++) {
      const lonW = tileLon(x, AREA_ZOOM);
      const lonE = tileLon(x + 1, AREA_ZOOM);
      for (let y = range.yMin; y <= range.yMax; y++) {
        if (explored.has(`${x},${y}`)) continue; // erkundet → kein Nebel
        const latN = tileLat(y, AREA_ZOOM);
        const latS = tileLat(y + 1, AREA_ZOOM);
        polys.push([
          [
            [lonW, latS],
            [lonE, latS],
            [lonE, latN],
            [lonW, latN],
            [lonW, latS],
          ],
        ]);
      }
    }
  }
  return { type: "Feature", properties: {}, geometry: { type: "MultiPolygon", coordinates: polys } };
}

/** Leerer Nebel (nichts vernebelt) — zum Ausblenden vor der Aufnahmeprüfung. */
export function emptyFog(): GeoJSON.Feature<GeoJSON.MultiPolygon> {
  return { type: "Feature", properties: {}, geometry: { type: "MultiPolygon", coordinates: [] } };
}

/** Geodätischer Kreis als Linien-GeoJSON (für den Entdecken-Radius). */
export function circleFeature(
  center: [number, number], // [lon, lat]
  radiusM: number,
  points = 64,
): GeoJSON.Feature<GeoJSON.LineString> {
  const [lon, lat] = center;
  const coords: number[][] = [];
  const latR = (lat * Math.PI) / 180;
  const dLat = (radiusM / 6378137) * (180 / Math.PI);
  const dLon = dLat / Math.cos(latR);
  for (let i = 0; i <= points; i++) {
    const a = (i / points) * 2 * Math.PI;
    coords.push([lon + dLon * Math.cos(a), lat + dLat * Math.sin(a)]);
  }
  return { type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: coords } };
}
