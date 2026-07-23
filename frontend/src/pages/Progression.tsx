// Progression (/progression) — in der Navigation „Analyse".
//
// Stand Etappe 1: die bisherigen Verlaufsdiagramme. Meilensteine, Skill-Trees
// und die sechsstufige Rang-Leiter aus design/Progression.dc.html folgen in
// Etappe 3.

import ProgressCharts from "../components/ProgressCharts";
import { useDash } from "../hooks/useDash";

export default function Progression() {
  const { rides } = useDash();

  if (rides.length === 0) {
    return (
      <section className="card">
        <h2>📈 Analyse</h2>
        <p>
          Noch keine Fahrten — lade unter „Fahrten“ deine erste Tour hoch, dann wächst hier die
          Kurve.
        </p>
      </section>
    );
  }
  return <ProgressCharts />;
}
