// Eine Zeile im Fahrtenlog (Fahrten.dc.html).
//
// ABWEICHUNG vom Entwurf: Die letzte Spalte heisst dort „QUEST" und zeigt die
// erfuellte Quest („✓ Huegel-Boss"). Diese Verknuepfung gibt es im Backend noch
// nicht — eine Fahrt weiss nicht, welche Quest sie erledigt hat. Statt eine
// Spalte zu fuellen, die immer dasselbe sagen wuerde, steht dort die QUELLE des
// Scores: Powermeter, Herzfrequenz oder Physik-Schaetzung. Das ist die Angabe,
// die der Nutzer beim Lesen einer Zahl wirklich braucht (§16).

import { Link } from "react-router-dom";
import type { Ride } from "../types";

export default function RideRow({ ride }: { ride: Ride }) {
  return (
    <Link className="sq-ride" to={`/rides/${ride.id}`}>
      <div>
        <div style={{ fontFamily: "var(--font-heading)", fontSize: 16 }}>
          {ride.is_ebike ? "🔋 " : ""}
          {ride.name ?? "Fahrt"}
        </div>
        <div style={{ fontSize: 13, color: "var(--color-neutral-600)" }}>
          {wann(ride.start_time)} · {ride.source_format.toUpperCase()}
        </div>
      </div>
      <span className="zahl">{(ride.distance_m / 1000).toFixed(1).replace(".", ",")} km</span>
      <span className="zahl">{ride.ascent_m !== null ? `${Math.round(ride.ascent_m)} m` : "—"}</span>
      <span className="zahl" style={{ color: "var(--color-accent)" }}>
        {ride.effort_score !== null ? Math.round(ride.effort_score) : "—"}
      </span>
      <span style={{ fontSize: 12, fontWeight: 700, color: "var(--color-neutral-500)" }}>
        {quelle(ride)}
      </span>
    </Link>
  );
}

function quelle(ride: Ride): string {
  if (ride.score_source === "power") return "⚡ gemessen";
  if (ride.score_source === "hr") return "❤️ Herzfrequenz";
  return "GPS · geschätzt";
}

// „Heute · 14:32", „Gestern · 18:05", „Mo · 07:12", sonst das Datum. Nah dran
// ist der Wochentag hilfreicher als ein Datum, weiter weg umgekehrt.
function wann(iso: string): string {
  const zeitpunkt = new Date(iso);
  const uhr = zeitpunkt.toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit" });

  const tag = new Date(zeitpunkt.getFullYear(), zeitpunkt.getMonth(), zeitpunkt.getDate());
  const heute = new Date();
  const heuteTag = new Date(heute.getFullYear(), heute.getMonth(), heute.getDate());
  const tageHer = Math.round((heuteTag.getTime() - tag.getTime()) / 86_400_000);

  if (tageHer === 0) return `Heute · ${uhr}`;
  if (tageHer === 1) return `Gestern · ${uhr}`;
  if (tageHer > 1 && tageHer < 7) {
    return `${zeitpunkt.toLocaleDateString("de-DE", { weekday: "short" })} · ${uhr}`;
  }
  return `${zeitpunkt.toLocaleDateString("de-DE")} · ${uhr}`;
}
