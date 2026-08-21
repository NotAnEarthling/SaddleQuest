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

/** Vollständiger dunkler Vektor-Stil mit 3D-Gebäuden, ohne Labels.
 *
 * Cyberpunk-Neon: stockdunkler Grund, glühende Straßen (Casing = verwaschenes
 * Neon-Halo, Kern = heller Strich), dunkle Neon-3D-Gebäude. Startpunkt Richtung
 * des Ziel-Looks — Feinschliff am lebenden Bild.
 */
export function protomapsVectorStyle(pmtilesUrl: string): StyleSpecification {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const layers = noLabels("protomaps", "dark") as any[];

  for (const l of layers) {
    const id: string = l.id;
    const srcLayer: string | undefined = l["source-layer"];
    l.paint = { ...(l.paint ?? {}) };
    if (l.type === "background") {
      l.paint["background-color"] = "#12142e";
    } else if (l.type === "fill") {
      if (srcLayer === "water") l.paint["fill-color"] = "#17244f";
      else if (srcLayer === "buildings") {
        l.paint["fill-color"] = "#221a44";
        l.paint["fill-opacity"] = 0.35;
      } else {
        // Land/Landcover/Landuse: dunkles Blau-Violett — nicht mehr fast schwarz,
        // damit die Karte auch in erkundeten Bereichen atmet (nicht zu düster).
        l.paint["fill-color"] = "#161a34";
      }
    } else if (l.type === "line" && srcLayer === "roads") {
      const isCasing = id.includes("casing");
      // Kleinere Straßen/Wege → Cyan, Hauptstraßen → Magenta.
      const cyan = /minor|service|link|path|pier/i.test(id);
      const neon = cyan ? "#38e6ff" : "#e26bff";
      if (isCasing) {
        // Casing wird zum Glow-Halo: breit, verwaschen, halbtransparent.
        l.paint["line-color"] = cyan ? "#1b8fd6" : "#a02ff0";
        l.paint["line-blur"] = 3;
        l.paint["line-opacity"] = 0.4;
      } else {
        l.paint["line-color"] = neon;
        l.paint["line-blur"] = 0.6;
      }
    } else if (l.type === "line") {
      // Grenzen u. Ä. sehr dezent.
      l.paint["line-opacity"] = 0.12;
    }
  }

  // Stilisierte 3D-Gebäude: Höhe aus den OSM-Daten, sonst einheitliche Blockhöhe.
  //
  // Global (die Planet-PMTiles decken die ganze Welt) — also KEINE Region-Sperre.
  // Damit die Extrusion überall greift, auch in Dörfern wie Bornim:
  //   * minzoom 13 statt 14 — Gebäude erscheinen schon bei etwas weiterem Blick,
  //     nicht erst wenn man ganz nah dran ist.
  //   * KEIN kind-Filter mehr — die „buildings"-Ebene enthält ohnehin nur Gebäude;
  //     ein fehlendes/abweichendes `kind` (kommt bei OSM-Dorfhäusern vor) schloss
  //     sie sonst fälschlich von der 3D-Darstellung aus.
  //   * Standardhöhe 9 m für Gebäude ohne Höhen-Tag — kleine Häuser lesen sich so
  //     klar als Block, nicht als flacher Fleck.
  //
  // WICHTIG (der „alles flach"-Bug): Der Test ist NICHT „hat es ein height-Tag",
  // sondern „ist die Höhe > 0". Protomaps speichert für Gebäude OHNE OSM-Höhe
  // `height = 0` (nicht etwa gar keinen Schlüssel) — `has "height"` wäre also
  // true, der Wert aber 0, und das Gebäude bliebe flach. In Städten tragen viele
  // Gebäude echte Höhen (→ 3D), in Dörfern wie Bornim fast keine (→ waren alle
  // flach). Nur bei einer echten Höhe > 0 diese nehmen, sonst den 9-m-Default.
  const buildingHeight = [
    "case",
    [">", ["to-number", ["get", "height"]], 0],
    ["to-number", ["get", "height"]],
    9,
  ];
  layers.push({
    id: "sq-buildings-3d",
    type: "fill-extrusion",
    source: "protomaps",
    "source-layer": "buildings",
    minzoom: 13,
    paint: {
      // Höher = etwas heller (Neon-Verlauf nach oben).
      "fill-extrusion-color": [
        "interpolate",
        ["linear"],
        buildingHeight,
        0,
        "#241a45",
        60,
        "#5a3aa8",
      ],
      "fill-extrusion-height": buildingHeight,
      "fill-extrusion-base": ["coalesce", ["to-number", ["get", "min_height"]], 0],
      "fill-extrusion-opacity": 0.92,
      "fill-extrusion-vertical-gradient": true,
    },
  });

  return {
    version: 8,
    // Keine Symbol-Layer (noLabels) → keine glyphs/fonts nötig.
    sources: {
      protomaps: { type: "vector", url: pmtilesUrl },
    },
    layers: layers as LayerSpecification[],
  };
}
