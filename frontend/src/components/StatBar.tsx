// Ein beschrifteter Fortschrittsbalken (Spiegel Dashboard.dc.html).
//
// Traegt im Entwurf beide Achsen (§5): Charakter-Level in Akzentfarbe, Form-Stufe
// in Gruen. Dass sie gleich aussehen, aber verschiedene Farben tragen, ist
// Absicht — zwei Balken, zwei Gefuehle.

import type { ReactNode } from "react";

export default function StatBar({
  label,
  meta,
  percent,
  color = "var(--color-accent)",
  trackColor,
}: {
  label: ReactNode;
  //: Rechts neben dem Label — „320 / 600 XP" oder „Wanderer II → I · 53 %".
  meta?: ReactNode;
  percent: number;
  color?: string;
  trackColor?: string;
}) {
  const anteil = Math.max(0, Math.min(100, percent));
  return (
    <div>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "baseline",
          gap: 12,
          marginBottom: 8,
        }}
      >
        <span style={{ fontWeight: 700, fontSize: 15 }}>{label}</span>
        {meta != null && (
          <span style={{ color: "var(--color-neutral-700)", fontSize: 14, whiteSpace: "nowrap" }}>
            {meta}
          </span>
        )}
      </div>
      <div className="sq-bar-track" style={trackColor ? { background: trackColor } : undefined}>
        <div className="sq-bar-fill" style={{ width: `${anteil}%`, background: color }} />
      </div>
    </div>
  );
}
