// Fokus-Deklaration (§12): was du WERDEN willst.
//
// Wichtig fuer das Spiegel-Prinzip: Der Fokus aendert NICHT, was du kannst — er
// lenkt nur, welche Quests kommen. Skillpunkte fliessen weiter dorthin, wo echte
// Arbeit erbracht wurde. Darum sitzt er hier und nicht bei den Skill-Zweigen.

import { SKILL_TREES } from "../labels";

const HINWEIS: Record<string, string> = {
  climber: "Fokus Bergfloh — kurze, steile Anstiege und Wiederholungsintervalle.",
  sprinter: "Fokus Antritt — explosive Sprints und Sekunden-Spitzen.",
  rouleur: "Fokus Rouleur — lange, gleichmäßige Blocks nah an der Schwelle.",
};

export default function FocusPicker({
  focus,
  suggested,
  eingestuft,
  onPick,
}: {
  focus: string | null;
  //: Beobachtung aus den bisherigen Fahrten — Vorschlag, keine Vorschrift.
  suggested: string | null;
  //: Vor bestandener Aufnahmepruefung greift der Fokus noch nicht (§7).
  eingestuft: boolean;
  onPick: (tree: string) => void;
}) {
  return (
    <div className="sq-panel">
      <div>
        <div className="sq-panel-title">Dein Fokus diese Saison</div>
        <div className="sq-panel-sub">
          Lenkt, welche Quests dir bevorzugt vorgeschlagen werden. Jederzeit wechselbar.
        </div>
      </div>
      <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
        {SKILL_TREES.map((tree) => (
          <button
            key={tree.key}
            type="button"
            className={`sq-focus-pill${focus === tree.key ? " active" : ""}`}
            title={tree.goal}
            aria-pressed={focus === tree.key}
            onClick={() => onPick(tree.key)}
          >
            {tree.short}
          </button>
        ))}
      </div>
      <div style={{ color: "var(--color-accent-700)", fontSize: 14 }}>
        {focus
          ? eingestuft
            ? HINWEIS[focus]
            : "Gemerkt. Er greift, sobald die Aufnahmeprüfung durch ist: Die ersten drei Fahrten sind für alle gleich, sonst wäre die Einstufung nicht vergleichbar."
          : suggested
            ? `Dein Fahren zeigt bisher vor allem ${
                SKILL_TREES.find((t) => t.key === suggested)?.label ?? ""
              } — such dir aus, ob du das ausbauen oder etwas anderes werden willst.`
            : "Optional: Sag, was du werden willst — es lenkt, welche Bosse dich finden. Ohne Fokus geht es auch."}
      </div>
    </div>
  );
}
