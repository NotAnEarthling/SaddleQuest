// Kleiner Info-Knopf (ⓘ): Erklärtext, der früher immer sichtbar unter einem
// Diagramm/Wert stand, steckt jetzt hinter einem Klick — ein Fenster zeigt ihn,
// drängt sich aber nicht mehr ungefragt auf (Nutzerwunsch, 23.09.2026).

import { useState } from "react";
import { useT } from "../i18n";

export default function InfoTip({ text }: { text: string }) {
  const t = useT();
  const [open, setOpen] = useState(false);

  return (
    <>
      <button
        type="button"
        className="sq-info-btn"
        aria-label={t("common.moreInfo")}
        onClick={() => setOpen(true)}
      >
        ⓘ
      </button>
      {open && (
        <div className="sq-info-backdrop" onClick={() => setOpen(false)}>
          <div className="sq-info-card" onClick={(e) => e.stopPropagation()}>
            <p>{text}</p>
            <button type="button" className="btn btn-ghost" onClick={() => setOpen(false)}>
              {t("common.close")}
            </button>
          </div>
        </div>
      )}
    </>
  );
}
