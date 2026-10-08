// Ziel des Reset-Links aus der "Passwort vergessen"-Mail (§17,
// /passwort-zuruecksetzen). Oeffentlich erreichbar wie /email-bestaetigen —
// der Link kommt oft in einem frischen Tab ohne Session-Cookie an.

import { useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import * as api from "../api";
import { useAuth } from "../hooks/useAuth";
import { useT } from "../i18n";

export default function PasswortZuruecksetzen() {
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const t = useT();
  const navigate = useNavigate();
  const { reload } = useAuth();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const neu = String(data.get("password"));
    const wiederholung = String(data.get("password2"));
    if (neu !== wiederholung) {
      setError(t("resetPassword.mismatch"));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.confirmPasswordReset(token, neu);
      await reload();
      setDone(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="sq-landing">
      <div className="sq-landing-row">
        <Link to="/" className="sq-brand" style={{ padding: 0 }}>
          <span aria-hidden>🚴</span> Saddlequest
        </Link>
      </div>

      <div className="sq-legal">
        <h1>{t("resetPassword.title")}</h1>

        {!token && <p className="error">{t("resetPassword.noToken")}</p>}

        {token && !done && (
          <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <p>{t("resetPassword.intro")}</p>
            <label style={{ display: "block" }}>
              <span className="sq-label">{t("resetPassword.newPassword")}</span>
              <input
                className="sq-input"
                name="password"
                type="password"
                required
                minLength={8}
                autoComplete="new-password"
              />
            </label>
            <label style={{ display: "block" }}>
              <span className="sq-label">{t("resetPassword.repeatPassword")}</span>
              <input
                className="sq-input"
                name="password2"
                type="password"
                required
                minLength={8}
                autoComplete="new-password"
              />
            </label>
            {error && <p className="error">{error}</p>}
            <button type="submit" className="btn btn-primary btn-block" disabled={busy}>
              {busy ? t("resetPassword.saving") : t("resetPassword.save")}
            </button>
          </form>
        )}

        {done && (
          <>
            <p>{t("resetPassword.done")}</p>
            <button type="button" className="btn btn-primary" onClick={() => navigate("/map")}>
              {t("verifyEmail.toApp")}
            </button>
          </>
        )}
      </div>
    </section>
  );
}
