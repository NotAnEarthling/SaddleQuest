// Mana = Erholungszustand (§9): Form minus Ermuedung, als Anteil 0..1.
//
// Der Nutzer sieht nie die drei Zahlen dahinter, sondern einen Satz. Genau das
// ist der Punkt: „Mana leer" ist eine Ansage, „Frische −12" ist eine Hausaufgabe.

import StatBar from "./StatBar";
import { useT, type TFunc } from "../i18n";
import type { Status } from "../types";

export function manaWort(mana: number, t: TFunc): string {
  if (mana >= 0.85) return t("mana.full");
  if (mana >= 0.5) return t("mana.filled");
  if (mana >= 0.25) return t("mana.draining");
  return t("mana.empty");
}

export default function ManaBar({ status }: { status: Status }) {
  const t = useT();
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
            {t("mana.label")} <span style={{ fontWeight: 500 }}>{t("mana.labelSub")}</span>
          </span>
        }
        meta={<span style={{ color: "var(--color-accent-2-800)" }}>{prozent} %</span>}
        percent={prozent}
        color="var(--color-accent-2-600)"
        trackColor="var(--color-accent-2-200)"
      />
      <div style={{ marginTop: 8, color: "var(--color-accent-2-800)", fontSize: 14 }}>
        {manaWort(status.mana, t)}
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
          {t("mana.rampUp")}
        </div>
      )}
    </div>
  );
}
