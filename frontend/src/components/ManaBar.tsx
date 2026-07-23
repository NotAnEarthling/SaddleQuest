// Mana = Erholungszustand (§9): Form minus Ermuedung, als Anteil 0..1.
//
// Der Nutzer sieht nie die drei Zahlen dahinter, sondern einen Satz. Genau das
// ist der Punkt: „Mana leer" ist eine Ansage, „Frische −12" ist eine Hausaufgabe.

import StatBar from "./StatBar";
import type { Status } from "../types";

export function manaWort(mana: number): string {
  if (mana >= 0.85) return "Mana voll — ein Boss wartet.";
  if (mana >= 0.5) return "Mana gefüllt — du bist bereit.";
  if (mana >= 0.25) return "Mana zehrt — halte es locker.";
  return "Mana leer — Zeit für die Rast am Lagerfeuer.";
}

export default function ManaBar({ status }: { status: Status }) {
  if (status.mana === null) return null;
  const prozent = Math.round(status.mana * 100);

  return (
    <div
      style={{
        padding: "16px 18px",
        background: "var(--color-accent-2-100)",
        borderRadius: 16,
      }}
    >
      <StatBar
        label={
          <span style={{ color: "var(--color-accent-2-800)" }}>
            ✦ Mana <span style={{ fontWeight: 500 }}>· dein Erholungszustand</span>
          </span>
        }
        meta={<span style={{ color: "var(--color-accent-2-800)" }}>{prozent} %</span>}
        percent={prozent}
        color="var(--color-accent-2-600)"
        trackColor="var(--color-accent-2-200)"
      />
      <div style={{ marginTop: 8, color: "var(--color-accent-2-800)", fontSize: 14 }}>
        {manaWort(status.mana)}
      </div>
      {status.form_ramp_up && (
        <div
          style={{
            marginTop: 6,
            color: "var(--color-accent-2-800)",
            fontSize: 13,
            fontStyle: "italic",
            opacity: 0.85,
          }}
        >
          Deine Werte schwingen sich noch ein: Die Form baut sich über ~6 Wochen auf — so lange
          liest sich das Mana etwas strenger, als dein Körper es ist.
        </div>
      )}
    </div>
  );
}
