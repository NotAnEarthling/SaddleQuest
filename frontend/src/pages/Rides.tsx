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
import type { Ride } from "../types";

export default function Rides() {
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
        <div style={{ fontFamily: "var(--font-heading)", fontSize: 26 }}>Fahrt hochladen</div>
        <div style={{ color: "var(--color-neutral-700)", marginTop: 4 }}>
          Lade deine Aufzeichnung hoch — wir lesen Strecke, Höhenprofil und Leistung aus und
          verwandeln sie in XP.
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
            🔥 Wie hart war das?
          </div>
          <div style={{ marginTop: 6, fontSize: 14, color: "var(--color-neutral-800)" }}>
            {rpeAsk.name ?? "Deine Fahrt"} · {Math.round(rpeAsk.duration_s / 60)} min — dein Gefühl
            zählt: 1 = ganz locker, 10 = alles gegeben.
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
            Deine Antwort schärft die Belastungs-Schätzung — GPS allein sieht nicht alles.{" "}
            <button type="button" className="btn btn-ghost" onClick={() => setRpeAsk(null)}>
              später beantworten
            </button>
          </div>
        </div>
      )}

      <div>
        <div style={{ fontWeight: 700, fontSize: 15, marginBottom: 12 }}>
          Deine Fahrten{" "}
          <span style={{ color: "var(--color-neutral-600)", fontWeight: 500 }}>
            — zuletzt aufgezeichnet
          </span>
        </div>

        {neuesteZuerst.length === 0 ? (
          <p style={{ color: "var(--color-neutral-700)" }}>
            Noch nichts hochgeladen. Die erste Fahrt startet deine Heldenreise.
          </p>
        ) : (
          <>
            <div className="sq-ride-head">
              <span>FAHRT</span>
              <span>DISTANZ</span>
              <span>HÖHE</span>
              <span>EFFORT</span>
              <span>QUELLE</span>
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
          Für einige Fahrten fehlt noch dein Gefühl —{" "}
          <button
            type="button"
            className="btn btn-ghost"
            onClick={() => setRpeAsk(neuesteZuerst.find((ride) => ride.rpe === null) ?? null)}
          >
            jetzt nachtragen
          </button>
          . Je mehr davon da sind, desto genauer wird die Belastungsrechnung.
        </p>
      )}
    </>
  );
}
