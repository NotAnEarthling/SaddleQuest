// Fog of War für MapLibre (§10.1): ein großes Deck-Polygon über dem Ausschnitt,
// aus dem die ERKUNDETEN Felder als Löcher ausgestanzt werden — die Karte scheint
// dort durch, der Rest bleibt vernebelt. Vektor-nativ (fill-Layer), kippt mit der
// 3D-Kamera flach auf dem Boden mit.
//
// Erkundete Felder kommen vom Server (listAreas) als (x,y)-Slippy-Kacheln bei
// AREA_ZOOM (=14, muss zum Backend passen).

const AREA_ZOOM = 14;

function tileLon(x: number, z: number): number {
  return (x / 2 ** z) * 360 - 180;
}
function tileLat(y: number, z: number): number {
  const n = Math.PI - (2 * Math.PI * y) / 2 ** z;
  return (180 / Math.PI) * Math.atan(0.5 * (Math.exp(n) - Math.exp(-n)));
}

/**
 * Deck-Polygon mit Löchern für die erkundeten Felder.
 * @param explored Menge "x,y" (Slippy-Kacheln bei AREA_ZOOM)
 * @param cover [west, süd, ost, nord] — der abzudeckende Bereich (großzügig)
 */
export function fogFeature(
  explored: Set<string>,
  cover: [number, number, number, number],
): GeoJSON.Feature<GeoJSON.Polygon> {
  const [w, s, e, n] = cover;
  // Außenring im Uhrzeigersinn.
  const outer: number[][] = [
    [w, s],
    [e, s],
    [e, n],
    [w, n],
    [w, s],
  ];
  const holes: number[][][] = [];
  for (const key of explored) {
    const comma = key.indexOf(",");
    const tx = +key.slice(0, comma);
    const ty = +key.slice(comma + 1);
    const lonW = tileLon(tx, AREA_ZOOM);
    const lonE = tileLon(tx + 1, AREA_ZOOM);
    const latN = tileLat(ty, AREA_ZOOM);
    const latS = tileLat(ty + 1, AREA_ZOOM);
    // Loch gegen den Uhrzeigersinn (GeoJSON-Konvention für innere Ringe).
    holes.push([
      [lonW, latS],
      [lonW, latN],
      [lonE, latN],
      [lonE, latS],
      [lonW, latS],
    ]);
  }
  return {
    type: "Feature",
    properties: {},
    geometry: { type: "Polygon", coordinates: [outer, ...holes] },
  };
}

/** Leerer Nebel (nichts abgedeckt) — zum Ausblenden vor der Aufnahmeprüfung. */
export function emptyFog(): GeoJSON.Feature<GeoJSON.Polygon> {
  return { type: "Feature", properties: {}, geometry: { type: "Polygon", coordinates: [] } };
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
