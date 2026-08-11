// Die gemeinsam genutzten Nutzerdaten (Status, Quests, Fahrten) — einmal
// geladen, von allen Seiten hinter dem Auth-Guard gelesen.
//
// Warum zentral und nicht je Seite: Spiegel, Quests, Fahrten und Progression
// zeigen dieselben Zahlen aus verschiedenen Winkeln. Wuerde jede Seite selbst
// laden, flackerte bei jedem Navigieren dieselbe Zahl neu — und der Server
// bekaeme vier Anfragen fuer eine Ansicht. Nach jeder Aenderung (Upload, RPE,
// Fokus) ruft die ausloesende Seite refresh().

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import * as api from "../api";
import type { Quests, Ride, Status } from "../types";

// Die Aufnahmepruefung verlangt drei Fahrten von je mindestens 20 Minuten am
// Stueck (§7, api/services.qualifying_rides). Kuerzere Fahrten werden verbucht
// und bringen XP, zaehlen aber NICHT fuer die Einstufung — sie ergeben keine
// 20-Min-Anstrengung und damit keine Kapazitaets-Aussage.
export const ONBOARDING_RIDES = 3;

// Eine Fahrt zaehlt fuer die Pruefung, wenn sie ein 20-Min-Bestwert-Fenster
// hat. Genau dieselbe Regel wie im Backend (best_20min_w is not None), damit
// die x/3-Anzeige nicht luegt.
export function isQualifyingRide(
  ride: { best_20min_w: number | null; duration_s?: number; moving_time_s?: number | null },
  ebikeStall = false,
): boolean {
  // E-Bike-Stall (§13): kein Watt-Fenster — die Aufnahme zählt die GESAMT-DAUER
  // ≥ 20 Min (genau wie services.qualifying_ebike_rides). Muskelrad: 20-Min-Watt.
  if (ebikeStall) return (ride.duration_s ?? ride.moving_time_s ?? 0) >= 20 * 60;
  return ride.best_20min_w !== null;
}

interface DashApi {
  status: Status | null;
  quests: Quests | null;
  rides: Ride[];
  error: string | null;
  // true bis zum ersten erfolgreichen Laden — danach nie wieder, damit ein
  // Refresh im Hintergrund die Seite nicht auf „Lade…" zurueckwirft.
  loading: boolean;
  refresh: () => Promise<void>;
}

const DashContext = createContext<DashApi | null>(null);

export function DashProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<Status | null>(null);
  const [quests, setQuests] = useState<Quests | null>(null);
  const [rides, setRides] = useState<Ride[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  // Zeitpunkt des letzten Ladens — damit das Neuladen beim Zurueckkehren nicht
  // bei jedem Fokuswechsel feuert.
  const lastLoadedRef = useRef(0);

  const refresh = useCallback(async () => {
    try {
      const [nextStatus, nextQuests, nextRides] = await Promise.all([
        api.getStatus(),
        api.getQuests(),
        api.listRides(),
      ]);
      setStatus(nextStatus);
      setQuests(nextQuests);
      setRides(nextRides);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
      lastLoadedRef.current = Date.now();
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  // Beim Zurueckkehren in die App neu laden: Form/Ermuedung/Mana rechnen gegen
  // HEUTE — kommt man an einem neuen Tag zurueck, muss die Frische nachziehen
  // (der Erholungszustand fuellt sich pro Ruhetag). Ohne das zeigte die App
  // ewig den Stand vom Oeffnen. Gedrosselt, damit rasche Fokuswechsel nicht
  // wiederholt laden.
  useEffect(() => {
    const maybeRefresh = () => {
      if (document.visibilityState !== "visible") return;
      if (Date.now() - lastLoadedRef.current < 15000) return;
      void refresh();
    };
    window.addEventListener("focus", maybeRefresh);
    document.addEventListener("visibilitychange", maybeRefresh);
    return () => {
      window.removeEventListener("focus", maybeRefresh);
      document.removeEventListener("visibilitychange", maybeRefresh);
    };
  }, [refresh]);

  const value = useMemo<DashApi>(
    () => ({ status, quests, rides, error, loading, refresh }),
    [status, quests, rides, error, loading, refresh],
  );

  return <DashContext.Provider value={value}>{children}</DashContext.Provider>;
}

export function useDash(): DashApi {
  const context = useContext(DashContext);
  if (!context) throw new Error("useDash() braucht einen DashProvider darueber.");
  return context;
}

// Aufnahmepruefung bestanden? Das entscheidet allein die EINSTUFUNG, nicht die
// Zahl der Fahrten: form_stufe ist genau dann gesetzt, wenn drei qualifizierende
// Fahrten vorliegen (§7, api/services.ftp_for_classification). Es ist dasselbe
// Signal, an dem die Quest-Engine die Aufnahmepruefung ein- und ausblendet —
// darum kann der Guard hier nie mit dem Coach auseinanderlaufen.
//
// Der frueher benutzte ride_count war falsch: Er zaehlte auch eine
// Vier-Minuten-Fahrt als bestanden, waehrend Coach und Einstufung sie
// (korrekt) verwarfen. Solange der Status fehlt, lautet die ehrliche Antwort
// „weiss ich nicht" — der Guard wartet dann, statt zu raten.
export function isOnboardingDone(status: Status | null): boolean | null {
  if (!status) return null;
  // Eine Wahrheit vom Server (services.onboarding_done): Muskelrad über die
  // Schwelle (form_stufe), E-Bike über die Dauer (§13) — sonst hinge ein
  // E-Bike-Fahrer ewig fest, weil ohne Watt nie eine Form-Stufe entsteht.
  return status.onboarding_done;
}
