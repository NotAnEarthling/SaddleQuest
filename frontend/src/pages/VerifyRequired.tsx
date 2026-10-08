// Sperrbildschirm für neue, unbestätigte Konten (§17 Pflicht-Verifizierung,
// Nutzerentscheidung 08.10.2026). Ersetzt AppShell komplett, solange
// `verification_required` true ist — ersetzt NICHT `email_verified` allein zu
// prüfen, weil ein ausgenommenes Bestandskonto ("Alte haben Glück") nach einem
// E-Mail-Wechsel kurz unbestätigt, aber trotzdem nutzbar sein kann (App.tsx
// RequireAuth prüft darum gezielt dieses Feld).

import { useState } from "react";
import * as api from "../api";
import { useAuth, useCurrentUser } from "../hooks/useAuth";
import { useT } from "../i18n";

export default function VerifyRequired() {
  const user = useCurrentUser();
  const { logout } = useAuth();
  const t = useT();
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function resend() {
    setBusy(true);
    setError(null);
    try {
      await api.resendVerification();
      setSent(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="onboarding">
      <h1>🚴 Saddlequest</h1>
      <p className="tagline">{t("verifyGate.title")}</p>
      <p>{t("verifyGate.text", { email: user.email ?? "" })}</p>
      {sent ? (
        <p>{t("verifyEmail.resent")}</p>
      ) : (
        <button type="button" className="btn btn-primary" onClick={() => void resend()} disabled={busy}>
          {busy ? t("verifyEmail.busy") : t("verifyEmail.resend")}
        </button>
      )}
      {error && <p className="error">{error}</p>}
      <p style={{ fontSize: 13, color: "var(--color-neutral-700)" }}>{t("verifyGate.deadline")}</p>
      <button type="button" className="btn btn-ghost" onClick={() => void logout()}>
        {t("nav.logout")}
      </button>
    </main>
  );
}
