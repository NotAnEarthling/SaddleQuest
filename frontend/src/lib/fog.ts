// Fog of War als Canvas-GridLayer (§10.1): JEDE Kartenkachel wird zunächst
// komplett gefüllt (Nebel), dann werden die erkundeten Felder wieder ausgestanzt
// (die Karte scheint durch). Der Clou gegenüber Einzel-Rechtecken: die Kosten
// hängen nur an der (kleinen) Zahl ERKUNDETER Felder, nicht an den vielen
// verdeckten — darum bleibt der Nebel auf JEDER Zoomstufe stehen, auch ganz
// rausgezoomt. Leaflet kümmert sich um Kachel-Positionierung und Zoom.
//
// Als wiederverwendbare Fabrik ausgelegt (Home-Karte). `fill` bestimmt die
// Nebelfarbe — auf der dunklen Neon-Karte ein tiefer, fast schwarzer Schleier,
// damit die erkundeten (helleren) Felder klar herausstechen.

import L from "leaflet";

// Feldraster — muss zum Backend AREA_TILE_ZOOM (=14) passen.
const AREA_ZOOM = 14;

export interface FogLayer extends L.GridLayer {
  setExplored(explored: Set<string>): void;
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
const FogGridLayer = (L.GridLayer as any).extend({
  _explored: new Set<string>(),
  _fill: "rgba(6, 8, 18, 0.72)",
  setExplored(this: any, explored: Set<string>) {
    this._explored = explored;
    this.redraw();
  },
  createTile(this: any, coords: { x: number; y: number; z: number }) {
    const size = this.getTileSize();
    const canvas = document.createElement("canvas");
    canvas.width = size.x;
    canvas.height = size.y;
    const ctx = canvas.getContext("2d");
    if (!ctx) return canvas;
    ctx.fillStyle = this._fill;
    ctx.fillRect(0, 0, size.x, size.y);
    const explored: Set<string> = this._explored;
    ctx.globalCompositeOperation = "destination-out"; // ab hier: „wegradieren"
    if (coords.z <= AREA_ZOOM) {
      // Eine Kartenkachel deckt mehrere Felder ab → nur die erkundeten ausstanzen.
      const factor = 2 ** (AREA_ZOOM - coords.z);
      const baseX = coords.x * factor;
      const baseY = coords.y * factor;
      const px = size.x / factor;
      for (const key of explored) {
        const comma = key.indexOf(",");
        const ex = +key.slice(0, comma);
        const ey = +key.slice(comma + 1);
        if (ex >= baseX && ex < baseX + factor && ey >= baseY && ey < baseY + factor) {
          // Math.ceil, damit ein winziges Feld beim Rauszoomen sichtbar bleibt.
          ctx.fillRect((ex - baseX) * px, (ey - baseY) * px, Math.ceil(px), Math.ceil(px));
        }
      }
    } else {
      // Reingezoomt: die Kachel liegt ganz in EINEM Feld → ganz Nebel oder ganz frei.
      const factor = 2 ** (coords.z - AREA_ZOOM);
      const ax = Math.floor(coords.x / factor);
      const ay = Math.floor(coords.y / factor);
      if (explored.has(`${ax},${ay}`)) ctx.fillRect(0, 0, size.x, size.y);
    }
    ctx.globalCompositeOperation = "source-over";
    return canvas;
  },
});

export function createFogLayer(opts?: L.GridLayerOptions & { fill?: string }): FogLayer {
  const layer = new FogGridLayer(opts) as FogLayer & { _fill: string };
  if (opts?.fill) layer._fill = opts.fill;
  return layer;
}
