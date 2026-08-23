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
import * as api from "../api";
import { ensurePmtilesProtocol, protomapsVectorStyle } from "../lib/mapStyleVector";

// Fallback-Mitte (Potsdam), bis man sich verortet.
const FALLBACK_CENTER: [number, number] = [52.4009, 13.0591]; // [lat, lon]

// Feldraster (§10.1) — muss zum Backend AREA_TILE_ZOOM (=14) passen.
const AREA_ZOOM = 14;

// Nordwest-Ecke (lon, lat) einer Slippy-Map-Kachel — Standard-OSM-Umkehrformel.
function tileNW(x: number, y: number, z: number): [number, number] {
  const n = 2 ** z;
  const lon = (x / n) * 360 - 180;
  const lat = (Math.atan(Math.sinh(Math.PI * (1 - (2 * y) / n))) * 180) / Math.PI;
  return [lon, lat];
}

export default function Erkundung() {
  const navigate = useNavigate();
  const mapDivRef = useRef<HTMLDivElement | null>(null);
  const fogCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const exploredRef = useRef<Set<string>>(new Set());
  const readyRef = useRef(false);
  const [locating, setLocating] = useState(false);
  const [hint, setHint] = useState<string | null>(null);

  // Nebel neu zeichnen: ganzen Schirm dunkel füllen, erkundete Felder ausstanzen.
  const drawFog = useCallback(() => {
    const map = mapRef.current;
    const canvas = fogCanvasRef.current;
    if (!map || !canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const dpr = window.devicePixelRatio || 1;
    const w = map.getContainer().clientWidth;
    const h = map.getContainer().clientHeight;
    if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      canvas.style.width = `${w}px`;
      canvas.style.height = `${h}px`;
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    // Dunkler Nebel-Schleier — deckt unter sich die Karten-Details ab.
    ctx.fillStyle = "rgba(7, 9, 20, 0.82)";
    ctx.fillRect(0, 0, w, h);
    ctx.globalCompositeOperation = "destination-out"; // ab hier: „wegradieren"
    for (const key of exploredRef.current) {
      const comma = key.indexOf(",");
      const tx = +key.slice(0, comma);
      const ty = +key.slice(comma + 1);
      const [lonW, latN] = tileNW(tx, ty, AREA_ZOOM);
      const [lonE, latS] = tileNW(tx + 1, ty + 1, AREA_ZOOM);
      const a = map.project([lonW, latN]);
      const b = map.project([lonE, latS]);
      const left = Math.min(a.x, b.x);
      const top = Math.min(a.y, b.y);
      const rw = Math.abs(b.x - a.x);
      const rh = Math.abs(b.y - a.y);
      // Ganz außerhalb des Schirms? Überspringen (spart Zeichenarbeit).
      if (left > w || top > h || left + rw < 0 || top + rh < 0) continue;
      // +1 Überlappung gegen Nähte zwischen benachbarten Feldern.
      ctx.fillRect(left - 0.5, top - 0.5, rw + 1, rh + 1);
    }
    ctx.globalCompositeOperation = "source-over";
  }, []);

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
      <div className="sq-explore-legend">🗺️ Erkundung — aufgedeckte Felder</div>
      {hint && (
        <div className="sq-map-geohint" onClick={() => setHint(null)}>
          {hint}
        </div>
      )}
    </div>
  );
}
