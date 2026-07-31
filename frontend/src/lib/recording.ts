// Browser-Aufnahme (§9/§15): GPS-Punkte sammeln und als GPX serialisieren.
//
// Bewusst KEIN zweiter Einlese-Pfad im Backend: Was hier aufgezeichnet wird,
// geht als GPX durch denselben Upload wie eine importierte Datei. Eine im
// Browser aufgezeichnete Fahrt ist damit für den Server nicht von einer aus
// Komoot/Strava exportierten zu unterscheiden — dieselbe Physik, dieselbe
// Ehrlichkeit (score_source "gps"). Herzfrequenz käme später per Web Bluetooth
// als <hr>-Extension dazu; der Parser liest sie schon.

export interface RecordedPoint {
  lat: number;
  lon: number;
  // Höhe [m] aus der Browser-Geolocation — oft null/ungenau (§ „Höhe schwach").
  ele: number | null;
  // Zeitstempel [ms seit Epoch].
  t: number;
}

const EARTH_RADIUS_M = 6371008.8;

/** Abstand zweier Punkte [m] (Haversine) — für die Live-Distanz. */
export function haversineM(a: RecordedPoint, b: RecordedPoint): number {
  const toRad = Math.PI / 180;
  const dLat = (b.lat - a.lat) * toRad;
  const dLon = (b.lon - a.lon) * toRad;
  const lat1 = a.lat * toRad;
  const lat2 = b.lat * toRad;
  const h =
    Math.sin(dLat / 2) ** 2 + Math.cos(lat1) * Math.cos(lat2) * Math.sin(dLon / 2) ** 2;
  return 2 * EARTH_RADIUS_M * Math.asin(Math.min(1, Math.sqrt(h)));
}

/** Aufsummierte Streckenlänge [m] über alle Punkte. */
export function totalDistanceM(points: RecordedPoint[]): number {
  let sum = 0;
  for (let i = 1; i < points.length; i++) sum += haversineM(points[i - 1], points[i]);
  return sum;
}

function escapeXml(text: string): string {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

/**
 * GPX 1.1 aus den aufgezeichneten Punkten. `<type>cycling</type>` deklariert die
 * Sportart bewusst als Rad — die „Fahrt aufzeichnen"-Funktion IST eine
 * Rad-Deklaration, gleichwertig zu Komoots „racebike" (core/activity.py nimmt
 * eindeutige Angaben ohne Tempo-Gate an).
 */
export function buildGpx(points: RecordedPoint[], name: string): string {
  const safeName = escapeXml(name.trim() || "Aufgezeichnete Fahrt");
  const rows = points
    .map((p) => {
      const ele = p.ele !== null && Number.isFinite(p.ele) ? `<ele>${p.ele.toFixed(1)}</ele>` : "";
      const time = `<time>${new Date(p.t).toISOString()}</time>`;
      return `      <trkpt lat="${p.lat.toFixed(6)}" lon="${p.lon.toFixed(6)}">${ele}${time}</trkpt>`;
    })
    .join("\n");
  return (
    '<?xml version="1.0" encoding="UTF-8"?>\n' +
    '<gpx version="1.1" creator="Saddlequest" xmlns="http://www.topografix.com/GPX/1/1">\n' +
    "  <trk>\n" +
    `    <name>${safeName}</name>\n` +
    "    <type>cycling</type>\n" +
    "    <trkseg>\n" +
    rows +
    "\n    </trkseg>\n" +
    "  </trk>\n" +
    "</gpx>\n"
  );
}

/** GPX als hochladbare Datei (dateiname mit Zeitstempel). */
export function gpxFile(points: RecordedPoint[], name: string): File {
  const gpx = buildGpx(points, name);
  const stamp = new Date().toISOString().slice(0, 19).replace(/[:T]/g, "-");
  return new File([gpx], `saddlequest-${stamp}.gpx`, { type: "application/gpx+xml" });
}
