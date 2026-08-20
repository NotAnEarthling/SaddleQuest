// Eigener, bewusst detailarmer MapLibre-Stil auf Basis der KOSTENLOSEN Vektor-
// Kacheln von OpenFreeMap (kein API-Key). Ziel: Pokémon-Go-Anmutung — nur Wege/
// Straßen, Wasser und stilisierte 3D-Gebäude, kaum Beschriftung, dunkles Neon.
//
// Datenquelle: OpenFreeMap (OpenMapTiles-Schema). Rendering läuft im Browser des
// Handys (WebGL), der Pi liefert davon nichts — nur unsere App-Dateien.
//
// Später leicht auf selbst gehostetes Protomaps/PMTiles umstellbar: dann nur die
// `sources`/`glyphs`-URLs tauschen, die Layer bleiben.

import type { StyleSpecification } from "maplibre-gl";

const OFM = "https://tiles.openfreemap.org";

export function neonMapStyle(): StyleSpecification {
  return {
    version: 8,
    glyphs: `${OFM}/fonts/{fontstack}/{range}.pbf`,
    sources: {
      openmaptiles: { type: "vector", url: `${OFM}/planet` },
    },
    // Nebliger Kartenrand: leicht neblig-dunkel, damit die Neon-Kanten tragen.
    // (Der Fog of War der App liegt zusätzlich als eigene Ebene darüber.)
    layers: [
      { id: "bg", type: "background", paint: { "background-color": "#131c38" } },
      {
        id: "water",
        type: "fill",
        source: "openmaptiles",
        "source-layer": "water",
        paint: { "fill-color": "#17356b" },
      },
      {
        id: "landuse-green",
        type: "fill",
        source: "openmaptiles",
        "source-layer": "landcover",
        filter: ["in", ["get", "class"], ["literal", ["wood", "grass", "park"]]],
        paint: { "fill-color": "#1c3a2b", "fill-opacity": 0.55 },
      },
      // Straßen: minimal, nach Wichtigkeit gestaffelt.
      {
        id: "roads-minor",
        type: "line",
        source: "openmaptiles",
        "source-layer": "transportation",
        filter: ["in", ["get", "class"], ["literal", ["minor", "service", "tertiary", "residential"]]],
        paint: {
          "line-color": "#48507e",
          "line-width": ["interpolate", ["linear"], ["zoom"], 12, 0.8, 16, 2.4, 19, 7],
        },
      },
      {
        id: "roads-major",
        type: "line",
        source: "openmaptiles",
        "source-layer": "transportation",
        filter: ["in", ["get", "class"], ["literal", ["motorway", "trunk", "primary", "secondary"]]],
        paint: {
          "line-color": "#7686c4",
          "line-width": ["interpolate", ["linear"], ["zoom"], 10, 1, 16, 4, 19, 10],
        },
      },
      // Rad-/Fußwege hervorheben — es ist ein Radspiel.
      {
        id: "paths",
        type: "line",
        source: "openmaptiles",
        "source-layer": "transportation",
        filter: ["in", ["get", "class"], ["literal", ["path", "track", "cycleway", "footway"]]],
        paint: {
          "line-color": "#45e0ff",
          "line-opacity": 0.7,
          "line-dasharray": [2, 2],
          "line-width": ["interpolate", ["linear"], ["zoom"], 13, 0.8, 16, 2, 19, 5],
        },
      },
      // Stilisierte 3D-Gebäude (extrudiert). Ohne Höhe eine einheitliche Blockhöhe.
      {
        id: "buildings-3d",
        type: "fill-extrusion",
        source: "openmaptiles",
        "source-layer": "building",
        minzoom: 14,
        paint: {
          "fill-extrusion-color": [
            "interpolate",
            ["linear"],
            ["coalesce", ["get", "render_height"], 6],
            0, "#3a2f6b",
            40, "#5a49a0",
          ],
          "fill-extrusion-height": ["coalesce", ["get", "render_height"], 6],
          "fill-extrusion-base": ["coalesce", ["get", "render_min_height"], 0],
          "fill-extrusion-opacity": 0.92,
          "fill-extrusion-vertical-gradient": true,
        },
      },
    ],
  };
}
