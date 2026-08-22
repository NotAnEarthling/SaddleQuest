// Erkundungs-Karte (/erkundung) — die „graue Karte" (§10.1): zeigt NUR, welche
// Felder schon aufgedeckt sind (klar) und welche noch im Nebel liegen. Bewusst
// OHNE POIs, ohne Aufzeichnung, ohne Routen — reine Übersicht der Erkundung,
// wie die frühere Entdecken-Seite, aber auf der neuen Vektorkarte.

import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import * as maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import * as api from "../api";
import { emptyFog, fogTilesFeature } from "../lib/fog";
import { ensurePmtilesProtocol, protomapsVectorStyle } from "../lib/mapStyleVector";

// Fallback-Mitte (Potsdam), bis man sich verortet.
const FALLBACK_CENTER: [number, number] = [52.4009, 13.0591]; // [lat, lon]

export default function Erkundung() {
  const navigate = useNavigate();
  const mapDivRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const readyRef = useRef(false);
  const [locating, setLocating] = useState(false);
  const [hint, setHint] = useState<string | null>(null);

  useEffect(() => {
    if (!mapDivRef.current) return;
    ensurePmtilesProtocol();
    const map = new maplibregl.Map({
      container: mapDivRef.current,
      style: protomapsVectorStyle(`pmtiles://${window.location.origin}/tiles/basemap.pmtiles`),
      center: [FALLBACK_CENTER[1], FALLBACK_CENTER[0]],
      zoom: 12,
      // Top-down: bei der Erkundungs-Übersicht zählt „welche Kacheln", nicht 3D.
      pitch: 0,
      bearing: 0,
      attributionControl: false,
      maxZoom: 19,
      minZoom: 3,
    });
    mapRef.current = map;
    map.addControl(new maplibregl.AttributionControl({ compact: true }), "bottom-right");

    async function loadAreas() {
      const m = mapRef.current;
      if (!m || !readyRef.current) return;
      const b = m.getBounds();
      const padX = b.getEast() - b.getWest();
      const padY = b.getNorth() - b.getSouth();
      const west = b.getWest() - padX;
      const south = b.getSouth() - padY;
      const east = b.getEast() + padX;
      const north = b.getNorth() + padY;
      try {
        const res = await api.listAreas({ south, west, north, east });
        const explored = new Set(res.tiles.map(([x, y]) => `${x},${y}`));
        (m.getSource("fog") as maplibregl.GeoJSONSource | undefined)?.setData(
          fogTilesFeature(explored, { west, south, east, north }, m.getZoom()),
        );
      } catch {
        /* Nebel behalten — kein Flackern */
      }
    }

    map.on("load", () => {
      readyRef.current = true;
      map.addSource("fog", { type: "geojson", data: emptyFog(), tolerance: 0 });
      map.addLayer({
        id: "fog",
        type: "fill",
        source: "fog",
        // Etwas kräftiger als auf der Home-Karte: hier ist der Kontrast
        // aufgedeckt/vernebelt der ganze Zweck der Seite.
        paint: { "fill-color": "#0d0820", "fill-opacity": 0.62 },
      });
      void loadAreas();
      map.on("moveend", () => void loadAreas());
    });

    return () => {
      readyRef.current = false;
      map.remove();
      mapRef.current = null;
    };
  }, []);

  function locate() {
    if (!("geolocation" in navigator)) {
      setHint("Dieses Gerät unterstützt keine Standortbestimmung.");
      return;
    }
    setLocating(true);
    setHint(null);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLocating(false);
        mapRef.current?.easeTo({
          center: [pos.coords.longitude, pos.coords.latitude],
          zoom: 14,
          duration: 800,
        });
      },
      (err) => {
        setLocating(false);
        setHint(
          (err as GeolocationPositionError).code === 1
            ? "Standort ist blockiert — in den Einstellungen freigeben."
            : "Standort nicht ermittelbar — nochmal versuchen.",
        );
      },
      { enableHighAccuracy: true, timeout: 12000, maximumAge: 5000 },
    );
  }

  return (
    <div className="sq-map-home">
      <div ref={mapDivRef} className="sq-map-canvas" />
      <div className="sq-map-topbar">
        <button
          type="button"
          className="sq-map-chip"
          onClick={() => navigate("/map")}
          aria-label="Zurück zur Karte"
        >
          ✕
        </button>
        <div className="sq-map-topbar-right">
          <button
            type="button"
            className="sq-map-chip"
            onClick={locate}
            aria-label="Mein Standort"
          >
            {locating ? "…" : "📍"}
          </button>
        </div>
      </div>
      <div className="sq-explore-legend">🗺️ Erkundung — aufgedeckte Felder</div>
      {hint && (
        <div className="sq-map-geohint" onClick={() => setHint(null)}>
          {hint}
        </div>
      )}
    </div>
  );
}
