// Karten-Stil für die Home-Karte auf Basis der KOSTENLOSEN OpenFreeMap-Tiles
// (kein API-Key). Statt einen eigenen Stil gegen unsichere Schema-Namen zu
// schreiben, nehmen wir OpenFreeMaps fertigen „liberty"-Stil (rendert garantiert
// korrekt) und färben ihn zur Laufzeit dunkel-neon um — unabhängig davon, wie die
// Quell-Layer exakt heißen. Rendering läuft im Browser (WebGL), nicht auf dem Pi.
//
// Später leicht auf selbst gehostetes Protomaps/PMTiles umstellbar.

import type { Map as MlMap } from "maplibre-gl";

// OpenFreeMaps Referenz-Stil (OpenMapTiles-Schema, weltweit, gratis, kein Key).
export const OFM_STYLE_URL = "https://tiles.openfreemap.org/styles/liberty";

// Wandelt den geladenen Stil in dunkles Neon + „detailarm" (ohne Beschriftung).
// Läuft im map.on("load")-Callback, wenn alle Layer da sind.
export function applyNeonDark(map: MlMap): void {
  const style = map.getStyle();
  if (!style?.layers) return;

  for (const layer of style.layers) {
    const id = layer.id;
    try {
      // Beschriftung/Icons komplett aus → „nur Wege und Gebäude".
      if (layer.type === "symbol") {
        map.setLayoutProperty(id, "visibility", "none");
        continue;
      }
      if (layer.type === "background") {
        map.setPaintProperty(id, "background-color", "#0f1730");
        continue;
      }
      if (layer.type === "fill") {
        const water = /water|ocean|sea|river|lake|bay/i.test(id);
        map.setPaintProperty(id, "fill-color", water ? "#16386c" : "#182240");
        continue;
      }
      if (layer.type === "line") {
        const path = /path|cycle|foot|track|pedestrian|steps/i.test(id);
        map.setPaintProperty(id, "line-color", path ? "#45e0ff" : "#5a68a6");
        if (path) map.setPaintProperty(id, "line-opacity", 0.75);
        continue;
      }
      if (layer.type === "fill-extrusion") {
        map.setPaintProperty(id, "fill-extrusion-color", "#3f3577");
        map.setPaintProperty(id, "fill-extrusion-opacity", 0.92);
        continue;
      }
    } catch {
      /* Layer kennt diese Property nicht — überspringen */
    }
  }

  // 3D-Gebäude sicherstellen, falls Liberty nur flache Gebäude mitbringt.
  const hasExtrusion = style.layers.some((l) => l.type === "fill-extrusion");
  if (!hasExtrusion) {
    try {
      map.addLayer({
        id: "sq-buildings-3d",
        type: "fill-extrusion",
        source: "openmaptiles",
        "source-layer": "building",
        minzoom: 14,
        paint: {
          "fill-extrusion-color": "#3f3577",
          "fill-extrusion-height": ["coalesce", ["get", "render_height"], 6],
          "fill-extrusion-base": ["coalesce", ["get", "render_min_height"], 0],
          "fill-extrusion-opacity": 0.92,
          "fill-extrusion-vertical-gradient": true,
        },
      });
    } catch {
      /* Quelle/Layer unbekannt — dann bleibt's flach, kein Beinbruch */
    }
  }
}
