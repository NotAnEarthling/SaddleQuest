// Zustimmungs-Fenster für Bestandskonten bzw. nach einer neuen Fassung der
// Rechtstexte (User.consent_required). Ersetzt AppShell wie VerifyRequired.
//
// Wer nicht zustimmen will, muss nicht: Daten herunterladen und Konto löschen
// gehen auch von hier aus (Nutzungsbedingungen §11), ebenso Abmelden.

import { useState, type FormEvent } from "react";
import * as api from "../api";
import ConsentChecks, { consentFromForm } from "../components/ConsentChecks";
import { useAuth, useCurrentUser } from "../hooks/useAuth";
import { useT } from "../i18n";

export default function ConsentRequired() {
  const user = useCurrentUser();
  const { logout, deleteAccount, reload } = useAuth();
  const t = useT();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.giveConsent(consentFromForm(new FormData(event.currentTarget)));
      await reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setBusy(false);
    }
  }

  return (
    <main className="onboarding">
      <h1>🚴 Saddlequest</h1>
      <p className="tagline">{t("consent.gateTitle")}</p>
      <p>{user.terms_version ? t("consent.gateUpdated") : t("consent.gateIntro")}</p>
      <form
        onSubmit={handleSubmit}
        style={{ display: "flex", flexDirection: "column", gap: 14, textAlign: "left" }}
      >
        <ConsentChecks birthYear={user.birth_year} />
        {error && <p className="error">{error}</p>}
        <button type="submit" className="btn btn-primary" disabled={busy}>
          {busy ? t("consent.saving") : t("consent.submit")}
        </button>
      </form>
      <p style={{ fontSize: 13, color: "var(--color-neutral-700)" }}>{t("consent.gateDecline")}</p>
      <div style={{ display: "flex", gap: 12, flexWrap: "wrap", justifyContent: "center" }}>
        <a className="btn btn-ghost" href={api.exportUrl()} download>
          {t("settings.export.submit")}
        </a>
        <button
          type="button"
          className="btn btn-ghost"
          onClick={() => {
            if (window.confirm(t("settings.danger.confirm"))) void deleteAccount();
          }}
        >
          {t("settings.danger.submit")}
        </button>
        <button type="button" className="btn btn-ghost" onClick={() => void logout()}>
          {t("nav.logout")}
        </button>
      </div>
    </main>
  );
}
