// Fog of War für MapLibre (§10.1): ein großes Deck-Polygon über dem Ausschnitt,
// aus dem die ERKUNDETEN Felder als Löcher ausgestanzt werden — die Karte scheint
// dort durch, der Rest bleibt vernebelt. Vektor-nativ (fill-Layer), kippt mit der
// 3D-Kamera flach auf dem Boden mit.
//
// Erkundete Felder kommen vom Server (listAreas) als (x,y)-Slippy-Kacheln bei
// AREA_ZOOM (=14, muss zum Backend passen).
//
// WICHTIG: Die erkundeten Kacheln werden VOR dem Ausstanzen zu zusammenhängenden
// Flächen VEREINT (Rand-Verfolgung übers Gitter). Früher war jede Kachel ein
// eigenes Rechteck-Loch — bei hunderten Löchern, die sich Kanten teilen, ließ der
// Tessellierer (earcut) an genau diesen geteilten Kanten haarfeine Nebelstreifen
// stehen. Das sah aus wie „Lücken zwischen zwei entdeckten Kacheln". Die
// Vereinigung entfernt alle inneren Kanten — es bleibt gar nichts mehr zum
// Durchscheinen.

const AREA_ZOOM = 14;

function tileLon(x: number, z: number): number {
  return (x / 2 ** z) * 360 - 180;
}
function tileLat(y: number, z: number): number {
  const n = Math.PI - (2 * Math.PI * y) / 2 ** z;
  return (180 / Math.PI) * Math.atan(0.5 * (Math.exp(n) - Math.exp(-n)));
}

/**
 * Vereint die erkundeten Gitter-Kacheln zu geschlossenen Rand-Ringen (in
 * Gitter-Koordinaten). Jede Kachelkante, deren Nachbar NICHT erkundet ist, ist
 * eine Randkante; die Randkanten werden zu Schleifen zusammengefügt. Ergebnis:
 * eine Handvoll großer Ringe statt tausender Einzelrechtecke, ohne innere Nähte.
 */
function mergeTilesToGridRings(explored: Set<string>): number[][][] {
  const has = (x: number, y: number) => explored.has(`${x},${y}`);
  // Gerichtete Randkanten, Innenseite konsequent rechts (Kachel im Uhrzeigersinn,
  // y wächst nach Süden). Map: Startecke "x,y" → Liste der Zielecken.
  const outgoing = new Map<string, number[][]>();
  const push = (sx: number, sy: number, ex: number, ey: number) => {
    const k = `${sx},${sy}`;
    const a = outgoing.get(k);
    if (a) a.push([ex, ey]);
    else outgoing.set(k, [[ex, ey]]);
  };
  for (const key of explored) {
    const c = key.indexOf(",");
    const x = +key.slice(0, c);
    const y = +key.slice(c + 1);
    if (!has(x, y - 1)) push(x, y, x + 1, y); // Nordkante  NW→NE
    if (!has(x + 1, y)) push(x + 1, y, x + 1, y + 1); // Ostkante   NE→SE
    if (!has(x, y + 1)) push(x + 1, y + 1, x, y + 1); // Südkante   SE→SW
    if (!has(x - 1, y)) push(x, y + 1, x, y); // Westkante  SW→NW
  }

  const rings: number[][][] = [];
  for (const startK of outgoing.keys()) {
    // Ein Startknoten kann mehrere ausgehende Kanten haben (Pinch-Punkte) →
    // solange welche übrig sind, jeweils eine neue Schleife von hier verfolgen.
    for (;;) {
      const startOuts = outgoing.get(startK);
      if (!startOuts || startOuts.length === 0) break;
      const comma = startK.indexOf(",");
      const sx = +startK.slice(0, comma);
      const sy = +startK.slice(comma + 1);
      const gridRing: number[][] = [[sx, sy]];
      let curK = startK;
      let guard = 0;
      const maxSteps = explored.size * 4 + 8;
      for (;;) {
        const outs = outgoing.get(curK);
        if (!outs || outs.length === 0) break; // geschlossener Ring endet hier
        const [nx, ny] = outs.pop()!;
        gridRing.push([nx, ny]);
        curK = `${nx},${ny}`;
        if (nx === sx && ny === sy) break; // zurück am Start → Ring zu
        if (++guard > maxSteps) break; // Sicherung gegen Endlosschleifen
      }
      rings.push(simplifyCollinear(gridRing));
    }
  }
  return rings;
}

/** Aufeinanderfolgende Punkte auf einer Geraden zusammenfassen (kürzere Ringe). */
function simplifyCollinear(ring: number[][]): number[][] {
  if (ring.length <= 3) return ring;
  const out: number[][] = [];
  const nPts = ring.length;
  for (let i = 0; i < nPts - 1; i++) {
    const prev = out.length ? out[out.length - 1] : ring[nPts - 2];
    const cur = ring[i];
    const next = ring[i + 1];
    const dx1 = cur[0] - prev[0];
    const dy1 = cur[1] - prev[1];
    const dx2 = next[0] - cur[0];
    const dy2 = next[1] - cur[1];
    // Kollinear (Kreuzprodukt 0 und gleiche Richtung) → Mittelpunkt weglassen.
    if (dx1 * dy2 - dy1 * dx2 !== 0) out.push(cur);
  }
  if (out.length) out.push([out[0][0], out[0][1]]); // Ring schließen
  return out.length >= 4 ? out : ring;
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
  // Vereinte Rand-Ringe der erkundeten Fläche → als Löcher ausstanzen. Keine
  // inneren geteilten Kanten mehr, darum keine Nebelstreifen zwischen Kacheln.
  const holes = mergeTilesToGridRings(explored).map((gridRing) =>
    gridRing.map(([gx, gy]) => [tileLon(gx, AREA_ZOOM), tileLat(gy, AREA_ZOOM)]),
  );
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
