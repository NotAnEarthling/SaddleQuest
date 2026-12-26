// Fahrt-Detailanalyse (§3): die gefahrene Route auf der Karte + Höhen-/Watt-/
// Puls-Kurve + ein aus den Kennzahlen abgeleiteter Coaching-Text.
//
// Karte: Leaflet mit OSM-Basemap, aber die Kacheln laufen über den eigenen
// Server (/api/tiles/..., adapters/tiles.py) — kein Dritter sieht am Ausschnitt,
// wo gefahren wurde (§15). Die Route liegt als eingefärbte Linie darüber:
// Watt/Tempo/Höhe/Puls je Abschnitt, umschaltbar. Nur vorhandene Kanäle sind
// wählbar (§3: keine erfundene Kurve).
//
// Kurven: handgezeichnetes SVG wie ProgressCharts (kein recharts — Pi-Build-RAM).
// Anders als dort ist die y-Achse hier NICHT auf 0 fixiert: Ein Höhenprofil über
// EINE Fahrt zeigt die Form des Geländes, kein Größenvergleich über die Zeit —
// eine 0-Achse plättete Brandenburg zur Geraden. Beide Enden sind beschriftet,
// damit die Spanne ehrlich ablesbar bleibt.

import { useEffect, useMemo, useRef, useState } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import * as api from "../api";
import { useT, type TFunc } from "../i18n";
import { useUnits, type UnitsValue } from "../units";
import { metricColor, routeScaleStops } from "../theme";
import type { Ride, Track } from "../types";

type MetricKey = "speed" | "ele" | "power" | "hr";

interface MetricDef {
  key: MetricKey;
  labelKey: string;
  unit: string;
  // Rohwert (SI) -> Anzeigewert (z. B. m/s -> km/h).
  toDisplay: (v: number) => number;
  color: string; // Kurvenfarbe (Legende/SVG); die Karte färbt per Skala.
}

const METRICS: MetricDef[] = [
  { key: "speed", labelKey: "rideTrack.metricSpeed", unit: "km/h", toDisplay: (v) => v * 3.6, color: metricColor.speed },
  { key: "ele", labelKey: "rideTrack.metricEle", unit: "m", toDisplay: (v) => v, color: metricColor.ele },
  { key: "power", labelKey: "rideTrack.metricPower", unit: "W", toDisplay: (v) => v, color: metricColor.power },
  { key: "hr", labelKey: "rideTrack.metricHr", unit: "bpm", toDisplay: (v) => v, color: metricColor.hr },
];

/** Rohkanal aus dem Track holen (speed ist immer da, Rest kann null sein). */
function channel(track: Track, key: MetricKey): (number | null)[] | null {
  if (key === "speed") return track.speed;
  return track[key];
}

// Tempo und Höhe folgen der gewählten Einheit; Watt/Puls bleiben, wie sie sind.
function metricToDisplay(m: MetricDef, u: UnitsValue, v: number): number {
  if (m.key === "speed") return u.speedValue(v);
  if (m.key === "ele") return u.elevationValue(v);
  return m.toDisplay(v);
}

function metricUnit(m: MetricDef, u: UnitsValue): string {
  if (m.key === "speed") return u.speedUnit;
  if (m.key === "ele") return u.elevationUnit;
  return m.unit;
}

/** Anzeigewerte eines Kanals; fehlende Punkte bleiben null. */
function displayValues(track: Track, m: MetricDef, u: UnitsValue): (number | null)[] | null {
  const raw = channel(track, m.key);
  if (!raw) return null;
  return raw.map((v) => (v === null ? null : metricToDisplay(m, u, v)));
}

function extent(values: (number | null)[]): [number, number] | null {
  const nums = values.filter((v): v is number => v !== null);
  if (nums.length === 0) return null;
  return [Math.min(...nums), Math.max(...nums)];
}

// Gleichmäßiger Stride (core/track.compress_track) verdichtet die Kurve fürs
// Diagramm — ein echter Spitzenwert kann dabei zwischen zwei Stichproben
// fallen und fehlt dann in `values`. Min/Max NUR aus `values` zu lesen würde
// Achsen-Beschriftung, Routenfarbe und den "Spitze X"-Text in der Coaching-
// Zeile systematisch zu niedrig zeigen (§3: keine Zahl darf kleiner als die
// Wahrheit wirken). `track.ranges` trägt die echte Spanne aus der VOLLEN
// Fahrt (core/track.track_extents) — Fallback auf `extent(values)` nur für
// Bestandsfahrten von vor dieser Änderung, die noch kein `ranges` haben.
function trueExtent(
  track: Track,
  m: MetricDef,
  u: UnitsValue,
  values: (number | null)[],
): [number, number] | null {
  const r = track.ranges?.[m.key];
  if (r) return [metricToDisplay(m, u, r[0]), metricToDisplay(m, u, r[1])];
  return extent(values);
}

/** Wie `trueExtent`, aber ohne Einheiten-Umrechnung — für Stellen, die (wie
 * `coachingText`) die Rohwerte selbst in Text umwandeln. */
function rawExtent(
  track: Track,
  key: MetricKey,
  values: (number | null)[],
): [number, number] | null {
  return track.ranges?.[key] ?? extent(values);
}

// Perzeptueller Farbverlauf niedrig->hoch: Blau -> Grün -> Gelb -> Rot. Ein
// einziger Verlauf für alle Metriken, damit „warm = mehr" überall gleich liest.
const SCALE_STOPS = routeScaleStops;

function hexToRgb(hex: string): [number, number, number] {
  const n = parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

/** Farbe für einen normierten Wert t in [0,1] entlang SCALE_STOPS. */
function colorFor(t: number): string {
  const clamped = Math.max(0, Math.min(1, t));
  const seg = clamped * (SCALE_STOPS.length - 1);
  const i = Math.min(SCALE_STOPS.length - 2, Math.floor(seg));
  const f = seg - i;
  const a = hexToRgb(SCALE_STOPS[i]);
  const b = hexToRgb(SCALE_STOPS[i + 1]);
  const mix = a.map((av, k) => Math.round(av + (b[k] - av) * f));
  return `rgb(${mix[0]},${mix[1]},${mix[2]})`;
}

const NO_DATA_COLOR = "#7a7f87"; // Lücke: grau, statt eine Farbe zu behaupten.

/** Positive Höhendifferenzen summieren, mit kleinem Totband gegen Rauschen. */
function totalAscent(ele: (number | null)[] | null): number | null {
  if (!ele) return null;
  let sum = 0;
  let last: number | null = null;
  for (const v of ele) {
    if (v === null) continue;
    if (last !== null && v - last > 1.0) sum += v - last;
    if (last === null || Math.abs(v - last) > 1.0) last = v;
  }
  return Math.round(sum);
}

function mean(values: (number | null)[]): number | null {
  const nums = values.filter((v): v is number => v !== null);
  if (nums.length === 0) return null;
  return nums.reduce((a, b) => a + b, 0) / nums.length;
}

// --- SVG-Kurve (eine Metrik über die Zeit) --------------------------------------

const CW = 320;
const CH = 80;
const CPAD_B = 10;

function TrackChart({
  values,
  ext,
  m,
  unit,
}: {
  values: (number | null)[];
  ext: [number, number] | null;
  m: MetricDef;
  unit: string;
}) {
  const t = useT();
  if (!ext) return null;
  const [min, max] = ext;
  const span = max - min || 1;
  const n = values.length;

  const x = (i: number) => (n <= 1 ? CW / 2 : (i * CW) / (n - 1));
  const y = (v: number) => CH - CPAD_B - ((v - min) / span) * (CH - CPAD_B - 2);

  // Lücken (null) unterbrechen die Linie, statt sie zu überbrücken (§3).
  const stuecke: string[] = [];
  let d = "";
  values.forEach((v, i) => {
    if (v === null) {
      if (d) stuecke.push(d);
      d = "";
      return;
    }
    d += `${d ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`;
  });
  if (d) stuecke.push(d);

  return (
    <div className="track-chart">
      <div className="track-chart-head">
        <span>
          <i style={{ background: m.color }} /> {t(m.labelKey)}
        </span>
        <span className="chart-max">
          {Math.round(min)}–{Math.round(max)} {unit}
        </span>
      </div>
      <svg viewBox={`0 0 ${CW} ${CH}`} className="chart" role="img" aria-label={t(m.labelKey)}>
        <line x1={0} y1={CH - CPAD_B} x2={CW} y2={CH - CPAD_B} className="chart-axis" />
        {stuecke.map((pfad, k) => (
          <path key={k} d={pfad} fill="none" stroke={m.color} strokeWidth={1.4} />
        ))}
      </svg>
    </div>
  );
}

// --- Karte (Leaflet, eingefärbte Route) -----------------------------------------

function RouteMap({ track, metric }: { track: Track; metric: MetricDef }) {
  const t = useT();
  const u = useUnits();
  const boxRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const routeRef = useRef<L.LayerGroup | null>(null);

  const latlngs = useMemo<[number, number][]>(
    () => track.lat.map((la, i) => [la, track.lon[i]]),
    [track],
  );

  // Karte einmalig aufbauen, wenn der Track da ist.
  useEffect(() => {
    if (!boxRef.current || mapRef.current || latlngs.length === 0) return;
    const map = L.map(boxRef.current, { attributionControl: true });
    L.tileLayer("/api/tiles/{z}/{x}/{y}.png", {
      maxZoom: 19,
      // §15: Attribution bleibt, aber die Kacheln kommen über die eigene Origin.
      attribution: "&copy; OpenStreetMap",
    }).addTo(map);
    map.fitBounds(latlngs, { padding: [16, 16] });
    routeRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;
    return () => {
      map.remove();
      mapRef.current = null;
      routeRef.current = null;
    };
  }, [latlngs]);

  // Route (neu) einfärben, wenn sich die Metrik ändert.
  useEffect(() => {
    const layer = routeRef.current;
    if (!layer || latlngs.length < 2) return;
    layer.clearLayers();

    const values = displayValues(track, metric, u);
    const ext = values ? trueExtent(track, metric, u, values) : null;

    for (let i = 1; i < latlngs.length; i++) {
      let color = metric.color;
      if (values && ext) {
        const v = values[i];
        const [min, max] = ext;
        color = v === null ? NO_DATA_COLOR : colorFor((v - min) / (max - min || 1));
      }
      L.polyline([latlngs[i - 1], latlngs[i]], { color, weight: 4, opacity: 0.9 }).addTo(layer);
    }
    // Start (grün) und Ziel (rot) als kleine Kreise — kein Icon-Asset nötig.
    L.circleMarker(latlngs[0], { radius: 5, color: "#2f9e44", fillOpacity: 1 })
      .bindTooltip(t("rideTrack.start"))
      .addTo(layer);
    L.circleMarker(latlngs[latlngs.length - 1], { radius: 5, color: "#e03131", fillOpacity: 1 })
      .bindTooltip(t("rideTrack.finish"))
      .addTo(layer);
  }, [track, metric, latlngs, t, u]);

  return <div className="ride-map" ref={boxRef} />;
}

// --- Coaching-Text (aus den Kennzahlen abgeleitet, §3 ehrlich) ------------------

function coachingText(track: Track, ride: Ride, t: TFunc, u: UnitsValue): string {
  const teile: string[] = [];
  const avgSpeed = mean(track.speed);
  if (avgSpeed !== null) {
    const speedExt = rawExtent(track, "speed", track.speed);
    const peak = speedExt
      ? t("rideTrack.coachSpeedPeak", { peak: u.speed(speedExt[1]) })
      : "";
    teile.push(t("rideTrack.coachSpeed", { avg: u.speed(avgSpeed) }) + peak + ".");
  }
  const ascent = totalAscent(track.ele);
  if (ascent !== null) {
    teile.push(
      ascent > 0
        ? t("rideTrack.coachAscent", { climb: u.elevation(ascent) })
        : t("rideTrack.coachFlat"),
    );
  }
  const avgPower = track.power ? mean(track.power) : null;
  if (avgPower !== null && ride.score_source === "power") {
    teile.push(t("rideTrack.coachPowerMeasured", { w: Math.round(avgPower) }));
  } else if (avgPower !== null) {
    teile.push(t("rideTrack.coachPowerEstimated", { w: Math.round(avgPower) }));
  }
  const avgHr = track.hr ? mean(track.hr) : null;
  if (avgHr !== null) {
    teile.push(t("rideTrack.coachHr", { bpm: Math.round(avgHr) }));
  }
  return teile.join(" ");
}

// --- Hauptkomponente ------------------------------------------------------------

export default function RideTrackView({ ride }: { ride: Ride }) {
  const t = useT();
  const u = useUnits();
  const [track, setTrack] = useState<Track | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [metric, setMetric] = useState<MetricKey>("speed");

  useEffect(() => {
    let aktiv = true;
    setTrack(null);
    setError(null);
    api
      .getTrack(ride.id)
      .then((t) => aktiv && setTrack(t))
      .catch((err) => aktiv && setError(err instanceof Error ? err.message : String(err)));
    return () => {
      aktiv = false;
    };
  }, [ride.id]);

  if (error) {
    return (
      <section className="card">
        <h2>{t("rideTrack.title")}</h2>
        <p className="error">{error}</p>
      </section>
    );
  }
  if (!track) {
    return (
      <section className="card muted">
        <h2>{t("rideTrack.title")}</h2>
        <p className="reason">{t("rideTrack.loading")}</p>
      </section>
    );
  }
  // Bestandsfahrt: Trackpunkte wurden vor der Einführung gelöscht — ehrlich sagen,
  // statt eine leere Karte zu zeigen (§3).
  if (!track.available || track.point_count === 0) {
    return (
      <section className="card muted">
        <h2>{t("rideTrack.title")}</h2>
        <p className="reason">{t("rideTrack.noRoute")}</p>
      </section>
    );
  }

  // Nur Metriken anbieten, die dieser Track wirklich trägt (§3).
  const verfuegbar = METRICS.filter((m) => {
    const vals = channel(track, m.key);
    return vals !== null && vals.some((v) => v !== null);
  });
  const aktiveMetrik = verfuegbar.find((m) => m.key === metric) ?? verfuegbar[0] ?? METRICS[0];

  return (
    <section className="card">
      <h2>{t("rideTrack.title")}</h2>

      <div className="focus-row">
        <span className="bar-label">{t("rideTrack.colorBy")}</span>
        {verfuegbar.map((m) => (
          <button
            key={m.key}
            className={`focus-btn ${aktiveMetrik.key === m.key ? "focus-active" : ""}`}
            onClick={() => setMetric(m.key)}
          >
            {t(m.labelKey)}
          </button>
        ))}
      </div>

      {track.lat.length > 0 ? (
        <>
          <RouteMap track={track} metric={aktiveMetrik} />
          <div className="map-legend">
            <span>{t("rideTrack.less")}</span>
            <i className="map-scale" />
            <span>
              {t("rideTrack.more")} {metricUnit(aktiveMetrik, u)}
            </span>
          </div>
        </>
      ) : (
        // Heimtrainer: keine Strecke in der Welt — ehrlich keine Karte (§3).
        <p className="reason">🏠 {t("rideTrack.indoorNoMap")}</p>
      )}

      <p className="reason">{coachingText(track, ride, t, u)}</p>

      <div className="track-charts">
        {verfuegbar.map((m) => {
          const vals = displayValues(track, m, u);
          if (!vals) return null;
          const ext = trueExtent(track, m, u, vals);
          return <TrackChart key={m.key} values={vals} ext={ext} m={m} unit={metricUnit(m, u)} />;
        })}
      </div>
    </section>
  );
}
