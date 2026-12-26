// Eine Zeile im Fahrtenlog (Fahrten.dc.html).
//
// ABWEICHUNG vom Entwurf: Die letzte Spalte heisst dort „QUEST" und zeigt die
// erfuellte Quest („✓ Huegel-Boss"). Diese Verknuepfung gibt es im Backend noch
// nicht — eine Fahrt weiss nicht, welche Quest sie erledigt hat. Statt eine
// Spalte zu fuellen, die immer dasselbe sagen wuerde, steht dort die QUELLE des
// Scores: Powermeter, Herzfrequenz oder Physik-Schaetzung. Das ist die Angabe,
// die der Nutzer beim Lesen einer Zahl wirklich braucht (§16).

import { Link } from "react-router-dom";
import { useCurrentUser } from "../hooks/useAuth";
import { localeTag, useI18n, type TFunc } from "../i18n";
import { useUnits } from "../units";
import type { Ride } from "../types";

export default function RideRow({ ride }: { ride: Ride }) {
  const { t, lang } = useI18n();
  const u = useUnits();
  const user = useCurrentUser();
  // Das gefahrene Rad (§13): Name aus dem Stall, auch wenn es inzwischen
  // archiviert ist (die Historie bleibt wahr). Null bei Bestandsfahrten ohne Rad.
  const bike = (user.bikes ?? []).find((b) => b.id === ride.bike_id);
  return (
    <Link className="sq-ride" to={`/rides/${ride.id}`}>
      <div>
        <div style={{ fontFamily: "var(--font-heading)", fontSize: 16 }}>
          {ride.indoor ? "🏠 " : ""}
          {ride.is_ebike ? "🔋 " : ""}
          {ride.name ?? t("rideRow.defaultName")}
        </div>
        <div style={{ fontSize: 13, color: "var(--color-neutral-600)" }}>
          {wann(ride.start_time, t, lang)} · {ride.source_format.toUpperCase()}
          {bike ? ` · ${bike.name}` : ""}
        </div>
      </div>
      <span className="zahl">{u.distance(ride.distance_m)}</span>
      <span className="zahl">{ride.ascent_m !== null ? u.elevation(ride.ascent_m) : "—"}</span>
      <span className="zahl" style={{ color: "var(--color-accent)" }}>
        {ride.effort_score !== null ? Math.round(ride.effort_score) : "—"}
      </span>
      <span style={{ fontSize: 12, fontWeight: 700, color: "var(--color-neutral-500)" }}>
        {quelle(ride, t)}
      </span>
    </Link>
  );
}

function quelle(ride: Ride, t: TFunc): string {
  if (ride.score_source === "power") return t("rideRow.srcPower");
  if (ride.score_source === "hr") return t("rideRow.srcHr");
  if (ride.score_source === "time") return t("rideRow.srcTime");
  return t("rideRow.srcGps");
}

// „Heute · 14:32", „Gestern · 18:05", „Mo · 07:12", sonst das Datum. Nah dran
// ist der Wochentag hilfreicher als ein Datum, weiter weg umgekehrt.
function wann(iso: string, t: TFunc, lang: string): string {
  const tag_ = localeTag(lang);
  const zeitpunkt = new Date(iso);
  const uhr = zeitpunkt.toLocaleTimeString(tag_, { hour: "2-digit", minute: "2-digit" });

  const tag = new Date(zeitpunkt.getFullYear(), zeitpunkt.getMonth(), zeitpunkt.getDate());
  const heute = new Date();
  const heuteTag = new Date(heute.getFullYear(), heute.getMonth(), heute.getDate());
  const tageHer = Math.round((heuteTag.getTime() - tag.getTime()) / 86_400_000);

  if (tageHer === 0) return `${t("rideRow.today")} · ${uhr}`;
  if (tageHer === 1) return `${t("rideRow.yesterday")} · ${uhr}`;
  if (tageHer > 1 && tageHer < 7) {
    return `${zeitpunkt.toLocaleDateString(tag_, { weekday: "short" })} · ${uhr}`;
  }
  return `${zeitpunkt.toLocaleDateString(tag_)} · ${uhr}`;
}
