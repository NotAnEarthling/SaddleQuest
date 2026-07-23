// Der Ring um die Spiegel-Figur samt Level-Abzeichen (Spiegel Dashboard.dc.html).
//
// Der Ring zeigt den Fortschritt zum naechsten Charakter-Level — die permanente
// Achse (§5), die nie sinkt. Bewusst NICHT die Form: die kann fallen, und ein
// rueckwaerts laufender Ring um die eigene Figur waere die entmutigendste
// Darstellung, die man dafuer waehlen koennte.
//
// Was im Ring steht, entscheidet der Aufrufer: auf dem Spiegel die echte
// MirrorFigure, in der Aufnahmepruefung die schlichte Rad-Silhouette.

import type { ReactNode } from "react";

export default function MirrorRing({
  percent,
  level,
  children,
}: {
  percent: number;
  //: null blendet das Abzeichen aus (vor der Einstufung).
  level: number | null;
  children: ReactNode;
}) {
  const anteil = Math.max(0, Math.min(100, percent));
  return (
    <div className="sq-mirror-ring">
      <div
        className="sq-mirror-ring-track"
        style={{
          background: `conic-gradient(var(--color-accent) 0% ${anteil}%, var(--color-neutral-300) ${anteil}% 100%)`,
        }}
      />
      <div className="sq-mirror-ring-inner">{children}</div>
      {level !== null && <div className="sq-mirror-level">Level {level}</div>}
    </div>
  );
}
