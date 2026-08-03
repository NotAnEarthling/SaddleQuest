// Einheiten-System (metrisch/imperial) — analog zu i18n, „Frontend rechnet um".
//
// Das Backend liefert konsequent SI-nahe Rohwerte (Meter, m/s, °C); hier wird
// daraus die Anzeige — je nach Nutzerwahl km/°C oder mi/°F. Die Zahl selbst wird
// dabei locale-korrekt formatiert (Intl.NumberFormat über den Sprach-Tag), statt
// den Dezimalpunkt hart durch ein Komma zu ersetzen (das war für Englisch falsch).
//
// Auto-Erkennung aus der Region des Browsers (US/GB/LR/MM → imperial), manueller
// Umschalter in den Einstellungen, Wahl bleibt in localStorage erhalten.

import { createContext, useCallback, useContext, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { localeTag, useI18n } from "../i18n";

export type UnitSystem = "metric" | "imperial";

const STORAGE_KEY = "sq_units";

// Umrechnungsfaktoren.
const M_PER_MI = 1609.344;
const FT_PER_M = 3.280839895;
const MPS_TO_KMH = 3.6;
const MPS_TO_MPH = 2.2369362921;

// Regionen mit imperialer Alltagsnutzung: USA, Liberia, Myanmar — plus GB, das
// offiziell metrisch ist, im Straßenverkehr aber Meilen fährt.
const IMPERIAL_REGIONS = new Set(["US", "GB", "LR", "MM"]);

function detectUnits(): UnitSystem {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved === "metric" || saved === "imperial") return saved;
  } catch {
    // localStorage gesperrt — dann eben aus der Browsersprache.
  }
  const langs = navigator.languages ?? [navigator.language];
  for (const l of langs) {
    const region = l.split("-")[1]?.toUpperCase();
    if (!region) continue;
    return IMPERIAL_REGIONS.has(region) ? "imperial" : "metric";
  }
  return "metric";
}

export interface UnitsValue {
  system: UnitSystem;
  setSystem: (s: UnitSystem) => void;
  /** Locale-korrekte Zahl (ohne Einheit). */
  num: (value: number, digits?: number) => string;
  // Distanz — Eingabe in Metern.
  distance: (meters: number) => string; // "12,3 km" | "7.6 mi"
  distanceValue: (meters: number) => number; // umgerechneter Rohwert (Charts)
  distanceUnit: string; // "km" | "mi"
  // Höhe — Eingabe in Metern.
  elevation: (meters: number) => string; // "540 m" | "1,772 ft"
  elevationValue: (meters: number) => number;
  elevationUnit: string; // "m" | "ft"
  // Tempo — Eingabe in m/s.
  speed: (mps: number) => string; // "24,5 km/h" | "15.2 mph"
  speedValue: (mps: number) => number;
  speedUnit: string; // "km/h" | "mph"
  // Temperatur — Eingabe in °C.
  temperature: (celsius: number) => string; // "18 °C" | "64 °F"
  temperatureValue: (celsius: number) => number;
  temperatureUnit: string; // "°C" | "°F"
  // Höhenmeter je Distanz (Revier-Kennzahl) — Eingabe in m/km.
  climbPerDistance: (mPerKm: number) => string; // "3,2 m/km" | "17 ft/mi"
}

const UnitsContext = createContext<UnitsValue | null>(null);

export function UnitsProvider({ children }: { children: ReactNode }) {
  const { lang } = useI18n();
  const [system, setSystemState] = useState<UnitSystem>(detectUnits);

  const setSystem = useCallback((s: UnitSystem) => {
    setSystemState(s);
    try {
      localStorage.setItem(STORAGE_KEY, s);
    } catch {
      // nicht speicherbar — gilt dann nur für diese Sitzung.
    }
  }, []);

  const value = useMemo<UnitsValue>(() => {
    const tag = localeTag(lang);
    const imperial = system === "imperial";

    const num = (v: number, digits = 0): string =>
      new Intl.NumberFormat(tag, {
        minimumFractionDigits: digits,
        maximumFractionDigits: digits,
      }).format(v);

    const distanceUnit = imperial ? "mi" : "km";
    const elevationUnit = imperial ? "ft" : "m";
    const speedUnit = imperial ? "mph" : "km/h";
    const temperatureUnit = imperial ? "°F" : "°C";

    const distanceValue = (m: number) => (imperial ? m / M_PER_MI : m / 1000);
    const elevationValue = (m: number) => (imperial ? m * FT_PER_M : m);
    const speedValue = (mps: number) => mps * (imperial ? MPS_TO_MPH : MPS_TO_KMH);
    const temperatureValue = (c: number) => (imperial ? c * 1.8 + 32 : c);

    return {
      system,
      setSystem,
      num,
      distanceUnit,
      elevationUnit,
      speedUnit,
      temperatureUnit,
      distanceValue,
      elevationValue,
      speedValue,
      temperatureValue,
      distance: (m) => `${num(distanceValue(m), 1)} ${distanceUnit}`,
      elevation: (m) => `${num(elevationValue(m), 0)} ${elevationUnit}`,
      speed: (mps) => `${num(speedValue(mps), 1)} ${speedUnit}`,
      temperature: (c) => `${num(temperatureValue(c), 0)} ${temperatureUnit}`,
      climbPerDistance: (mPerKm) => {
        // m/km → ft/mi: Höhe in Fuß, Distanz in Meilen.
        const v = imperial ? mPerKm * FT_PER_M * (M_PER_MI / 1000) : mPerKm;
        return `${num(v, imperial ? 0 : 1)} ${elevationUnit}/${distanceUnit}`;
      },
    };
  }, [system, setSystem, lang]);

  return <UnitsContext.Provider value={value}>{children}</UnitsContext.Provider>;
}

export function useUnits(): UnitsValue {
  const ctx = useContext(UnitsContext);
  if (!ctx) throw new Error("useUnits muss innerhalb von <UnitsProvider> genutzt werden");
  return ctx;
}

/** Für den Umschalter: Systeme mit Beschriftungs-Schlüssel + Beispiel. */
export const UNIT_SYSTEMS: { code: UnitSystem; labelKey: string }[] = [
  { code: "metric", labelKey: "units.metric" },
  { code: "imperial", labelKey: "units.imperial" },
];
