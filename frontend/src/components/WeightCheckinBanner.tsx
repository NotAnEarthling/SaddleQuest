// Sanfte Gewichts-Check-in-Erinnerung (§16/§4): ÜBERSPRINGBAR, kein Gate.
//
// Veraltetes Fahrergewicht verzerrt leise die Watt-Schätzung (core/checkin.py).
// Diese Komponente zeigt nur den Hinweis — wie UpdateBanner.tsx; Weggeklickt
// bleibt es für die laufende Sitzung weg, kommt aber beim nächsten Login/Tag
// wieder, solange die Bestätigung noch fällig ist (kein Zwang, aber auch kein
// endgültiges „nie wieder").

import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useCurrentUser } from "../hooks/useAuth";
import { useT } from "../i18n";

const DISMISS_KEY = "sq_weight_checkin_dismissed_v1";

export default function WeightCheckinBanner() {
  const user = useCurrentUser();
  const navigate = useNavigate();
  const t = useT();
  const [dismissed, setDismissed] = useState<boolean>(() => {
    try {
      return sessionStorage.getItem(DISMISS_KEY) === "1";
    } catch {
      return false;
    }
  });

  if (!user.weight_checkin_due || dismissed) return null;

  const dismiss = () => {
    try {
      sessionStorage.setItem(DISMISS_KEY, "1");
    } catch {
      // egal — dann bleibt es nur fuer dieses Rendern weg.
    }
    setDismissed(true);
  };

  return (
    <div className="sq-update-banner" role="status">
      <span className="sq-update-text">{t("weightCheckin.banner")}</span>
      <span className="sq-update-actions">
        <button
          type="button"
          className="btn btn-primary"
          onClick={() => navigate("/einstellungen")}
        >
          {t("weightCheckin.confirm")}
        </button>
        <button
          type="button"
          className="btn btn-ghost"
          onClick={dismiss}
          aria-label={t("weightCheckin.later")}
        >
          {t("weightCheckin.later")}
        </button>
      </span>
    </div>
  );
}
