// Aufnahme-Zustandsmaschine für die Browser-Fahrt (§9/§15).
//
// Ein Besitzer für alles Seiteneffekt-Behaftete: GPS-Watch, Wake Lock und die
// absturzsichere Zwischenspeicherung. Die Seite (Aufzeichnen.tsx) ruft nur
// start/pause/resume/stop und liest abgeleitete Live-Werte.
//
// Grenze, die ehrlich benannt gehört: Im Browser gibt es KEIN zuverlässiges
// Hintergrund-Tracking. Sperrt sich das Handy oder wandert der Tab in den
// Hintergrund, drosseln Mobilbrowser watchPosition — iOS besonders. Darum hält
// der Wake Lock den Bildschirm wach (Handy an den Lenker), und der laufende
// Track liegt gespiegelt im localStorage, damit ein Reload/Absturz nichts frisst.

import { useCallback, useEffect, useRef, useState } from "react";
import type { RecordedPoint } from "../lib/recording";
import { totalDistanceM } from "../lib/recording";
import { watchPosition, isNative } from "../lib/geo";
import type { GeoHandle, GeoFix, GeoErrorCode } from "../lib/geo";

export type RecorderState = "idle" | "recording" | "paused" | "review";

// Fixes, die schlechter als das sind, verwerfen wir: ein Ausreißer „teleportiert"
// sonst die Strecke und bläht Distanz/Spitzentempo auf. Der erste Fix zählt
// trotzdem, damit die Aufnahme überhaupt anspringt.
const MAX_ACCURACY_M = 75;

// Kommt so lange kein frischer Fix, gilt das GPS als „still" — dann warnen wir,
// weil sich sonst unbemerkt eine Lücke in die Strecke frisst (Bildschirm aus,
// Tunnel, Häuserschlucht). 15 s ist großzügig gegen kurzes Zappeln.
const GPS_STALE_MS = 15000;

const STORAGE_KEY = "sq_recording_v1";

interface Persisted {
  state: "recording" | "paused";
  points: RecordedPoint[];
}

function load(): Persisted | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const data = JSON.parse(raw) as Persisted;
    if (!Array.isArray(data.points) || data.points.length === 0) return null;
    return data;
  } catch {
    return null;
  }
}

export interface Recorder {
  state: RecorderState;
  points: RecordedPoint[];
  distanceM: number;
  durationS: number;
  lastAccuracyM: number | null;
  gpsError: string | null;
  // Hält der Browser den Bildschirm aktiv wach? false = Wake Lock nicht unterstützt
  // oder verweigert → der Nutzer muss den Bildschirm selbst anlassen.
  wakeLockActive: boolean;
  // Seit >GPS_STALE_MS kein frischer Fix, während aufgenommen wird → Lücken-Gefahr.
  gpsStale: boolean;
  // Beim Laden eine unterbrochene Aufnahme gefunden (Reload/Absturz mitten drin).
  recovered: boolean;
  start: () => void;
  pause: () => void;
  resume: () => void;
  stop: () => void;
  discard: () => void;
}

export function useRideRecorder(): Recorder {
  const recoveredData = useRef<Persisted | null>(load());
  const [state, setState] = useState<RecorderState>(
    recoveredData.current ? "paused" : "idle",
  );
  const [points, setPoints] = useState<RecordedPoint[]>(
    recoveredData.current?.points ?? [],
  );
  const [lastAccuracyM, setLastAccuracyM] = useState<number | null>(null);
  const [gpsError, setGpsError] = useState<string | null>(null);
  const [wakeLockActive, setWakeLockActive] = useState<boolean>(false);
  const [gpsStale, setGpsStale] = useState<boolean>(false);
  const [recovered, setRecovered] = useState<boolean>(!!recoveredData.current);
  const lastFixAt = useRef<number>(0);

  // Refs, damit die watchPosition-Callback immer den aktuellen Zustand sieht,
  // ohne den Watch bei jedem Punkt neu aufzusetzen.
  const stateRef = useRef(state);
  stateRef.current = state;
  const geoHandle = useRef<GeoHandle | null>(null);
  // Hintergrund-Modus des laufenden Watchers (nur nativ relevant): true, solange
  // aufgenommen wird (Vordergrund-Dienst), false wenn nur Position für die Karte.
  const geoBg = useRef<boolean | null>(null);
  const wakeLock = useRef<WakeLockSentinel | null>(null);
  const lastPersist = useRef(0);

  // --- Persistenz (gedrosselt) ---
  const persist = useCallback((next: RecordedPoint[], recording: boolean, force = false) => {
    const now = Date.now();
    if (!force && now - lastPersist.current < 4000) return;
    lastPersist.current = now;
    try {
      if (next.length === 0) {
        localStorage.removeItem(STORAGE_KEY);
      } else {
        localStorage.setItem(
          STORAGE_KEY,
          JSON.stringify({ state: recording ? "recording" : "paused", points: next }),
        );
      }
    } catch {
      // Speicher voll/gesperrt — die Aufnahme läuft trotzdem weiter.
    }
  }, []);

  // --- GPS-Watch (plattform-neutral über lib/geo): läuft, solange aufgenommen
  //     ODER pausiert wird (Position für die Karte). Punkte werden aber NUR im
  //     Zustand "recording" angehängt. Nativ hält ein Vordergrund-Dienst das GPS
  //     im Hintergrund wach; im Web drosselt das OS bei gesperrtem Schirm. ---
  const handleFix = useCallback(
    (f: GeoFix) => {
      setGpsError(null);
      setLastAccuracyM(f.accuracy);
      lastFixAt.current = Date.now();
      setGpsStale(false);
      if (stateRef.current !== "recording") return;
      setPoints((prev) => {
        // Schlechte Fixes verwerfen — außer dem allerersten (Anspringen).
        if (prev.length > 0 && f.accuracy != null && f.accuracy > MAX_ACCURACY_M) return prev;
        const next = [...prev, { lat: f.lat, lon: f.lon, ele: f.ele, t: f.t }];
        persist(next, true);
        return next;
      });
    },
    [persist],
  );

  const handleErr = useCallback((code: GeoErrorCode) => {
    // Fehler-CODE (nicht Text): die Seite übersetzt via t(record.gps.<code>).
    setGpsError(code);
  }, []);

  const stopWatch = useCallback(() => {
    geoHandle.current?.stop();
    geoHandle.current = null;
    geoBg.current = null;
  }, []);

  // Watcher an den Zustand angleichen. Nativ unterscheidet sich recording (mit
  // Vordergrund-Dienst) von paused (nur Karte) → bei Wechsel neu aufsetzen. Im Web
  // ignoriert die Quelle das Hintergrund-Flag, ein Watcher genügt für beide
  // Zustände (kein unnötiger Neustart, damit keine Lücke entsteht).
  const syncWatch = useCallback(
    (s: RecorderState) => {
      const on = s === "recording" || s === "paused";
      const bg = s === "recording";
      if (!on) {
        stopWatch();
        return;
      }
      const needStart = geoHandle.current === null || (isNative() && geoBg.current !== bg);
      if (!needStart) return;
      stopWatch();
      geoHandle.current = watchPosition(
        { background: bg, backgroundText: "Zeichnet die Fahrt auf …" },
        handleFix,
        handleErr,
      );
      geoBg.current = bg;
    },
    [handleFix, handleErr, stopWatch],
  );

  // --- Wake Lock: Bildschirm wach halten, solange aufgenommen wird. ---
  const requestWakeLock = useCallback(async () => {
    try {
      if (!("wakeLock" in navigator)) {
        setWakeLockActive(false); // API fehlt → Nutzer muss den Bildschirm selbst anlassen
        return;
      }
      if (wakeLock.current === null) {
        wakeLock.current = await navigator.wakeLock.request("screen");
        wakeLock.current.addEventListener?.("release", () => {
          wakeLock.current = null;
          setWakeLockActive(false);
        });
      }
      setWakeLockActive(true);
    } catch {
      // Verweigert/gescheitert — Aufnahme läuft ohne, der Bildschirm kann von
      // selbst ausgehen (dann stoppt das OS das GPS). Sichtbar machen, statt
      // still zu scheitern: die Seite warnt dann.
      setWakeLockActive(false);
    }
  }, []);

  const releaseWakeLock = useCallback(() => {
    void wakeLock.current?.release?.();
    wakeLock.current = null;
    setWakeLockActive(false);
  }, []);

  // Wake Lock wird beim Tab-Wechsel vom System freigegeben — beim Zurückkommen
  // erneut anfordern, solange aufgenommen wird.
  useEffect(() => {
    function onVisible() {
      if (document.visibilityState === "visible" && stateRef.current === "recording") {
        void requestWakeLock();
      }
    }
    document.addEventListener("visibilitychange", onVisible);
    return () => document.removeEventListener("visibilitychange", onVisible);
  }, [requestWakeLock]);

  // Watch/Lock am (aktuellen) Zustand ausrichten.
  useEffect(() => {
    if (state === "recording") {
      syncWatch(state);
      void requestWakeLock();
    } else if (state === "paused") {
      syncWatch(state); // Position für die Karte, aber ohne Anhängen
      releaseWakeLock();
    } else {
      stopWatch();
      releaseWakeLock();
    }
  }, [state, syncWatch, stopWatch, requestWakeLock, releaseWakeLock]);

  // GPS-Stille erkennen: kommt während der Aufnahme zu lange kein Fix, Warnung an.
  useEffect(() => {
    if (state !== "recording") {
      setGpsStale(false);
      return;
    }
    const id = window.setInterval(() => {
      if (lastFixAt.current && Date.now() - lastFixAt.current > GPS_STALE_MS) {
        setGpsStale(true);
      }
    }, 3000);
    return () => window.clearInterval(id);
  }, [state]);

  // Aufräumen beim Verlassen der Seite.
  useEffect(() => {
    return () => {
      stopWatch();
      releaseWakeLock();
    };
  }, [stopWatch, releaseWakeLock]);

  // --- Aktionen ---
  const start = useCallback(() => {
    setRecovered(false);
    setPoints([]);
    persist([], false, true);
    lastFixAt.current = Date.now(); // nicht sofort „still" melden
    setGpsStale(false);
    setState("recording");
  }, [persist]);

  const pause = useCallback(() => {
    setState("paused");
    setPoints((p) => {
      persist(p, false, true);
      return p;
    });
  }, [persist]);

  const resume = useCallback(() => {
    setRecovered(false);
    lastFixAt.current = Date.now();
    setGpsStale(false);
    setState("recording");
  }, []);

  const stop = useCallback(() => {
    setState((s) => (s === "idle" ? "idle" : "review"));
    setPoints((p) => {
      persist(p, false, true);
      return p;
    });
  }, [persist]);

  const discard = useCallback(() => {
    setRecovered(false);
    setPoints([]);
    persist([], false, true);
    setState("idle");
  }, [persist]);

  const distanceM = totalDistanceM(points);
  const durationS =
    points.length >= 2 ? Math.max(0, (points[points.length - 1].t - points[0].t) / 1000) : 0;

  return {
    state,
    points,
    distanceM,
    durationS,
    lastAccuracyM,
    gpsError,
    wakeLockActive,
    gpsStale,
    recovered,
    start,
    pause,
    resume,
    stop,
    discard,
  };
}
