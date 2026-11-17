// Fog-of-War als Canvas-Overlay über einer MapLibre-Karte (§10.1).
//
// Mechanik wie die bewährte alte Leaflet-Entdecken-Karte: Der ganze Schirm wird
// dunkel gefüllt, dann werden die ERKUNDETEN Felder ausgestanzt (destination-out) —
// die Karte scheint dort durch. Die Kosten hängen nur an der kleinen Zahl
// erkundeter Felder, nicht an der riesigen Nebelfläche → der Nebel deckt
// FLÄCHENDECKEND auf jeder Zoomstufe.
//
// Anders als ein starres Rechteck-Overlay projizieren wir jedes Feld über seine
// VIER Ecken (map.project) und füllen ein Viereck. Damit sitzt der Nebel auch bei
// geneigter Karte (pitch, 3D) und gedrehter Karte (Heading-up) pixelgenau. Alle
// Felder werden in EINEN Pfad gezeichnet und einmal gefüllt — so verschwinden die
// Nähte zwischen benachbarten erkundeten Feldern.

import type * as maplibregl from "maplibre-gl";

// Feldraster (§10.1) — muss zum Backend AREA_TILE_ZOOM (=14) passen.
export const AREA_ZOOM = 14;

// Nordwest-Ecke (lon, lat) einer Slippy-Map-Kachel — Standard-OSM-Umkehrformel.
function tileNW(x: number, y: number, z: number): [number, number] {
  const n = 2 ** z;
  const lon = (x / n) * 360 - 180;
  const lat = (Math.atan(Math.sinh(Math.PI * (1 - (2 * y) / n))) * 180) / Math.PI;
  return [lon, lat];
}

/**
 * Zeichnet den Nebel neu: Schirm dunkel füllen, erkundete Felder ausstanzen.
 * `explored` = Menge "x,y" der erkundeten Felder bei AREA_ZOOM.
 * `opacity` = Deckkraft des Schleiers (0..1) — höher = stärker verdeckt.
 */
export function drawFogCanvas(
  map: maplibregl.Map,
  canvas: HTMLCanvasElement,
  explored: Set<string>,
  opacity = 0.82,
): void {
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  const dpr = window.devicePixelRatio || 1;
  const w = map.getContainer().clientWidth;
  const h = map.getContainer().clientHeight;
  if (w === 0 || h === 0) return;
  if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    canvas.style.width = `${w}px`;
    canvas.style.height = `${h}px`;
  }
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);
  ctx.fillStyle = `rgba(7, 9, 20, ${opacity})`;
  ctx.fillRect(0, 0, w, h);

  ctx.globalCompositeOperation = "destination-out"; // ab hier: „wegradieren"
  ctx.beginPath();
  for (const key of explored) {
    const comma = key.indexOf(",");
    const tx = +key.slice(0, comma);
    const ty = +key.slice(comma + 1);
    const [lonW, latN] = tileNW(tx, ty, AREA_ZOOM);
    const [lonE, latS] = tileNW(tx + 1, ty + 1, AREA_ZOOM);
    const nw = map.project([lonW, latN]);
    const ne = map.project([lonE, latN]);
    const se = map.project([lonE, latS]);
    const sw = map.project([lonW, latS]);
    // Ganz außerhalb des Schirms? Überspringen (spart Zeichenarbeit).
    const minx = Math.min(nw.x, ne.x, se.x, sw.x);
    const maxx = Math.max(nw.x, ne.x, se.x, sw.x);
    const miny = Math.min(nw.y, ne.y, se.y, sw.y);
    const maxy = Math.max(nw.y, ne.y, se.y, sw.y);
    if (maxx < 0 || minx > w || maxy < 0 || miny > h) continue;
    ctx.moveTo(nw.x, nw.y);
    ctx.lineTo(ne.x, ne.y);
    ctx.lineTo(se.x, se.y);
    ctx.lineTo(sw.x, sw.y);
    ctx.closePath();
  }
  ctx.fill();
  ctx.globalCompositeOperation = "source-over";
}
