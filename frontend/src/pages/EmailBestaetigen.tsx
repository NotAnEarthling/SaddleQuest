// Ziel des Verifizierungs-Links aus der Bestätigungs-Mail (§17, /email-bestaetigen).
//
// Oeffentlich erreichbar wie /impressum: der Link kommt oft in einem frischen
// Tab/Browser ohne Session-Cookie an. Das Einlösen selbst ist bewusst ein
// Knopfdruck, keine automatische Aktion beim Laden der Seite — sonst würde ein
// Mail-Client-Linkscanner (die viele Links automatisch "sicherheitsprüfend"
// aufrufen) das Token verbrauchen, bevor der Nutzer überhaupt geklickt hat.

import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import * as api from "../api";
import { useT } from "../i18n";

type Status = "idle" | "busy" | "done" | "error";

export default function EmailBestaetigen() {
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const t = useT();
  const [status, setStatus] = useState<Status>("idle");
  const [error, setError] = useState<string | null>(null);

  async function bestaetigen() {
    setStatus("busy");
    setError(null);
    try {
      await api.verifyEmail(token);
      setStatus("done");
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setStatus("error");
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
        <h1>{t("verifyEmail.title")}</h1>

        {!token && <p className="error">{t("verifyEmail.noToken")}</p>}

        {token && status === "idle" && (
          <>
            <p>{t("verifyEmail.intro")}</p>
            <button type="button" className="btn btn-primary" onClick={bestaetigen}>
              {t("verifyEmail.confirm")}
            </button>
          </>
        )}

        {status === "busy" && <p>{t("verifyEmail.busy")}</p>}

        {status === "done" && (
          <>
            <p>{t("verifyEmail.done")}</p>
            <Link to="/" className="btn btn-primary">
              {t("verifyEmail.toApp")}
            </Link>
          </>
        )}

        {status === "error" && (
          <>
            <p className="error">{error ?? t("verifyEmail.invalid")}</p>
            <Link to="/" className="btn btn-secondary">
              {t("verifyEmail.toApp")}
            </Link>
          </>
        )}
      </div>
    </section>
  );
}
