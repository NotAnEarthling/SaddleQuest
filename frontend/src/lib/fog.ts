// Fog of War für MapLibre (§10.1): ein großes Deck-Polygon über dem Ausschnitt,
// aus dem die ERKUNDETEN Felder als Löcher ausgestanzt werden — die Karte scheint
// dort durch, der Rest bleibt vernebelt. Vektor-nativ (fill-Layer), kippt mit der
// 3D-Kamera flach auf dem Boden mit.
//
// Erkundete Felder kommen vom Server (listAreas) als (x,y)-Slippy-Kacheln bei
// AREA_ZOOM (=14, muss zum Backend passen).
//
// Bewusst EIN Loch PRO Kachel (robuste Rechtecke), nicht zu Flächen vereint: Die
// Vereinigung erzeugte an „Pinch"-Punkten (Kacheln, die sich nur über Eck
// berühren) selbstüberschneidende Ringe, die der Tessellierer nicht füllen kann —
// dann blieben ganze erkundete Bereiche vernebelt. Der Renderer setzt kantengleiche
// Nachbar-Löcher ohnehin nahtlos aneinander (kein Streifen dazwischen); Lücken auf
// Diagonalen verhindert bereits die Segment-Interpolation im Backend
// (core/areas.tiles_covering_path). Deckung schlägt Cleverness (§3).

const AREA_ZOOM = 14;

function tileLon(x: number, z: number): number {
  return (x / 2 ** z) * 360 - 180;
}
function tileLat(y: number, z: number): number {
  const n = Math.PI - (2 * Math.PI * y) / 2 ** z;
  return (180 / Math.PI) * Math.atan(0.5 * (Math.exp(n) - Math.exp(-n)));
}

/** Fester, weltgroßer Deckel (Web-Mercator-Grenzen), knapp innerhalb der
 * Datumsgrenze, damit das Polygon eindeutig „die ganze Welt" meint. Der Nebel
 * muss beim Zoomen NICHT neu dimensioniert werden — seine Kante taucht nie im
 * Bild auf, egal wie weit man raus- oder reinzoomt. */
export const WORLD_COVER: [number, number, number, number] = [-179.999, -85.06, 179.999, 85.06];

/**
 * Deck-Polygon mit einem rechteckigen Loch je erkundeter Kachel.
 * @param explored Menge "x,y" (Slippy-Kacheln bei AREA_ZOOM)
 * @param cover [west, süd, ost, nord] — der abzudeckende Bereich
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
