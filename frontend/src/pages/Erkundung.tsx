// Erkundungs-Karte (/erkundung) — die „graue Karte" (§10.1): zeigt NUR, welche
// Felder aufgedeckt sind (volle Karte sichtbar) und welche noch im Nebel liegen.
// Bewusst OHNE POIs, ohne Aufzeichnung, ohne Routen — reine Erkundungs-Übersicht.
//
// Karte: die schöne dunkle Vektorkarte (wie die Home-Karte), aber FLACH (kein 3D).
// Fog: die bewährte Mechanik der alten Leaflet-Entdecken-Seite, hier als
// Canvas-OVERLAY über MapLibre — der ganze Schirm wird dunkel gefüllt, dann werden
// die ERKUNDETEN Felder pixelgenau ausgestanzt (destination-out). Kosten hängen nur
// an der kleinen Zahl erkundeter Felder → der Nebel deckt FLÄCHENDECKEND auf jeder
// Zoomstufe (anders als die frühere Polygon-Variante, die über die Zoomstufen
// bockte). Kontrast trotz dunkler Basis: unter dem Nebel verschwinden die
// Neon-Details, aufgedeckt zeigt sich die volle Karte.

import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import * as maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import "../lib/maplibreWorker";
import * as api from "../api";
import { ensurePmtilesProtocol, protomapsVectorStyle } from "../lib/mapStyleVector";
import { drawFogCanvas } from "../lib/fogCanvas";
import { useGfxLevel } from "../hooks/useGfxLevel";

// Fallback-Mitte (Potsdam), bis man sich verortet.
const FALLBACK_CENTER: [number, number] = [52.4009, 13.0591]; // [lat, lon]

// Deckkraft des Nebels auf der reinen Übersichts-Seite: kräftig — hier zählt der
// Kontrast aufgedeckt/vernebelt, es liegt keine Route/Position darunter.
const FOG_OPACITY = 0.82;

export default function Erkundung() {
  const navigate = useNavigate();
  const mapDivRef = useRef<HTMLDivElement | null>(null);
  const fogCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const exploredRef = useRef<Set<string>>(new Set());
  const readyRef = useRef(false);
  const [locating, setLocating] = useState(false);
  const [hint, setHint] = useState<string | null>(null);
  // Gesamtzahl aufgedeckter Felder (für den Titel) — null, solange nicht geladen.
  const [total, setTotal] = useState<number | null>(null);

  // Grafikstufe: „detailreich“ = treibende Nebelschwaden + weiche Feldränder (lib/fogCanvas).
  const [gfx] = useGfxLevel();
  const mistRef = useRef(gfx === "rich");
  mistRef.current = gfx === "rich";

  // Nebel neu zeichnen (gemeinsame Mechanik, siehe lib/fogCanvas).
  const drawFog = useCallback(() => {
    const map = mapRef.current;
    const canvas = fogCanvasRef.current;
    if (map && canvas) {
      drawFogCanvas(map, canvas, exploredRef.current, FOG_OPACITY, {
        mistTime: mistRef.current ? performance.now() / 1000 : null,
      });
    }
  }, []);

  // Schwaden treiben lassen: ~20 Bilder/s genügen für langsamen Nebel und schonen den Akku;
  // im Hintergrund-Tab pausiert requestAnimationFrame ohnehin.
  useEffect(() => {
    drawFog();
    if (gfx !== "rich") return;
    let raf = 0;
    let last = 0;
    const tick = (now: number) => {
      if (now - last > 50) {
        last = now;
        drawFog();
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [gfx, drawFog]);

  const loadAreas = useCallback(async () => {
    const map = mapRef.current;
    if (!map || !readyRef.current) return;
    const b = map.getBounds();
    const padX = b.getEast() - b.getWest();
    const padY = b.getNorth() - b.getSouth();
    try {
      const res = await api.listAreas({
        south: b.getSouth() - padY,
        west: b.getWest() - padX,
        north: b.getNorth() + padY,
        east: b.getEast() + padX,
      });
      exploredRef.current = new Set(res.tiles.map(([x, y]) => `${x},${y}`));
      setTotal(res.total);
      drawFog();
    } catch {
      /* Nebel behalten — kein Flackern */
    }
  }, [drawFog]);

  useEffect(() => {
    if (!mapDivRef.current || mapRef.current) return;
    ensurePmtilesProtocol();
    const map = new maplibregl.Map({
      container: mapDivRef.current,
      style: protomapsVectorStyle(`pmtiles://${window.location.origin}/tiles/basemap.pmtiles`),
      center: [FALLBACK_CENTER[1], FALLBACK_CENTER[0]],
      zoom: 12,
      // Flach (kein 3D): bei der Erkundungs-Übersicht zählt „welche Kacheln".
      pitch: 0,
      bearing: 0,
      dragRotate: false,
      attributionControl: false,
      maxZoom: 19,
      minZoom: 3,
    });
    mapRef.current = map;
    map.touchZoomRotate.disableRotation();
    map.addControl(new maplibregl.AttributionControl({ compact: true }), "bottom-right");

    map.on("load", () => {
      readyRef.current = true;
      drawFog();
      void loadAreas();
    });
    // Bei jeder Bewegung (Pan/Zoom) das Overlay mit der Karte mitziehen.
    map.on("move", drawFog);
    map.on("moveend", () => void loadAreas());

    const onResize = () => {
      map.resize();
      drawFog();
    };
    window.addEventListener("resize", onResize);

    // Beim Start auf die eigene Position zentrieren (man erkundet, was um einen ist).
    if ("geolocation" in navigator) {
      navigator.geolocation.getCurrentPosition(
        (pos) => map.easeTo({ center: [pos.coords.longitude, pos.coords.latitude], zoom: 14 }),
        () => {
          /* keine Freigabe → Potsdam-Fallback bleibt */
        },
        { enableHighAccuracy: true, timeout: 12000, maximumAge: 5000 },
      );
    }

    return () => {
      readyRef.current = false;
      window.removeEventListener("resize", onResize);
      map.remove();
      mapRef.current = null;
    };
  }, [drawFog, loadAreas]);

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
      <canvas ref={fogCanvasRef} className="sq-fog-overlay" />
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
          <button type="button" className="sq-map-chip" onClick={locate} aria-label="Mein Standort">
            {locating ? "…" : "📍"}
          </button>
        </div>
      </div>
      <div className="sq-explore-legend">
        🗺️ Erkundung — {total != null ? `${total.toLocaleString("de-DE")} ` : ""}aufgedeckte
        Felder
      </div>
      {hint && (
        <div className="sq-map-geohint" onClick={() => setHint(null)}>
          {hint}
        </div>
      )}
    </div>
  );
}
