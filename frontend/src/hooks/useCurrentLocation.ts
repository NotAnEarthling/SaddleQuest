// Aktueller Standort für ortsbezogene Ansichten (Radwetter, Quests; §9).
//
// „Die Vorhersage soll immer am aktuellen Ort hängen, nicht am Zuhause." Darum
// fragt der Hook beim Laden selbstständig die Position ab — einmal die Freigabe,
// danach löst der Browser sie still auf. Der zuletzt bekannte Ort liegt im
// localStorage, damit sofort etwas Sinnvolles dasteht, während ein frischer Fix
// nachkommt. Schlägt GPS fehl (verweigert/offline), bleibt coords null und der
// Server fällt auf den letzten Fahrort zurück — nie ein harter Fehler.

import { useCallback, useEffect, useRef, useState } from "react";

export interface Coords {
  lat: number;
  lon: number;
}

const STORAGE_KEY = "sq_last_location_v1";
// Für Wetter/Gelände reicht grobe Genauigkeit (der Server rundet ohnehin auf
// ~11 km) — das spart Akku und ist schneller. Ein bis zu 10 min alter Fix ist
// beim Laden völlig ausreichend; der Knopf erzwingt einen frischen.
const LOAD_MAX_AGE_MS = 10 * 60 * 1000;

function loadCached(): Coords | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? (JSON.parse(raw) as Coords) : null;
  } catch {
    return null;
  }
}

export interface LocationState {
  coords: Coords | null;
  locating: boolean;
  // true, sobald die Freigabe verweigert ist — die UI kann dann erklären, warum
  // die Vorhersage beim letzten Fahrort bleibt.
  denied: boolean;
  refresh: () => void;
}

export function useCurrentLocation(): LocationState {
  const [coords, setCoords] = useState<Coords | null>(loadCached);
  const [locating, setLocating] = useState(false);
  const [denied, setDenied] = useState(false);
  const active = useRef(true);

  const locate = useCallback((maxAge: number) => {
    if (!("geolocation" in navigator)) return;
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        if (!active.current) return;
        const c = { lat: pos.coords.latitude, lon: pos.coords.longitude };
        setCoords(c);
        setDenied(false);
        setLocating(false);
        try {
          localStorage.setItem(STORAGE_KEY, JSON.stringify(c));
        } catch {
          // Speicher gesperrt — der Ort gilt dann eben nur für diese Sitzung.
        }
      },
      (err) => {
        if (!active.current) return;
        setLocating(false);
        setDenied((err as GeolocationPositionError | undefined)?.code === 1);
      },
      { enableHighAccuracy: false, timeout: 12000, maximumAge: maxAge },
    );
  }, []);

  useEffect(() => {
    active.current = true;
    locate(LOAD_MAX_AGE_MS);
    return () => {
      active.current = false;
    };
  }, [locate]);

  const refresh = useCallback(() => locate(0), [locate]);
  return { coords, locating, denied, refresh };
}
