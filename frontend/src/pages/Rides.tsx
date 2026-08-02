// Fahrten (/rides) — uebernommen aus design/Fahrten.dc.html.
//
// Import oben, Fahrtenlog darunter. Die RPE-Frage („Wie hart war das?", §8)
// erscheint direkt nach dem Import: Sie kalibriert den GPS-Schaetzfehler ueber
// die Zeit, und spaeter erinnert sich niemand mehr ehrlich daran.

import { useState } from "react";
import * as api from "../api";
import RideRow from "../components/RideRow";
import UploadDropzone from "../components/UploadDropzone";
import { useDash } from "../hooks/useDash";
import { useT } from "../i18n";
import type { Ride } from "../types";

export default function Rides() {
  const t = useT();
  const { rides, refresh } = useDash();
  const [error, setError] = useState<string | null>(null);
  const [rpeAsk, setRpeAsk] = useState<Ride | null>(null);

  async function handleRpe(ride: Ride, rpe: number) {
    setError(null);
    try {
      await api.setRideRpe(ride.id, rpe);
      setRpeAsk(null);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  // Neueste zuerst — die Liste liest sich von oben nach unten rueckwaerts in
  // der Zeit, wie jeder Verlauf.
  const neuesteZuerst = [...rides].reverse();

  return (
    <>
      {error && <p className="error">{error}</p>}

      <div>
        <div style={{ fontFamily: "var(--font-heading)", fontSize: 26 }}>
          {t("rides.uploadTitle")}
        </div>
        <div style={{ color: "var(--color-neutral-700)", marginTop: 4 }}>
          {t("rides.uploadSub")}
        </div>
      </div>

      <UploadDropzone
        onUploaded={async (neue) => {
          await refresh();
          // Nur fuer die letzte Fahrt fragen — sonst prasseln zehn Fragen herunter.
          const ohneRpe = neue.filter((ride) => ride.rpe === null);
          setRpeAsk(ohneRpe.length > 0 ? ohneRpe[ohneRpe.length - 1] : null);
        }}
      />

      {rpeAsk && (
        <div className="sq-note">
          <div style={{ fontFamily: "var(--font-heading)", fontSize: 20 }}>
            {t("rides.rpeTitle")}
          </div>
          <div style={{ marginTop: 6, fontSize: 14, color: "var(--color-neutral-800)" }}>
            {t("rides.rpeAskLine", {
              name: rpeAsk.name ?? t("rides.defaultRideName"),
              min: Math.round(rpeAsk.duration_s / 60),
            })}
          </div>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap", margin: "12px 0" }}>
            {Array.from({ length: 10 }, (_, i) => i + 1).map((n) => (
              <button
                key={n}
                type="button"
                className="btn btn-secondary"
                style={{ minWidth: 44 }}
                onClick={() => void handleRpe(rpeAsk, n)}
              >
                {n}
              </button>
            ))}
          </div>
          <div style={{ fontSize: 14, color: "var(--color-neutral-700)" }}>
            {t("rides.rpeHint")}{" "}
            <button type="button" className="btn btn-ghost" onClick={() => setRpeAsk(null)}>
              {t("rides.rpeLater")}
            </button>
          </div>
        </div>
      )}

      <div>
        <div style={{ fontWeight: 700, fontSize: 15, marginBottom: 12 }}>
          {t("rides.yourRides")}{" "}
          <span style={{ color: "var(--color-neutral-600)", fontWeight: 500 }}>
            {t("rides.yourRidesSub")}
          </span>
        </div>

        {neuesteZuerst.length === 0 ? (
          <p style={{ color: "var(--color-neutral-700)" }}>{t("rides.empty")}</p>
        ) : (
          <>
            <div className="sq-ride-head">
              <span>{t("rides.colRide")}</span>
              <span>{t("rides.colDistance")}</span>
              <span>{t("rides.colAscent")}</span>
              <span>{t("rides.colEffort")}</span>
              <span>{t("rides.colSource")}</span>
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              {neuesteZuerst.map((ride) => (
                <RideRow key={ride.id} ride={ride} />
              ))}
            </div>
          </>
        )}
      </div>

      {neuesteZuerst.some((ride) => ride.rpe === null) && (
        <p style={{ margin: 0, fontSize: 14, color: "var(--color-neutral-600)" }}>
          {t("rides.missingRpe")}{" "}
          <button
            type="button"
            className="btn btn-ghost"
            onClick={() => setRpeAsk(neuesteZuerst.find((ride) => ride.rpe === null) ?? null)}
          >
            {t("rides.addNow")}
          </button>
          {t("rides.missingRpeAfter")}
        </p>
      )}
    </>
  );
}
