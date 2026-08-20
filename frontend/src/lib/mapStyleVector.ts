// Vektor-Stil für die selbst gehostete Weltkarte (PMTiles auf dem Pi).
//
// Basis: der offizielle Protomaps-„dark"-Stil OHNE Beschriftung (noLabels) —
// garantiert schema-korrekt für die heruntergeladene Planet-Datei, dunkel und
// „detailarm" (nur Wege/Flächen). Darüber legen wir extrudierte 3D-Gebäude aus
// den OSM-Höhen. Rendering läuft im Browser (WebGL); der Pi liefert nur die eine
// .pmtiles-Datei per Range-Request aus.

import { noLabels } from "protomaps-themes-base";
import * as maplibregl from "maplibre-gl";
import { Protocol } from "pmtiles";
import type { LayerSpecification, StyleSpecification } from "maplibre-gl";

let registered = false;

/** pmtiles://-Protokoll bei MapLibre anmelden (einmalig, vor dem Karten-Init). */
export function ensurePmtilesProtocol(): void {
  if (registered) return;
  const protocol = new Protocol();
  maplibregl.addProtocol("pmtiles", protocol.tile);
  registered = true;
}

/** Vollständiger dunkler Vektor-Stil mit 3D-Gebäuden, ohne Labels. */
export function protomapsVectorStyle(pmtilesUrl: string): StyleSpecification {
  const layers = noLabels("protomaps", "dark") as LayerSpecification[];

  // Stilisierte 3D-Gebäude: Höhe aus den OSM-Daten, sonst einheitliche Blockhöhe
  // (sieht bewusst „spielig" aus). Erst ab z14, sonst zu viele Polygone.
  layers.push({
    id: "sq-buildings-3d",
    type: "fill-extrusion",
    source: "protomaps",
    "source-layer": "buildings",
    minzoom: 14,
    filter: ["in", "kind", "building", "building_part"],
    paint: {
      "fill-extrusion-color": "#3f3577",
      "fill-extrusion-height": ["coalesce", ["to-number", ["get", "height"]], 6],
      "fill-extrusion-base": ["coalesce", ["to-number", ["get", "min_height"]], 0],
      "fill-extrusion-opacity": 0.9,
      "fill-extrusion-vertical-gradient": true,
    },
  } as LayerSpecification);

  return {
    version: 8,
    // Keine Symbol-Layer (noLabels) → keine glyphs/fonts nötig.
    sources: {
      protomaps: { type: "vector", url: pmtilesUrl },
    },
    layers,
  };
}
