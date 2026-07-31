// Radwetter-Leiste: die nächsten Tage im Fahrgebiet als gut/okay/schlecht (§9/§11).
//
// Selbstladend (eigener fetch), damit sie ohne Umbau in jede Seite passt. Zeigt
// nichts, solange es kein Fahrgebiet gibt (noch keine Fahrt mit Track) — dann
// kennt der Server keinen Ort. Das „Fahrgebiet" ist der Start der jüngsten Fahrt.

import { useEffect, useState } from "react";
import * as api from "../api";
import type { ForecastDay } from "../types";

const RATING: Record<string, { emoji: string; label: string }> = {
  good: { emoji: "🟢", label: "gut" },
  ok: { emoji: "🟡", label: "okay" },
  bad: { emoji: "🔴", label: "schlecht" },
};

const WEEKDAY = ["So", "Mo", "Di", "Mi", "Do", "Fr", "Sa"];

function dayLabel(iso: string, index: number): string {
  if (index === 0) return "Heute";
  if (index === 1) return "Morgen";
  return WEEKDAY[new Date(`${iso}T00:00:00`).getDay()];
}

function subLine(day: ForecastDay): string {
  if (day.precip_mm !== null && day.precip_mm >= 0.5) return `${Math.round(day.precip_mm)} mm`;
  if (day.wind_max_ms !== null) return `${Math.round(day.wind_max_ms * 3.6)} km/h`;
  return "";
}

export default function RadwetterLeiste() {
  const [days, setDays] = useState<ForecastDay[] | null>(null);

  useEffect(() => {
    let active = true;
    api
      .getForecast(7)
      .then((d) => active && setDays(d))
      .catch(() => active && setDays([]));
    return () => {
      active = false;
    };
  }, []);

  // Nichts anzeigen, solange geladen wird oder es kein Fahrgebiet gibt.
  if (!days || days.length === 0) return null;

  return (
    <div>
      <div style={{ fontWeight: 700, fontSize: 15, marginBottom: 12 }}>
        Radwetter{" "}
        <span style={{ color: "var(--color-neutral-600)", fontWeight: 500 }}>
          — die nächsten Tage in deinem Fahrgebiet
        </span>
      </div>
      <div className="sq-radwetter">
        {days.map((day, index) => {
          const r = RATING[day.rating] ?? RATING.ok;
          return (
            <div
              key={day.date}
              className="sq-radwetter-day"
              title={`${r.label} · Fahrbarkeit ${day.score}/100`}
            >
              <div className="sq-radwetter-wd">{dayLabel(day.date, index)}</div>
              <div style={{ fontSize: 20, margin: "2px 0" }}>{r.emoji}</div>
              <div className="sq-radwetter-temp">
                {day.temp_max_c !== null ? `${Math.round(day.temp_max_c)}°` : "–"}
              </div>
              <div className="sq-radwetter-sub">{subLine(day)}</div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
