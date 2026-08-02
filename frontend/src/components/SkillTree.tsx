// Die drei Skill-Zweige (§12) als Balken — GEMESSEN, nicht gewaehlt.
//
// Die Balken sind relativ zum staerksten Zweig skaliert, nicht zu einer festen
// Obergrenze: Es gibt keine „volle" Ausdauer, und ein Balken, der bei jedem
// irgendwann rechts anschlaegt, hoerte auf, etwas zu erzaehlen.

import { skillTrees } from "../labels";
import { useT } from "../i18n";

export default function SkillTree({
  skills,
  title = true,
}: {
  skills: Record<string, number>;
  title?: boolean;
}) {
  const t = useT();
  const SKILL_TREES = skillTrees(t);
  const max = Math.max(1, ...SKILL_TREES.map((tree) => skills[tree.key] ?? 0));

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      {title && (
        <span style={{ fontWeight: 700, fontSize: 15 }}>
          {t("skills.title")}{" "}
          <span style={{ color: "var(--color-neutral-600)", fontWeight: 500 }}>
            {t("skills.subtitle")}
          </span>
        </span>
      )}
      <div className="sq-skillgrid">
        {SKILL_TREES.map((tree) => {
          const wert = skills[tree.key] ?? 0;
          return (
            <Zeile key={tree.key} label={tree.label} percent={(wert / max) * 100} wert={wert} />
          );
        })}
      </div>
    </div>
  );
}

function Zeile({ label, percent, wert }: { label: string; percent: number; wert: number }) {
  return (
    <>
      <span>{label}:</span>
      <div className="sq-bar-track" style={{ height: 11 }}>
        <div
          className="sq-bar-fill"
          style={{ width: `${percent}%`, background: "var(--color-accent)" }}
        />
      </div>
      <span className="zahl">{Math.round(wert)}</span>
    </>
  );
}
