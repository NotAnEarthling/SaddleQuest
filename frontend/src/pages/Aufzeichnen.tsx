// Fahrt im Browser aufzeichnen (/aufzeichnen, §9/§15).
//
// Erspart den Umweg über Radcomputer/Strava/Komoot und lässt Leute ganz ohne
// externes Gerät Touren erfassen: GPS im Browser sammeln, am Ende als GPX durch
// denselben Upload schicken wie eine importierte Datei (kein zweiter Ingest).
//
// Ehrlich benannte Grenze (siehe useRideRecorder): zuverlässig nur mit wachem
// Bildschirm — Handy an den Lenker. Hintergrund-Tracking bei gesperrtem Gerät
// kann eine Web-App nicht leisten; das könnte erst eine native App.

import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import * as api from "../api";
import { useRideRecorder } from "../hooks/useRideRecorder";
import { useDash } from "../hooks/useDash";
import { useT } from "../i18n";
import { useUnits } from "../units";
import { gpxFile } from "../lib/recording";

function fmtDuration(totalS: number): string {
  const s = Math.floor(totalS % 60);
  const m = Math.floor((totalS / 60) % 60);
  const h = Math.floor(totalS / 3600);
  const pad = (n: number) => String(n).padStart(2, "0");
  return h > 0 ? `${h}:${pad(m)}:${pad(s)}` : `${m}:${pad(s)}`;
}

export default function Aufzeichnen() {
  const rec = useRideRecorder();
  const { refresh } = useDash();
  const navigate = useNavigate();
  const t = useT();
  const u = useUnits();

  const [name, setName] = useState("");
  const [useOsm, setUseOsm] = useState(true);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  const mapRef = useRef<L.Map | null>(null);
  const mapNode = useRef<HTMLDivElement | null>(null);
  const lineRef = useRef<L.Polyline | null>(null);
  const dotRef = useRef<L.CircleMarker | null>(null);

  // Nur während der Aufnahme/Pause zeigen wir die Live-Karte — im Review-Panel
  // wird der Container nicht gerendert, darum darf showMap dort nicht true sein
  // (sonst hinge Leaflet an einem abgehängten DOM-Knoten). Nach dem Speichern
  // trägt die Fahrt-Detailseite die Karte.
  const showMap =
    (rec.state === "recording" || rec.state === "paused") && rec.points.length > 0;

  // Karte einmalig aufbauen, sobald der Container sichtbar ist.
  useEffect(() => {
    if (!showMap || !mapNode.current || mapRef.current) return;
    const map = L.map(mapNode.current, { zoomControl: true, attributionControl: false });
    L.tileLayer("/api/tiles/{z}/{x}/{y}.png", { maxZoom: 19 }).addTo(map);
    map.setView([rec.points[0].lat, rec.points[0].lon], 16);
    lineRef.current = L.polyline([], { color: "#2f855a", weight: 5 }).addTo(map);
    dotRef.current = L.circleMarker([rec.points[0].lat, rec.points[0].lon], {
      radius: 7,
      color: "#fff",
      weight: 2,
      fillColor: "#2f855a",
      fillOpacity: 1,
    }).addTo(map);
    mapRef.current = map;
  }, [showMap, rec.points]);

  // Linie + Positionspunkt bei jedem neuen Fix aktualisieren.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || rec.points.length === 0) return;
    const latlngs = rec.points.map((p) => [p.lat, p.lon] as [number, number]);
    lineRef.current?.setLatLngs(latlngs);
    const last = latlngs[latlngs.length - 1];
    dotRef.current?.setLatLng(last);
    // Der Karte folgen, solange aufgenommen wird (nicht im Review, da darf man
    // frei schauen).
    if (rec.state === "recording") {
      map.panTo(last, { animate: true });
    }
  }, [rec.points, rec.state]);

  // Karte abbauen, wenn sie nicht mehr gebraucht wird (Zustand zurück auf idle).
  useEffect(() => {
    if (!showMap && mapRef.current) {
      mapRef.current.remove();
      mapRef.current = null;
      lineRef.current = null;
      dotRef.current = null;
    }
  }, [showMap]);

  async function save() {
    setSaving(true);
    setSaveError(null);
    try {
      const file = gpxFile(rec.points, name);
      const ride = await api.uploadRide(file, useOsm);
      rec.discard();
      await refresh();
      navigate(`/rides/${ride.id}`);
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  }

  // Live-Anzeige: Distanz mit 2 Nachkommastellen (feiner als die Listen), Tempo
  // und GPS-Genauigkeit über die gewählte Einheit.
  const distStr = `${u.num(u.distanceValue(rec.distanceM), 2)} ${u.distanceUnit}`;
  const avgStr = u.speed(rec.durationS > 0 ? rec.distanceM / rec.durationS : 0);

  return (
    <>
      <div>
        <div style={{ fontFamily: "var(--font-heading)", fontSize: 26 }}>{t("record.title")}</div>
        <div style={{ color: "var(--color-neutral-700)", marginTop: 4 }}>{t("record.subtitle")}</div>
      </div>

      {rec.recovered && rec.state === "paused" && (
        <div className="card" style={{ borderColor: "var(--color-accent-2-500)" }}>
          <b>{t("record.recoveredTitle")}</b> {t("record.recoveredText")}
        </div>
      )}

      {rec.gpsError && <p className="error">{t(`record.gps.${rec.gpsError}`)}</p>}

      {rec.state === "idle" && (
        <div className="card sq-rec-hero">
          <div style={{ fontSize: 44 }} aria-hidden>
            🛰️
          </div>
          <p className="reason" style={{ maxWidth: 460 }}>
            {t("record.idleHintA")} <b>{t("record.idleHintImportant")}</b> {t("record.idleHintB")}
          </p>
          <button type="button" className="btn btn-primary btn-block" onClick={rec.start}>
            ● {t("record.start")}
          </button>
        </div>
      )}

      {(rec.state === "recording" || rec.state === "paused") && (
        <>
          <div className="sq-rec-stats">
            <Stat label={t("record.stat.time")} value={fmtDuration(rec.durationS)} />
            <Stat label={t("record.stat.distance")} value={distStr} />
            <Stat label={t("record.stat.avgSpeed")} value={avgStr} />
            <Stat
              label="GPS"
              value={rec.lastAccuracyM !== null ? `±${u.elevation(rec.lastAccuracyM)}` : "…"}
            />
          </div>

          <div
            className={`sq-rec-badge${rec.state === "recording" ? " live" : ""}`}
            aria-live="polite"
          >
            {rec.state === "recording"
              ? `● ${t("record.recordingPoints", { count: rec.points.length })}`
              : `❚❚ ${t("record.paused")}`}
          </div>

          {rec.state === "recording" && !rec.wakeLockActive && (
            <div className="card" style={{ borderColor: "var(--fatigue)", color: "var(--fatigue)" }}>
              {t("record.warnNoWakeLock")}
            </div>
          )}
          {rec.state === "recording" && rec.gpsStale && (
            <div className="card" style={{ borderColor: "var(--fatigue)" }}>
              {t("record.warnGpsStale")}
            </div>
          )}

          {showMap && <div ref={mapNode} className="sq-rec-map" />}

          <div className="sq-rec-controls">
            {rec.state === "recording" ? (
              <button type="button" className="btn btn-secondary" onClick={rec.pause}>
                ❚❚ {t("record.pause")}
              </button>
            ) : (
              <button type="button" className="btn btn-primary" onClick={rec.resume}>
                ▶ {t("record.resume")}
              </button>
            )}
            <button
              type="button"
              className="btn"
              style={{ background: "var(--fatigue)", color: "#fff" }}
              onClick={rec.stop}
            >
              ■ {t("record.stop")}
            </button>
          </div>
        </>
      )}

      {rec.state === "review" && (
        <div className="card sq-settings">
          <h2>{t("record.saveTitle")}</h2>
          {rec.points.length < 2 ? (
            <>
              <p className="reason">{t("record.tooFew")}</p>
              <button type="button" className="btn btn-secondary" onClick={rec.discard}>
                {t("record.discard")}
              </button>
            </>
          ) : (
            <>
              <div className="sq-rec-stats" style={{ marginBottom: 4 }}>
                <Stat label={t("record.stat.time")} value={fmtDuration(rec.durationS)} />
                <Stat label={t("record.stat.distance")} value={distStr} />
                <Stat label={t("record.stat.avgSpeed")} value={avgStr} />
                <Stat label={t("record.stat.points")} value={String(rec.points.length)} />
              </div>
              <label>
                <span className="sq-label">{t("record.nameLabel")}</span>
                <input
                  className="sq-input"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder={t("record.namePlaceholder")}
                />
              </label>
              <label
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 8,
                  fontSize: 14,
                  color: "var(--color-neutral-700)",
                }}
              >
                <input
                  type="checkbox"
                  checked={useOsm}
                  onChange={(e) => setUseOsm(e.target.checked)}
                  style={{ width: "auto" }}
                />
                {t("record.osmLabel")}
              </label>
              {saveError && <p className="error">{saveError}</p>}
              <div className="sq-rec-controls">
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={saving}
                  onClick={() => void save()}
                >
                  {saving ? t("common.saving") : t("record.save")}
                </button>
                <button
                  type="button"
                  className="btn btn-ghost"
                  disabled={saving}
                  onClick={rec.discard}
                >
                  {t("record.discard")}
                </button>
              </div>
            </>
          )}
        </div>
      )}
    </>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="sq-rec-stat">
      <div className="sq-rec-stat-value">{value}</div>
      <div className="sq-rec-stat-label">{label}</div>
    </div>
  );
}
