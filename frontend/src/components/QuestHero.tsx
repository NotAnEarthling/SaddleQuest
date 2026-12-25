// Die Tages-Quest als Hero (Spiegel Dashboard.dc.html / Quests.dc.html).
//
// ABWEICHUNG vom Entwurf: Dort heisst der Knopf „Quest annehmen". Annehmen
// laesst sich hier nichts — eine Quest gilt als erledigt, wenn eine echte Fahrt
// sie erfuellt (§10 „verifizierbar"), nicht per Klick. Ein Knopf, der so tut,
// als koenne man sich zu etwas verpflichten, waere genau die Art Behauptung,
// die §3 verbietet. Der Aufrufer gibt darum vor, wohin der Knopf fuehrt.

import { Link } from "react-router-dom";
import { QUEST_ICONS, questText } from "../labels";
import { useT } from "../i18n";
import type { DailyQuest, DoneBasis } from "../types";
import DoneBasisHint from "./DoneBasisHint";

export default function QuestHero({
  quest,
  action,
  done = false,
  basis = null,
}: {
  quest: DailyQuest;
  action?: { label: string; to: string };
  // Tages-Quest heute durch echte Fahrten erfüllt (§10)? Dann zeigt auch der
  // Spiegel „erledigt ✓" + Ruhe-Hinweis (§3.4), wie das Quest-Board.
  done?: boolean;
  // Echt mit Watt/Puls geprüft oder nur geschätzt (reine GPS-Fahrt)?
  basis?: DoneBasis | null;
}) {
  const t = useT();
  return (
    <div className={`sq-questhero${done ? " erledigt" : ""}`}>
      <div style={{ maxWidth: 640 }}>
        {done && (
          <span className="sq-quest-kicker" style={{ marginBottom: 8 }}>
            ✓ {t("quests.doneKicker")}
          </span>
        )}
        <div className="sq-questhero-title">
          {QUEST_ICONS[quest.quest_type] ?? "📜"} {t("dashboard.todaysQuest")} ·{" "}
          {questText(t, quest.title_key, quest.params, quest.title)}
        </div>
        <div style={{ marginTop: 6, color: "var(--color-neutral-800)" }}>
          {done
            ? t("quests.doneRestHint")
            : questText(t, quest.narrative_key, quest.params, quest.narrative)}
        </div>
        {done && <DoneBasisHint basis={basis} />}
        {!done && (
          <div style={{ marginTop: 8, color: "var(--color-accent-700)", fontSize: 14 }}>
            {questText(t, quest.reason_key, quest.params, quest.reason)}
          </div>
        )}
        <details style={{ marginTop: 8 }}>
          <summary style={{ cursor: "pointer", color: "var(--color-accent-700)", fontSize: 14 }}>
            {t("quests.whatBehind")}
          </summary>
          <div style={{ marginTop: 6, fontSize: 14, color: "var(--color-neutral-800)" }}>
            {questText(t, quest.workout_key, quest.params, quest.workout)}
          </div>
        </details>
      </div>
      {action && (
        <Link className="btn btn-primary" to={action.to} style={{ whiteSpace: "nowrap" }}>
          {action.label}
        </Link>
      )}
    </div>
  );
}
