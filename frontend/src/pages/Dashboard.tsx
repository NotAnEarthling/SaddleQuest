// Spiegel-Dashboard (/dashboard) — uebernommen aus design/Spiegel Dashboard.dc.html.
//
// Das Cockpit zeigt die beiden Achsen (§5) bewusst als ZWEI getrennte Balken:
// Charakter-Level in Akzentfarbe (permanent, steigt nur), Form-Stufe in Gruen
// (lebendig, kann fallen). Sie zusammenzulegen waere die eine Vereinfachung,
// die das ganze Progressionsmodell kaputtmachen wuerde.
//
// Abweichungen vom Entwurf:
//  · Im Ring sitzt die echte MirrorFigure statt der Rad-Silhouette — sie traegt
//    Trikotfarbe (Form-Stufe), Groesse (Level), Aura (Mana) und Kulisse
//    (Skill-Anteile). Der Entwurf nennt seine Silhouette selbst „Platzhalter".
//  · Belohnungen, Kosmetik und Messstufe haengen an den Flags in features.ts
//    und sind derzeit aus.

import { useState } from "react";
import { Link } from "react-router-dom";
import * as api from "../api";
import FocusPicker from "../components/FocusPicker";
import ManaBar from "../components/ManaBar";
import MirrorFigure from "../components/MirrorFigure";
import MirrorRing from "../components/MirrorRing";
import QuestHero from "../components/QuestHero";
import SkillTree from "../components/SkillTree";
import StatBar from "../components/StatBar";
import { useCurrentUser } from "../hooks/useAuth";
import { useDash } from "../hooks/useDash";
import { useT, type TFunc } from "../i18n";
import { useUnits } from "../units";
import { ROEMISCH, STUFEN_REIHE, formStufeLabel, stufenNamen } from "../labels";
import type { Status } from "../types";

export default function Dashboard() {
  const user = useCurrentUser();
  const { status, quests, refresh } = useDash();
  const t = useT();
  const u = useUnits();
  const [error, setError] = useState<string | null>(null);
  const ridesWord = (n: number) => t(n === 1 ? "common.rides.one" : "common.rides.other");

  async function handleFocus(tree: string) {
    setError(null);
    try {
      // Nochmal derselbe Knopf = Fokus wieder abwaehlen.
      await api.setFocus(status?.focus === tree ? null : tree);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  if (!status) return <p>{t("dashboard.loading")}</p>;

  const stufe = formStufeLabel(t, status.form_stufe, status.form_division);
  const levelProzent =
    status.xp_for_next_level > 0 ? (status.xp_into_level / status.xp_for_next_level) * 100 : 0;

  return (
    <>
      {error && <p className="error">{error}</p>}

      <div className="sq-dash-head">
        <div>
          <div style={{ fontFamily: "var(--font-heading)", fontSize: 30, lineHeight: 1 }}>
            {user.name}
          </div>
          <div style={{ color: "var(--color-neutral-700)", marginTop: 4 }}>
            {t("dashboard.welcome")}
          </div>
        </div>
        <span
          style={{
            background: "var(--color-accent-2-100)",
            color: "var(--color-accent-2-800)",
            border: "1.5px solid var(--color-accent-2-300)",
            padding: "10px 20px",
            borderRadius: 999,
            fontFamily: "var(--font-heading)",
            fontSize: 20,
          }}
        >
          {stufe ?? t("dashboard.notRanked")}
        </span>
      </div>

      <div className="sq-dash-grid">
        <div className="sq-dash-figure">
          <MirrorRing percent={levelProzent} level={status.level}>
            <MirrorFigure status={status} />
          </MirrorRing>
          <div
            style={{
              textAlign: "center",
              color: "var(--color-accent-800)",
              fontSize: 14,
              lineHeight: 1.4,
              maxWidth: 250,
            }}
          >
            {t("dashboard.figureCaption")}
          </div>
        </div>

        <div className="sq-dash-values">
          <StatBar
            label={
              <>
                ⭐ {t("dashboard.level")}{" "}
                <span style={{ color: "var(--color-neutral-600)", fontWeight: 500 }}>
                  {t("dashboard.levelMeta")}
                </span>
              </>
            }
            meta={`${Math.round(status.xp_into_level)} / ${Math.round(
              status.xp_for_next_level,
            )} XP`}
            percent={levelProzent}
          />

          <StatBar
            label={
              <>
                🌡️ {t("dashboard.form")}{" "}
                <span style={{ color: "var(--color-neutral-600)", fontWeight: 500 }}>
                  {t("dashboard.formMeta")}
                </span>
              </>
            }
            meta={formMeta(t, status)}
            percent={(status.form_progress ?? 0) * 100}
            color="var(--color-accent-2-500)"
          />

          <div className="sq-kennzahlen">
            {status.ftp_w ? (
              <>
                <span>
                  {t("dashboard.threshold")} <b>{Math.round(status.ftp_w)} W</b>
                </span>
                <span className="sep">·</span>
                <span>
                  <b>{status.wkg_age_graded !== null ? u.num(status.wkg_age_graded, 2) : "—"} W/kg</b>{" "}
                  <span style={{ color: "var(--color-neutral-600)" }}>{t("dashboard.ageGraded")}</span>
                </span>
                <span className="sep">·</span>
              </>
            ) : (
              <>
                <span style={{ color: "var(--color-neutral-700)" }}>{t("dashboard.noThreshold")}</span>
                <span className="sep">·</span>
              </>
            )}
            {status.lthr_bpm && (
              <>
                <span>
                  ❤️ <b>{Math.round(status.lthr_bpm)} bpm</b> {t("dashboard.threshold")}
                </span>
                <span className="sep">·</span>
              </>
            )}
            <span>
              <b>{status.ride_count}</b> {ridesWord(status.ride_count)}
            </span>
          </div>

          <ManaBar status={status} />

          <SkillTree skills={status.skills} />

          <p style={{ margin: 0, fontSize: 14, color: "var(--color-neutral-700)" }}>
            {status.terrain
              ? t(status.terrain === "huegelig" ? "dashboard.terrainHilly" : "dashboard.terrainFlat", {
                  mpk: u.climbPerDistance(status.terrain_median_m_per_km ?? 0),
                  count: status.terrain_sample_size,
                  rides: ridesWord(status.terrain_sample_size),
                })
              : t("dashboard.terrainUnknown")}
          </p>
        </div>
      </div>

      <div className="sq-cardrow">
        <FocusPicker
          focus={status.focus}
          suggested={status.suggested_focus}
          eingestuft={status.form_stufe !== null}
          onPick={(tree) => void handleFocus(tree)}
        />
      </div>

      {quests ? (
        <QuestHero
          quest={quests.daily}
          done={quests.daily_done}
          action={{ label: t("dashboard.toQuests"), to: "/quests" }}
        />
      ) : (
        <p>{t("dashboard.loadingQuest")}</p>
      )}

      <p style={{ margin: 0, fontSize: 14, color: "var(--color-neutral-600)" }}>
        {t("dashboard.footerA")} <Link to="/rides">{t("nav.rides")}</Link> {t("dashboard.footerB")}{" "}
        <Link to="/progression">{t("nav.analysis")}</Link>
        {t("dashboard.footerC")}
      </p>
    </>
  );
}

// „Wanderer II → I · 53 %": das nahe naechste Ziel (§6, 18 sichtbare Schritte).
// Bei Unterstufe I geht es in die naechste Hauptstufe, bei Legende I ist Schluss.
function formMeta(t: TFunc, status: Status): string | undefined {
  if (!status.form_stufe || status.form_division === null) return undefined;
  const namen = stufenNamen(t);
  const name = namen[status.form_stufe] ?? status.form_stufe;
  const prozent =
    status.form_progress !== null ? ` · ${Math.round(status.form_progress * 100)} %` : "";

  if (status.form_division > 1) {
    return `${name} ${ROEMISCH[status.form_division]} → ${
      ROEMISCH[status.form_division - 1]
    }${prozent}`;
  }
  const index = STUFEN_REIHE.indexOf(status.form_stufe as (typeof STUFEN_REIHE)[number]);
  const naechste = index >= 0 && index < STUFEN_REIHE.length - 1 ? STUFEN_REIHE[index + 1] : null;
  if (!naechste) return `${name} I ${t("dashboard.peakSuffix")}${prozent}`;
  return `${name} I → ${namen[naechste]}${prozent}`;
}
