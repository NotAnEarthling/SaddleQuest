// Radwetter-Leiste: die nächsten Tage im Fahrgebiet als gut/okay/schlecht (§9/§11).
//
// Selbstladend, wenn keine `days` übergeben werden — so passt sie ohne Umbau in
// jede Seite. Wer die Vorhersage schon hat (Quests-Seite, für den Quest-Tag-
// Tipp), reicht sie als Prop herein und markiert per `highlightDate` den besten
// Tag. Zeigt nichts, solange es kein Fahrgebiet gibt (keine Fahrt mit Track).

import { useEffect, useState } from "react";
import * as api from "../api";
import type { ForecastDay } from "../types";

export const RATING: Record<string, { emoji: string; label: string }> = {
  good: { emoji: "🟢", label: "gut" },
  ok: { emoji: "🟡", label: "okay" },
  bad: { emoji: "🔴", label: "schlecht" },
};

const WEEKDAY = ["So", "Mo", "Di", "Mi", "Do", "Fr", "Sa"];

/** „Heute"/„Morgen"/Wochentag zu einem ISO-Datum an Position `index` der Liste. */
export function dayLabel(iso: string, index: number): string {
  if (index === 0) return "Heute";
  if (index === 1) return "Morgen";
  return WEEKDAY[new Date(`${iso}T00:00:00`).getDay()];
}

/** Index in die Verfügbarkeits-Flags (Mo…So) zu einem ISO-Datum. */
export function availabilityIndex(iso: string): number {
  return (new Date(`${iso}T00:00:00`).getDay() + 6) % 7;
}

/** Kann an diesem Tag gefahren werden? Ohne Flags gilt jeder Tag als frei. */
export function isAvailable(iso: string, availability?: boolean[]): boolean {
  if (!availability || availability.length !== 7) return true;
  return availability[availabilityIndex(iso)];
}

function subLine(day: ForecastDay): string {
  if (day.precip_mm !== null && day.precip_mm >= 0.5) return `${Math.round(day.precip_mm)} mm`;
  if (day.wind_max_ms !== null) return `${Math.round(day.wind_max_ms * 3.6)} km/h`;
  return "";
}

export default function RadwetterLeiste({
  days: daysProp,
  highlightDate,
  availability,
}: {
  days?: ForecastDay[];
  highlightDate?: string;
  // Wochentags-Flags Mo…So: an nicht-freien Tagen wird der Eintrag gedämpft.
  availability?: boolean[];
} = {}) {
  const [fetched, setFetched] = useState<ForecastDay[] | null>(daysProp ?? null);

  useEffect(() => {
    if (daysProp !== undefined) {
      setFetched(daysProp);
      return;
    }
    let active = true;
    api
      .getForecast(7)
      .then((d) => active && setFetched(d))
      .catch(() => active && setFetched([]));
    return () => {
      active = false;
    };
  }, [daysProp]);

  if (!fetched || fetched.length === 0) return null;

  return (
    <div>
      <div style={{ fontWeight: 700, fontSize: 15, marginBottom: 12 }}>
        Radwetter{" "}
        <span style={{ color: "var(--color-neutral-600)", fontWeight: 500 }}>
          — die nächsten Tage in deinem Fahrgebiet
        </span>
      </div>
      <div className="sq-radwetter">
        {fetched.map((day, index) => {
          const r = RATING[day.rating] ?? RATING.ok;
          const best = highlightDate === day.date;
          const wochentagFrei = isAvailable(day.date, availability);
          const frei = wochentagFrei && !day.calendar_busy;
          const grund = day.calendar_busy
            ? "an diesem Tag hast du Termine"
            : "an diesem Tag kannst du nicht";
          return (
            <div
              key={day.date}
              className={`sq-radwetter-day${best ? " best" : ""}${frei ? "" : " off"}`}
              title={
                frei
                  ? `${r.label} · Fahrbarkeit ${day.score}/100`
                  : `${r.label} · Fahrbarkeit ${day.score}/100 · ${grund}`
              }
            >
              <div className="sq-radwetter-wd">{dayLabel(day.date, index)}</div>
              <div style={{ fontSize: 20, margin: "2px 0" }}>{r.emoji}</div>
              <div className="sq-radwetter-temp">
                {day.temp_max_c !== null ? `${Math.round(day.temp_max_c)}°` : "–"}
              </div>
              <div className="sq-radwetter-sub">
                {day.calendar_busy ? "📅 Termin" : subLine(day)}
              </div>
              {best && <div className="sq-radwetter-star">★</div>}
            </div>
          );
        })}
      </div>
    </div>
  );
}
