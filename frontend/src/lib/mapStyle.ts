// Karten-Stil für die Home-Karte.
//
// Bewusst RASTER über unseren eigenen same-origin-Proxy `/api/tiles` — exakt die
// Kacheln, die schon in der alten Leaflet-Karte zuverlässig rendern. Vektor-Tiles
// von OpenFreeMap luden zwar (Attribution/Hintergrund da), zeichneten aber keine
// Features (MapLibre dekodiert Vektor über einen Web-Worker; in diesem Setup kam
// nichts an). Raster braucht keinen Worker → rendert verlässlich.
//
// 3D bleibt über die Kamera (pitch/rotate) erhalten — ein gekippter Kartenblick
// wie beim frühen Pokémon Go. Extrudierte Vektor-Gebäude kommen zurück, wenn wir
// die Tiles selbst hosten (dann same-origin und damit dasselbe verlässliche Bild).
//
// Dunkel-Neon direkt über die Raster-Paint-Properties (nicht per CSS-Filter, damit
// Nebel/Spur/Marker unberührt bleiben).

import type { StyleSpecification } from "maplibre-gl";

export function rasterNightStyle(): StyleSpecification {
  return {
    version: 8,
    sources: {
      osm: {
        type: "raster",
        // ?v bricht den BROWSER-Cache, wenn die Quelle wechselt (sonst zeigt das
        // Handy noch die alten, beschrifteten OSM-Kacheln unter derselben URL).
        tiles: ["/api/tiles/{z}/{x}/{y}.png?v=cartodark"],
        tileSize: 256,
        maxzoom: 19,
        attribution: "© OpenStreetMap © CARTO",
      },
    },
    layers: [
      { id: "bg", type: "background", paint: { "background-color": "#0a0e1f" } },
      {
        id: "osm",
        type: "raster",
        source: "osm",
        paint: {
          // CARTO dark_nolabels ist sehr dunkel (fast schwarz). Etwas anheben +
          // ins Blau/Violett ziehen → „dunkles Neon" statt totes Schwarz. Nur ein
          // Zwischenstand bis zur selbst gehosteten Vektorkarte (voller Look).
          "raster-brightness-min": 0.08,
          "raster-brightness-max": 0.95,
          "raster-contrast": 0.12,
          "raster-saturation": 0.28,
          "raster-hue-rotate": 325,
        },
      },
    ],
  };
}
