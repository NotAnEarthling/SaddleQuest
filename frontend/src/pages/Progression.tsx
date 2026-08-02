// Progression (/progression) — uebernommen aus design/Progression.dc.html.
// In der Navigation heisst der Screen „Analyse".
//
// Abweichungen vom Entwurf:
//  · Die Formkurve ist der echte Verlaufsgraph aus ProgressCharts (mit eigenem
//    Zeitraum-Umschalter), nicht der gezeichnete SVG-Pfad des Entwurfs. Dessen
//    3M/6M/1J-Segment entfaellt darum — zwei Umschalter fuer dieselbe Sache
//    waeren eine Bedienfalle.
//  · Die Skill-Trees stehen als Punktestaende, nicht als dreistufige
//    Knotenleiter. Fuer Stufen braeuchte es Schwellen („ab wie vielen Punkten
//    ist Berg Stufe 2?"), die es im Domaenen-Kern nicht gibt. Sie zu erfinden
//    hiesse, Fortschritt zu behaupten (§3) — das gehoert entschieden, nicht
//    geraten.

import ProgressCharts from "../components/ProgressCharts";
import RankLadder from "../components/RankLadder";
import { useDash } from "../hooks/useDash";
import { skillTrees } from "../labels";
import { useT } from "../i18n";

export default function Progression() {
  const { rides, status } = useDash();
  const tf = useT();
  const SKILL_TREES = skillTrees(tf);

  if (rides.length === 0) {
    return (
      <div className="sq-panel">
        <div className="sq-panel-title">{tf("progression.empty.title")}</div>
        <div className="sq-panel-sub">{tf("progression.empty.sub")}</div>
      </div>
    );
  }

  return (
    <>
      <div>
        <div style={{ fontFamily: "var(--font-heading)", fontSize: 26 }}>
          {tf("progression.formCurve")}
        </div>
        <div style={{ color: "var(--color-neutral-700)", marginTop: 4 }}>
          {tf("progression.formCurveSub")}
        </div>
      </div>

      {status && (
        <div className="sq-milestones">
          <Kachel
            label={tf("progression.tiles.level")}
            wert={String(status.level)}
            ton="akzent"
          />
          <Kachel
            label={tf("progression.tiles.threshold")}
            wert={status.ftp_w !== null ? `${Math.round(status.ftp_w)} W` : "—"}
          />
          <Kachel
            label={tf("progression.tiles.wkg")}
            wert={
              status.wkg_age_graded !== null
                ? status.wkg_age_graded.toFixed(2).replace(".", ",")
                : "—"
            }
          />
          <Kachel
            label={tf("progression.tiles.totalRides")}
            wert={String(status.ride_count)}
            ton="gruen"
          />
        </div>
      )}

      <ProgressCharts />

      {status && (
        <div>
          <div style={{ fontWeight: 700, fontSize: 15, marginBottom: 14 }}>
            {tf("progression.skillTrees")}{" "}
            <span style={{ color: "var(--color-neutral-600)", fontWeight: 500 }}>
              {tf("progression.skillTreesSub")}
            </span>
          </div>
          <div className="sq-trees">
            {SKILL_TREES.map((tree) => {
              const wert = status.skills[tree.key] ?? 0;
              const max = Math.max(1, ...SKILL_TREES.map((t) => status.skills[t.key] ?? 0));
              const fuehrend = wert > 0 && wert === max;
              return (
                <div key={tree.key} className="sq-tree">
                  <div style={{ fontFamily: "var(--font-heading)", fontSize: 16 }}>
                    {tree.icon} {tree.label}
                  </div>
                  <div
                    style={{
                      fontFamily: "var(--font-heading)",
                      fontSize: 30,
                      margin: "10px 0 4px",
                      color: fuehrend ? "var(--color-accent-800)" : undefined,
                    }}
                  >
                    {Math.round(wert)}
                  </div>
                  <div style={{ fontSize: 12, color: "var(--color-neutral-600)" }}>
                    {tf("progression.points")}
                  </div>
                  <div className="sq-bar-track" style={{ height: 9, marginTop: 12 }}>
                    <div
                      className="sq-bar-fill"
                      style={{
                        width: `${(wert / max) * 100}%`,
                        background: fuehrend
                          ? "var(--color-accent)"
                          : "var(--color-accent-2-500)",
                      }}
                    />
                  </div>
                  {status.focus === tree.key && (
                    <div style={{ marginTop: 10, fontSize: 12, color: "var(--color-accent-700)" }}>
                      {tf("progression.declaredFocus")}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {status && <RankLadder status={status} />}
    </>
  );
}

function Kachel({
  label,
  wert,
  ton,
}: {
  label: string;
  wert: string;
  ton?: "akzent" | "gruen";
}) {
  const hintergrund =
    ton === "akzent"
      ? "var(--color-accent-100)"
      : ton === "gruen"
        ? "var(--color-accent-2-100)"
        : "var(--color-neutral-100)";
  const farbe =
    ton === "akzent"
      ? "var(--color-accent-800)"
      : ton === "gruen"
        ? "var(--color-accent-2-800)"
        : undefined;

  return (
    <div className="sq-metric" style={{ background: hintergrund }}>
      <div className="sq-metric-label" style={farbe ? { color: farbe } : undefined}>
        {label}
      </div>
      <div className="sq-metric-wert" style={farbe ? { color: farbe } : undefined}>
        {wert}
      </div>
    </div>
  );
}
