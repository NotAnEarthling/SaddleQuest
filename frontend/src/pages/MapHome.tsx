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

import { useEffect, useRef, useState, type ChangeEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import * as maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import "../lib/maplibreWorker";
import * as api from "../api";
import { isNative } from "../lib/geo";
import { NAV } from "../components/AppShell";
import Avatar3D from "../components/Avatar3D";
import { AvatarMapLayer } from "../components/AvatarMapLayer";
import CharacterFigure, { MirrorStatusBackdrop } from "../components/CharacterFigure";
import { showMapAvatar3D } from "../features";
import { useAvatarLook } from "../hooks/useAvatarLook";
import { useWidgetPortraitSync } from "../widgetPortrait";
import MirrorRing from "../components/MirrorRing";
import { useAuth, useCurrentUser } from "../hooks/useAuth";
import { isOnboardingDone, useDash } from "../hooks/useDash";
import { useRideRecorder } from "../hooks/useRideRecorder";
import { useT } from "../i18n";
import { useUnits } from "../units";
import { gpxFile, haversineM, type RecordedPoint } from "../lib/recording";
import { rasterNightStyle } from "../lib/mapStyle";
import { ensurePmtilesProtocol, protomapsVectorStyle } from "../lib/mapStyleVector";
import { circleFeature } from "../lib/fog";
import { poiCategoryIcon, poiCategoryLabel } from "../labels";
import type { Poi } from "../types";

const EMPTY_LINE: GeoJSON.Feature<GeoJSON.LineString> = {
  type: "Feature",
  properties: {},
  geometry: { type: "LineString", coordinates: [] },
};

// Eine aktive Route auf der Karte — egal ob Tour-Vorschlag (§10.2) oder
// Navigation zu einem Ziel. Vereinheitlicht, damit Zeichnen/GPX/Info-Band beides
// tragen. `destName` gesetzt = Navigation, `poiCount` gesetzt = Tour-Vorschlag.
interface ActiveRoute {
  coords: [number, number][]; // [lat, lon]
  lengthKm: number;
  durationMin: number;
  gpx: string;
  poiCount?: number;
  unexploredCount?: number; // angesteuerte Neuland-Felder (Bias unerkundetes Terrain)
  destName?: string;
}

// Fallback-Mitte (Potsdam), falls kein Standort verfügbar ist.
const FALLBACK_CENTER: [number, number] = [52.4009, 13.0591];

// Mindestabstand (m), ab dem ein POI überhaupt angezeigt wird. Näheres wäre zu
// Fuß erreichbar — man soll aber FAHREN. 2 km = jenseits bequemen Gehens, mit dem
// Rad trivial. Bewusst eine Konstante (leicht justierbar, 1500–3000 sinnvoll).
const MIN_POI_DISTANCE_M = 2000;

// Höchstens so viele BEKANNTE (entdeckte) Punkte gleichzeitig — die fernen
// „Hinfahr"-Ziele. Es werden die NÄCHSTGELEGENEN jenseits des Radius gezeigt;
// beim Bewegen/Zoomen erscheinen dadurch von selbst wieder andere.
const MAX_POI_MARKERS = 8;

// Höchstens so viele UNBEKANNTE „?"-Punkte im Entdecken-Radius — die nahen Ziele
// zum Hinfahren+Foto. Gedeckelt, damit dichte Städte die Karte nicht zupflastern.
const MAX_UNKNOWN_MARKERS = 12;

// Auf true stellen, sobald basemap.pmtiles auf dem Pi liegt (/tiles/): dann kommt
// die selbst gehostete Vektor-Weltkarte mit echten 3D-Gebäuden statt der flachen
// CARTO-Raster-Zwischenlösung. Bis dahin false = Raster.
const USE_VECTOR_TILES = true;

// Fog of War lebt bewusst NICHT mehr auf der Home-Karte, sondern auf der eigenen
// Erkundungs-Seite (/erkundung, pages/Erkundung.tsx). Die Home-Karte zeigt Karte +
// Charakter + POIs + Route, ungetrübt.

// Nur noch der Fallback-Punkt (showMapAvatar3D aus): der echte 3D-Avatar lebt jetzt
// in AvatarMapLayer.ts (Welt-Raum, kein DOM-Marker mehr — vgl. dessen Kopfkommentar).
function characterEl(): HTMLElement {
  const el = document.createElement("div");
  el.className = "sq-map-char";
  return el;
}

function poiEl(poi: Poi): HTMLElement {
  const revealed = poi.discovered || poi.source === "custom";
  const glyph = revealed ? poiCategoryIcon(poi.category) : "?";
  const el = document.createElement("div");
  el.className = revealed ? (poi.discovered ? "sq-map-poi discovered" : "sq-map-poi") : "sq-map-poi unknown";
  el.textContent = glyph;
  return el;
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

// Kurswinkel (0..360°, 0 = Nord, im Uhrzeigersinn) von a nach b — für „Fahr-/
// Blickrichtung oben" beim Aufzeichnen.
function bearingDeg(a: RecordedPoint, b: RecordedPoint): number {
  const toRad = Math.PI / 180;
  const phi1 = a.lat * toRad;
  const phi2 = b.lat * toRad;
  const dLon = (b.lon - a.lon) * toRad;
  const y = Math.sin(dLon) * Math.cos(phi2);
  const x = Math.cos(phi1) * Math.sin(phi2) - Math.sin(phi1) * Math.cos(phi2) * Math.cos(dLon);
  return ((Math.atan2(y, x) * 180) / Math.PI + 360) % 360;
}

const WIZARD_OFFERED_KEY = "sq.charakter.assistent";

export default function MapHome() {
  const user = useCurrentUser();
  const { status, refresh } = useDash();
  const { logout } = useAuth();
  const navigate = useNavigate();
  const t = useT();
  const u = useUnits();
  const rec = useRideRecorder();
  const mapDivRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const readyRef = useRef(false);
  const poiMarkersRef = useRef<maplibregl.Marker[]>([]);
  const charMarkerRef = useRef<maplibregl.Marker | null>(null);
  const charPosRef = useRef<[number, number] | null>(null); // [lat, lon]
  // Welt-Raum-Layer des Charakters (showMapAvatar3D) — ersetzt den früheren DOM-Marker,
  // s. AvatarMapLayer.ts. Auch für das Mirror-HUD-Icon unten rechts (Avatar3D direkt).
  const avatarLayerRef = useRef<AvatarMapLayer | null>(null);
  const [avatarLayerReady, setAvatarLayerReady] = useState(false);
  const look3d = useAvatarLook(showMapAvatar3D ? {} : { config: null, registry: null, slots: null });
  // Widget-Porträt still nachziehen, wenn sich die Figur geändert hat (nur bei Opt-in).
  useWidgetPortraitSync(look3d);
  const headingRef = useRef<number | null>(null); // zuletzt bekannte Fahrtrichtung [°]

  // Erstes Gestalten (Entscheidung Nils, 06.10.2026): wer seine Figur noch nie gespeichert
  // hat — also frisch registriert auf der Karte landet —, kommt in den Assistenten des
  // Charakter-Editors. Höchstens einmal je Sitzung, falls man ihn abbricht.
  useEffect(() => {
    let alive = true;
    try {
      if (sessionStorage.getItem(WIZARD_OFFERED_KEY)) return;
    } catch {
      /* gesperrter Speicher — dann eben ohne Merker */
    }
    api
      .getCharacter()
      .then((s) => {
        if (!alive || s.created !== false) return;
        try {
          sessionStorage.setItem(WIZARD_OFFERED_KEY, "1");
        } catch {
          /* s. o. */
        }
        navigate("/charakter");
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [navigate]);
  // Echter Gerätekompass beim Aufzeichnen: aktuelle Blickrichtung, Pause-Flag
  // (an, sobald man die Karte selbst bewegt), ob der Sensor läuft, Drossel-Zeit
  // und der gebundene Handler (zum Abmelden).
  const compassHeadingRef = useRef<number | null>(null);
  const compassPausedRef = useRef(false);
  const compassOnRef = useRef(false);
  const compassApplyRef = useRef(0);
  const onOrientRef = useRef<((e: DeviceOrientationEvent) => void) | null>(null);
  const compassResumeRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const loadPoisRef = useRef<(() => void) | null>(null);
  const locateRef = useRef<((auto?: boolean) => void) | null>(null);
  const fileRef = useRef<HTMLInputElement | null>(null);
  const [selected, setSelected] = useState<Poi | null>(null);
  // Karten-Menü (das ☰ öffnet ein echtes Dropdown, kein Direktsprung mehr).
  const [menuOpen, setMenuOpen] = useState(false);
  // Routen (§10.2): aktive Route (Tour-Vorschlag ODER Navigation zum Ziel),
  // Ladezustand, Fehlertext, Tour-Picker.
  const [route, setRoute] = useState<ActiveRoute | null>(null);
  const [routeBusy, setRouteBusy] = useState(false);
  const [routeErr, setRouteErr] = useState<string | null>(null);
  const [routePickerOpen, setRoutePickerOpen] = useState(false);
  // Tour-Picker: nach Dauer (min) oder direkt nach Distanz (km) planen.
  const [routeMode, setRouteMode] = useState<"min" | "km">("min");
  // Freie Eingabe im Tour-Picker (beliebige Zahl statt der Presets).
  const [routeCustom, setRouteCustom] = useState<string>("");
  // Zielsuche (Navigation): Panel offen, Eingabe, Treffer, Suchlauf.
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState<api.GeoResult[]>([]);
  const [searching, setSearching] = useState(false);

  // Standort: iOS fragt NUR nach echter Nutzer-Geste (Button), nie beim Autoload.
  const [locating, setLocating] = useState(false);
  const [located, setLocated] = useState(false);
  const [geoHint, setGeoHint] = useState<string | null>(null);

  // Entdecken-Flow (Foto-Check-in am „?"-Punkt).
  const [discovering, setDiscovering] = useState(false);
  const [flash, setFlash] = useState<{ kind: "ok" | "info" | "error"; text: string } | null>(null);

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

  // Karte initialisieren (einmal) — MapLibre GL: 3D-Tilt, Vektor, detailarm.
  useEffect(() => {
    if (!mapDivRef.current || mapRef.current) return;
    if (USE_VECTOR_TILES) ensurePmtilesProtocol();
    const map = new maplibregl.Map({
      container: mapDivRef.current,
      style: USE_VECTOR_TILES
        ? protomapsVectorStyle(`pmtiles://${window.location.origin}/tiles/basemap.pmtiles`)
        : rasterNightStyle(),
      center: [FALLBACK_CENTER[1], FALLBACK_CENTER[0]], // [lng, lat]
      zoom: 15.5,
      pitch: 48, // Schrägblick wie bei Pokémon Go
      bearing: 0,
      attributionControl: false,
      maxZoom: 19,
      // Nicht bis zur ganzen (fast schwarzen) Welt rauszoomen lassen — es ist eine
      // Standort-Karte, kein Atlas. z4 ≈ Länder-/Regionsebene reicht als Weitwinkel.
      minZoom: 4,
    });

    mapRef.current = map;
    map.addControl(new maplibregl.AttributionControl({ compact: true }), "bottom-right");

    // Nutzerwunsch (02.10.2026): Zoomen/Drehen soll um die Figur (= Kartenmitte)
    // passieren, nicht um die Finger/den Mauszeiger (MapLibre-Standard). Wegziehen
    // (dragPan) bleibt bewusst aktiv — zum Erkunden von POIs/Quests abseits der
    // eigenen Position.
    map.scrollZoom.enable({ around: "center" });
    map.touchZoomRotate.enable({ around: "center" });

    // Während der Aufnahme folgt die Karte dem Fahrer — dann NICHT bei jedem
    // Schwenk die POIs neu laden (spart Requests und Neuaufbau).
    const onMove = () => {
      if (recStateRef.current === "recording") return;
      void loadPois();
    };

    function src(id: string): maplibregl.GeoJSONSource | undefined {
      return mapRef.current?.getSource(id) as maplibregl.GeoJSONSource | undefined;
    }

    async function loadPois() {
      const m = mapRef.current;
      if (!m || !readyRef.current) return;
      // Vor bestandener Aufnahmeprüfung: keine Punkte, kein Ring (§7).
      if (!onboardingDoneRef.current) {
        poiMarkersRef.current.forEach((mk) => mk.remove());
        poiMarkersRef.current = [];
        src("radius")?.setData(EMPTY_LINE);
        return;
      }
      const cp = charPosRef.current;
      // Neon-Ring am Spieler = Entdecken-Zone (≤2 km): drinnen die „?", draußen
      // die fernen „Hinfahr"-Ziele.
      if (cp) src("radius")?.setData(circleFeature([cp[1], cp[0]], MIN_POI_DISTANCE_M));
      const b = m.getBounds();
      try {
        const pois = await api.listPois({
          south: b.getSouth(),
          west: b.getWest(),
          north: b.getNorth(),
          east: b.getEast(),
        });
        poiMarkersRef.current.forEach((mk) => mk.remove());
        poiMarkersRef.current = [];
        const center = b.getCenter();
        const ref: [number, number] = cp ?? [center.lat, center.lng];
        const withDist = pois.map((p) => ({
          p,
          d: distanceKm(ref, [p.latitude_deg, p.longitude_deg]),
        }));
        // Bekannt (entdeckt/eigener Punkt): die fernen Ziele jenseits des Radius.
        const known = withDist
          .filter(
            ({ p, d }) => (p.discovered || p.source === "custom") && (!cp || d * 1000 >= MIN_POI_DISTANCE_M),
          )
          .sort((a, b2) => a.d - b2.d)
          .slice(0, MAX_POI_MARKERS);
        // Unbekannt: die NAHEN „?" im Entdecken-Radius (≤2 km).
        const unknown = withDist
          .filter(({ p, d }) => !(p.discovered || p.source === "custom") && cp !== null && d * 1000 <= MIN_POI_DISTANCE_M)
          .sort((a, b2) => a.d - b2.d)
          .slice(0, MAX_UNKNOWN_MARKERS);
        for (const { p: poi } of [...known, ...unknown]) {
          const el = poiEl(poi);
          el.addEventListener("click", (ev) => {
            ev.stopPropagation();
            setFlash(null);
            setSelected(poi);
          });
          const marker = new maplibregl.Marker({ element: el })
            .setLngLat([poi.longitude_deg, poi.latitude_deg])
            .addTo(m);
          poiMarkersRef.current.push(marker);
        }
      } catch {
        /* stiller Fehler — Karte bleibt nutzbar */
      }
    }
    loadPoisRef.current = loadPois;

    // Ortung — NUR per Button (iOS zeigt den Dialog sonst nicht). Zentriert die
    // Karte, setzt den Charakter-Punkt und lädt POIs/Nebel um dich herum.
    function locate(auto = false) {
      // Der 📍-Tap ist eine Nutzer-Geste — die Gelegenheit, in DERSELBEN Geste die
      // Kompass-Freigabe anzufragen, damit er auch außerhalb der Aufnahme greift.
      // Beim automatischen Orten (ohne Tap) ginge das nicht, also weglassen.
      if (!auto) void enableCompass();
      if (!("geolocation" in navigator)) {
        setGeoHint("Dieses Gerät unterstützt keine Standortbestimmung.");
        return;
      }
      setLocating(true);
      setGeoHint(null);
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          const m = mapRef.current;
          const here: [number, number] = [pos.coords.latitude, pos.coords.longitude];
          charPosRef.current = here;
          setLocated(true);
          setLocating(false);
          if (!m) return;
          m.easeTo({ center: [here[1], here[0]], zoom: 17, duration: 800 });
          if (showMapAvatar3D) {
            avatarLayerRef.current?.setPosition([here[1], here[0]]);
          } else if (!charMarkerRef.current) {
            charMarkerRef.current = new maplibregl.Marker({ element: characterEl() })
              .setLngLat([here[1], here[0]])
              .addTo(m);
          } else {
            charMarkerRef.current.setLngLat([here[1], here[0]]);
          }
          void loadPois();
        },
        (err) => {
          setLocating(false);
          // Automatisch gescheitert: still bleiben, der Knopf ist ja noch da.
          if (auto) return;
          const code = (err as GeolocationPositionError).code;
          setGeoHint(
            code === 1
              ? "Standort ist blockiert — in den iPhone-Einstellungen für Safari/die App freigeben."
              : code === 3
                ? "Standort hat zu lange gebraucht — nochmal versuchen."
                : "Standort nicht ermittelbar — nochmal versuchen.",
          );
        },
        { enableHighAccuracy: true, timeout: 12000, maximumAge: 5000 },
      );
    }
    locateRef.current = locate;

    map.on("load", () => {
      readyRef.current = true;
      // Quellen + Ebenen: Radius-Ring, Route, Aufnahme-Spur. (Der Fog of War lebt
      // jetzt auf der eigenen Erkundungs-Seite, nicht hier.)
      map.addSource("radius", { type: "geojson", data: EMPTY_LINE });
      map.addLayer({
        id: "radius",
        type: "line",
        source: "radius",
        paint: { "line-color": "#3cdcff", "line-width": 1.6, "line-dasharray": [3, 3], "line-opacity": 0.75 },
      });
      // Vorgeschlagene Quest-Route (§10.2): breites Neon-Band UNTER der
      // Live-Aufzeichnung, mit weichem Glow-Casing darunter.
      map.addSource("route", { type: "geojson", data: EMPTY_LINE });
      map.addLayer({
        id: "route-glow",
        type: "line",
        source: "route",
        layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": "#ffb347", "line-width": 12, "line-opacity": 0.25, "line-blur": 6 },
      });
      map.addLayer({
        id: "route",
        type: "line",
        source: "route",
        layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": "#ffcf6b", "line-width": 4, "line-opacity": 0.95 },
      });

      map.addSource("track", { type: "geojson", data: EMPTY_LINE });
      map.addLayer({
        id: "track",
        type: "line",
        source: "track",
        layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": "#34d9ff", "line-width": 5, "line-opacity": 0.95 },
      });

      // Welt-Raum-Avatar (AvatarMapLayer.ts) statt des flachen DOM-Markers — ein
      // echtes custom "3d"-Layer, teilt sich MapLibres eigene Kamera/Projektion mit
      // den extrudierten Gebäuden, skaliert/perspektiviert darum korrekt mit.
      if (showMapAvatar3D && !avatarLayerRef.current) {
        const layer = new AvatarMapLayer();
        avatarLayerRef.current = layer;
        map.addLayer(layer);
        if (look3d) layer.setLook(look3d);
        if (charPosRef.current) layer.setPosition([charPosRef.current[1], charPosRef.current[0]]);
        // look3d löst oft schneller auf als MapLibre fertig lädt (eigene API-Calls,
        // unabhängig vom Kartenstil) — dann lief obiges "if (look3d)" bereits ins Leere,
        // BEVOR der Layer hier existierte. setAvatarLayerReady stößt den [look3d]-Effekt
        // unten nochmal an, sobald der Layer da ist, statt dass der Look für immer fehlt.
        setAvatarLayerReady(true);
      }

      // KEINE automatische Ortung (iOS würde die Freigabe still verweigern) —
      // erst der „Mein Standort"-Button löst sie per Nutzer-Geste aus. Bis dahin
      // die Fallback-Sicht laden.
      void loadPois();
      map.on("moveend", onMove);
      // Fasst man die Karte SELBST an (Ziehen/Drehen/Pinch), den Kompass-Follow
      // pausieren — nur bei nutzer-ausgelösten Bewegungen (originalEvent gesetzt),
      // nicht bei unseren eigenen easeTo/setBearing. Reaktiviert wird er beim
      // nächsten Eigen-Vorankommen (≥ 8 m, im Aufnahme-Effekt).
      map.on("movestart", (e) => {
        if ((e as unknown as { originalEvent?: unknown }).originalEvent) {
          compassPausedRef.current = true;
          if (compassResumeRef.current) clearTimeout(compassResumeRef.current);
        }
      });
      map.on("moveend", (e) => {
        // Nur bei NUTZER-Bewegungen (originalEvent) und NUR außerhalb der Aufnahme
        // den Kompass nach kurzer Ruhe wieder aufnehmen. Beim Aufzeichnen erwacht
        // er stattdessen durch Eigen-Vorankommen (≥ 8 m, im Aufnahme-Effekt).
        if (!(e as unknown as { originalEvent?: unknown }).originalEvent) return;
        if (recStateRef.current === "recording") return;
        if (compassResumeRef.current) clearTimeout(compassResumeRef.current);
        compassResumeRef.current = setTimeout(() => {
          compassPausedRef.current = false;
        }, 4000);
      });
    });

    return () => {
      readyRef.current = false;
      if (onOrientRef.current) {
        window.removeEventListener("deviceorientationabsolute", onOrientRef.current as EventListener);
        window.removeEventListener("deviceorientation", onOrientRef.current as EventListener);
        onOrientRef.current = null;
        compassOnRef.current = false;
      }
      if (compassResumeRef.current) clearTimeout(compassResumeRef.current);
      poiMarkersRef.current.forEach((mk) => mk.remove());
      poiMarkersRef.current = [];
      charMarkerRef.current = null;
      avatarLayerRef.current = null; // map.remove() ruft bereits AvatarMapLayer.onRemove()
      setAvatarLayerReady(false);
      loadPoisRef.current = null;
      locateRef.current = null;
      map.remove();
      mapRef.current = null;
    };
    // Karte genau EINMAL aufbauen; look3d kommt später per eigenem Effekt (unten).
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Aussehen geändert (Identität/Garderobe) → der Welt-Raum-Layer baut sich neu.
  // Hängt zusätzlich an avatarLayerReady: löst look3d auf, bevor der Map-Layer existiert
  // (häufiger Fall, s. Kommentar bei setAvatarLayerReady), muss dieser Effekt erneut
  // laufen, sobald der Layer bereit ist — sonst bleibt die Figur für immer ohne Aussehen.
  useEffect(() => {
    if (showMapAvatar3D && look3d) avatarLayerRef.current?.setLook(look3d);
  }, [look3d, avatarLayerReady]);

  // Aufnahmeprüfung bestanden, während die Karte offen ist? Dann Punkte nachladen;
  // frisch verloren (theoretisch) → Marker + Ring leeren.
  useEffect(() => {
    const map = mapRef.current;
    if (onboardingDone) {
      loadPoisRef.current?.();
    } else if (map && readyRef.current) {
      poiMarkersRef.current.forEach((mk) => mk.remove());
      poiMarkersRef.current = [];
      (map.getSource("radius") as maplibregl.GeoJSONSource | undefined)?.setData(EMPTY_LINE);
    }
  }, [onboardingDone]);

  // Aufnahme-Spur zeichnen: bei jedem neuen Fix die Linie verlängern, den
  // Charakter-Punkt mitnehmen und (während aufgenommen wird) der Karte folgen.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !readyRef.current) return;
    const trackSrc = map.getSource("track") as maplibregl.GeoJSONSource | undefined;
    if (rec.points.length === 0) {
      trackSrc?.setData(EMPTY_LINE);
      headingRef.current = null;
      return;
    }
    const coords = rec.points.map((p) => [p.lon, p.lat] as [number, number]);
    trackSrc?.setData({ type: "Feature", properties: {}, geometry: { type: "LineString", coordinates: coords } });
    const last = rec.points[rec.points.length - 1];
    charPosRef.current = [last.lat, last.lon];
    if (showMapAvatar3D) {
      avatarLayerRef.current?.setPosition([last.lon, last.lat]);
    } else if (!charMarkerRef.current) {
      charMarkerRef.current = new maplibregl.Marker({ element: characterEl() })
        .setLngLat([last.lon, last.lat])
        .addTo(map);
    } else {
      charMarkerRef.current.setLngLat([last.lon, last.lat]);
    }
    if (rec.state === "recording") {
      if (rec.points.length >= 2) {
        const prev = rec.points[rec.points.length - 2];
        const movedM = haversineM(prev, last);
        // Wieder ≥ 8 m vorangekommen → eine etwaige Kompass-Pause (vom manuellen
        // Karten-Bewegen) aufheben; der Kompass folgt dann erneut.
        if (movedM >= 8) compassPausedRef.current = false;
        // Fallback-Kurs aus der Fahrtrichtung (falls kein Kompass läuft).
        if (movedM >= 4) headingRef.current = bearingDeg(prev, last);
      }
      // Karten-Avatar: Stehen/Schieben/Fahren nach Tempo, Rad in Fahrtrichtung
      avatarLayerRef.current?.setHeading(headingRef.current);
      avatarLayerRef.current?.setSpeed(currentSpeedMps(rec.points));
      if (compassOnRef.current) {
        // Kamera steuert der Kompass-Handler (Blickrichtung oben). Ist er pausiert
        // (man schaut sich um), die Karte bewusst in Ruhe lassen.
      } else {
        // Ohne Kompass: „Fahrtrichtung oben" aus GPS.
        map.easeTo({
          center: [last.lon, last.lat],
          bearing: headingRef.current ?? map.getBearing(),
          duration: 800,
        });
      }
    }
  }, [rec.points, rec.state]);

  // Beim Start der Aufnahme näher heranzoomen (auf den Fahrer); nach dem Ende
  // wieder Nord oben (die Fahrtrichtungs-Drehung gilt nur während der Aufnahme).
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !readyRef.current) return;
    // Außerhalb einer laufenden Aufnahme gibt es kein Tempo → Figur steht.
    if (rec.state !== "recording") avatarLayerRef.current?.setSpeed(0);
    if (rec.state === "recording" && charPosRef.current) {
      const [lat, lon] = charPosRef.current;
      map.easeTo({ center: [lon, lat], zoom: Math.max(map.getZoom(), 16) });
    } else if (rec.state === "idle") {
      headingRef.current = null;
      // Läuft der Kompass, dreht er außerhalb der Aufnahme weiter — nur ohne
      // Kompass wieder Nord oben.
      if (!compassOnRef.current && map.getBearing() !== 0) {
        map.easeTo({ bearing: 0, duration: 500 });
      }
    }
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
      // justRecorded → die Ride-Detail-Seite zeigt die Belohnungs-Karte (§8/§9).
      navigate(`/rides/${ride.id}`, { state: { justRecorded: true } });
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  }

  // Echter Gerätekompass für „Blickrichtung oben" beim Aufzeichnen. iOS 13+
  // verlangt die Sensor-Freigabe in einer Nutzer-Geste (Aufnahme-Start-Button).
  // Fällt der Sensor aus/abgelehnt, bleibt die GPS-Fahrtrichtung als Fallback.
  // Standort von selbst holen, wenn er schon freigegeben ist: in der iOS- und
  // Android-App (Standort hat man dort beim Einrichten erlaubt) oder wenn der Browser die
  // Freigabe als „granted" meldet. Sonst bleibt es beim Tipp-Knopf, weil
  // Safari den Dialog nur nach einem Tipp zeigt.
  useEffect(() => {
    if (!onboardingDone || located) return;
    let cancelled = false;
    void (async () => {
      if (!(await geoAlreadyAllowed())) return;
      const start = Date.now();
      while (!readyRef.current && Date.now() - start < 15000) {
        await new Promise((r) => setTimeout(r, 200));
      }
      if (!cancelled && readyRef.current) locateRef.current?.(true);
    })();
    return () => {
      cancelled = true;
    };
    // Nur beim ersten Mal nach dem Laden bzw. sobald die Aufnahmeprüfung durch ist.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [onboardingDone]);

  async function enableCompass() {
    try {
      const DOE = window.DeviceOrientationEvent as unknown as {
        requestPermission?: () => Promise<string>;
      };
      if (DOE && typeof DOE.requestPermission === "function") {
        const res = await DOE.requestPermission();
        if (res !== "granted") return;
      }
    } catch {
      return;
    }
    if (compassOnRef.current) return;
    const handler = (e: DeviceOrientationEvent) => {
      const ev = e as DeviceOrientationEvent & { webkitCompassHeading?: number };
      let heading: number | null = null;
      if (typeof ev.webkitCompassHeading === "number") heading = ev.webkitCompassHeading; // iOS: echt Nord
      else if (ev.absolute && typeof ev.alpha === "number") heading = (360 - ev.alpha) % 360; // Android absolut
      if (heading == null || Number.isNaN(heading)) return;
      compassHeadingRef.current = heading;
      const map = mapRef.current;
      // Kompass greift IMMER (auch außerhalb der Aufnahme) — außer der Spieler
      // hat die Karte gerade selbst bewegt (Pause).
      if (!map || compassPausedRef.current) return;
      const now = Date.now();
      if (now - compassApplyRef.current < 120) return; // ~8×/s genügt, ruhig
      compassApplyRef.current = now;
      const recording = recStateRef.current === "recording";
      const cp = charPosRef.current;
      // Beim Aufzeichnen der Karte folgen (zentrieren + drehen); sonst nur drehen,
      // damit man frei umherschauen kann, ohne an den Standort geheftet zu sein.
      if (recording && cp) {
        map.easeTo({ center: [cp[1], cp[0]], bearing: heading, duration: 200 });
      } else {
        map.easeTo({ bearing: heading, duration: 200 });
      }
    };
    onOrientRef.current = handler;
    compassOnRef.current = true;
    window.addEventListener("deviceorientationabsolute", handler as EventListener);
    window.addEventListener("deviceorientation", handler as EventListener);
  }

  // Aufnahme starten: in DERSELBEN Geste die Kompass-Freigabe anfordern.
  function startRecording() {
    compassPausedRef.current = false;
    void enableCompass();
    rec.start();
  }

  // Route (lat,lon-Punkte) auf der Karte zeichnen und den Ausschnitt darauf zoomen.
  function drawRoute(coords: [number, number][]) {
    const map = mapRef.current;
    if (!map) return;
    const line: GeoJSON.Feature<GeoJSON.LineString> = {
      type: "Feature",
      properties: {},
      geometry: { type: "LineString", coordinates: coords.map(([lat, lon]) => [lon, lat]) },
    };
    (map.getSource("route") as maplibregl.GeoJSONSource | undefined)?.setData(line);
    if (coords.length) {
      const lons = coords.map(([, lon]) => lon);
      const lats = coords.map(([lat]) => lat);
      map.fitBounds(
        [
          [Math.min(...lons), Math.min(...lats)],
          [Math.max(...lons), Math.max(...lats)],
        ],
        { padding: 70, duration: 800, maxZoom: 15 },
      );
    }
  }

  // Startpunkt: Spieler-Standort, sonst Bildmitte.
  function routeStart(): [number, number] {
    const cp = charPosRef.current;
    if (cp) return cp;
    const c = mapRef.current!.getCenter();
    return [c.lat, c.lng];
  }

  // Automatische Quest-Route vorschlagen (§10.2): Rundtour nach Ziel-Dauer ODER
  // direkter km-Vorgabe (genau eines gesetzt).
  async function suggestTour(opts: { minutes?: number; km?: number }) {
    if (!mapRef.current) return;
    const [lat, lon] = routeStart();
    setRoutePickerOpen(false);
    setRouteBusy(true);
    setRouteErr(null);
    try {
      const r = await api.suggestRoute({
        start_lat: lat,
        start_lon: lon,
        minutes: opts.minutes,
        target_km: opts.km,
      });
      setRoute({
        coords: r.coords,
        lengthKm: r.length_km,
        durationMin: r.duration_min,
        gpx: r.gpx,
        poiCount: r.poi_count,
        unexploredCount: r.unexplored_count,
      });
      drawRoute(r.coords);
    } catch (err) {
      setRouteErr(err instanceof Error ? err.message : String(err));
    } finally {
      setRouteBusy(false);
    }
  }

  // Zielsuche (Navigation): Text → Kandidaten, in Standortnähe biasen.
  async function runSearch() {
    const q = searchQuery.trim();
    if (!q) return;
    setSearching(true);
    setRouteErr(null);
    try {
      const [lat, lon] = routeStart();
      setSearchResults(await api.geocode(q, { lat, lon }));
    } catch (err) {
      setRouteErr(err instanceof Error ? err.message : String(err));
      setSearchResults([]);
    } finally {
      setSearching(false);
    }
  }

  // Navigation zum gewählten Treffer: BRouter routet Start → Ziel.
  async function navigateTo(dest: api.GeoResult) {
    if (!mapRef.current) return;
    const [lat, lon] = routeStart();
    setSearchOpen(false);
    setSearchResults([]);
    setRouteBusy(true);
    setRouteErr(null);
    try {
      const r = await api.routeTo({
        start_lat: lat,
        start_lon: lon,
        dest_lat: dest.lat,
        dest_lon: dest.lon,
        dest_name: dest.name,
      });
      setRoute({
        coords: r.coords,
        lengthKm: r.length_km,
        durationMin: r.duration_min,
        gpx: r.gpx,
        destName: r.dest_name || dest.name,
      });
      drawRoute(r.coords);
    } catch (err) {
      setRouteErr(err instanceof Error ? err.message : String(err));
    } finally {
      setRouteBusy(false);
    }
  }

  function clearRoute() {
    setRoute(null);
    setRouteErr(null);
    const map = mapRef.current;
    (map?.getSource("route") as maplibregl.GeoJSONSource | undefined)?.setData(EMPTY_LINE);
  }

  async function downloadRouteGpx() {
    if (!route) return;
    const name = `saddlequest-route-${Math.round(route.lengthKm)}km`;
    // Native App: der WebView speichert keine Blob-Downloads. Darum den GPX kurz
    // auf dem Server hinterlegen und die Datei über den System-Browser öffnen
    // (Android bietet dann „Öffnen mit …" an: Komoot, Dateien, Radcomputer-App).
    if (isNative()) {
      try {
        const { token } = await api.storeGpx(route.gpx, name);
        window.open(api.gpxDownloadUrl(token), "_system");
      } catch (err) {
        setRouteErr(err instanceof Error ? err.message : String(err));
      }
      return;
    }
    // Web: klassischer Blob-Download.
    const blob = new Blob([route.gpx], { type: "application/gpx+xml" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${name}.gpx`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  // Entdecken: Kamera öffnen (auf dem Handy direkt), Foto → Position → Server
  // prüft die Nähe selbst (core/pois.check_presence). Kein Import nötig.
  function beginDiscover() {
    setFlash(null);
    fileRef.current?.click();
  }

  async function onPhotoPicked(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0] ?? null;
    event.target.value = ""; // dasselbe Foto darf erneut gewählt werden
    if (!file || !selected) return;
    const target = selected;
    setDiscovering(true);
    setFlash({ kind: "info", text: "Prüfe deinen Standort …" });
    try {
      const pos = await new Promise<GeolocationPosition>((resolve, reject) =>
        navigator.geolocation.getCurrentPosition(resolve, reject, {
          enableHighAccuracy: true,
          timeout: 12000,
          maximumAge: 5000,
        }),
      );
      const result = await api.discoverPoi(target.id, {
        lat: pos.coords.latitude,
        lon: pos.coords.longitude,
        accuracy: Number.isFinite(pos.coords.accuracy) ? pos.coords.accuracy : null,
        photo: file,
      });
      if (result.reason === "ok" || result.reason === "already") {
        setSelected(result.poi);
        loadPoisRef.current?.();
        setFlash({
          kind: "ok",
          text:
            result.reason === "already"
              ? "Schon entdeckt ✓"
              : `Entdeckt: ${result.poi.name ?? "unbekannter Ort"} 🎉`,
        });
      } else if (result.reason === "too_far") {
        setFlash({ kind: "info", text: `Noch zu weit weg (${u.elevation(result.distance_m)}). Fahr näher ran.` });
      } else {
        setFlash({ kind: "info", text: "Standort zu ungenau — im Freien nochmal versuchen." });
      }
    } catch (err) {
      const code = (err as GeolocationPositionError | undefined)?.code;
      setFlash({
        kind: "error",
        text:
          code === 1
            ? "Standortfreigabe nötig, um zu entdecken."
            : code === 2 || code === 3
              ? "Standort nicht ermittelbar — nochmal versuchen."
              : "Entdecken fehlgeschlagen — nochmal versuchen.",
      });
    } finally {
      setDiscovering(false);
    }
  }

  const selectedRevealed = selected ? selected.discovered || selected.source === "custom" : false;

  return (
    <div className="sq-map-home">
      <div ref={mapDivRef} className="sq-map-canvas" />
      <div className="sq-map-scanlines" aria-hidden="true" />
      <div className="sq-map-vignette" aria-hidden="true" />

      {/* Kopfzeile: Menü + (Standort) + Gold */}
      <div className="sq-map-topbar">
        <button
          type="button"
          className="sq-map-chip"
          onClick={() => setMenuOpen((open) => !open)}
          aria-label={t("nav.menu")}
          aria-expanded={menuOpen}
        >
          {menuOpen ? "✕" : "☰"}
        </button>
        <div className="sq-map-topbar-right">
          <button
            type="button"
            className="sq-map-chip"
            onClick={() => locateRef.current?.(false)}
            aria-label="Mein Standort"
          >
            {locating ? "…" : "📍"}
          </button>
          {onboardingDone && !recording && (
            <>
              <button
                type="button"
                className="sq-map-chip"
                onClick={() => {
                  setRouteErr(null);
                  setSearchOpen((open) => !open);
                }}
                aria-label="Ziel suchen"
                aria-expanded={searchOpen}
              >
                🔎
              </button>
              <button
                type="button"
                className="sq-map-chip"
                onClick={() => {
                  setRouteErr(null);
                  setRoutePickerOpen((open) => !open);
                }}
                aria-label="Tour vorschlagen"
                aria-expanded={routePickerOpen}
              >
                {routeBusy ? "…" : "🧭"}
              </button>
            </>
          )}
          <div className="sq-map-chip sq-map-gold">🪙 {user.gold ?? 0}</div>
        </div>
      </div>

      {/* Zielsuche (Navigation): Eingabe + Trefferliste → Route dorthin. */}
      {searchOpen && (
        <>
          <div className="sq-map-menu-backdrop" onClick={() => setSearchOpen(false)} />
          <div className="sq-map-search">
            <form
              className="sq-map-search-row"
              onSubmit={(e) => {
                e.preventDefault();
                void runSearch();
              }}
            >
              <input
                type="text"
                inputMode="search"
                placeholder="Ziel, z. B. Hauptbahnhof"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                autoFocus
              />
              <button type="submit" disabled={searching || !searchQuery.trim()}>
                {searching ? "…" : "Suchen"}
              </button>
            </form>
            {searchResults.length > 0 && (
              <ul className="sq-map-search-results">
                {searchResults.map((r, i) => (
                  <li key={`${r.lat},${r.lon},${i}`}>
                    <button type="button" onClick={() => void navigateTo(r)}>
                      <span className="sq-map-search-name">{r.name || r.label}</span>
                      {r.label && r.label !== r.name && (
                        <span className="sq-map-search-label">{r.label}</span>
                      )}
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </>
      )}

      {/* Tour-Picker: Ziel-Dauer wählen → Route vorschlagen (§10.2). */}
      {routePickerOpen && (
        <>
          <div className="sq-map-menu-backdrop" onClick={() => setRoutePickerOpen(false)} />
          <div className="sq-map-tourpicker">
            <div className="sq-map-tourpicker-title">🧭 Tour für …</div>
            {/* Modus: nach Dauer oder direkt nach Distanz. */}
            <div className="sq-map-tourpicker-modes">
              <button
                type="button"
                className={routeMode === "min" ? "active" : ""}
                onClick={() => setRouteMode("min")}
              >
                Dauer
              </button>
              <button
                type="button"
                className={routeMode === "km" ? "active" : ""}
                onClick={() => setRouteMode("km")}
              >
                Distanz
              </button>
            </div>
            <div className="sq-map-tourpicker-row">
              {routeMode === "min"
                ? [30, 60, 90].map((m) => (
                    <button key={m} type="button" onClick={() => void suggestTour({ minutes: m })}>
                      {m} min
                    </button>
                  ))
                : [20, 40, 60].map((km) => (
                    <button key={km} type="button" onClick={() => void suggestTour({ km })}>
                      {km} km
                    </button>
                  ))}
            </div>
            {/* Freie Eingabe: beliebige Zahl im aktuellen Modus. */}
            <form
              className="sq-map-tourpicker-custom"
              onSubmit={(e) => {
                e.preventDefault();
                const n = Number(routeCustom.replace(",", "."));
                if (!Number.isFinite(n) || n <= 0) return;
                setRouteCustom("");
                void suggestTour(routeMode === "min" ? { minutes: n } : { km: n });
              }}
            >
              <input
                type="number"
                inputMode="numeric"
                min={1}
                value={routeCustom}
                onChange={(e) => setRouteCustom(e.target.value)}
                placeholder={routeMode === "min" ? "z. B. 45" : "z. B. 35"}
              />
              <span className="sq-map-tourpicker-unit">{routeMode === "min" ? "min" : "km"}</span>
              <button type="submit" disabled={!routeCustom.trim()}>
                Los
              </button>
            </form>
            <div className="sq-map-tourpicker-hint">entspannt · ab deinem Standort</div>
          </div>
        </>
      )}

      {/* Fehler (z. B. Routing-Engine aus / keine Kachel für die Region). */}
      {routeErr && !routeBusy && (
        <div className="sq-map-geohint" onClick={() => setRouteErr(null)}>
          🧭 {routeErr}
        </div>
      )}

      {/* Info-Band der aktiven Route (Tour ODER Navigation) + GPX + Entfernen. */}
      {route && (
        <div className="sq-map-routecard">
          <div className="sq-map-routecard-stats">
            {route.destName && <span className="sq-map-routecard-dest">→ {route.destName}</span>}
            <span>🚴 {route.lengthKm.toFixed(1)} km</span>
            <span>⏱ {Math.round(route.durationMin)} min</span>
            {route.poiCount ? <span>📍 {route.poiCount}</span> : null}
            {route.unexploredCount ? (
              <span title="neue Gebiete auf der Route">🆕 {route.unexploredCount}</span>
            ) : null}
          </div>
          <div className="sq-map-routecard-actions">
            <button type="button" className="sq-map-routecard-gpx" onClick={() => void downloadRouteGpx()}>
              GPX
            </button>
            <button type="button" className="sq-map-routecard-clear" onClick={clearRoute} aria-label="Route entfernen">
              ✕
            </button>
          </div>
        </div>
      )}

      {/* Echtes Dropdown-Menü (das ☰ öffnete früher fälschlich direkt den Spiegel).
          Spiegel/Quests/Kampagne stehen bewusst NICHT drin — die erreicht man über
          Avatar bzw. Quests-Knopf (siehe AppShell). */}
      {menuOpen && (
        <>
          <div className="sq-map-menu-backdrop" onClick={() => setMenuOpen(false)} />
          <nav className="sq-map-menu">
            {NAV.map((item) => (
              <button
                key={item.to}
                type="button"
                onClick={() => {
                  setMenuOpen(false);
                  navigate(item.to);
                }}
              >
                {t(`nav.${item.key}`)}
              </button>
            ))}
            <button
              type="button"
              className="sq-map-menu-logout"
              onClick={() => void logout()}
            >
              {t("nav.logout")}
            </button>
          </nav>
        </>
      )}

      {/* Standort-Aufruf (iOS fragt nur per Tipp) — bis man sich verortet hat. */}
      {onboardingDone && !located && !recording && (
        <button
          type="button"
          className="sq-map-locatecta"
          onClick={() => locateRef.current?.(false)}
          disabled={locating}
        >
          {locating ? "📍 Suche deinen Standort …" : "📍 Tippe für deinen Standort"}
        </button>
      )}
      {geoHint && <div className="sq-map-geohint">{geoHint}</div>}

      {/* Solange die Aufnahmeprüfung läuft: erklären, warum die Karte leer ist. */}
      {!onboardingDone && !recording && (
        <div className="sq-map-lockchip">🔒 Punkte erscheinen nach der Aufnahmeprüfung</div>
      )}

      {/* Ausgewählter Punkt */}
      {selected && (
        <div className="sq-map-poicard">
          <div className="sq-map-poicard-head">
            <span className="sq-map-poicard-icon">
              {selectedRevealed ? poiCategoryIcon(selected.category) : "❓"}
            </span>
            <div>
              <div className="sq-map-poicard-name">
                {selectedRevealed
                  ? (selected.name ?? poiCategoryLabel(t, selected.category))
                  : "Unentdeckter Punkt"}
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

          {selected.discovered && selected.has_photo && (
            <img
              src={api.poiPhotoUrl(selected.id)}
              alt="Trophäenfoto"
              className="sq-map-poicard-photo"
              loading="lazy"
            />
          )}

          <div className="sq-map-poicard-hint">
            {selectedRevealed
              ? "Fahr aus eigener Kraft dorthin — künftig gibt's Gold & EXP je nach Distanz und Trainingsfaktoren."
              : "Fahr hin und mach vor Ort ein Foto, um ihn zu entdecken."}
          </div>

          {flash && (
            <div className={`sq-map-poicard-flash ${flash.kind}`}>{flash.text}</div>
          )}

          {!selectedRevealed && (
            <button
              type="button"
              className="btn btn-primary sq-map-poicard-btn"
              disabled={discovering}
              onClick={beginDiscover}
            >
              {discovering ? "Prüfe …" : "📷 Entdecken"}
            </button>
          )}
        </div>
      )}

      {/* HUD unten — nur im Ruhezustand: Quests links, Avatar rechts */}
      {rec.state === "idle" && (
        <div className="sq-map-hud">
          <button
            type="button"
            className="sq-map-quests"
            onClick={() => navigate("/quests")}
            data-tutorial="tut-quests"
          >
            <span className="sq-map-quests-icon">🗺️</span>
            <span>Quests</span>
          </button>

          <Link to="/dashboard" className="sq-map-avatar" aria-label="Zum Spiegel" data-tutorial="tut-avatar">
            <MirrorRing percent={levelPct} level={status?.level ?? null}>
              {status ? (
                showMapAvatar3D ? (
                  <div className="sq-dash-figure-3d">
                    <svg viewBox="0 0 200 200" className="sq-dash-figure-3d-backdrop" aria-hidden="true">
                      <MirrorStatusBackdrop status={status} />
                    </svg>
                    <Avatar3D look={look3d} variant="map" />
                  </div>
                ) : (
                  <CharacterFigure status={status} bike={activeBike} />
                )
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
            onClick={recording ? rec.stop : startRecording}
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

      {/* Öffnet auf dem Handy direkt die Kamera; am Desktop den Dateidialog. */}
      <input
        ref={fileRef}
        type="file"
        accept="image/*"
        capture="environment"
        onChange={(e) => void onPhotoPicked(e)}
        style={{ display: "none" }}
      />
    </div>
  );
}


/** Darf die Seite den Standort ohne Tipp abfragen? */
async function geoAlreadyAllowed(): Promise<boolean> {
  // Die iOS-App hängt das an ihren User-Agent (ios/Sources/SaddleQuest/WebView.swift).
  if (navigator.userAgent.includes("SaddleQuestiOS")) return true;
  // Android-App (Capacitor): keine Tipp-Pflicht für den Dialog; ist der Standort noch
  // nicht erlaubt, fragt Android selbst einmal nach.
  if (isNative()) return true;
  try {
    const p = await navigator.permissions?.query({ name: "geolocation" as PermissionName });
    return p?.state === "granted";
  } catch {
    return false;
  }
}
