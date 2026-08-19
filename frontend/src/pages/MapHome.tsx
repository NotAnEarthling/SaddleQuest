// MapHome (/map) — das Pokémon-Go-artige Zuhause: eine bildschirmfüllende
// Cyberpunk-Karte, auf der der eigene Charakter steht. Unten rechts der Kopf mit
// Level (→ Spiegel), unten links die Quests, POIs als Punkte zum Hinfahren.
//
// Bewusst als eigenständiges Vollbild (position: fixed) über der AppShell — die
// Karte IST das Zuhause, Navigation läuft über die HUD-Buttons. Rohes Leaflet wie
// in Entdecken; Kacheln über den /api/tiles-Proxy, per CSS-Filter „dunkel/neon".
//
// V1 pragmatisch: Charakter-Punkt + Karte + POIs + HUD. Die Belohnungs-Mechanik
// (Gold/EXP beim Hinfahren) und Quests-als-Punkte/Touren kommen als Nächstes.

import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import * as api from "../api";
import CharacterFigure from "../components/CharacterFigure";
import MirrorRing from "../components/MirrorRing";
import { useCurrentUser } from "../hooks/useAuth";
import { useDash } from "../hooks/useDash";
import { useT } from "../i18n";
import { poiCategoryIcon, poiCategoryLabel } from "../labels";
import type { Poi } from "../types";

// Fallback-Mitte (Potsdam), falls kein Standort verfügbar ist.
const FALLBACK_CENTER: [number, number] = [52.4009, 13.0591];

// Mindestabstand (m), ab dem ein POI überhaupt angezeigt wird. Näheres wäre zu
// Fuß erreichbar — man soll aber FAHREN. 2 km = jenseits bequemen Gehens, mit dem
// Rad trivial. Bewusst eine Konstante (leicht justierbar, 1500–3000 sinnvoll).
const MIN_POI_DISTANCE_M = 2000;

// Höchstens so viele Punkte gleichzeitig auf der Karte (Performance + Übersicht).
// Es werden die NÄCHSTGELEGENEN jenseits des Radius gezeigt; beim Bewegen/Zoomen
// erscheinen dadurch von selbst wieder andere.
const MAX_POI_MARKERS = 8;

function characterIcon(): L.DivIcon {
  return L.divIcon({
    className: "sq-map-charicon",
    html: '<div class="sq-map-char"></div>',
    iconSize: [28, 28],
    iconAnchor: [14, 14],
  });
}

function poiIcon(poi: Poi): L.DivIcon {
  const revealed = poi.discovered || poi.source === "custom";
  const glyph = revealed ? poiCategoryIcon(poi.category) : "◈";
  return L.divIcon({
    className: "sq-map-poi-divicon",
    html: `<div class="sq-map-poi${poi.discovered ? " discovered" : ""}">${glyph}</div>`,
    iconSize: [34, 34],
    iconAnchor: [17, 17],
  });
}

// Grobe Luftlinie in km (Haversine) — für „noch X km" am ausgewählten Punkt.
function distanceKm(a: [number, number], b: [number, number]): number {
  const R = 6371;
  const dLat = ((b[0] - a[0]) * Math.PI) / 180;
  const dLon = ((b[1] - a[1]) * Math.PI) / 180;
  const s =
    Math.sin(dLat / 2) ** 2 +
    Math.cos((a[0] * Math.PI) / 180) * Math.cos((b[0] * Math.PI) / 180) * Math.sin(dLon / 2) ** 2;
  return R * 2 * Math.atan2(Math.sqrt(s), Math.sqrt(1 - s));
}

export default function MapHome() {
  const user = useCurrentUser();
  const { status } = useDash();
  const navigate = useNavigate();
  const t = useT();
  const mapDivRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const poiLayerRef = useRef<L.LayerGroup | null>(null);
  const charMarkerRef = useRef<L.Marker | null>(null);
  const radiusRef = useRef<L.Circle | null>(null);
  const charPosRef = useRef<[number, number] | null>(null);
  const [selected, setSelected] = useState<Poi | null>(null);

  // Karte initialisieren (einmal).
  useEffect(() => {
    if (!mapDivRef.current || mapRef.current) return;
    const map = L.map(mapDivRef.current, {
      center: FALLBACK_CENTER,
      zoom: 14,
      zoomControl: false,
      attributionControl: false,
    });
    mapRef.current = map;
    L.tileLayer("/api/tiles/{z}/{x}/{y}.png", { maxZoom: 19, minZoom: 3 }).addTo(map);
    poiLayerRef.current = L.layerGroup().addTo(map);

    // Standort → Charakter-Punkt. Fallback bleibt die Mitte.
    if ("geolocation" in navigator) {
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          const here: [number, number] = [pos.coords.latitude, pos.coords.longitude];
          charPosRef.current = here;
          map.setView(here, 15);
          charMarkerRef.current = L.marker(here, { icon: characterIcon(), zIndexOffset: 1000 }).addTo(map);
          // Neon-Ring: innerhalb davon werden keine Punkte gezeigt (fahr los!).
          radiusRef.current = L.circle(here, {
            radius: MIN_POI_DISTANCE_M,
            color: "#3cdcff",
            weight: 1.5,
            dashArray: "6 8",
            fill: true,
            fillColor: "#3cdcff",
            fillOpacity: 0.05,
            interactive: false,
          }).addTo(map);
          void loadPois();
        },
        () => void loadPois(),
        { enableHighAccuracy: true, timeout: 8000, maximumAge: 60000 },
      );
    } else {
      void loadPois();
    }

    const onMove = () => void loadPois();
    map.on("moveend", onMove);

    async function loadPois() {
      const m = mapRef.current;
      const layer = poiLayerRef.current;
      if (!m || !layer) return;
      const b = m.getBounds();
      try {
        const pois = await api.listPois({
          south: b.getSouth(),
          west: b.getWest(),
          north: b.getNorth(),
          east: b.getEast(),
        });
        layer.clearLayers();
        const cp = charPosRef.current;
        const center = b.getCenter();
        const ref: [number, number] = cp ?? [center.lat, center.lng];
        const eligible = pois
          // Zu nah am Spieler? Raus — das soll man nicht zu Fuß ablaufen.
          .filter(
            (p) => !cp || distanceKm(cp, [p.latitude_deg, p.longitude_deg]) * 1000 >= MIN_POI_DISTANCE_M,
          )
          // Nur die nächstgelegenen paar zeigen (Performance + Übersicht).
          .map((p) => ({ p, d: distanceKm(ref, [p.latitude_deg, p.longitude_deg]) }))
          .sort((a, b2) => a.d - b2.d)
          .slice(0, MAX_POI_MARKERS);
        for (const { p: poi } of eligible) {
          const marker = L.marker([poi.latitude_deg, poi.longitude_deg], { icon: poiIcon(poi) });
          marker.on("click", () => setSelected(poi));
          layer.addLayer(marker);
        }
      } catch {
        /* stiller Fehler — Karte bleibt nutzbar */
      }
    }

    return () => {
      map.off("moveend", onMove);
      map.remove();
      mapRef.current = null;
      poiLayerRef.current = null;
      charMarkerRef.current = null;
      radiusRef.current = null;
    };
  }, []);

  const activeBikes = (user.bikes ?? []).filter((b) => !b.archived);
  const activeBike = activeBikes.find((b) => b.is_default) ?? activeBikes[0] ?? null;
  const levelPct =
    status && status.xp_for_next_level > 0
      ? (status.xp_into_level / status.xp_for_next_level) * 100
      : 0;
  const selectedDist =
    selected && charPosRef.current
      ? distanceKm(charPosRef.current, [selected.latitude_deg, selected.longitude_deg])
      : null;

  return (
    <div className="sq-map-home">
      <div ref={mapDivRef} className="sq-map-canvas" />
      <div className="sq-map-scanlines" aria-hidden="true" />

      {/* Kopfzeile: Menü + Gold */}
      <div className="sq-map-topbar">
        <button type="button" className="sq-map-chip" onClick={() => navigate("/dashboard")} aria-label="Menü">
          ☰
        </button>
        <div className="sq-map-chip sq-map-gold">🪙 {user.gold ?? 0}</div>
      </div>

      {/* Ausgewählter Punkt */}
      {selected && (
        <div className="sq-map-poicard">
          <div className="sq-map-poicard-head">
            <span className="sq-map-poicard-icon">{poiCategoryIcon(selected.category)}</span>
            <div>
              <div className="sq-map-poicard-name">
                {selected.name ?? (selected.discovered ? poiCategoryLabel(t, selected.category) : "Unentdeckter Punkt")}
              </div>
              <div className="sq-map-poicard-meta">
                {poiCategoryLabel(t, selected.category)}
                {selectedDist !== null ? ` · ${selectedDist.toFixed(1)} km Luftlinie` : ""}
              </div>
            </div>
            <button type="button" className="sq-map-poicard-close" onClick={() => setSelected(null)} aria-label="Schließen">
              ✕
            </button>
          </div>
          <div className="sq-map-poicard-hint">
            Fahr aus eigener Kraft dorthin — künftig gibt's Gold &amp; EXP je nach Distanz und Trainingsfaktoren.
          </div>
        </div>
      )}

      {/* HUD unten */}
      <div className="sq-map-hud">
        <button type="button" className="sq-map-quests" onClick={() => navigate("/quests")}>
          <span className="sq-map-quests-icon">🗺️</span>
          <span>Quests</span>
        </button>

        <Link to="/dashboard" className="sq-map-avatar" aria-label="Zum Spiegel">
          <MirrorRing percent={levelPct} level={status?.level ?? null}>
            {status ? (
              <CharacterFigure status={status} bike={activeBike} />
            ) : (
              <div className="sq-map-avatar-load">🚴</div>
            )}
          </MirrorRing>
        </Link>
      </div>
    </div>
  );
}
