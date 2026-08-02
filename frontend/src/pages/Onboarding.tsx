// Aufnahmepruefung (/onboarding) — uebernommen aus design/Onboarding.dc.html.
//
// Drei echte Fahrten setzen die Start-Form-Stufe (§7). Nach jeder Fahrt
// aktualisiert sich die vorlaeufige Einstufung rechts; die Navigation bleibt
// bis zum Abschluss gesperrt (AppShell).
//
// EINE Abweichung vom Entwurf: Dort heisst der Knopf „Fahrt 3 starten". Starten
// kann Saddlequest nichts — V1 baut bewusst keinen eigenen GPS-Tracker, Fahrten
// werden importiert (PROJECT.md §18). Aus dem Knopf wird darum der Upload.

import { Navigate } from "react-router-dom";
import UploadDropzone from "../components/UploadDropzone";
import { ONBOARDING_RIDES, isOnboardingDone, isQualifyingRide, useDash } from "../hooks/useDash";
import { formStufeLabel } from "../labels";
import { useT } from "../i18n";

// Was die drei Fahrten leisten sollen. Der Nutzer faehrt, wie er will (§7) —
// das hier ist ein Vorschlag, keine Bedingung.
const PLAN = [
  { titel: "Locker einrollen", hinweis: "45 Min nach Gefühl." },
  { titel: "Dein Hausanstieg", hinweis: "Ein Berg, voll gefahren." },
  { titel: "20-Minuten-Test", hinweis: "Gleichmäßig hart." },
];

export default function Onboarding() {
  const { status, rides, error, loading, refresh } = useDash();
  const t = useT();

  if (loading) return <p>Lade deine Aufnahmeprüfung…</p>;
  // Fertig? Dann gehoert der Nutzer auf den Spiegel, nicht mehr hierher.
  if (isOnboardingDone(status)) return <Navigate to="/dashboard" replace />;

  // Fortschritt zaehlt nur qualifizierende Fahrten (>= 20 Min) — genau wie die
  // Einstufung im Backend. Eine kurze Fahrt zaehlt hoch (ride_count), aber nicht
  // hier.
  const qualifiziert = rides.filter(isQualifyingRide).length;
  const zuKurz = rides.length - qualifiziert;
  const done = Math.min(qualifiziert, ONBOARDING_RIDES);
  const percent = Math.round((done / ONBOARDING_RIDES) * 100);
  const stufe = formStufeLabel(t, status?.form_stufe, status?.form_division);

  return (
    <>
      {error && <p className="error">{error}</p>}

      <div className="sq-onboarding-grid">
        {/* linke Seite: Text + Schritte */}
        <div style={{ display: "flex", flexDirection: "column", gap: 22 }}>
          <div>
            <span
              style={{
                display: "inline-block",
                background: "var(--color-accent-2-100)",
                color: "var(--color-accent-2-800)",
                fontSize: 13,
                fontWeight: 700,
                padding: "5px 14px",
                borderRadius: 999,
              }}
            >
              DEINE AUFNAHMEPRÜFUNG
            </span>
            <div
              style={{
                fontFamily: "var(--font-heading)",
                fontSize: 30,
                marginTop: 14,
                lineHeight: 1.15,
              }}
            >
              Fahr dreimal, wie du fährst.
              <br />
              Wir eichen den Rest.
            </div>
            <div style={{ color: "var(--color-neutral-700)", marginTop: 10, maxWidth: 460 }}>
              Keine Fragebögen, keine Selbsteinschätzung. Aus drei echten Fahrten lesen wir deine
              Schwelle, dein Revier und deine Stärken — und setzen deinen Start-Charakter fair auf.
            </div>
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            {PLAN.map((eintrag, index) => {
              const erledigt = index < done;
              return (
                <div key={eintrag.titel} style={{ display: "flex", alignItems: "center", gap: 14 }}>
                  <span className={`sq-step ${erledigt ? "sq-step-done" : "sq-step-open"}`}>
                    {erledigt ? "✓" : index + 1}
                  </span>
                  <div>
                    <div style={{ fontWeight: 700 }}>
                      Fahrt {index + 1} · {eintrag.titel}
                    </div>
                    <div style={{ fontSize: 14, color: "var(--color-neutral-600)" }}>
                      {eintrag.hinweis} {erledigt ? "— abgeschlossen." : "— noch offen."}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>

          <div>
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                fontSize: 13,
                marginBottom: 6,
              }}
            >
              <span style={{ fontWeight: 700 }}>Fortschritt</span>
              <span style={{ color: "var(--color-neutral-600)" }}>
                {done} von {ONBOARDING_RIDES}
              </span>
            </div>
            <div className="sq-bar-track">
              <div
                className="sq-bar-fill"
                style={{ width: `${percent}%`, background: "var(--color-accent)" }}
              />
            </div>
          </div>

          {zuKurz > 0 && (
            <div
              style={{
                background: "var(--color-accent-2-100)",
                border: "1.5px solid var(--color-accent-2-300)",
                color: "var(--color-accent-2-800)",
                borderRadius: 14,
                padding: "12px 16px",
                fontSize: 14,
              }}
            >
              {zuKurz === 1
                ? "Eine deiner Fahrten war kürzer als 20 Minuten am Stück."
                : `${zuKurz} deiner Fahrten waren kürzer als 20 Minuten am Stück.`}{" "}
              Sie ist verbucht und bringt XP, zählt aber nicht für die Einstufung: Aus so kurzen
              Fahrten lässt sich deine Schwelle nicht ablesen. Für die Prüfung brauchst du{" "}
              {ONBOARDING_RIDES} Fahrten von jeweils mindestens 20 Minuten.
            </div>
          )}

          <UploadDropzone
            hint={`Qualifizierende Fahrt ${done + 1} von ${ONBOARDING_RIDES} — mind. 20 Min, GPX, FIT oder TCX.`}
            onUploaded={refresh}
          />
        </div>

        {/* rechte Seite: Vorschau-Einstufung */}
        <div
          className="sq-card3d"
          style={{
            background: "var(--color-accent-2-100)",
            borderRadius: 24,
            padding: 30,
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            gap: 16,
          }}
        >
          <div style={{ fontSize: 13, color: "var(--color-accent-2-800)", fontWeight: 700 }}>
            VORLÄUFIGE EINSTUFUNG
          </div>
          <div style={{ position: "relative", width: 210, height: 210 }}>
            <div
              style={{
                position: "absolute",
                inset: 0,
                borderRadius: 999,
                background: `conic-gradient(var(--color-accent) 0% ${percent}%, var(--color-neutral-300) ${percent}% 100%)`,
              }}
            />
            <div
              style={{
                position: "absolute",
                inset: 12,
                borderRadius: 999,
                background: "var(--color-bg)",
                display: "flex",
                alignItems: "flex-end",
                justifyContent: "center",
                overflow: "hidden",
              }}
            >
              <svg viewBox="0 0 240 170" style={{ width: "86%", marginBottom: 6 }} aria-hidden>
                <circle className="sq-figure-wheel" cx="58" cy="126" r="34" />
                <circle className="sq-figure-wheel" cx="182" cy="126" r="34" />
                <path
                  className="sq-figure-frame"
                  d="M58 126 L106 120 L96 90 L106 120 L168 98 L96 90 M168 98 L182 126 M168 98 L176 90"
                />
                <path
                  className="sq-figure-rider"
                  d="M96 90 L140 54 L176 96 M96 90 L112 118 L98 126"
                />
                <circle cx="150" cy="43" r="12" style={{ fill: "var(--color-accent)" }} />
              </svg>
            </div>
          </div>
          <div style={{ fontFamily: "var(--font-heading)", fontSize: 22 }}>
            {stufe ?? "Noch nicht eingestuft"}
          </div>
          <div
            style={{
              display: "flex",
              gap: 10,
              flexWrap: "wrap",
              justifyContent: "center",
              fontSize: 13,
            }}
          >
            {/* Die Schwelle erst NACH der Einstufung zeigen (form_stufe gesetzt),
                nicht die vorlaeufige Messung ab Fahrt 1 — sonst verwechselt man
                den Vorschauwert mit dem endgueltigen. Auf dieser Seite ist
                form_stufe bis zum Abschluss immer null, die Zahl erscheint also
                erst auf dem Spiegel. Das Revier bleibt: es ist eine Beobachtung,
                kein Rang. */}
            {status?.form_stufe != null && status.ftp_w != null && (
              <span style={{ background: "var(--color-bg)", borderRadius: 999, padding: "6px 14px" }}>
                ~{Math.round(status.ftp_w)} W Schwelle
              </span>
            )}
            {status?.terrain && (
              <span style={{ background: "var(--color-bg)", borderRadius: 999, padding: "6px 14px" }}>
                Revier: {status.terrain === "huegelig" ? "hügelig" : "flach"}
              </span>
            )}
          </div>
          <div
            style={{
              fontSize: 13,
              color: "var(--color-accent-2-800)",
              textAlign: "center",
              maxWidth: 260,
            }}
          >
            {done === 0
              ? "Lade deine erste Fahrt hoch — danach steht hier eine erste Einschätzung."
              : done < ONBOARDING_RIDES
                ? `Noch ${ONBOARDING_RIDES - done} ${
                    ONBOARDING_RIDES - done === 1 ? "Fahrt" : "Fahrten"
                  } — dann steht dein Start-Charakter und die erste echte Quest wartet.`
                : "Deine Prüfung ist durch."}
          </div>
        </div>
      </div>
    </>
  );
}
