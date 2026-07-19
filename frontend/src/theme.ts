// Design-Tokens (Farben) — die EINE Quelle für alle Farben, die in JS/SVG/Leaflet
// gesetzt werden (Spiegel-Figur, Verlaufsdiagramme, Karten-Einfärbung). Vorher
// lagen sie als Hex-Literale verstreut in MirrorFigure/ProgressCharts/
// RideTrackView — ein Re-Theme hätte dort nicht gegriffen.
//
// CSS-seitige Farben stehen spiegelbildlich in styles.css :root (gleiche Namen,
// gleiche Werte). Für ein Design-Werkzeug (Claude Design) steht die Farbwelt
// damit benannt an genau zwei zentralen Stellen statt in Dutzenden Literalen.
// WICHTIG: Werte hier und in styles.css :root synchron halten.

// Form-Stufen (§6) — Trikot-/Rahmenfarbe der Spiegel-Figur je Stufe.
export const stufeColor: Record<string, string> = {
  NEULING: "#9aa0a6",
  WANDERER: "#7cb342",
  PFADFINDER: "#29b6f6",
  VETERAN: "#ab47bc",
  GRENZGAENGER: "#ef5350",
  LEGENDE: "#f6c453",
};
export const stufeColorFallback = "#9aa0a6"; // unbekannte Stufe
export const stufeColorUnranked = "#5f6368"; // noch nicht eingestuft

// Skill-Trees (§12) in den Verlaufsdiagrammen.
export const skillColor: Record<string, string> = {
  climber: "#7cc4ff",
  sprinter: "#ffd166",
  rouleur: "#8ce99a",
};

// Diagramm-Serien (ProgressCharts).
export const chartColor = {
  form: "#8ce99a",
  fatigue: "#ff8787",
  distance: "#7cc4ff",
  best20: "#ffd166",
  np: "#b197fc",
  speedTop: "#ff8787",
  speedAvg: "#7cc4ff",
};

// Fahrt-Detail: Metrik-Kurven + eingefärbte Route (RideTrackView).
export const metricColor: Record<string, string> = {
  speed: "#7cc4ff",
  ele: "#8ce99a",
  power: "#ffd166",
  hr: "#ff8787",
};
// Farbverlauf der Route, niedrig -> hoch (muss zu .map-scale in styles.css passen).
export const routeScaleStops = ["#4a90d9", "#8ce99a", "#ffd166", "#ff8787"];
export const routeNoData = "#7a7f87"; // Lücke: grau, keine Farbe behaupten
export const routeStart = "#2f9e44";
export const routeEnd = "#e03131";

// Spiegel-Figur-Kulisse (MirrorFigure).
export const figureColor = {
  mountain: "#3c4a57",
  bolt: "#f6c453",
  road: "#5b6a78",
  waitText: "#8a929c",
  auraOk: "rgba(124,179,66,0.30)", // Mana >= 0: grüne Aura
  auraLow: "rgba(126,87,194,0.25)", // Mana < 0: violette Aura
};
