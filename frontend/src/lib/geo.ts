// Einheitliche GPS-Quelle für Web und native App (§ Android-Stufe 2).
//
// Web (Mobilbrowser): `navigator.geolocation.watchPosition` — genau wie bisher.
// Das OS drosselt das im Hintergrund/bei gesperrtem Schirm; deshalb überhaupt die
// native App.
// Native (Capacitor): `@capacitor-community/background-geolocation` — ein
// Vordergrund-Dienst mit Benachrichtigung, der ungedrosselt weiterortet, auch wenn
// die App im Hintergrund ist oder das Handy am Lenker gesperrt liegt.
//
// Der Rest des Codes (useRideRecorder) kennt nur diese Schnittstelle und muss nicht
// wissen, auf welcher Plattform er läuft.

import { Capacitor, registerPlugin } from "@capacitor/core";

export interface GeoFix {
  lat: number;
  lon: number;
  ele: number | null;
  accuracy: number | null; // Meter (Radius), kleiner = besser
  t: number; // ms seit Epoch
}

export type GeoErrorCode = "denied" | "timeout" | "unavailable";

export interface GeoHandle {
  stop: () => void;
}

export interface GeoWatchOptions {
  // true, solange aufgenommen wird → Vordergrund-Dienst + Benachrichtigung, damit
  // das OS das GPS im Hintergrund nicht abschaltet. false = nur Position für die
  // Karte (App im Vordergrund), keine Benachrichtigung.
  background: boolean;
  // Text der Dauer-Benachrichtigung (nur nativ, nur wenn background=true).
  backgroundText?: string;
}

// --- Native Plugin-Typen (nur das, was wir nutzen) ---
interface BgLocation {
  latitude: number;
  longitude: number;
  accuracy: number | null;
  altitude: number | null;
  bearing: number | null;
  speed: number | null;
  time: number | null;
}
interface BgError {
  code: string; // z. B. "NOT_AUTHORIZED"
  message?: string;
}
interface BgGeolocationPlugin {
  addWatcher(
    options: {
      backgroundMessage?: string;
      backgroundTitle?: string;
      requestPermissions?: boolean;
      stale?: boolean;
      distanceFilter?: number;
    },
    callback: (location: BgLocation | null, error: BgError | null) => void,
  ): Promise<string>;
  removeWatcher(options: { id: string }): Promise<void>;
  openSettings(): Promise<void>;
}

export function isNative(): boolean {
  try {
    return Capacitor.isNativePlatform();
  } catch {
    return false;
  }
}

// Bewegungsschwelle in Metern: unter distanceFilter meldet das Plugin keinen neuen
// Fix. Klein genug fürs Radfahren, groß genug gegen GPS-Zappeln im Stand.
const DISTANCE_FILTER_M = 5;

function watchNative(
  opts: GeoWatchOptions,
  onFix: (f: GeoFix) => void,
  onError: (code: GeoErrorCode) => void,
): GeoHandle {
  const plugin = registerPlugin<BgGeolocationPlugin>("BackgroundGeolocation");
  let watcherId: string | null = null;
  let stopped = false;

  plugin
    .addWatcher(
      {
        // Ist backgroundMessage gesetzt, läuft der Vordergrund-Dienst (Hintergrund
        // erlaubt). Ohne den Schlüssel ortet das Plugin nur im Vordergrund.
        backgroundMessage: opts.background
          ? (opts.backgroundText ?? "Zeichnet die Fahrt auf …")
          : undefined,
        backgroundTitle: "Saddlequest",
        requestPermissions: true,
        stale: false,
        distanceFilter: DISTANCE_FILTER_M,
      },
      (location, error) => {
        if (error) {
          onError(error.code === "NOT_AUTHORIZED" ? "denied" : "unavailable");
          return;
        }
        if (!location) return;
        onFix({
          lat: location.latitude,
          lon: location.longitude,
          ele: location.altitude ?? null,
          accuracy: location.accuracy ?? null,
          t: location.time ?? Date.now(),
        });
      },
    )
    .then((id) => {
      // Wurde in der Zwischenzeit schon gestoppt, den Watcher gleich wieder lösen.
      if (stopped) void plugin.removeWatcher({ id });
      else watcherId = id;
    })
    .catch(() => onError("unavailable"));

  return {
    stop: () => {
      stopped = true;
      if (watcherId) {
        void plugin.removeWatcher({ id: watcherId });
        watcherId = null;
      }
    },
  };
}

function watchWeb(
  onFix: (f: GeoFix) => void,
  onError: (code: GeoErrorCode) => void,
): GeoHandle {
  if (!("geolocation" in navigator)) {
    onError("unavailable");
    return { stop: () => {} };
  }
  const id = navigator.geolocation.watchPosition(
    (pos) =>
      onFix({
        lat: pos.coords.latitude,
        lon: pos.coords.longitude,
        ele: pos.coords.altitude ?? null,
        accuracy: pos.coords.accuracy ?? null,
        t: pos.timestamp,
      }),
    (err) => {
      const code = (err as GeolocationPositionError).code;
      onError(code === 1 ? "denied" : code === 3 ? "timeout" : "unavailable");
    },
    // maximumAge: 0 — nie einen zwischengespeicherten (oft WLAN-basierten,
    // ungenauen) Fix wiederverwenden, immer den frischesten GNSS-Fix nehmen.
    { enableHighAccuracy: true, timeout: 20000, maximumAge: 0 },
  );
  return { stop: () => navigator.geolocation.clearWatch(id) };
}

// Startet eine Positions-Überwachung und liefert ein Handle zum Stoppen.
// Wählt automatisch die native oder die Web-Quelle.
export function watchPosition(
  opts: GeoWatchOptions,
  onFix: (f: GeoFix) => void,
  onError: (code: GeoErrorCode) => void,
): GeoHandle {
  return isNative() ? watchNative(opts, onFix, onError) : watchWeb(onFix, onError);
}
