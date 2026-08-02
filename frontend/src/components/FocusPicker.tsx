// Fokus-Deklaration (§12): was du WERDEN willst.
//
// Wichtig fuer das Spiegel-Prinzip: Der Fokus aendert NICHT, was du kannst — er
// lenkt nur, welche Quests kommen. Skillpunkte fliessen weiter dorthin, wo echte
// Arbeit erbracht wurde. Darum sitzt er hier und nicht bei den Skill-Zweigen.

import { skillTrees } from "../labels";
import { useT } from "../i18n";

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
  const t = useT();
  const SKILL_TREES = skillTrees(t);
  return (
    <div className="sq-panel">
      <div>
        <div className="sq-panel-title">{t("focus.title")}</div>
        <div className="sq-panel-sub">{t("focus.sub")}</div>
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
            ? t(`focus.hint.${focus}`)
            : t("focus.notedYet")
          : suggested
            ? t("focus.suggested", {
                tree: SKILL_TREES.find((tr) => tr.key === suggested)?.label ?? "",
              })
            : t("focus.none")}
      </div>
    </div>
  );
}
