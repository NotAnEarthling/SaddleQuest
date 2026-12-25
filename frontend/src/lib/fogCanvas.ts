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
//
// Grafikstufe „detailreich“ (lib/gfx3d.ts): über dem dunklen Schleier treiben hellere
// Nebelschwaden aus prozeduralem Rauschen (lib/fogNoise.ts), und die aufgedeckten Felder
// laufen mit weichem Rand aus. Der weiche Rand nutzt shadowBlur statt ctx.filter (das
// kennt Safari/iOS nicht): der Ausstanz-Pfad liegt außerhalb des Schirms, nur sein
// unscharfer Schatten trifft die richtige Stelle und radiert dort weich aus.

import type * as maplibregl from "maplibre-gl";
import { FOG_TEX, mistLayers, mistPixels } from "./fogNoise";

// Feldraster (§10.1) — muss zum Backend AREA_TILE_ZOOM (=14) passen.
export const AREA_ZOOM = 14;

// Nordwest-Ecke (lon, lat) einer Slippy-Map-Kachel — Standard-OSM-Umkehrformel.
function tileNW(x: number, y: number, z: number): [number, number] {
  const n = 2 ** z;
  const lon = (x / n) * 360 - 180;
  const lat = (Math.atan(Math.sinh(Math.PI * (1 - (2 * y) / n))) * 180) / Math.PI;
  return [lon, lat];
}

let mistCanvas: HTMLCanvasElement | null = null;

/** Schwaden-Textur einmal erzeugen (256², ~10 ms). */
function mistSource(): HTMLCanvasElement {
  if (mistCanvas) return mistCanvas;
  const c = document.createElement("canvas");
  c.width = FOG_TEX;
  c.height = FOG_TEX;
  const ctx = c.getContext("2d");
  if (ctx) ctx.putImageData(new ImageData(mistPixels(), FOG_TEX, FOG_TEX), 0, 0);
  mistCanvas = c;
  return c;
}

export interface FogStyle {
  /** Zeit in Sekunden fürs Treiben der Schwaden; null = flacher Schleier (klassisch). */
  mistTime: number | null;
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
  style: FogStyle = { mistTime: null },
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

  const soft = style.mistTime !== null;
  if (soft) {
    const c = map.getCenter();
    const pattern = ctx.createPattern(mistSource(), "repeat");
    if (pattern) {
      for (const l of mistLayers([c.lng, c.lat], map.getZoom(), w, h, style.mistTime ?? 0)) {
        if (l.alpha <= 0.001) continue;
        pattern.setTransform(new DOMMatrix([l.scale, 0, 0, l.scale, l.tx, l.ty]));
        ctx.globalAlpha = l.alpha;
        ctx.fillStyle = pattern;
        ctx.fillRect(0, 0, w, h);
      }
      ctx.globalAlpha = 1;
    }
  }

  ctx.globalCompositeOperation = "destination-out"; // ab hier: „wegradieren"
  // Weicher Rand: Pfad um OFF nach links verschoben zeichnen, nur der Schatten landet
  // (unscharf) an der echten Stelle. shadowOffset/-Blur gelten in Gerätepixeln.
  const OFF = soft ? w + 64 : 0;
  if (soft) {
    // Randbreite ~ ein Fünftel einer Feldkante, gedeckelt (kleine Felder nicht wegblurren)
    const mid = map.getCenter();
    const tx = Math.floor(((mid.lng + 180) / 360) * 2 ** AREA_ZOOM);
    const [aLon] = tileNW(tx, 0, AREA_ZOOM);
    const [bLon] = tileNW(tx + 1, 0, AREA_ZOOM);
    const lat = Math.min(80, Math.max(-80, mid.lat));
    const cell = Math.abs(map.project([bLon, lat]).x - map.project([aLon, lat]).x);
    // Deckkraft des Schattens = Deckkraft der Füllfarbe: voll ausradieren (die Schwaden
    // lägen sonst als Rest über den aufgedeckten Feldern)
    ctx.fillStyle = "#000";
    ctx.shadowColor = "#000";
    ctx.shadowBlur = Math.min(18, Math.max(1.5, cell * 0.2)) * dpr;
    ctx.shadowOffsetX = OFF * dpr;
    ctx.shadowOffsetY = 0;
  }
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
    ctx.moveTo(nw.x - OFF, nw.y);
    ctx.lineTo(ne.x - OFF, ne.y);
    ctx.lineTo(se.x - OFF, se.y);
    ctx.lineTo(sw.x - OFF, sw.y);
    ctx.closePath();
  }
  ctx.fill();
  ctx.globalCompositeOperation = "source-over";
  ctx.shadowColor = "transparent";
  ctx.shadowBlur = 0;
  ctx.shadowOffsetX = 0;
}
