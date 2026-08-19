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
import { isOnboardingDone, useDash } from "../hooks/useDash";
import { useRideRecorder } from "../hooks/useRideRecorder";
import { useT } from "../i18n";
import { useUnits } from "../units";
import { gpxFile, haversineM, type RecordedPoint } from "../lib/recording";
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

// mm:ss bzw. h:mm:ss für die Fahrzeit-Anzeige im Aufnahme-HUD.
function fmtDuration(totalS: number): string {
  const s = Math.floor(totalS % 60);
  const m = Math.floor((totalS / 60) % 60);
  const h = Math.floor(totalS / 3600);
  const pad = (n: number) => String(n).padStart(2, "0");
  return h > 0 ? `${h}:${pad(m)}:${pad(s)}` : `${m}:${pad(s)}`;
}

// Momentan-Tempo [m/s] aus den letzten ~6 s — ruhiger als nur der letzte Punkt,
// aber reaktiv genug fürs Live-HUD. Vor dem zweiten Fix noch 0.
function currentSpeedMps(points: RecordedPoint[]): number {
  if (points.length < 2) return 0;
  const last = points[points.length - 1];
  const cutoff = last.t - 6000;
  let i = points.length - 1;
  while (i > 0 && points[i - 1].t >= cutoff) i--;
  let dist = 0;
  for (let k = i + 1; k < points.length; k++) dist += haversineM(points[k - 1], points[k]);
  const dt = (last.t - points[i].t) / 1000;
  return dt > 0 ? dist / dt : 0;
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
  const { status, refresh } = useDash();
  const navigate = useNavigate();
  const t = useT();
  const u = useUnits();
  const rec = useRideRecorder();
  const mapDivRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const poiLayerRef = useRef<L.LayerGroup | null>(null);
  const charMarkerRef = useRef<L.Marker | null>(null);
  const radiusRef = useRef<L.Circle | null>(null);
  const trackRef = useRef<L.Polyline | null>(null);
  const charPosRef = useRef<[number, number] | null>(null);
  const loadPoisRef = useRef<(() => void) | null>(null);
  const [selected, setSelected] = useState<Poi | null>(null);

  // Aufnahme-Zustand als Ref, damit die (einmal aufgesetzte) moveend-Callback den
  // aktuellen Zustand sieht, ohne die Karte neu zu initialisieren.
  const recStateRef = useRef(rec.state);
  recStateRef.current = rec.state;

  // POIs erst NACH bestandener Aufnahmeprüfung (§7). Vorher zeigt die Karte nur
  // Charakter + Aufnahme. Als Ref, damit die einmal aufgesetzte loadPois-Closure
  // den aktuellen Stand sieht.
  const onboardingDone = isOnboardingDone(status) === true;
  const onboardingDoneRef = useRef(onboardingDone);
  onboardingDoneRef.current = onboardingDone;

  // Speichern-Overlay nach dem Beenden.
  const [rideName, setRideName] = useState("");
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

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
    // Neon-Spur der laufenden Aufnahme (leer, bis Punkte kommen).
    trackRef.current = L.polyline([], { color: "#34d9ff", weight: 5, opacity: 0.9 }).addTo(map);

    // Standort → Charakter-Punkt. Fallback bleibt die Mitte.
    if ("geolocation" in navigator) {
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          const here: [number, number] = [pos.coords.latitude, pos.coords.longitude];
          charPosRef.current = here;
          map.setView(here, 15);
          charMarkerRef.current = L.marker(here, { icon: characterIcon(), zIndexOffset: 1000 }).addTo(map);
          void loadPois();
        },
        () => void loadPois(),
        { enableHighAccuracy: true, timeout: 8000, maximumAge: 60000 },
      );
    } else {
      void loadPois();
    }

    // Während der Aufnahme folgt die Karte dem Fahrer (viele panTo) — dann NICHT
    // bei jedem Schwenk die POIs neu laden (spart Requests und Neuaufbau).
    const onMove = () => {
      if (recStateRef.current === "recording") return;
      void loadPois();
    };
    map.on("moveend", onMove);

    async function loadPois() {
      const m = mapRef.current;
      const layer = poiLayerRef.current;
      if (!m || !layer) return;
      // Vor bestandener Aufnahmeprüfung: keine Punkte, kein Ring (§7).
      if (!onboardingDoneRef.current) {
        layer.clearLayers();
        if (radiusRef.current) {
          radiusRef.current.remove();
          radiusRef.current = null;
        }
        return;
      }
      // Neon-Ring am Spieler (Mindestabstand) — einmalig, sobald Position bekannt.
      const cp0 = charPosRef.current;
      if (cp0 && !radiusRef.current) {
        radiusRef.current = L.circle(cp0, {
          radius: MIN_POI_DISTANCE_M,
          color: "#3cdcff",
          weight: 1.5,
          dashArray: "6 8",
          fill: true,
          fillColor: "#3cdcff",
          fillOpacity: 0.05,
          interactive: false,
        }).addTo(m);
      }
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
    loadPoisRef.current = loadPois;

    return () => {
      map.off("moveend", onMove);
      map.remove();
      mapRef.current = null;
      poiLayerRef.current = null;
      charMarkerRef.current = null;
      radiusRef.current = null;
      trackRef.current = null;
      loadPoisRef.current = null;
    };
  }, []);

  // Aufnahmeprüfung bestanden, während die Karte offen ist? Dann die Punkte
  // nachladen; frisch verloren (theoretisch) → Layer + Ring leeren.
  useEffect(() => {
    if (onboardingDone) {
      loadPoisRef.current?.();
    } else {
      poiLayerRef.current?.clearLayers();
      radiusRef.current?.remove();
      radiusRef.current = null;
    }
  }, [onboardingDone]);

  // Aufnahme-Spur zeichnen: bei jedem neuen Fix die Polylinie verlängern, den
  // Charakter-Punkt mitnehmen und (während aufgenommen wird) der Karte folgen.
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (rec.points.length === 0) {
      trackRef.current?.setLatLngs([]);
      return;
    }
    const latlngs = rec.points.map((p) => [p.lat, p.lon] as [number, number]);
    trackRef.current?.setLatLngs(latlngs);
    const last = latlngs[latlngs.length - 1];
    charPosRef.current = last;
    if (!charMarkerRef.current) {
      charMarkerRef.current = L.marker(last, { icon: characterIcon(), zIndexOffset: 1000 }).addTo(map);
    } else {
      charMarkerRef.current.setLatLng(last);
    }
    if (rec.state === "recording") map.panTo(last, { animate: true });
  }, [rec.points, rec.state]);

  // Beim Start der Aufnahme näher heranzoomen (auf den Fahrer).
  useEffect(() => {
    const map = mapRef.current;
    if (map && rec.state === "recording" && charPosRef.current) {
      map.setView(charPosRef.current, Math.max(map.getZoom(), 16));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rec.state]);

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

  // Aufnahme-Live-Werte fürs HUD.
  const recording = rec.state === "recording" || rec.state === "paused";
  const speedStr = u.speed(currentSpeedMps(rec.points));
  const recDistStr = `${u.num(u.distanceValue(rec.distanceM), 2)} ${u.distanceUnit}`;
  const recTimeStr = fmtDuration(rec.durationS);

  async function saveRide() {
    setSaving(true);
    setSaveError(null);
    try {
      // Gleicher Upload-Pfad wie /aufzeichnen: GPX → uploadRide (kein zweiter Ingest).
      const file = gpxFile(rec.points, rideName);
      const ride = await api.uploadRide(file, true);
      rec.discard();
      setRideName("");
      await refresh();
      navigate(`/rides/${ride.id}`);
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  }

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

      {/* Solange die Aufnahmeprüfung läuft: erklären, warum die Karte leer ist. */}
      {!onboardingDone && !recording && (
        <div className="sq-map-lockchip">🔒 Punkte erscheinen nach der Aufnahmeprüfung</div>
      )}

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

      {/* HUD unten — nur im Ruhezustand: Quests links, Avatar rechts */}
      {rec.state === "idle" && (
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
      )}

      {/* Aufnahme-HUD (unten links): Tempo · Strecke · Zeit */}
      {recording && (
        <div className="sq-map-rechud" aria-live="polite">
          {rec.state === "paused" && <div className="sq-map-recpaused">❚❚ Pausiert</div>}
          <div className="sq-map-recstat">
            <span className="v">{speedStr}</span>
            <span className="l">Tempo</span>
          </div>
          <div className="sq-map-recstat">
            <span className="v">{recDistStr}</span>
            <span className="l">Strecke</span>
          </div>
          <div className="sq-map-recstat">
            <span className="v">{recTimeStr}</span>
            <span className="l">Zeit</span>
          </div>
        </div>
      )}

      {/* GPS-Warnung während der Aufnahme */}
      {recording && rec.gpsError && (
        <div className="sq-map-gpswarn">{t(`record.gps.${rec.gpsError}`)}</div>
      )}

      {/* Aufnahme starten/pausieren/beenden — mittig unten */}
      {rec.state !== "review" && (
        <div className="sq-map-recbtn-wrap">
          {rec.state === "recording" && (
            <button
              type="button"
              className="sq-map-recsub"
              onClick={rec.pause}
              aria-label="Aufnahme pausieren"
            >
              ❚❚
            </button>
          )}
          {rec.state === "paused" && (
            <button
              type="button"
              className="sq-map-recsub resume"
              onClick={rec.resume}
              aria-label="Aufnahme fortsetzen"
            >
              ▶
            </button>
          )}
          <button
            type="button"
            className={`sq-map-recbtn${rec.state === "recording" ? " live" : ""}${rec.state === "paused" ? " paused" : ""}`}
            onClick={recording ? rec.stop : rec.start}
            aria-label={recording ? "Aufnahme beenden" : "Aufnahme starten"}
          >
            <span className="sq-map-recbtn-glyph">{recording ? "■" : "●"}</span>
          </button>
        </div>
      )}

      {/* Speichern-Overlay nach dem Beenden */}
      {rec.state === "review" && (
        <div className="sq-map-saveoverlay">
          <div className="sq-map-savecard">
            {rec.points.length < 2 ? (
              <>
                <div className="sq-map-savetitle">Zu kurz zum Speichern</div>
                <p className="sq-map-savehint">
                  Es kamen zu wenige GPS-Punkte zusammen — schalte den Standort frei und fahr ein Stück.
                </p>
                <div className="sq-map-savebtns">
                  <button type="button" className="btn btn-ghost" onClick={rec.discard}>
                    Verwerfen
                  </button>
                </div>
              </>
            ) : (
              <>
                <div className="sq-map-savetitle">Fahrt speichern?</div>
                <div className="sq-map-saverow">
                  <div>
                    <div className="v">{recDistStr}</div>
                    <div className="l">Strecke</div>
                  </div>
                  <div>
                    <div className="v">{recTimeStr}</div>
                    <div className="l">Zeit</div>
                  </div>
                </div>
                <input
                  className="sq-input"
                  value={rideName}
                  onChange={(e) => setRideName(e.target.value)}
                  placeholder="Name (optional)"
                />
                {saveError && <p className="error">{saveError}</p>}
                <div className="sq-map-savebtns">
                  <button
                    type="button"
                    className="btn btn-primary"
                    disabled={saving}
                    onClick={() => void saveRide()}
                  >
                    {saving ? "Speichert…" : "Speichern"}
                  </button>
                  <button
                    type="button"
                    className="btn btn-ghost"
                    disabled={saving}
                    onClick={rec.discard}
                  >
                    Verwerfen
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
