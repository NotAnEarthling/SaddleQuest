// Entdecker-Karte (/entdecken, §10.1) — der Erkundungs-Modus neben den Quests.
//
// Eine Leaflet-Karte, zentriert auf die AKTUELLE GPS-Position (nicht den
// Wohnort — man erkundet, was um einen herum ist). POIs kommen pro Ausschnitt
// vom Server (der lädt fehlende OSM-Kacheln nach). Fog of War: unentdeckte
// Punkte sind ein „❓"-Marker mit Kategorie-Rahmen, der Name wird erst mit der
// Entdeckung enthüllt.
//
// Entdecken = Live-Check-in: Der Nutzer steht vor dem POI, macht per Kamera ein
// Foto, das Gerät meldet Position + Genauigkeit, und der SERVER rechnet den
// Abstand selbst (core/pois.check_presence). Kein Fahrradcomputer, kein Import
// nötig — hingehen, Foto, entdeckt.
//
// Kamera bewusst über <input capture> statt getUserMedia: das öffnet auf dem
// Handy direkt die Kamera-App und liefert eine fertige Datei — robuster als ein
// eigenes Video/Canvas-Gebastel, und über HTTPS (Tailscale) erlaubt.
//
// Kacheln laufen wie in RideTrackView über den eigenen /api/tiles-Proxy (§15).

import { useCallback, useEffect, useRef, useState, type ChangeEvent } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
// Marker-Clustering: nahe Punkte werden zu einem Bündel mit Zahl gefasst und
// splitten beim Reinzoomen auf — sonst ertränken dichte Städte (Potsdam!) die
// Karte in Hunderten überlappenden Markern. Import augmentiert L um
// markerClusterGroup (Seiteneffekt) + bringt die Cluster-Styles mit.
import "leaflet.markercluster";
import "leaflet.markercluster/dist/MarkerCluster.css";
import "leaflet.markercluster/dist/MarkerCluster.Default.css";
import * as api from "../api";
import { poiCategoryIcon, poiCategoryLabel } from "../labels";
import { useT } from "../i18n";
import type { Poi } from "../types";

// Unterhalb dieser Zoomstufe wird nicht nachgeladen: zu weit raus wären es zu
// viele POIs (und zu viele Overpass-Kacheln). Passt zum Server-Deckel.
const MIN_ZOOM = 11;
// Fallback, wenn keine Standortfreigabe da ist: Mitte Deutschlands, weit raus.
const GERMANY_CENTER: [number, number] = [51.163, 10.447];

// Feldraster (§10.1) — muss zum Backend AREA_TILE_ZOOM (=14) passen.
const AREA_ZOOM = 14;

// Fog-of-War als Canvas-GridLayer: JEDE Kartenkachel wird zunächst komplett grau
// gefüllt, dann werden die erkundeten Felder wieder ausgestanzt (die bunte Karte
// scheint durch). Der Clou gegenüber Einzel-Rechtecken: die Kosten hängen nur an
// der (kleinen) Zahl ERKUNDETER Felder, nicht an den vielen grauen — darum bleibt
// das Grau auf JEDER Zoomstufe stehen, auch ganz rausgezoomt. Leaflet kümmert
// sich dabei um Kachel-Positionierung und Zoom.
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const FogGridLayer = (L.GridLayer as any).extend({
  _explored: new Set<string>(),
  setExplored(this: any, explored: Set<string>) {
    this._explored = explored;
    this.redraw();
  },
  createTile(this: any, coords: { x: number; y: number; z: number }) {
    const size = this.getTileSize();
    const canvas = document.createElement("canvas");
    canvas.width = size.x;
    canvas.height = size.y;
    const ctx = canvas.getContext("2d");
    if (!ctx) return canvas;
    // Dunkles Grau, damit die aufgedeckten (bunten) Felder klar herausstechen.
    ctx.fillStyle = "rgba(38, 43, 54, 0.66)";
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

/** Aktuelle Geräteposition als Promise (Browser-Geolocation-API). */
function currentPosition(): Promise<GeolocationPosition> {
  return new Promise((resolve, reject) => {
    if (!("geolocation" in navigator)) {
      reject(new Error("Standort wird von diesem Gerät nicht unterstützt."));
      return;
    }
    navigator.geolocation.getCurrentPosition(resolve, reject, {
      enableHighAccuracy: true,
      timeout: 12000,
      maximumAge: 5000,
    });
  });
}

/** Marker-Icon: Kategorie-Emoji, unentdeckt als „❓" (Fog of War). */
function markerIcon(poi: Poi): L.DivIcon {
  const revealed = poi.discovered || poi.source === "custom";
  const glyph = revealed ? poiCategoryIcon(poi.category) : "❓";
  const cls = [
    "sq-poi-marker",
    poi.discovered ? "discovered" : "",
    poi.source === "custom" ? "custom" : "",
  ]
    .filter(Boolean)
    .join(" ");
  return L.divIcon({
    html: `<span class="${cls}">${glyph}</span>`,
    className: "sq-poi-divicon",
    iconSize: [32, 32],
    iconAnchor: [16, 16],
  });
}

type Flash = { kind: "ok" | "info" | "error"; text: string };

export default function Entdecken() {
  const boxRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const poiLayerRef = useRef<L.MarkerClusterGroup | null>(null);
  const fogLayerRef = useRef<L.GridLayer | null>(null);
  const meLayerRef = useRef<L.LayerGroup | null>(null);
  const fileRef = useRef<HTMLInputElement | null>(null);
  const loadTimer = useRef<number | undefined>(undefined);

  const [pois, setPois] = useState<Poi[]>([]);
  const [selected, setSelected] = useState<Poi | null>(null);
  const [zoomedOut, setZoomedOut] = useState(false);
  const [loading, setLoading] = useState(false);
  const [locating, setLocating] = useState(false);
  const [busy, setBusy] = useState(false);
  const [flash, setFlash] = useState<Flash | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadPois = useCallback(async () => {
    const map = mapRef.current;
    if (!map) return;
    if (map.getZoom() < MIN_ZOOM) {
      setPois([]);
      setZoomedOut(true);
      return;
    }
    setZoomedOut(false);
    const b = map.getBounds();
    setLoading(true);
    try {
      const list = await api.listPois({
        south: b.getSouth(),
        west: b.getWest(),
        north: b.getNorth(),
        east: b.getEast(),
      });
      setPois(list);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, []);

  // Erkundete Felder des Ausschnitts holen und der Fog-Ebene geben — die malt
  // das Grau selbst (auf jeder Zoomstufe). Kein Zoom-Deckel mehr: rausgezoomt
  // ist die Box groß, liefert aber nur die (wenigen) erkundeten Felder.
  const loadAreas = useCallback(async () => {
    const map = mapRef.current;
    const fog = fogLayerRef.current as (L.GridLayer & { setExplored?: (s: Set<string>) => void }) | null;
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
    loadTimer.current = window.setTimeout(() => {
      void loadPois();
      void loadAreas();
    }, 350);
  }, [loadPois, loadAreas]);

  const locate = useCallback(async () => {
    setLocating(true);
    try {
      const pos = await currentPosition();
      const map = mapRef.current;
      if (!map) return;
      const here: [number, number] = [pos.coords.latitude, pos.coords.longitude];
      map.setView(here, Math.max(map.getZoom(), 15));
      const me = meLayerRef.current;
      if (me) {
        me.clearLayers();
        // Als Marker (nicht circleMarker), damit der Punkt in Leaflets
        // markerPane liegt und immer ÜBER den grauen Feld-Rechtecken sichtbar ist.
        L.marker(here, {
          icon: L.divIcon({
            className: "",
            html: '<span class="sq-here-dot"></span>',
            iconSize: [18, 18],
            iconAnchor: [9, 9],
          }),
          interactive: false,
        })
          .bindTooltip("Du bist hier")
          .addTo(me);
      }
      setNotice(null);
      void loadPois();
      void loadAreas();
    } catch (err) {
      // Fehler nach Ursache unterscheiden — sonst rät der Nutzer, warum kein
      // Standort kommt. code 1 = Freigabe verweigert/blockiert (dann zeigt iOS
      // KEIN Popup, es muss in den Einstellungen umgestellt werden), 3 = Timeout.
      const code = (err as GeolocationPositionError | undefined)?.code;
      if (code === 1) {
        setNotice(
          'Standort für diese Seite ist blockiert — darum kommt kein Popup. iPhone: Einstellungen → ' +
            'Safari → Standort → „Fragen" (oder Ortungsdienste → Safari → „Beim Verwenden"). Danach die ' +
            'Seite neu laden und nochmal „Mein Standort" tippen.',
        );
      } else if (code === 3) {
        setNotice("Die Standort-Suche hat zu lange gedauert. Kurz unter freiem Himmel nochmal versuchen.");
      } else {
        setNotice(
          "Standort momentan nicht ermittelbar. Prüfe, ob die Ortungsdienste an sind " +
            "(iPhone: Einstellungen → Datenschutz & Sicherheit → Ortungsdienste).",
        );
      }
    } finally {
      setLocating(false);
    }
  }, [loadPois, loadAreas]);

  // Karte einmalig aufbauen.
  useEffect(() => {
    if (!boxRef.current || mapRef.current) return;
    const map = L.map(boxRef.current, { attributionControl: true }).setView(GERMANY_CENTER, 6);
    L.tileLayer("/api/tiles/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: "&copy; OpenStreetMap",
    }).addTo(map);
    // Fog-of-War (Canvas-GridLayer) in der overlayPane: über der Basiskarte,
    // aber unter den Markern.
    const fog = new FogGridLayer({ pane: "overlayPane" });
    fogLayerRef.current = fog;
    fog.addTo(map);
    poiLayerRef.current = L.markerClusterGroup({
      maxClusterRadius: 60,
      showCoverageOnHover: false,
      chunkedLoading: true,
    });
    map.addLayer(poiLayerRef.current);
    meLayerRef.current = L.layerGroup().addTo(map);
    mapRef.current = map;
    map.on("moveend", scheduleLoad);
    // Leaflet misst den Container manchmal zu früh (0 px), wenn die Seite noch
    // einläuft — ein Tick später neu vermessen.
    setTimeout(() => map.invalidateSize(), 0);
    // Einmal die aktuelle (Fallback-)Sicht bewerten, damit der Hinweis stimmt
    // (bei Deutschland-Zoom: „Zoom näher heran") — sonst bliebe der Startzustand
    // fälschlich bei „0 Punkte im Ausschnitt".
    void loadPois();
    void loadAreas();
    // Standort NICHT automatisch abfragen: iOS zeigt den Dialog zuverlässig nur
    // als Reaktion auf eine echte Nutzer-Geste. Ein Auto-Aufruf beim Laden kann
    // die Freigabe still auf „verweigert" setzen — danach kommt gar kein Popup
    // mehr. Darum triggert erst der „Mein Standort"-Button die Ortung.
    setNotice('Tippe „📍 Mein Standort", um die Karte auf deine Umgebung zu zentrieren.');
    return () => {
      map.remove();
      mapRef.current = null;
      poiLayerRef.current = null;
      fogLayerRef.current = null;
      meLayerRef.current = null;
    };
  }, [scheduleLoad, loadPois, loadAreas]);

  // Marker neu setzen, wenn sich die POIs ändern.
  useEffect(() => {
    const layer = poiLayerRef.current;
    if (!layer) return;
    layer.clearLayers();
    // Gebündelt hinzufügen (addLayers) statt einzeln — deutlich schneller bei
    // Hunderten Markern, und chunkedLoading hält die UI flüssig.
    const markers = pois.map((poi) => {
      const marker = L.marker([poi.latitude_deg, poi.longitude_deg], { icon: markerIcon(poi) });
      marker.on("click", () => {
        setFlash(null);
        setSelected(poi);
      });
      return marker;
    });
    layer.addLayers(markers);
  }, [pois]);

  function beginDiscover() {
    setFlash(null);
    fileRef.current?.click();
  }

  async function onPhotoPicked(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0] ?? null;
    event.target.value = ""; // erlaubt, dasselbe Foto erneut zu wählen
    if (!file || !selected) return;
    const target = selected;
    setBusy(true);
    setFlash({ kind: "info", text: "Prüfe deinen Standort…" });
    try {
      const pos = await currentPosition();
      const result = await api.discoverPoi(target.id, {
        lat: pos.coords.latitude,
        lon: pos.coords.longitude,
        accuracy: Number.isFinite(pos.coords.accuracy) ? pos.coords.accuracy : null,
        photo: file,
      });
      if (result.reason === "ok" || result.reason === "already") {
        setPois((prev) => prev.map((p) => (p.id === result.poi.id ? result.poi : p)));
        setSelected(result.poi);
        setFlash({
          kind: "ok",
          text:
            result.reason === "already"
              ? "Diesen Ort hattest du schon entdeckt."
              : `🎉 Entdeckt: ${result.poi.name ?? "Unbekannter Ort"}!`,
        });
      } else if (result.reason === "too_far") {
        setFlash({
          kind: "info",
          text: `Noch ${Math.round(result.distance_m)} m entfernt — geh näher ran und versuch es nochmal.`,
        });
      } else {
        setFlash({
          kind: "info",
          text: "Dein GPS ist gerade zu ungenau. Kurz unter freiem Himmel warten und nochmal.",
        });
      }
    } catch (err) {
      const code = (err as GeolocationPositionError | undefined)?.code;
      if (code === 1) {
        setFlash({
          kind: "error",
          text: 'Standort blockiert — kein Popup möglich. iPhone: Einstellungen → Safari → Standort → „Fragen", dann Seite neu laden.',
        });
      } else if (code === 2 || code === 3) {
        setFlash({ kind: "error", text: "Standort ließ sich nicht ermitteln — kurz unter freiem Himmel warten und nochmal." });
      } else {
        setFlash({ kind: "error", text: "Etwas ging beim Entdecken schief. Bitte nochmal versuchen." });
      }
    } finally {
      setBusy(false);
    }
  }

  const discoveredCount = pois.filter((p) => p.discovered).length;

  return (
    <>
      <div>
        <div style={{ fontFamily: "var(--font-heading)", fontSize: 26 }}>Entdecken</div>
        <div style={{ color: "var(--muted)", marginTop: 4 }}>
          Graue Felder sind noch unerkundet — du deckst sie auf, indem du hindurchfährst und die
          Fahrt hochlädst. Die unbekannten Punkte (❓) entdeckst du dagegen vor Ort: hinfahren,
          Foto, entdeckt. Läuft neben Training und Quests, ganz für sich.
        </div>
      </div>

      <div className="sq-discover-bar">
        <button type="button" className="btn btn-ghost" onClick={() => void locate()}>
          📍 Mein Standort
        </button>
        <span style={{ color: "var(--muted)", fontSize: 13 }}>
          {locating
            ? "Suche deinen Standort…"
            : loading
              ? "Lade Umgebung…"
              : zoomedOut
                ? 'Zoom näher heran (oder „Mein Standort"), dann erscheinen die Punkte.'
                : `${pois.length} Punkte im Ausschnitt · ${discoveredCount} entdeckt`}
        </span>
      </div>

      {notice && (
        <p className="reason" style={{ marginTop: 4 }}>
          {notice}
        </p>
      )}

      <div className="discover-map" ref={boxRef} />

      {error && <p className="error">{error}</p>}

      {selected ? (
        <PoiPanel poi={selected} busy={busy} flash={flash} onDiscover={beginDiscover} />
      ) : (
        <p className="reason">Tippe einen Marker an, um einen Ort auszuwählen.</p>
      )}

      {/* Öffnet auf dem Handy direkt die Kamera; auf dem Desktop den Dateidialog. */}
      <input
        ref={fileRef}
        type="file"
        accept="image/*"
        capture="environment"
        onChange={(e) => void onPhotoPicked(e)}
        style={{ display: "none" }}
      />
    </>
  );
}

function PoiPanel({
  poi,
  busy,
  flash,
  onDiscover,
}: {
  poi: Poi;
  busy: boolean;
  flash: Flash | null;
  onDiscover: () => void;
}) {
  const t = useT();
  const revealed = poi.discovered || poi.source === "custom";
  return (
    <div className="sq-questcard">
      <div className="sq-questcard-head">
        <span className="sq-questcard-title">
          {revealed ? poiCategoryIcon(poi.category) : "❓"}{" "}
          {revealed ? (poi.name ?? poiCategoryLabel(t, poi.category)) : "Unbekannter Ort"}
        </span>
        <span
          className="sq-questcard-status"
          style={{
            color: poi.discovered ? "var(--color-accent-2-700)" : "var(--color-neutral-500)",
          }}
        >
          {poi.discovered ? "✓ entdeckt" : "unentdeckt"}
        </span>
      </div>

      <div style={{ color: "var(--muted)", fontSize: 14, marginTop: 6 }}>
        {poiCategoryLabel(t, poi.category)}
        {!poi.discovered &&
          " · Steh direkt davor, dann zählt es. Der Name verrät sich erst mit der Entdeckung."}
      </div>

      {poi.discovered && poi.has_photo && (
        <img
          src={api.poiPhotoUrl(poi.id)}
          alt="Deine Trophäe"
          className="sq-poi-photo"
          loading="lazy"
        />
      )}

      {flash && (
        <p
          className={flash.kind === "error" ? "error" : "reason"}
          style={
            flash.kind === "ok"
              ? { color: "var(--color-accent-2-700)", fontWeight: 600 }
              : undefined
          }
        >
          {flash.text}
        </p>
      )}

      {!poi.discovered && (
        <button
          type="button"
          className="btn btn-primary"
          disabled={busy}
          onClick={onDiscover}
          style={{ marginTop: 10 }}
        >
          {busy ? "Prüfe…" : "📷 Ich bin hier — entdecken"}
        </button>
      )}
    </div>
  );
}
