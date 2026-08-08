// Design-Tokens (Farben) — die EINE Quelle für alle Farben, die in JS/SVG/Leaflet
// gesetzt werden (Spiegel-Figur, Verlaufsdiagramme, Karten-Einfärbung).
//
// Abgestimmt auf das Design-System aus Claude Design (warmes Creme, blaugrauer
// Akzent #6d92a3, Oliv #7a8a5e). Die vorherigen Werte waren fuer das alte
// dunkle Theme gemacht und wirkten auf hellem Grund grell/ausgewaschen.
//
// CSS-seitige Farben stehen spiegelbildlich in styles.css :root.
// WICHTIG: routeScaleStops muss zum Verlauf von .map-scale passen.

// Form-Stufen (§6) — Trikot-/Rahmenfarbe der Spiegel-Figur je Stufe.
// Aufsteigend: gedeckt -> Oliv -> Blaugrau -> Violett -> Kupfer -> Gold.
export const stufeColor: Record<string, string> = {
  NEULING: "#a19786",
  WANDERER: "#7a8a5e",
  PFADFINDER: "#6d92a3",
  VETERAN: "#8c6a9e",
  GRENZGAENGER: "#b2622d",
  LEGENDE: "#c9a227",
};
export const stufeColorFallback = "#a19786"; // unbekannte Stufe
export const stufeColorUnranked = "#c0b6a5"; // noch nicht eingestuft

// Skill-Trees (§12): Berg = Blaugrau (Fels/Himmel), Antritt = Gold (Blitz),
// Ausdauer = Oliv (die lange Strasse).
export const skillColor: Record<string, string> = {
  climber: "#6d92a3",
  sprinter: "#c9932b",
  rouleur: "#7a8a5e",
};

// Diagramm-Serien (ProgressCharts).
export const chartColor = {
  form: "#7a8a5e",
  fatigue: "#b2622d",
  distance: "#6d92a3",
  best20: "#c9932b",
  np: "#8c6a9e",
  speedTop: "#b2622d",
  speedAvg: "#6d92a3",
};

// Fahrt-Detail: Metrik-Kurven + eingefärbte Route (RideTrackView).
export const metricColor: Record<string, string> = {
  speed: "#6d92a3",
  ele: "#7a8a5e",
  power: "#c9932b",
  hr: "#b2622d",
};
// Farbverlauf der Route, niedrig -> hoch. Muss zu .map-scale in styles.css
// passen und auf der hellen OSM-Karte lesbar bleiben (darum kraeftig).
export const routeScaleStops = ["#4a6fa5", "#7a8a5e", "#c9932b", "#a33a2a"];
export const routeNoData = "#a19786"; // Lücke: neutral, keine Farbe behaupten
export const routeStart = "#4a7c3f";
export const routeEnd = "#a33a2a";

// Spiegel-Figur-Kulisse (MirrorFigure).
export const figureColor = {
  mountain: "#8fa0a8",
  bolt: "#c9932b",
  road: "#a19786",
  waitText: "#82796a",
  auraOk: "rgba(122,138,94,0.30)", // Mana >= 0: olivgrüne Aura
  auraLow: "rgba(140,106,158,0.25)", // Mana < 0: violette Aura
  battery: "#3fae6b", // E-Bike-Akku am Rahmen (§13): grün, klar als Motor lesbar
  batteryBolt: "#ffffff", // Blitz auf dem Akku
};
