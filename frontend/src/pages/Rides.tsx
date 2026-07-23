// Fahrten (/rides): Import + Fahrtenlog.
//
// Stand Etappe 1: der bisherige Fahrten-Ausschnitt, aber mit dem neuen
// Mehrfach-Upload (components/UploadDropzone). Die Optik aus
// design/Fahrten.dc.html samt eigener RideRow folgt in Etappe 3.

import { useState } from "react";
import { useNavigate } from "react-router-dom";
import * as api from "../api";
import UploadDropzone from "../components/UploadDropzone";
import { useDash } from "../hooks/useDash";
import type { Ride } from "../types";

export default function Rides() {
  const { rides, refresh } = useDash();
  const navigate = useNavigate();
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

  return (
    <>
      {error && <p className="error">{error}</p>}

      {rpeAsk && (
        <section className="card quest">
          <h2>🔥 Wie hart war das?</h2>
          <p>
            {rpeAsk.name ?? "Deine Fahrt"} · {Math.round(rpeAsk.duration_s / 60)} min — dein Gefühl
            zählt: 1 = ganz locker, 10 = alles gegeben.
          </p>
          <div className="rpe-scale">
            {Array.from({ length: 10 }, (_, i) => i + 1).map((n) => (
              <button key={n} className="rpe-btn" onClick={() => void handleRpe(rpeAsk, n)}>
                {n}
              </button>
            ))}
          </div>
          <p className="reason">
            Deine Antwort schärft die Belastungs-Schätzung — GPS allein sieht nicht alles.
          </p>
          <button className="linkish" onClick={() => setRpeAsk(null)}>
            später beantworten
          </button>
        </section>
      )}

      <section className="card">
        <h2>Fahrten importieren</h2>
        <UploadDropzone
          onUploaded={async (neue) => {
            await refresh();
            // Nach dem Import gleich nach dem Gefuehl fragen (§8) — aber nur
            // fuer die letzte Fahrt, sonst prasseln zehn Fragen herunter.
            const ohneRpe = neue.filter((ride) => ride.rpe === null);
            setRpeAsk(ohneRpe.length > 0 ? ohneRpe[ohneRpe.length - 1] : null);
          }}
        />
      </section>

      {rides.length > 0 && (
        <section className="card">
          <h2>Fahrtenlog</h2>
          <table>
            <thead>
              <tr>
                <th>Datum</th>
                <th>Name</th>
                <th>km</th>
                <th>Dauer</th>
                <th>Score</th>
                <th>Quelle</th>
                <th>Neuland</th>
                <th>RPE</th>
              </tr>
            </thead>
            <tbody>
              {[...rides].reverse().map((ride) => (
                <tr
                  key={ride.id}
                  className="ride-row"
                  onClick={() => navigate(`/rides/${ride.id}`)}
                  title="Zur Traineranalyse"
                >
                  <td>{new Date(ride.start_time).toLocaleDateString("de-DE")}</td>
                  <td>{ride.name ?? "—"}</td>
                  <td>{(ride.distance_m / 1000).toFixed(1)}</td>
                  <td>{Math.round(ride.duration_s / 60)} min</td>
                  <td>{ride.effort_score !== null ? Math.round(ride.effort_score) : "—"}</td>
                  <td
                    title={
                      (ride.is_ebike
                        ? "E-Bike: ohne Powermeter keine Watt-Kennzahlen — die Physik kann Motor und Beine nicht trennen (§6). "
                        : "") +
                      (ride.score_source === "power"
                        ? "Powermeter (Goldstandard)"
                        : ride.score_source === "hr"
                          ? "Herzfrequenz (innere Last)"
                          : "Physik-Schätzung aus GPS")
                    }
                  >
                    {ride.is_ebike ? "🔋 " : ""}
                    {ride.score_source === "power"
                      ? "⚡ Watt"
                      : ride.score_source === "hr"
                        ? "❤️ HF"
                        : "GPS"}
                  </td>
                  <td title="Neu befahrener Schotter (§10)">
                    {ride.new_gravel_m ? `🧭 ${Math.round(ride.new_gravel_m)} m` : "—"}
                  </td>
                  <td onClick={(e) => e.stopPropagation()}>
                    {ride.rpe !== null ? (
                      ride.rpe
                    ) : (
                      <button className="linkish" onClick={() => setRpeAsk(ride)}>
                        beantworten
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </>
  );
}
