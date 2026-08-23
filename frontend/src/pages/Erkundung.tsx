// Erkundungs-Karte (/erkundung) — die „graue Karte" (§10.1): zeigt NUR, welche
// Felder schon aufgedeckt sind (bunt) und welche noch im Nebel liegen. Bewusst
// OHNE POIs, ohne Aufzeichnung, ohne Routen — reine Übersicht der Erkundung.
//
// Umsetzung wie die frühere, bewährte Entdecken-Seite: Leaflet mit dem eigenen
// /api/tiles-Proxy als Basis (§15) und einem Canvas-Fog-GridLayer darüber. Der
// Clou: JEDE Kartenkachel wird zuerst komplett grau gefüllt, dann werden die
// ERKUNDETEN Felder ausgestanzt (die bunte Karte scheint durch). Die Kosten
// hängen nur an der kleinen Zahl erkundeter Felder, nicht an der riesigen
// Nebelfläche — darum steht das Grau flächendeckend auf JEDER Zoomstufe (Leaflet
// positioniert die Kacheln selbst). Genau das, was die MapLibre-Polygon-Variante
// über die Zoomstufen nie sauber hinbekam.

import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import * as api from "../api";

// Fallback-Mitte (Potsdam), bis man sich verortet.
const FALLBACK_CENTER: [number, number] = [52.4009, 13.0591]; // [lat, lon]

// Feldraster (§10.1) — muss zum Backend AREA_TILE_ZOOM (=14) passen.
const AREA_ZOOM = 14;

// Fog-of-War als Canvas-GridLayer (siehe Kopf-Kommentar).
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const FogGridLayer = (L.GridLayer as any).extend({
  _explored: new Set<string>(),
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  setExplored(this: any, explored: Set<string>) {
    this._explored = explored;
    this.redraw();
  },
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  createTile(this: any, coords: { x: number; y: number; z: number }) {
    const size = this.getTileSize();
    const canvas = document.createElement("canvas");
    canvas.width = size.x;
    canvas.height = size.y;
    const ctx = canvas.getContext("2d");
    if (!ctx) return canvas;
    // Dunkles Indigo, damit die aufgedeckten (bunten) Felder klar herausstechen.
    ctx.fillStyle = "rgba(9, 8, 22, 0.72)";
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
      // Reingezoomt: die Kachel liegt ganz in EINEM Feld → ganz grau oder ganz frei.
      const factor = 2 ** (coords.z - AREA_ZOOM);
      const ax = Math.floor(coords.x / factor);
      const ay = Math.floor(coords.y / factor);
      if (explored.has(`${ax},${ay}`)) ctx.fillRect(0, 0, size.x, size.y);
    }
    ctx.globalCompositeOperation = "source-over";
    return canvas;
  },
});

export default function Erkundung() {
  const navigate = useNavigate();
  const boxRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const fogLayerRef = useRef<L.GridLayer | null>(null);
  const loadTimer = useRef<number | undefined>(undefined);
  const [locating, setLocating] = useState(false);
  const [hint, setHint] = useState<string | null>(null);

  // Erkundete Felder des Ausschnitts holen und der Fog-Ebene geben — die malt das
  // Grau selbst (auf jeder Zoomstufe). Rausgezoomt ist die Box groß, liefert aber
  // nur die (wenigen) erkundeten Felder.
  const loadAreas = useCallback(async () => {
    const map = mapRef.current;
    const fog = fogLayerRef.current as
      | (L.GridLayer & { setExplored?: (s: Set<string>) => void })
      | null;
    if (!map || !fog?.setExplored) return;
    const b = map.getBounds();
    try {
      const res = await api.listAreas({
        south: b.getSouth(),
        west: b.getWest(),
        north: b.getNorth(),
        east: b.getEast(),
      });
      fog.setExplored(new Set(res.tiles.map(([x, y]) => `${x},${y}`)));
    } catch {
      // Bei einem Fehler das bisherige Grau behalten — kein Flackern.
    }
  }, []);

  const scheduleLoad = useCallback(() => {
    window.clearTimeout(loadTimer.current);
    loadTimer.current = window.setTimeout(() => void loadAreas(), 300);
  }, [loadAreas]);

  useEffect(() => {
    if (!boxRef.current || mapRef.current) return;
    const map = L.map(boxRef.current, {
      attributionControl: true,
      zoomControl: false, // oben links sitzt das ✕ — kein doppeltes Bedienelement
      minZoom: 3,
      maxZoom: 19,
    });
    map.setView(FALLBACK_CENTER, 12);
    L.tileLayer("/api/tiles/{z}/{x}/{y}.png", {
      maxZoom: 19,
      // §15: Attribution bleibt, aber die Kacheln kommen über die eigene Origin.
      attribution: "&copy; OpenStreetMap",
    }).addTo(map);

    const fog = new FogGridLayer();
    fog.addTo(map);
    fogLayerRef.current = fog;
    mapRef.current = map;

    // Leaflet braucht die Container-Größe; nach dem Mount sicherheitshalber neu messen.
    setTimeout(() => map.invalidateSize(), 0);
    void loadAreas();
    map.on("moveend", scheduleLoad);

    // Beim Start auf die eigene Position zentrieren (man erkundet, was um einen ist).
    if ("geolocation" in navigator) {
      navigator.geolocation.getCurrentPosition(
        (pos) => map.setView([pos.coords.latitude, pos.coords.longitude], 14),
        () => {
          /* keine Freigabe → Potsdam-Fallback bleibt */
        },
        { enableHighAccuracy: true, timeout: 12000, maximumAge: 5000 },
      );
    }

    return () => {
      window.clearTimeout(loadTimer.current);
      map.remove();
      mapRef.current = null;
      fogLayerRef.current = null;
    };
  }, [loadAreas, scheduleLoad]);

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
        mapRef.current?.setView(
          [pos.coords.latitude, pos.coords.longitude],
          Math.max(mapRef.current.getZoom(), 14),
        );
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
      <div ref={boxRef} className="sq-map-canvas" />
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
