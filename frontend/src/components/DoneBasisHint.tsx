// Worauf das „erledigt" der Tages-Quest beruht (§15 Transparenz statt Schein-
// Präzision, Entscheidung 18.12.2026): Mit Watt oder Puls prüft der Server die
// Zone echt; eine reine GPS-Fahrt erfüllt die Zonen-Quest nur über die Näherung
// (Dauer + locker) und wird darum deutlich als „geschätzt" gekennzeichnet.

import { useT } from "../i18n";
import type { DoneBasis } from "../types";

export default function DoneBasisHint({ basis }: { basis?: DoneBasis | null }) {
  const t = useT();
  if (!basis) return null;
  const estimated = basis === "estimated";
  return (
    <div
      className="sq-quest-donebasis"
      style={{
        marginTop: 6,
        fontSize: 13,
        color: estimated ? "var(--color-neutral-700)" : "var(--color-accent-2-800)",
        fontStyle: estimated ? "italic" : undefined,
      }}
    >
      {estimated ? `≈ ${t("quests.doneEstimated")}` : `✓ ${t("quests.doneMeasured")}`}
    </div>
  );
}
