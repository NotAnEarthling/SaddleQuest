// Die sechsstufige Rang-Leiter (§6) — Progression.dc.html.
//
// ZWEI Abweichungen vom Entwurf, beide inhaltlich zwingend:
//
// 1. Namen. Der Entwurf schreibt Reiter und Kapitaen fuer Rang 4 und 5.
//    Massgeblich ist PROJECT.md §6 und das Backend-Enum: Veteran und
//    Grenzgaenger (entschieden am 23.07.2026). Die Namen kommen aus labels.ts,
//    damit sie an genau einer Stelle stehen.
//
// 2. Grenzwerte. Der Entwurf beschriftet die Raenge mit absoluten Watt
//    („ab 250 W"). Das waere gegen das Kernprinzip: §6 stuft nach W/kg an der
//    Schwelle, geschlechts- UND altersangepasst (Age-Grading). Absolute Watt
//    wuerden leichte, weibliche und aeltere Fahrer strukturell nach unten
//    sortieren — genau der Anti-KOM-Fehler, den die App vermeiden will.
//    Darum steht hier kein Schwellenwert, sondern der eigene age-graded Wert.

import { stufenNamen, STUFEN_REIHE, ROEMISCH } from "../labels";
import { useT } from "../i18n";
import { useUnits } from "../units";
import type { Status } from "../types";

export default function RankLadder({ status }: { status: Status }) {
  const t = useT();
  const u = useUnits();
  const STUFEN_NAMEN = stufenNamen(t);
  const aktuellerIndex = status.form_stufe
    ? STUFEN_REIHE.indexOf(status.form_stufe as (typeof STUFEN_REIHE)[number])
    : -1;
  const naechste =
    aktuellerIndex >= 0 && aktuellerIndex < STUFEN_REIHE.length - 1
      ? STUFEN_NAMEN[STUFEN_REIHE[aktuellerIndex + 1]]
      : null;

  return (
    <div>
      <div style={{ fontWeight: 700, fontSize: 15, marginBottom: 14 }}>
        {t("rankLadder.title")}{" "}
        <span style={{ color: "var(--color-neutral-600)", fontWeight: 500 }}>
          {t("rankLadder.subtitle")}
          {aktuellerIndex >= 0 &&
            ` ${t("rankLadder.rankOf", {
              index: aktuellerIndex + 1,
              count: STUFEN_REIHE.length,
            })}`}
        </span>
      </div>

      <div className="sq-rankrow">
        {STUFEN_REIHE.map((stufe, index) => {
          const zustand =
            aktuellerIndex < 0
              ? "locked"
              : index < aktuellerIndex
                ? "done"
                : index === aktuellerIndex
                  ? "now"
                  : "locked";
          return (
            <div key={stufe} className={`sq-rank ${zustand}`}>
              <span className="sq-rank-badge">
                {zustand === "done"
                  ? "✓"
                  : zustand === "now"
                    ? (status.form_division !== null && ROEMISCH[status.form_division]) || "●"
                    : "🔒"}
              </span>
              <span
                className="sq-rank-name"
                style={zustand === "now" ? { color: "var(--color-accent-800)" } : undefined}
              >
                {STUFEN_NAMEN[stufe]}
              </span>
              <span
                className="sq-rank-note"
                style={zustand === "now" ? { color: "var(--color-accent-700)" } : undefined}
              >
                {zustand === "now"
                  ? status.wkg_age_graded !== null
                    ? t("rankLadder.youWkg", {
                        wkg: u.num(status.wkg_age_graded, 2),
                      })
                    : t("rankLadder.you")
                  : zustand === "done"
                    ? t("rankLadder.done")
                    : t("rankLadder.todo")}
              </span>
            </div>
          );
        })}
      </div>

      {aktuellerIndex < 0 ? (
        <p style={{ marginTop: 12, fontSize: 13, color: "var(--color-neutral-700)" }}>
          {status.is_ebike ? t("rankLadder.explorer") : t("rankLadder.notRanked")}
        </p>
      ) : (
        status.form_progress !== null && (
          <div style={{ marginTop: 12 }}>
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                fontSize: 13,
                marginBottom: 6,
                gap: 12,
              }}
            >
              <span style={{ color: "var(--color-neutral-700)" }}>
                {status.form_division !== null && status.form_division > 1 ? (
                  <>
                    {t("rankLadder.progressTo")}{" "}
                    <b>
                      {STUFEN_NAMEN[status.form_stufe ?? ""]}{" "}
                      {ROEMISCH[status.form_division - 1]}
                    </b>
                  </>
                ) : naechste ? (
                  <>
                    {t("rankLadder.progressTo")} <b>{naechste}</b>
                  </>
                ) : (
                  <b>{t("rankLadder.topReached")}</b>
                )}
              </span>
              <span style={{ color: "var(--color-neutral-600)" }}>
                {Math.round(status.form_progress * 100)} %
              </span>
            </div>
            <div className="sq-bar-track">
              <div
                className="sq-bar-fill"
                style={{
                  width: `${Math.max(2, status.form_progress * 100)}%`,
                  background: "var(--color-accent)",
                }}
              />
            </div>
            <p style={{ marginTop: 8, fontSize: 13, color: "var(--color-neutral-600)" }}>
              {t("rankLadder.explain")}
            </p>
          </div>
        )
      )}
    </div>
  );
}
