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

export type RecorderState = "idle" | "recording" | "paused" | "review";

// Fixes, die schlechter als das sind, verwerfen wir: ein Ausreißer „teleportiert"
// sonst die Strecke und bläht Distanz/Spitzentempo auf. Der erste Fix zählt
// trotzdem, damit die Aufnahme überhaupt anspringt.
const MAX_ACCURACY_M = 75;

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
  const [recovered, setRecovered] = useState<boolean>(!!recoveredData.current);

  // Refs, damit die watchPosition-Callback immer den aktuellen Zustand sieht,
  // ohne den Watch bei jedem Punkt neu aufzusetzen.
  const stateRef = useRef(state);
  stateRef.current = state;
  const watchId = useRef<number | null>(null);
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

  // --- GPS-Watch: läuft, solange aufgenommen ODER pausiert wird (Position für
  //     die Karte), Punkte angehängt werden aber NUR im Zustand "recording". ---
  const startWatch = useCallback(() => {
    if (watchId.current !== null || !("geolocation" in navigator)) return;
    watchId.current = navigator.geolocation.watchPosition(
      (pos) => {
        setGpsError(null);
        setLastAccuracyM(pos.coords.accuracy ?? null);
        if (stateRef.current !== "recording") return;
        const acc = pos.coords.accuracy;
        setPoints((prev) => {
          // Schlechte Fixes verwerfen — außer dem allerersten (Anspringen).
          if (prev.length > 0 && acc != null && acc > MAX_ACCURACY_M) return prev;
          const next = [
            ...prev,
            {
              lat: pos.coords.latitude,
              lon: pos.coords.longitude,
              ele: pos.coords.altitude ?? null,
              t: pos.timestamp,
            },
          ];
          persist(next, true);
          return next;
        });
      },
      (err) => {
        const code = (err as GeolocationPositionError).code;
        if (code === 1) {
          setGpsError(
            'Standort ist blockiert — darum kommt kein Popup. iPhone: Einstellungen → Safari → ' +
              'Standort → „Fragen". Danach neu laden.',
          );
        } else if (code === 3) {
          setGpsError("Standort-Suche dauert zu lange. Kurz unter freiem Himmel probieren.");
        } else {
          setGpsError("Standort momentan nicht ermittelbar. Sind die Ortungsdienste an?");
        }
      },
      { enableHighAccuracy: true, timeout: 20000, maximumAge: 2000 },
    );
  }, [persist]);

  const stopWatch = useCallback(() => {
    if (watchId.current !== null) {
      navigator.geolocation.clearWatch(watchId.current);
      watchId.current = null;
    }
  }, []);

  // --- Wake Lock: Bildschirm wach halten, solange aufgenommen wird. ---
  const requestWakeLock = useCallback(async () => {
    try {
      if ("wakeLock" in navigator && wakeLock.current === null) {
        wakeLock.current = await navigator.wakeLock.request("screen");
        wakeLock.current.addEventListener?.("release", () => {
          wakeLock.current = null;
        });
      }
    } catch {
      // Nicht unterstützt/verweigert — Aufnahme läuft ohne, der Bildschirm kann
      // dann von selbst ausgehen (dann stoppt das Betriebssystem das GPS).
    }
  }, []);

  const releaseWakeLock = useCallback(() => {
    void wakeLock.current?.release?.();
    wakeLock.current = null;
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
      startWatch();
      void requestWakeLock();
    } else if (state === "paused") {
      startWatch(); // Position für die Karte, aber ohne Anhängen
      releaseWakeLock();
    } else {
      stopWatch();
      releaseWakeLock();
    }
  }, [state, startWatch, stopWatch, requestWakeLock, releaseWakeLock]);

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
    recovered,
    start,
    pause,
    resume,
    stop,
    discard,
  };
}
