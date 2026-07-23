// Quests (/quests).
//
// Stand Etappe 1: der bisherige Quest-Ausschnitt, aus App.tsx herausgeloest.
// Overtrain-Gate, Wochen-Quests und Kampagne aus design/Quests.dc.html folgen
// in Etappe 3 — die Kampagne braucht ausserdem ein Backend-Modell, das es
// heute noch nicht gibt.

import { useDash } from "../hooks/useDash";
import { QUEST_ICONS } from "../labels";

export default function Quests() {
  const { quests } = useDash();
  if (!quests) return <p>Lade Quests…</p>;

  return (
    <>
      <section className="card quest">
        <h2>
          {QUEST_ICONS[quests.daily.quest_type] ?? "📜"} Heutige Quest: {quests.daily.title}
        </h2>
        <p>{quests.daily.narrative}</p>
        <p className="reason">{quests.daily.reason}</p>
        <details>
          <summary>Was steckt dahinter?</summary>
          <p>{quests.daily.workout}</p>
        </details>
      </section>

      {quests.weekly && (
        <section className="card">
          <h2>🏹 {quests.weekly.title}</h2>
          <p>{quests.weekly.narrative}</p>
          <p>
            Fortschritt:{" "}
            <strong>
              {quests.weekly.rides_done}/{quests.weekly.rides_target}
            </strong>{" "}
            Ausfahrten ·{" "}
            <strong>
              {quests.weekly.hard_rides_done}/{quests.weekly.hard_rides_target}
            </strong>{" "}
            Bossfights
          </p>
        </section>
      )}

      {quests.exploration && (
        <section className="card quest">
          <h2>
            {QUEST_ICONS.exploration} {quests.exploration.quest.title}
            {quests.exploration.completed && (
              <span className="badge badge-stufe explored-badge">✓ entdeckt</span>
            )}
          </h2>
          <p>{quests.exploration.quest.narrative}</p>
          <p className="reason">{quests.exploration.quest.reason}</p>
          <p>
            Bisher erkundet: <strong>{quests.exploration.explored_cell_count}</strong>{" "}
            Schotter-Felder
            {quests.exploration.last_new_gravel_m !== null && (
              <>
                {" · "}zuletzt{" "}
                <strong>{Math.round(quests.exploration.last_new_gravel_m)} m</strong> Neuland
              </>
            )}
          </p>
          <details>
            <summary>Was steckt dahinter?</summary>
            <p>{quests.exploration.quest.workout}</p>
          </details>
        </section>
      )}
    </>
  );
}
