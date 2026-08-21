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
// Kacheln, jede als eigenes, unabhängiges Quadrat.
//
// GRÖBER BEIM RAUSZOOMEN: Bei AREA_ZOOM (14) ist eine Kachel ~1,5 km. Weit
// draußen umfasst der Ausschnitt zu viele davon, um sie einzeln zu vernebeln —
// dann fasst fogTilesFeature sie zu gröberen Kacheln zusammen (eine grobe Kachel
// gilt als erkundet, sobald IRGENDEINE ihrer feinen Kacheln erkundet ist). So
// bleibt der Nebel bei jedem Zoom sichtbar und die Quadrat-Zahl beschränkt.

export const AREA_ZOOM = 14;

function tileLon(x: number, z: number): number {
  return (x / 2 ** z) * 360 - 180;
}
function tileLat(y: number, z: number): number {
  const n = Math.PI - (2 * Math.PI * y) / 2 ** z;
  return (180 / Math.PI) * Math.atan(0.5 * (Math.exp(n) - Math.exp(-n)));
}

/** (x,y)-Slippy-Kachel einer Koordinate bei Zoom z (Standard-OSM-Formel). */
export function lonLatToTile(lon: number, lat: number, z: number = AREA_ZOOM): [number, number] {
  const n = 2 ** z;
  const x = Math.floor(((lon + 180) / 360) * n);
  const latR = (lat * Math.PI) / 180;
  const y = Math.floor(((1 - Math.asinh(Math.tan(latR)) / Math.PI) / 2) * n);
  const clamp = (v: number) => Math.max(0, Math.min(n - 1, v));
  return [clamp(x), clamp(y)];
}

/** Obergrenze an Nebel-Quadraten je Bild — darunter drückt fogTilesFeature die
 * Zoomstufe der Nebelkacheln so weit herunter, bis es passt. */
const MAX_FOG_TILES = 6000;

export interface LngLatBox {
  west: number;
  south: number;
  east: number;
  north: number;
}

/**
 * Nebel als ein Quadrat je UNERKUNDETER Kachel im sichtbaren Bereich, mit
 * automatisch gröberen Kacheln beim Rauszoomen.
 * @param explored Menge "x,y" ERKUNDETER Slippy-Kacheln bei AREA_ZOOM (vom Server)
 * @param box sichtbarer Bereich (bereits gepuffert) in Längen-/Breitengrad
 * @param mapZoom aktueller Karten-Zoom — bestimmt die Nebel-Kachel-Zoomstufe
 */
export function fogTilesFeature(
  explored: Set<string>,
  box: LngLatBox,
  mapZoom: number,
): GeoJSON.Feature<GeoJSON.MultiPolygon> {
  // Startzoom für die Nebelkacheln: nah an der Kartenzoomstufe, aber nie feiner
  // als die Datengrundlage (AREA_ZOOM). Danach so lange vergröbern, bis die Zahl
  // der Quadrate unter dem Deckel liegt.
  let fogZoom = Math.min(AREA_ZOOM, Math.max(1, Math.floor(mapZoom) + 1));
  let range = tileRange(box, fogZoom);
  while (fogZoom > 1 && tileCount(range) > MAX_FOG_TILES) {
    fogZoom -= 1;
    range = tileRange(box, fogZoom);
  }

  // Erkundete Felder auf die (evtl. gröbere) Nebel-Zoomstufe herunterrechnen:
  // eine grobe Kachel ist erkundet, sobald eine ihrer feinen Kacheln erkundet ist.
  const shift = AREA_ZOOM - fogZoom; // ≥ 0
  const exploredAtFog = new Set<string>();
  for (const key of explored) {
    const comma = key.indexOf(",");
    const x = +key.slice(0, comma) >> shift;
    const y = +key.slice(comma + 1) >> shift;
    exploredAtFog.add(`${x},${y}`);
  }

  const polys: number[][][][] = [];
  if (tileCount(range) <= MAX_FOG_TILES) {
    for (let x = range.xMin; x <= range.xMax; x++) {
      const lonW = tileLon(x, fogZoom);
      const lonE = tileLon(x + 1, fogZoom);
      for (let y = range.yMin; y <= range.yMax; y++) {
        if (exploredAtFog.has(`${x},${y}`)) continue; // erkundet → kein Nebel
        const latN = tileLat(y, fogZoom);
        const latS = tileLat(y + 1, fogZoom);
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

interface TileRange {
  xMin: number;
  yMin: number;
  xMax: number;
  yMax: number;
}

function tileRange(box: LngLatBox, z: number): TileRange {
  const [xMin, yMin] = lonLatToTile(box.west, box.north, z); // y wächst nach Süden
  const [xMax, yMax] = lonLatToTile(box.east, box.south, z);
  return { xMin, yMin, xMax, yMax };
}

function tileCount(r: TileRange): number {
  return Math.max(0, r.xMax - r.xMin + 1) * Math.max(0, r.yMax - r.yMin + 1);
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
