// Fahrt-Analyse (/rides/:id) — die Traineransicht einer einzelnen Fahrt.
//
// Stand Etappe 1: der bisherige Detail-Ausschnitt. Karte und Kurven kommen
// bereits aus components/RideTrackView (echter Leaflet-Track). Terrain-Badge,
// Kalibrierungs-Hinweis und die RPE-Frage im Design-Gewand aus
// design/Ride-Analyse.dc.html folgen in Etappe 3.

import { useNavigate, useParams } from "react-router-dom";
import RideTrackView from "../components/RideTrackView";
import { useDash } from "../hooks/useDash";
import { SKILL_TREES } from "../labels";

export default function RideAnalysis() {
  const { rides } = useDash();
  const navigate = useNavigate();
  const { id } = useParams();
  const ride = rides.find((r) => String(r.id) === id);

  if (!ride) {
    return (
      <section className="card">
        <p>Diese Fahrt gibt es nicht (mehr).</p>
        <button className="linkish" onClick={() => navigate("/rides")}>
          zurück zu den Fahrten
        </button>
      </section>
    );
  }

  const netto =
    ride.moving_time_s && ride.moving_time_s > 0
      ? (ride.distance_m / ride.moving_time_s) * 3.6
      : null;

  return (
    <>
      <button className="linkish" onClick={() => navigate("/rides")}>
        ← Fahrten
      </button>
      <section className="card">
        <h2>
          {ride.is_ebike ? "🔋 " : "🚴 "}
          {ride.name ?? "Fahrt"}{" "}
          <span className="hero-name">
            {new Date(ride.start_time).toLocaleDateString("de-DE")}
          </span>
        </h2>
        <div className="kennzahlen">
          <Kennzahl label="Distanz" value={`${(ride.distance_m / 1000).toFixed(1)} km`} />
          <Kennzahl label="Dauer (brutto)" value={`${Math.round(ride.duration_s / 60)} min`} />
          {netto !== null && <Kennzahl label="Netto-Schnitt" value={`${netto.toFixed(1)} km/h`} />}
          {ride.top_speed_mps !== null && (
            <Kennzahl label="Spitze (5 s)" value={`${(ride.top_speed_mps * 3.6).toFixed(1)} km/h`} />
          )}
          {ride.effort_score !== null && (
            <Kennzahl label="Effort-Score" value={`${Math.round(ride.effort_score)}`} />
          )}
          {ride.best_20min_w !== null && (
            <Kennzahl label="Beste 20 min" value={`${Math.round(ride.best_20min_w)} W`} />
          )}
          {ride.normalized_power_w !== null && (
            <Kennzahl label="Normalized Power" value={`${Math.round(ride.normalized_power_w)} W`} />
          )}
          {ride.best_20min_hr != null && (
            <Kennzahl label="Beste 20 min HF" value={`${Math.round(ride.best_20min_hr)} bpm`} />
          )}
          {ride.new_gravel_m ? (
            <Kennzahl label="Neuland" value={`🧭 ${Math.round(ride.new_gravel_m)} m`} />
          ) : null}
          <Kennzahl label="RPE" value={ride.rpe !== null ? `${ride.rpe}/10` : "—"} />
        </div>
      </section>

      {Object.keys(ride.skill_points).length > 0 && (
        <section className="card">
          <h2>Skillpunkte dieser Fahrt (§12)</h2>
          <div className="bars">
            {SKILL_TREES.map((tree) => {
              const value = ride.skill_points[tree.key] ?? 0;
              const max = Math.max(1, ...SKILL_TREES.map((t) => ride.skill_points[t.key] ?? 0));
              return (
                <div className="bar-row" key={tree.key}>
                  <span className="bar-label">
                    {tree.icon} {tree.label}
                  </span>
                  <div className="bar-track">
                    <div
                      className="bar-fill bar-skill"
                      style={{ width: `${(value / max) * 100}%` }}
                    />
                  </div>
                  <span className="bar-value">{Math.round(value)}</span>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* Karte (gefahrene Route, nach Watt/Tempo/Höhe/Puls einfärbbar) + Höhen-/
          Watt-/Puls-Kurven + Coaching-Text aus der gespeicherten Zeitreihe.
          Altfahrten ohne Track zeigen darin ehrlich nur den Hinweis — ihre
          Punkte wurden nach dem Upload gelöscht (§3). */}
      <RideTrackView ride={ride} />
    </>
  );
}

function Kennzahl({ label, value }: { label: string; value: string }) {
  return (
    <div className="kennzahl">
      <span className="kennzahl-label">{label}</span>
      <span className="kennzahl-value">{value}</span>
    </div>
  );
}
