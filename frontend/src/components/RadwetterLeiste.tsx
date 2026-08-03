// Radwetter-Leiste: die nächsten Tage im Fahrgebiet als gut/okay/schlecht (§9/§11).
//
// Selbstladend, wenn keine `days` übergeben werden — so passt sie ohne Umbau in
// jede Seite. Wer die Vorhersage schon hat (Quests-Seite, für den Quest-Tag-
// Tipp), reicht sie als Prop herein und markiert per `highlightDate` den besten
// Tag. Alle sichtbaren Texte laufen über i18n (t()).

import { useEffect, useState } from "react";
import * as api from "../api";
import { useT, type TFunc } from "../i18n";
import { useUnits, type UnitsValue } from "../units";
import type { ForecastDay } from "../types";

//: Emoji je Fahrbarkeits-Ampel; das Label kommt übersetzt aus t().
export const RATING: Record<string, { emoji: string }> = {
  good: { emoji: "🟢" },
  ok: { emoji: "🟡" },
  bad: { emoji: "🔴" },
};

/** Übersetztes Ampel-Label (gut/okay/schlecht). */
export function ratingLabel(t: TFunc, rating: string): string {
  return t(`weather.rating.${rating in RATING ? rating : "ok"}`);
}

//: getDay() 0=So … 6=Sa → i18n-Schlüssel unter common.weekdayShort.
const WEEKDAY_KEYS = ["sun", "mon", "tue", "wed", "thu", "fri", "sat"] as const;

/** „Heute"/„Morgen"/Wochentag zu einem ISO-Datum an Position `index` der Liste. */
export function dayLabel(t: TFunc, iso: string, index: number): string {
  if (index === 0) return t("weather.today");
  if (index === 1) return t("weather.tomorrow");
  return t(`common.weekdayShort.${WEEKDAY_KEYS[new Date(`${iso}T00:00:00`).getDay()]}`);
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

function subLine(day: ForecastDay, u: UnitsValue): string {
  if (day.precip_mm !== null && day.precip_mm >= 0.5) return `${Math.round(day.precip_mm)} mm`;
  if (day.wind_max_ms !== null) return u.speed(day.wind_max_ms);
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
  const t = useT();
  const u = useUnits();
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
        {t("weather.title")}{" "}
        <span style={{ color: "var(--color-neutral-600)", fontWeight: 500 }}>
          {t("weather.subtitle")}
        </span>
      </div>
      <div className="sq-radwetter">
        {fetched.map((day, index) => {
          const r = RATING[day.rating] ?? RATING.ok;
          const best = highlightDate === day.date;
          const wochentagFrei = isAvailable(day.date, availability);
          const frei = wochentagFrei && !day.calendar_busy;
          const base = t("weather.tooltip.base", { label: ratingLabel(t, day.rating), score: day.score });
          const grund = day.calendar_busy
            ? t("weather.tooltip.busy")
            : t("weather.tooltip.unavailable");
          return (
            <div
              key={day.date}
              className={`sq-radwetter-day${best ? " best" : ""}${frei ? "" : " off"}`}
              title={frei ? base : `${base} · ${grund}`}
            >
              <div className="sq-radwetter-wd">{dayLabel(t, day.date, index)}</div>
              <div style={{ fontSize: 20, margin: "2px 0" }}>{r.emoji}</div>
              <div className="sq-radwetter-temp">
                {day.temp_max_c !== null ? `${u.num(u.temperatureValue(day.temp_max_c), 0)}°` : "–"}
              </div>
              <div className="sq-radwetter-sub">
                {day.calendar_busy ? `📅 ${t("weather.appointment")}` : subLine(day, u)}
              </div>
              {best && <div className="sq-radwetter-star">★</div>}
            </div>
          );
        })}
      </div>
    </div>
  );
}
