// Sanfte Erinnerung, die E-Mail zu bestätigen (§17): ÜBERSPRINGBAR, kein Gate.
//
// Unbestätigte Adressen blockieren nichts (core/Registrierung bleibt sofort
// nutzbar) — dieses Band bietet nur den erneuten Versand an, falls die erste
// Mail verpasst/im Spam gelandet ist. Gleiches Muster wie
// WeightCheckinBanner.tsx: Weggeklickt bleibt es für die laufende Sitzung weg,
// kommt aber beim nächsten Login/Tag wieder, solange die Bestätigung fehlt.

import { useState } from "react";
import * as api from "../api";
import { useCurrentUser } from "../hooks/useAuth";
import { useT } from "../i18n";

const DISMISS_KEY = "sq_verify_email_dismissed_v1";

export default function VerifyEmailBanner() {
  const user = useCurrentUser();
  const t = useT();
  const [dismissed, setDismissed] = useState<boolean>(() => {
    try {
      return sessionStorage.getItem(DISMISS_KEY) === "1";
    } catch {
      return false;
    }
  });
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);

  if (user.email_verified || dismissed) return null;

  const dismiss = () => {
    try {
      sessionStorage.setItem(DISMISS_KEY, "1");
    } catch {
      // egal — dann bleibt es nur fuer dieses Rendern weg.
    }
    setDismissed(true);
  };

  async function resend() {
    setBusy(true);
    try {
      await api.resendVerification();
      setSent(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="sq-update-banner" role="status">
      <span className="sq-update-text">{sent ? t("verifyEmail.resent") : t("verifyEmail.banner")}</span>
      <span className="sq-update-actions">
        {!sent && (
          <button type="button" className="btn btn-primary" onClick={resend} disabled={busy}>
            {t("verifyEmail.resend")}
          </button>
        )}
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
