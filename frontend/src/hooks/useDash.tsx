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
  useState,
  type ReactNode,
} from "react";
import * as api from "../api";
import type { Quests, Ride, Status } from "../types";

// Die Aufnahmepruefung sind die ersten drei Fahrten (§7).
export const ONBOARDING_RIDES = 3;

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
    }
  }, []);

  useEffect(() => {
    void refresh();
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

// Aufnahmepruefung bestanden? Solange der Status noch nicht da ist, lautet die
// ehrliche Antwort „weiss ich nicht" — der Guard wartet dann, statt zu raten.
export function isOnboardingDone(status: Status | null): boolean | null {
  if (!status) return null;
  return status.ride_count >= ONBOARDING_RIDES;
}
